from footybitez.utils.gemini_client import create_gemini_client
import os
import io
import time
import requests
import random
import re
import warnings
import json
import logging
from dotenv import load_dotenv
from footybitez.utils.llm_models import GEMINI_VISION_MODELS

logger = logging.getLogger(__name__)

# Suppress the ddgs package rename warning from duckduckgo_search
warnings.filterwarnings("ignore", category=RuntimeWarning, message=".*duckduckgo_search.*ddgs.*")
warnings.filterwarnings("ignore", category=UserWarning, message=".*ddgs.*")

# Support both the new 'ddgs' package and the legacy 'duckduckgo_search'
try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None


class MediaSourcer:
    def __init__(self, download_dir="footybitez/media/downloads"):
        load_dotenv()
        self.pexels_api_key = os.getenv("PEXELS_API_KEY")
        self.unsplash_api_key = os.getenv("UNSPLASH_ACCESS_KEY")
        self.pixabay_api_key = os.getenv("PIXABAY_API_KEY")
        self.api_football_key = os.getenv("API_FOOTBALL_KEY")
        self.gemini_keys = self._collect_gemini_keys()
        self.download_dir = download_dir
        self.credits_file = os.path.join(download_dir, "image_credits.txt")
        # In-memory cache so the same entity isn't looked up twice against
        # API-Football's tight daily quota (100 req/day) within one pipeline run.
        self._api_football_cache = {}
        # (api_key, model) pairs known to be quota-exhausted or unavailable for the
        # rest of THIS run. Without this, a 429 (quota) or 404 (model retired) on the
        # very first image check gets rediscovered from scratch on every subsequent
        # image — observed burning 5+ minutes per image once the free-tier daily
        # quota was hit, because every candidate re-tried the same dead combination.
        self._gemini_unusable = set()
        self._vision_calls = 0
        self._vision_budget = max(0, int(os.getenv("GEMINI_VISION_MAX_CALLS", "8")))
        
        # Clean directory at startup to ensure no stale cached assets are reused
        self.startup_cleanup()
        os.makedirs(download_dir, exist_ok=True)
        self.used_urls = set()

        # ── Football-only filter constants ──────────────────────────────────
        # Keywords that identify wrong-sport or wrong-gender content
        self._BAD_KEYWORDS = [
            # American football
            "nfl", "gridiron", "american football", "superbowl", "super bowl",
            "touchdown", "quarterback", "helmet", "nfl draft", "cfl", "afl",
            # Rugby
            "rugby", "rugby union", "rugby league",
            # Other sports
            "cricket", "hockey", "nhl", "baseball", "basketball", "nba",
            "tennis", "golf", "boxing", "mma", "volleyball",
            # Beach/futsal variants (different from standard association football)
            "beach socca", "beach soccer", "beach football", "sand soccer",
            "futsal", "futbol sala", "indoor football", "indoor soccer",
            "seven-a-side", "five-a-side",
            # Wrong gender
            "women", "woman", "female", "ladies", "girls",
            "nwsl", "wsl", "nwt", "women's national", "women football",
            "women soccer", "womens",
        ]
        # Safe suffix appended to every query
        self._FOOTBALL_SAFE_SUFFIX = "association football soccer men"
        # Negative suffix for search engines that support it
        self._FOOTBALL_NEG_SUFFIX = "-nfl -american -rugby -gridiron -cricket -hockey -women -nwsl -wsl -beach -futsal"

        # Initialize credits file
        if os.path.exists(self.credits_file):
            os.remove(self.credits_file)

    def startup_cleanup(self):
        """Cleans download folder of any leftover or failed cache files at startup."""
        import shutil
        if os.path.exists(self.download_dir):
            try:
                for filename in os.listdir(self.download_dir):
                    file_path = os.path.join(self.download_dir, filename)
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.unlink(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
            except Exception as e:
                print(f"Startup cleanup warning: {e}")


    def _collect_gemini_keys(self):
        keys = []
        for suffix in ["", "2", "3"]:
            val = os.getenv(f"GEMINI_API_KEY{suffix}")
            if val:
                keys.append(val)
        return keys

    def cleanup(self):
        """Deletes all downloaded media files to save space."""
        import shutil
        if os.path.exists(self.download_dir):
            try:
                shutil.rmtree(self.download_dir)
                os.makedirs(self.download_dir, exist_ok=True)
                print(f"Cleaned up {self.download_dir}")
            except Exception as e:
                print(f"Cleanup warning: {e}")

    def _add_credit(self, text):
        """Appends a credit line to the credits file."""
        with open(self.credits_file, "a", encoding="utf-8") as f:
            f.write(text + "\n")

    def _write_image_meta(self, filepath: str, source: str, artist: str = ""):
        try:
            with open(filepath + ".json", "w", encoding="utf-8") as f:
                json.dump({"source": source, "artist": artist}, f)
        except Exception:
            pass

    def _download_file(self, url, filepath, context_query: str = "", strict: bool = True):
        """
        Downloads a file using requests with headers, then runs it through the
        safety+relevance MIDDLEWARE before it is allowed to remain on disk.

        `context_query` is the topic/entity/segment text this image is supposed to
        depict — passed to the vision check so it verifies actual relevance to the
        script, not just "is this football in general".

        `strict` controls fail-safe behaviour if the vision check itself cannot be
        completed (quota exhausted, network error, etc.):
          - True  (default; used for open/uncurated sources like DDG, Wikimedia,
            AI-generated images) -> the file is REJECTED (fail closed).
          - False (used for pre-moderated sources like Unsplash/Pixabay/TheSportsDB/
            Wikipedia that already apply their own safe-search) -> the file is kept,
            relying on the text-keyword filter that already ran.
        """
        if not hasattr(self, "_rejected_downloads"):
            self._rejected_downloads = set()
        cache_key = (url, context_query, strict)
        if cache_key in self._rejected_downloads:
            return
        if strict and not self._vision_available():
            return
        if os.path.exists(filepath):
            return
        try:
            if "wikimedia.org" in url:
                headers = {
                    'User-Agent': 'FootyBitezBot/1.0 (contact: admin@footybitez.com; sudden-developer)'
                }
            else:
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                  'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0'
                }
            with requests.get(url, headers=headers, stream=True, timeout=15) as r:
                r.raise_for_status()
                if 'text/html' in r.headers.get('Content-Type', '').lower():
                    return
                with open(filepath, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
        except Exception as e:
            print(f"Download failed {url}: {e}")
            return

        if not os.path.exists(filepath):
            return

        if os.path.getsize(filepath) < 100:
            os.remove(filepath)
            return

        # Reject tiny previews before consuming a vision call.
        try:
            from PIL import Image
            with Image.open(filepath) as image:
                if min(image.size) < 360 or max(image.size) < 640:
                    self._rejected_downloads.add(cache_key)
                    os.remove(filepath)
                    return
        except Exception:
            self._rejected_downloads.add(cache_key)
            os.remove(filepath)
            return

        # Run post-download visual safety+relevance MIDDLEWARE.
        # This is deliberately OUTSIDE the download try/except above: a bug in (or
        # transient error from) the safety check must never be swallowed and must
        # never leave an unverified image sitting on disk. Any failure here defaults
        # to rejecting the file rather than silently accepting it.
        try:
            passed = self._check_image_safety_and_relevance(filepath, context_query=context_query, strict=strict)
        except Exception as e:
            print(f"[Filter] Safety check crashed for {os.path.basename(filepath)}: {e}. Rejecting (fail-safe).")
            passed = False

        if not passed:
            self._rejected_downloads.add(cache_key)
            print(f"[Filter] Visual safety/relevance check failed for: {os.path.basename(filepath)}. Deleting.")
            try:
                os.remove(filepath)
            except Exception:
                pass
        else:
            print(f"DEBUG MEDIA: Downloaded {os.path.basename(filepath)} FROM {url}")


    # ─────────────────────────────────────────────────────────
    # FOOTBALL-ONLY FILTER ENGINE
    # ─────────────────────────────────────────────────────────

    def _make_football_query(self, raw_query: str, is_entity: bool = False) -> str:
        """
        Sanitizes a raw search query to be football-specific.
        Strips bad-sport keywords and appends sport-safe terms.
        """
        from footybitez.media.football_scope import permitted_keywords, scope_for, search_suffix
        q = raw_query.strip()
        scope = getattr(self, '_scene_scope', None) or scope_for(q)
        allowed = permitted_keywords(scope)
        suffix = search_suffix(scope)
        # Remove any bad keywords accidentally in the query
        for bk in self._BAD_KEYWORDS:
            if bk in allowed:
                continue
            q = re.sub(r"(?<!\w)" + re.escape(bk) + r"(?!\w)", "", q, flags=re.IGNORECASE).strip()
        # Always append the safe football suffix
        if suffix not in q.lower():
            q = f"{q} {suffix}"
        return q

    def _is_bad_image(self, url: str = "", title: str = "", tags: str = "") -> bool:
        """
        Returns True if this image should be rejected (wrong sport / wrong gender / adult content).
        Checks URL, filename, title, and tags strings.
        """
        # 1. Check for adult/NSFW substrings in the URL (case-insensitive)
        url_lower = url.lower()
        nsfw_url_substrings = [
            "porn", "xxx", "nsfw", "erotic", "nude", "nudit", "onlyfans", 
            "xvideo", "xhamster", "redtube", "youporn", "hentai", "milf", "blowjob", 
            "vagina", "penis", "pussy", "boobs", "naughty", "playboy", 
            "sensual", "softcore", "orgasm", "ejaculat", "semen",
            "fuck", "boob", "naked", "busty", "camgirl", "chaturbate",
            "xhcdn", "pornhub", "xvideos", "xnxx", "phncdn", "xv-cdn"
        ]
        for sub in nsfw_url_substrings:
            if sub in url_lower:
                print(f"[Filter] Rejected image — matched adult substring '{sub}' in URL: {url[:120]}")
                return True
                
        # Special check for 'sex' in the URL (excluding geographic / names false positives)
        if "sex" in url_lower:
            is_false_positive = False
            for fp in ["sussex", "essex", "middlesex", "sexton", "sexsmith"]:
                if fp in url_lower:
                    is_false_positive = True
                    break
            if not is_false_positive:
                print(f"[Filter] Rejected image — matched 'sex' (non-geographic) in URL: {url[:120]}")
                return True

        # 2. Check for adult/NSFW keywords in the title and tags (using word boundaries to avoid false positives)
        title_lower = title.lower() if title else ""
        tags_lower = tags.lower() if tags else ""
        
        # Removed 'adult' (conflicts with adult/senior team), 'hardcore' (conflicts with hardcore fans),
        # 'escort' (conflicts with player/child escorts), and 'dick' (conflicts with names like Dick Advocaat)
        adult_keywords_pattern = r"\b(porn|pornography|sex|nude|nudity|erotic|erotica|nsfw|hentai|naked|nakedness|sexy|sensual|busty|milf|xxx|softcore|blowjob|fuck|vagina|penis|boob|boobs|pussy|pornstar|playboy)\b"
        
        if re.search(adult_keywords_pattern, title_lower) or re.search(adult_keywords_pattern, tags_lower):
            print(f"[Filter] Rejected image — matched adult keyword in title or tags: Title='{title_lower[:100]}', Tags='{tags_lower[:100]}'")
            return True

        # 3. Check existing wrong-sport / wrong-gender keywords
        combined = f"{url} {title} {tags}".lower()
        # Normalize underscores to spaces for better matching
        combined = combined.replace("_", " ").replace("-", " ")
        from footybitez.media.football_scope import permitted_keywords
        allowed = permitted_keywords(getattr(self, '_scene_scope', None))
        for bk in self._BAD_KEYWORDS:
            if bk in allowed:
                continue
            if re.search(r"(?<!\w)" + re.escape(bk) + r"(?!\w)", combined):
                print(f"[Filter] Rejected image — matched bad keyword '{bk}' in: {url[:80]}")
                return True
        return False

    # Words the VISUAL_KEYWORD_RULES prompt (script_generator.py) reliably injects
    # around a name ("National Team", "World Cup", etc.) — excluded so they never
    # get mistaken for the actual entity being searched for.
    _NAME_TOKEN_STOPWORDS = {
        "the", "and", "of", "in", "on", "for", "national", "team", "teams",
        "football", "soccer", "world", "cup", "men", "club", "fc", "vs", "an",
        "action", "portrait", "match", "stadium", "association",
    }

    def _required_name_token(self, query: str) -> str | None:
        """
        Picks ONE distinguishing token from `query` that a candidate image's
        title/tags MUST contain — a cheap, offline check that works even when
        Gemini is unreachable/exhausted (unlike the vision-based relevance
        check, which is the only thing currently guarding against this).

        This exists because Wikimedia/Commons/TheSportsDB text search matches
        on ANY overlapping word, not the actual person — searching "Diego
        Maradona" surfaced "Diego Forlán" and "Diego Costa" photos in
        production (same first name, different person entirely), and those
        sailed straight through because Wikimedia is intentionally fail-open
        on the vision check (see _fetch_wikimedia_images) once Gemini's quota
        is exhausted. Matching on first name alone is nearly useless in
        football, where "Diego", "Carlos", "Luis" etc. are extremely common —
        so this specifically targets the SECOND capitalized name token
        (typically a surname) when the query looks like "[Full Name] [club]
        soccer ..." (the player-focused pattern the prompt rules produce), or
        the single remaining token for a "[Country] National Team ..." query.

        Returns None if the query doesn't look like a clear named-entity
        query (no usable capitalized tokens) — generic queries like "football
        stadium crowd atmosphere" are not affected by this check at all.
        """
        clean = query.replace('*', '')
        words = re.findall(r"[A-Za-z']+", clean)
        cap_tokens = [
            w for w in words
            if len(w) > 2 and w[0].isupper() and w.lower() not in self._NAME_TOKEN_STOPWORDS
        ]
        if not cap_tokens:
            return None
        # 2+ leading proper-noun tokens -> assume "[First] [Last] ..." and require
        # the surname (2nd token), which is far more distinguishing than a common
        # first name. A single token (e.g. a country, or a mononym like "Neymar")
        # is used as-is.
        return cap_tokens[1].lower() if len(cap_tokens) >= 2 else cap_tokens[0].lower()

    def _name_mismatch(self, query: str, title: str = "", tags: str = "") -> bool:
        """
        Returns True if `query` clearly names a specific entity but the
        candidate's title/tags don't mention it at all. See
        _required_name_token for why this check exists and how the token is
        chosen. Safe to call unconditionally — it silently no-ops (returns
        False) for non-named, generic queries.
        """
        token = self._required_name_token(query)
        if not token:
            return False
        haystack = f"{title} {tags}".lower().replace("_", " ").replace("-", " ")
        return token not in haystack

    def _vision_available(self):
        if getattr(self, "_vision_calls", 0) >= getattr(self, "_vision_budget", 8):
            return False
        return any((key, model) not in self._gemini_unusable
                   for key in self.gemini_keys for model in GEMINI_VISION_MODELS)

    def _check_image_safety_and_relevance(self, filepath: str, context_query: str = "", strict: bool = True) -> bool:
        """
        MIDDLEWARE: sits between "image downloaded/generated" and "image is allowed
        into the video". Uses the Gemini multimodal API to inspect the image file
        and answers three questions:
          1. Is it NSFW / nudity / sexually explicit? -> always rejected.
          2. Is it football/soccer related at all? -> rejected if not.
          3. If `context_query` (the script topic/entity/segment text this image is
             supposed to depict) is given, does the image actually match THAT
             specific subject — not just "football in general"? -> rejected if not.

        `strict` decides what happens if the check cannot be completed at all
        (no API keys, every key/model failed, response blocked with empty text):
          - strict=True  -> FAIL CLOSED: reject the image. Used for open/uncurated
            sources (DDG, Wikimedia Commons, AI-generated images) where an
            unverifiable image is exactly the kind of risk that got the channel
            banned before.
          - strict=False -> FAIL OPEN: keep the image, relying on the text-keyword
            filter that already ran. Used only for pre-moderated, safe-search-backed
            sources (Unsplash content_filter=high, Pixabay safesearch=true,
            TheSportsDB, Wikipedia).

        Returns False if the image should be rejected/deleted.
        """
        filename = os.path.basename(filepath)
        if self.gemini_keys and not self._vision_available():
            return not strict

        if not self.gemini_keys:
            if strict:
                print(f"[Safety] No GEMINI_API_KEY configured — cannot verify '{filename}' from an uncurated source. Rejecting (fail-safe).")
                return False
            print("[Safety] No GEMINI_API_KEY available for visual safety check. Relying on text filter.")
            return True

        from PIL import Image
        try:
            with Image.open(filepath) as source:
                source.verify()
            with Image.open(filepath) as source:
                img = source.convert("RGB")
        except Exception as e:
            print(f"[Safety] Failed to open image for visual check {filepath}: {e}")
            return False

        from google import genai
        from google.genai import types

        context_clause = (
            f"The image is supposed to depict this specific subject: \"{context_query.strip()[:200]}\". "
            if context_query and context_query.strip() else ""
        )
        prompt = (
            "Analyze this image. You must answer three questions:\n"
            "1. Is there any nudity, pornography, sexually suggestive poses, or NSFW content?\n"
            "2. Is this image related to the specified football code (soccer, women’s football, beach soccer or futsal as requested) — stadium, fans, players, jerseys, badges, match action, or the explicitly narrated host-city landmark?\n"
            f"3. {context_clause}Does the image plausibly match that specific subject (the right "
            "player/team/event/topic), not just football in general? If no specific subject was given, answer true.\n"
            "Respond strictly in JSON format with three boolean keys:\n"
            "'is_nsfw', 'is_football_related', 'matches_context'."
        )

        safety_settings = [
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
            )
        ]

        # See footybitez/utils/llm_models.py — gemini-2.0-flash and
        # gemini-2.5-flash-lite were both retired for this project within weeks
        # of each other, so this list lives in one shared, env-overridable place
        # now instead of being hardcoded separately in every file that needs it.
        candidate_models = GEMINI_VISION_MODELS

        attempted_any = False
        for key in self.gemini_keys:
            for model in candidate_models:
                combo = (key, model)
                if combo in self._gemini_unusable:
                    # Already known dead/exhausted this run — skip straight past it
                    # instead of re-discovering the same 429/404 on every image.
                    continue
                if not self._vision_available():
                    continue
                attempted_any = True
                self._vision_calls = getattr(self, "_vision_calls", 0) + 1
                try:
                    client = create_gemini_client(key)
                    response = client.models.generate_content(
                        model=model,
                        contents=[img, prompt],
                        config=types.GenerateContentConfig(
                            safety_settings=safety_settings,
                            response_mime_type="application/json"
                        )
                    )

                    if not response.text:
                        print(f"[Safety] Image blocked by Gemini safety filters for {filename}. Rejecting.")
                        return False

                    data = json.loads(response.text)
                    required = ("is_nsfw", "is_football_related", "matches_context")
                    if not isinstance(data, dict) or any(type(data.get(key)) is not bool for key in required):
                        print("[Safety] Invalid vision response schema. Rejecting.")
                        return False
                    is_nsfw = data["is_nsfw"]
                    is_football = data["is_football_related"]
                    matches_context = data["matches_context"]

                    if is_nsfw:
                        print(f"[Safety] Gemini classified image {filename} as NSFW. REJECTED.")
                        return False

                    if not is_football:
                        print(f"[Safety] Gemini classified image {filename} as not football-related. REJECTED.")
                        return False

                    if context_query and not matches_context:
                        print(f"[Safety] Gemini says image {filename} does NOT match script context '{context_query[:60]}'. REJECTED.")
                        return False

                    print(f"[Safety] Image {filename} passed safety+relevance check" + (f" (context='{context_query[:40]}')" if context_query else "") + ".")
                    return True
                except Exception as e:
                    err_str = str(e).lower()
                    if "safety" in err_str or "blocked" in err_str:
                        print(f"[Safety] Image blocked during API call for {filename}: {e}. Rejecting.")
                        return False
                    is_quota_or_missing = (
                        "429" in err_str or "resource_exhausted" in err_str or "quota" in err_str
                        or "404" in err_str or "not_found" in err_str
                        or "400" in err_str or "invalid_argument" in err_str
                    )
                    if is_quota_or_missing:
                        # Daily/rate quota exceeded, or the model no longer exists —
                        # neither recovers within this run. Mark it dead and move on
                        # immediately (no sleep — a 1s pause does nothing for a daily
                        # quota and just adds latency across every remaining image).
                        self._gemini_unusable.add(combo)
                        print(f"[Safety] Marking {model} on this key as unusable for the rest of this run: {e}")
                        continue
                    # Genuinely transient (network blip, 503 momentarily overloaded) —
                    # worth a brief pause before the next key/model attempt.
                    print(f"[Safety] Gemini visual check failed on key/model {model}: {e}")
                    time.sleep(1)
                    continue

        if not attempted_any:
            print(f"[Safety] All Gemini key/model combinations are marked unusable this run — skipping API call for '{filename}'.")

        if strict:
            print(f"[Safety] Gemini API rate limited/offline on ALL keys — cannot verify '{filename}' from an uncurated source. Rejecting (fail-safe).")
            return False
        print(f"[Safety] Gemini API rate limited or offline. Falling back to text check for {filename}.")
        return True

    def _fetch_thesportsdb_image(self, entity_name: str) -> str | None:
        """
        Fetches an official player or team image from TheSportsDB free API.
        TheSportsDB only covers association football (soccer) when filtered by sport.
        No API key needed for the free tier.
        Returns a local file path or None.
        """
        try:
            # Search players
            url = f"https://www.thesportsdb.com/api/v1/json/3/searchplayers.php"
            r = requests.get(url, params={"p": entity_name},
                             headers={"User-Agent": "FootyBitezBot/1.0"}, timeout=10)
            if r.status_code == 200:
                players = r.json().get("player", []) or []
                # Filter: only soccer/football (idSport=17 in TSDB) and men
                for p in players:
                    sport = (p.get("strSport") or "").lower()
                    gender = (p.get("strGender") or "Male").strip()
                    if sport not in ("soccer", "football") and sport != "":
                        continue
                    if gender.lower() not in ("male", "m", ""):
                        continue
                    # TheSportsDB's search is fuzzy/partial-text, not exact-match —
                    # verify the returned player's actual name against what was
                    # searched for (see _required_name_token).
                    if self._name_mismatch(entity_name, title=p.get("strPlayer", "")):
                        continue
                    thumb = p.get("strThumb") or p.get("strCutout")
                    if thumb and thumb not in self.used_urls:
                        fname = f"tsdb_player_{hash(entity_name)}.jpg"
                        fpath = os.path.join(self.download_dir, fname)
                        self._download_file(thumb, fpath, context_query=f"{entity_name} (football player)", strict=False)
                        if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                            self.used_urls.add(thumb)
                            self._add_credit(f"Image from TheSportsDB (Player: {entity_name})")
                            self._write_image_meta(fpath, "TheSportsDB", entity_name)
                            print(f"[TheSportsDB] Got player image for '{entity_name}'")
                            return fpath

            # Search teams
            url2 = f"https://www.thesportsdb.com/api/v1/json/3/searchteams.php"
            r2 = requests.get(url2, params={"t": entity_name},
                              headers={"User-Agent": "FootyBitezBot/1.0"}, timeout=10)
            if r2.status_code == 200:
                teams = r2.json().get("teams", []) or []
                for t in teams:
                    sport = (t.get("strSport") or "").lower()
                    if sport not in ("soccer", "football", ""):
                        continue
                    if self._name_mismatch(entity_name, title=t.get("strTeam", "")):
                        continue
                    badge = t.get("strTeamBadge") or t.get("strTeamJersey")
                    banner = t.get("strTeamBanner")
                    img_url = banner or badge
                    if img_url and img_url not in self.used_urls:
                        fname = f"tsdb_team_{hash(entity_name)}.jpg"
                        fpath = os.path.join(self.download_dir, fname)
                        self._download_file(img_url, fpath, context_query=f"{entity_name} (football club)", strict=False)
                        if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                            self.used_urls.add(img_url)
                            self._add_credit(f"Image from TheSportsDB (Team: {entity_name})")
                            self._write_image_meta(fpath, "TheSportsDB", entity_name)
                            print(f"[TheSportsDB] Got team image for '{entity_name}'")
                            return fpath
        except Exception as e:
            print(f"[TheSportsDB] Error for '{entity_name}': {e}")
        return None

    def _fetch_api_football_image(self, entity_name: str, is_team: bool = False) -> str | None:
        """
        Fetches an official player photo or team logo from API-Football
        (api-sports' direct dashboard.api-football.com API — the RapidAPI
        marketplace listing for this API no longer exists, so this hits
        api-sports.io directly). Free tier is small (100 req/day, 10/min),
        so this is only called after TheSportsDB has already had a chance to
        resolve the entity, and results are cached in-memory per entity name
        for the lifetime of this MediaSourcer instance.

        Returns a local file path or None. Never raises.
        """
        if not self.api_football_key:
            return None

        cache_key = entity_name.strip().lower()
        if cache_key in self._api_football_cache:
            return self._api_football_cache[cache_key]

        result = None
        try:
            headers = {
                "x-apisports-key": self.api_football_key,
            }
            base_url = "https://v3.football.api-sports.io"

            if is_team:
                r = requests.get(f"{base_url}/teams", headers=headers,
                                  params={"search": entity_name}, timeout=10)
                if r.status_code == 200:
                    response_list = r.json().get("response", []) or []
                    for item in response_list:
                        team = item.get("team", {}) or {}
                        if self._name_mismatch(entity_name, title=team.get("name", "")):
                            continue
                        logo = team.get("logo")
                        if logo and logo not in self.used_urls:
                            fname = f"apifootball_team_{hash(entity_name)}.jpg"
                            fpath = os.path.join(self.download_dir, fname)
                            self._download_file(logo, fpath,
                                                 context_query=f"{entity_name} (football player/club)",
                                                 strict=False)
                            if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                                self.used_urls.add(logo)
                                self._add_credit(f"Image from API-Football (Team: {entity_name})")
                                self._write_image_meta(fpath, "API-Football", entity_name)
                                print(f"[API-Football] Got team logo for '{entity_name}'")
                                result = fpath
                            break
            else:
                r = requests.get(f"{base_url}/players", headers=headers,
                                  params={"search": entity_name}, timeout=10)
                if r.status_code == 200:
                    response_list = r.json().get("response", []) or []
                    for item in response_list:
                        player = item.get("player", {}) or {}
                        if self._name_mismatch(entity_name, title=player.get("name", "")):
                            continue
                        photo = player.get("photo")
                        if photo and photo not in self.used_urls:
                            fname = f"apifootball_player_{hash(entity_name)}.jpg"
                            fpath = os.path.join(self.download_dir, fname)
                            self._download_file(photo, fpath,
                                                 context_query=f"{entity_name} (football player/club)",
                                                 strict=False)
                            if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                                self.used_urls.add(photo)
                                self._add_credit(f"Image from API-Football (Player: {entity_name})")
                                self._write_image_meta(fpath, "API-Football", entity_name)
                                print(f"[API-Football] Got player photo for '{entity_name}'")
                                result = fpath
                            break
        except Exception as e:
            print(f"[API-Football] Error for '{entity_name}': {e}")
            result = None

        self._api_football_cache[cache_key] = result
        return result

    # ─────────────────────────────────────────────────────────
    # PUBLIC API — called by main.py (Shorts pipeline)
    # ─────────────────────────────────────────────────────────

    def _is_player_query(self, query: str) -> bool:
        players = {
            "klose", "messi", "ronaldo", "haaland", "mbappe", "bellingham", "vinicius", "yamal", "neymar",
            "pele", "maradona", "zidane", "cruyff", "ronaldinho", "henry", "beckham", "kane", "salah",
            "lewandowski", "modric", "kroos", "benzema", "suarez", "zlatan", "ibrahimovic", "hazard",
            "de bruyne", "saka", "foden", "palmer", "musiala", "wirtz", "griezmann", "martinez", "rashford"
        }
        query_lower = query.lower()
        return any(p in query_lower for p in players)

    def get_title_card_image(self, topic: str, allow_ai: bool = True) -> str:
        """
        Fetches or generates a portrait (9:16) title card image for Shorts.
        4-tier fallback chain — NEVER raises, always returns a valid path.
        """
        print(f"Sourcing title card image for: {topic}")

        # If AI is disabled (e.g., breaking news), try finding real match photos first
        if not allow_ai:
            path = self._fetch_ddg_image(
                f"{topic} match action portrait",
                suffix=f"title_real_{hash(topic)}"
            )
            if path:
                return path

        # 1. DuckDuckGo portrait search
        path = self._fetch_ddg_image(
            f"football {topic} stadium crowd action portrait",
            suffix=f"title_{hash(topic)}"
        )
        if path:
            return path

        # 2. Unsplash
        paths = self._fetch_unsplash_image(f"{topic} football portrait", count=1)
        if paths:
            return paths[0]

        if not allow_ai:
            print("[MediaSourcer] AI image generation disabled. Falling back to solid card.")
            return self._create_solid_card(topic)

        is_player = self._is_player_query(topic)

        # 3. Pollinations.ai (no API key, no quota)
        poll_path = os.path.join(self.download_dir, f"poll_title_{hash(topic)}.jpg")
        
        poll_prompt = f"football {topic} stadium crowd action, portrait vertical, dramatic lighting, dark background, cinematic"
        if is_player:
            poll_prompt = (
                "football match atmosphere with stadium crowd cheering, team colors, banners, "
                "dramatic lighting, dark background, portrait vertical, no faces visible, cinematic, "
                "sports photography style"
            )

        if self._fetch_pollinations_image(poll_prompt, poll_path):
            return poll_path

        # 4. Gemini AI image generation (new SDK)
        if self.gemini_keys:
            ai_path = os.path.join(self.download_dir, f"ai_title_{hash(topic)}.jpg")
            
            gemini_prompt = f"football {topic} stadium crowd action, sports photography, dramatic"
            if is_player:
                gemini_prompt = (
                    "football match atmosphere with stadium crowd cheering, team colors, banners, "
                    "sports photography style, dramatic, no faces visible"
                )

            if self.generate_ai_image_for_shorts(gemini_prompt, ai_path):
                return ai_path


        # 5. PIL solid dark gradient card (ultimate fallback — never crash)
        return self._create_solid_card(topic)

    def get_profile_image(self, entity_query: str) -> str | None:
        """
        Fetches a portrait image of the primary entity (player/club).
        Priority chain: Wikipedia → TheSportsDB → API-Football → Wikimedia → Unsplash → Pixabay → Openverse → DDG
        Returns None if nothing found — caller handles the fallback.
        """
        print(f"Sourcing profile image for: {entity_query}")

        # 1. Wikipedia Page Summary (most accurate — exact match for players/clubs)
        path = self.get_wikipedia_entity_image(entity_query)
        if path:
            return path

        # 2. TheSportsDB (football-specific database, no wrong-sport risk)
        path = self._fetch_thesportsdb_image(entity_query)
        if path:
            return path

        # 2b. API-Football (api-sports.io direct, small daily quota — only spent on
        # entities TheSportsDB couldn't already resolve; no-op if no key set)
        path = self._fetch_api_football_image(entity_query)
        if path:
            return path

        # 3. Wikimedia Commons (filtered)
        path = self._fetch_wikimedia_image(f"{entity_query} footballer portrait")
        if path:
            return path

        # 4. Unsplash (filtered)
        paths = self._fetch_unsplash_image(f"{entity_query} soccer player portrait", count=1)
        if paths:
            return paths[0]

        # 5. Pixabay (filtered)
        paths = self._fetch_pixabay_image(f"{entity_query} football player", count=1)
        if paths:
            return paths[0]

        # 6. Openverse (filtered) — no API key/account, so no quota to run out of and
        # nothing that can get "suspended" the way API-Football's account did.
        paths = self._fetch_openverse_image(f"{entity_query} soccer player portrait", count=1)
        if paths:
            return paths[0]

        # 7. DDG fallback (filtered)
        return self._fetch_ddg_image(f"{entity_query} soccer portrait", suffix=f"profile_{hash(entity_query)}")

    def get_media(self, visual_keyword: str, count: int = 3, prefer_real_match: bool = False, licensed_only: bool = False) -> list:
        """
        Fetches a list of image paths for a given visual keyword.
        Used by Shorts pipeline for segment visuals.
        Priority: (DDG if prefer_real_match) → Wikipedia entity → TheSportsDB → API-Football → Wikimedia → Unsplash → Pixabay → Openverse → DDG
        All queries are filtered to men's association football only.
        """
        results = []

        if prefer_real_match and not licensed_only:
            print(f"Prioritizing real match visuals from DDG for: {visual_keyword}")
            ddg_paths = self._fetch_ddg_images(visual_keyword, suffix=f"real_{hash(visual_keyword)}", count=count)
            results.extend(ddg_paths)
            if len(results) >= count:
                return results[:count]

        safe_query = self._make_football_query(visual_keyword)

        # 1. If the keyword looks like a named entity, try Wikipedia + TheSportsDB first
        if not licensed_only and len(visual_keyword.split()) <= 3 and not re.search(r"\d", visual_keyword):
            wiki_entity = self.get_wikipedia_entity_image(visual_keyword)
            if wiki_entity:
                results.append(wiki_entity)

            if len(results) < count:
                tsdb = self._fetch_thesportsdb_image(visual_keyword)
                if tsdb:
                    results.append(tsdb)

            # API-Football (api-sports.io direct, small daily quota — only spent on
            # entities TheSportsDB couldn't already resolve; no-op without key)
            if len(results) < count:
                apif = self._fetch_api_football_image(visual_keyword)
                if apif:
                    results.append(apif)

        # 2. Wikimedia Commons (filtered)
        if len(results) < count:
            wiki_paths = self._fetch_wikimedia_images(visual_keyword, count=count - len(results))
            results.extend(wiki_paths)

        # 3. Unsplash (filtered)
        if len(results) < count:
            unsplash_paths = self._fetch_unsplash_image(safe_query, count=count - len(results))
            results.extend(unsplash_paths)

        # 4. Pixabay (filtered)
        if len(results) < count:
            pix_paths = self._fetch_pixabay_image(safe_query, count=count - len(results))
            results.extend(pix_paths)

        # 5. Openverse (filtered) — no API key/account, so no quota to run out of and
        # nothing that can get "suspended" the way API-Football's account did.
        if len(results) < count:
            openverse_paths = self._fetch_openverse_image(safe_query, count=count - len(results))
            results.extend(openverse_paths)

        # 6. DDG fallback (filtered)
        if len(results) < count and not licensed_only:
            path = self._fetch_ddg_image(safe_query, suffix=f"seg_{hash(visual_keyword)}")
            if path:
                results.append(path)

        return results[:count]

    def get_thumbnail_image(self, query):
        """Fetches a high-contrast image for the thumbnail."""
        print(f"Sourcing thumbnail for: {query}")
        path = self._fetch_unsplash_image(f"{query} high contrast documentary", count=1)
        if path:
            return path[0]

        path = self._fetch_pixabay_image(f"{query} cinematic", count=1)
        if path:
            return path[0]

        return self._fetch_ddg_image(f"{query} soccer wallpaper 4k", "thumb")

    def get_media_for_script(self, image_queries, thumbnail_query=None):
        """
        Main pipeline for documentary image sourcing.
        Prioritizes Wikimedia -> Unsplash -> Pixabay.
        """
        assets = {}

        if thumbnail_query:
            assets['thumbnail'] = self.get_thumbnail_image(thumbnail_query)

        for i, query in enumerate(image_queries):
            print(f"Sourcing image {i+1}/{len(image_queries)}: {query}")

            path = self._fetch_wikimedia_image(query)
            if path:
                assets[f"image_{i}"] = path
                continue

            paths = self._fetch_unsplash_image(query, count=1)
            if paths:
                assets[f"image_{i}"] = paths[0]
                continue

            paths = self._fetch_pixabay_image(query, count=1)
            if paths:
                assets[f"image_{i}"] = paths[0]
                continue

            assets[f"image_{i}"] = self._fetch_ddg_image(f"{query} soccer", f"fallback_{i}")

        return assets

    def get_wikipedia_entity_image(self, entity_name: str) -> str | None:
        """
        Fetches the primary image from a Wikipedia article for a named entity.
        This guarantees accuracy — the image is the one Wikipedia uses for this exact person/club.
        Validates that the image is football-relevant before returning.
        """
        import requests
        try:
            url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + entity_name.replace(" ", "_")
            r = requests.get(url, headers={'User-Agent': 'FootyBitezBot/1.0 (contact: admin@footybitez.com)'}, timeout=10)
            if r.status_code != 200:
                return None
            
            data = r.json()
            image_url = (data.get("originalimage", {}).get("source") or
                         data.get("thumbnail", {}).get("source"))
            
            # Validate that the image is football-relevant
            if image_url:
                url_lower = image_url.lower()
                if any(kw in url_lower for kw in ["trump", "president", "politician", "award", "ceremony", "meeting"]):
                    # Non-football image - fall through to MediaWiki API for more options
                    logger.info(f"[Orchestrator] Wikipedia thumbnail contains non-football keywords - trying MediaWiki images list")
                    result = self._get_wikipedia_images_from_api(entity_name)
                    if result:
                        return result
                    return None
                
                fname = f"wiki_entity_{hash(image_url)}.jpg"
                fpath = os.path.join(self.download_dir, fname)
                self._download_file(image_url, fpath, context_query=entity_name, strict=False)
                if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                    self._add_credit(f"Image from Wikipedia (Entity: {entity_name})")
                    self._write_image_meta(fpath, "Wikipedia Page Summary API", entity_name)
                    return fpath
            else:
                # No thumbnail - try MediaWiki API for all images on the page
                result = self._get_wikipedia_images_from_api(entity_name)
                if result:
                    return result
                    
        except Exception as e:
            print(f"Wikipedia entity image lookup error ({entity_name}): {e}")
            # Try MediaWiki API as fallback
            return self._get_wikipedia_images_from_api(entity_name)
        return None
    
    def _get_wikipedia_images_from_api(self, entity_name: str) -> str | None:
        """
        Fetches the first football-relevant image from Wikipedia's full images list via MediaWiki API.
        Filters for images containing entity name + football keywords in the filename.
        """
        try:
            api_url = "https://en.wikipedia.org/w/api.php"
            params = {
                "action": "query",
                "titles": entity_name,
                "prop": "images",
                "format": "json",
                "redirects": True,
            }
            r = requests.get(api_url, params=params, headers={'User-Agent': 'FootyBitezBot/1.0'}, timeout=10)
            if r.status_code != 200:
                return None
            
            data = r.json()
            pages = data.get("query", {}).get("pages", {})
            if not pages:
                return None
            
            page_id = next(iter(pages))
            images = pages[page_id].get("images", [])
            
            football_keywords = ["playing", "football", "soccer", "goal", "match", "training", "action", "ronaldo", "goalkeeper", "ball", "kit", "stadium"]
            entity_lower = entity_name.lower().replace(" ", "_")
            
            for img in images:
                img_title = img.get("title", "")
                img_lower = img_title.lower()
                
                # Prefer images with entity name and football keywords
                has_entity = entity_lower in img_lower or entity_name.split()[0].lower() in img_lower
                has_football = any(kw in img_lower for kw in football_keywords)
                
                if has_entity or has_football:
                    # Get imageinfo for the image URL
                    info_params = {
                        "action": "query",
                        "titles": img_title,
                        "prop": "imageinfo",
                        "iiprop": "url",
                        "format": "json",
                    }
                    info_r = requests.get(api_url, params=info_params, headers={'User-Agent': 'FootyBitezBot/1.0'}, timeout=10)
                    if info_r.status_code == 200:
                        info_data = info_r.json()
                        info_pages = info_data.get("query", {}).get("pages", {})
                        for info_page in info_pages.values():
                            imageinfo = info_page.get("imageinfo", [])
                            if imageinfo:
                                img_url = imageinfo[0].get("url", "")
                                if img_url:
                                    fname = f"wiki_api_{hash(img_url)}.jpg"
                                    fpath = os.path.join(self.download_dir, fname)
                                    self._download_file(img_url, fpath, context_query=entity_name, strict=False)
                                    if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                                        self._add_credit(f"Image from Wikipedia (Entity: {entity_name})")
                                        self._write_image_meta(fpath, "Wikipedia API Images", entity_name)
                                        return fpath
            return None
        except Exception as e:
            print(f"Wikipedia API images fallback error ({entity_name}): {e}")
            return None

    def fetch_pexels_video(self, query: str, output_path: str) -> bool:
        """
        Fetches a CC0 stock football video from Pexels.
        Pexels API is free — register at pexels.com/api for a key.
        """
        import requests
        
        PEXELS_API_KEY = self.pexels_api_key
        if not PEXELS_API_KEY:
            print("[Pexels] No API Key set.")
            return False
        
        try:
            r = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": PEXELS_API_KEY},
                params={"query": query, "per_page": 5, "orientation": "landscape"},
                timeout=15
            )
            
            if r.status_code != 200:
                print(f"[Pexels] API error {r.status_code}: {r.text}")
                return False
            
            videos = r.json().get("videos", [])
            if not videos:
                print(f"[Pexels] No videos found for query '{query}'")
                return False
            
            for video in videos:
                for vfile in video.get("video_files", []):
                    if vfile.get("width", 0) >= 1280 and vfile.get("file_type") == "video/mp4":
                        video_url = vfile["link"]
                        vid_r = requests.get(video_url, timeout=60, stream=True)
                        if vid_r.status_code == 200:
                            os.makedirs(os.path.dirname(output_path), exist_ok=True)
                            with open(output_path, 'wb') as f:
                                for chunk in vid_r.iter_content(chunk_size=8192):
                                    f.write(chunk)
                            print(f"[Pexels] Successfully downloaded video for '{query}' to {output_path}")
                            return True
        except Exception as e:
            print(f"[Pexels] Exception during video fetch: {e}")
        return False

    # ─────────────────────────────────────────────────────────
    # AI IMAGE GENERATION
    # ─────────────────────────────────────────────────────────

    def generate_ai_image_for_shorts(self, prompt: str, output_path: str, max_attempts: int = 3) -> bool:
        """
        Generates a 9:16 portrait AI image for Shorts using Gemini (new SDK, free tier).
        Model: gemini-2.5-flash-image

        Every generated image is run through the same safety+relevance MIDDLEWARE as
        downloaded images before being accepted (AI generators can drift off-topic or,
        rarely, produce inappropriate content — never trust them blindly). If the
        image fails the check, generation is retried up to `max_attempts` times before
        giving up so the caller can fall back to the next source tier.

        Returns True on success, False on any failure.
        """
        if not self.gemini_keys:
            return False

        try:
            from google import genai
            from google.genai import types
            from PIL import Image as PILImage
        except ImportError:
            print("[AI Image] google-genai or Pillow not installed.")
            return False

        full_prompt = (
            f"portrait orientation 9:16, {prompt}, "
            f"dramatic lighting, dark background, sports photography style, "
            f"family-friendly, safe for work, no text overlays, cinematic quality"
        )

        image_model = "gemini-2.5-flash-image"

        for attempt in range(max_attempts):
            generated = False
            for i, key in enumerate(self.gemini_keys):
                combo = (key, image_model)
                if combo in self._gemini_unusable:
                    # Already confirmed dead (daily quota / zero allocation) earlier
                    # in this run — skip straight past it instead of re-discovering
                    # the same failure on every attempt.
                    continue
                try:
                    client = create_gemini_client(key)
                    response = client.models.generate_content(
                        model=image_model,
                        contents=full_prompt,
                        config=types.GenerateContentConfig(
                            response_modalities=["TEXT", "IMAGE"]
                        )
                    )
                    for part in response.candidates[0].content.parts:
                        if part.inline_data and part.inline_data.mime_type.startswith("image/"):
                            img = PILImage.open(io.BytesIO(part.inline_data.data)).convert("RGB")
                            img = img.resize((1080, 1920), PILImage.LANCZOS)
                            os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
                            img.save(output_path, "JPEG", quality=95)
                            print(f"[AI Image] Generated shorts image with key #{i+1} (attempt {attempt+1}/{max_attempts})")
                            generated = True
                            break
                    if generated:
                        break
                except Exception as e:
                    print(f"[AI Image] Key #{i+1} failed: {e}")
                    err_str = str(e).lower()
                    if any(term in err_str for term in ["429", "resource_exhausted", "quota", "404", "not_found"]):
                        self._gemini_unusable.add(combo)
                    try:
                        from footybitez.media.football_visual_generator import handle_429_sleep
                        handle_429_sleep(str(e))
                    except Exception as sleep_err:
                        print(f"[AI Image] Error during sleep: {sleep_err}")

            if not generated:
                continue  # every key failed to even produce an image this attempt

            try:
                passed = self._check_image_safety_and_relevance(output_path, context_query=prompt, strict=True)
            except Exception as e:
                print(f"[AI Image] Safety check crashed: {e}. Rejecting (fail-safe).")
                passed = False

            if passed:
                return True

            print(f"[AI Image] Generated image REJECTED by safety/relevance check (attempt {attempt+1}/{max_attempts}). Regenerating...")
            try:
                os.remove(output_path)
            except Exception:
                pass

        print(f"[AI Image] Gave up after {max_attempts} attempts — no safe/relevant image could be generated.")
        return False

    # ─────────────────────────────────────────────────────────
    # PRIVATE FETCH HELPERS
    # ─────────────────────────────────────────────────────────

    def _fetch_wikimedia_image(self, query):
        """Fetches a single image from Wikimedia Commons API (used for profile images)."""
        results = self._fetch_wikimedia_images(query, count=1)
        return results[0] if results else None

    def _fetch_wikimedia_images(self, query, count=3):
        """Fetches up to `count` images from Wikimedia Commons with football-only filter."""
        results = []

        # Commons search is conjunctive: appending "association football
        # soccer men" to a concrete subject suppresses good licensed results.
        # Retain the exact subject, and enforce sport/scope in the unchanged
        # response-side filters, metadata checks and safety middleware.
        clean_query = re.sub(r"[^\w\s-]", "", query)
        clean_query = re.sub(r"\s+", " ", clean_query).strip()[:60]

        queries_to_try = [clean_query]

        for attempt_query in queries_to_try:
            if len(results) >= count:
                break
            try:
                search_url = "https://commons.wikimedia.org/w/api.php"
                params = {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": f"{attempt_query} filetype:bitmap",
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                }
                headers = {'User-Agent': 'FootyBitezBot/1.0'}
                r = requests.get(search_url, params=params, headers=headers, timeout=10)
                if r.status_code != 200 or not r.text.strip():
                    continue
                try:
                    data = r.json()
                except json.JSONDecodeError:
                    continue

                pages = data.get("query", {}).get("pages", {})
                if not pages:
                    continue

                for page_id in pages:
                    if len(results) >= count:
                        break
                    page = pages[page_id]
                    imageinfo = page.get("imageinfo", [])
                    if not imageinfo:
                        continue

                    url = imageinfo[0].get("url", "")
                    if url in self.used_urls:
                        continue
                    mime = imageinfo[0].get("mime", "")

                    # Skip SVGs, audio, video
                    if not mime.startswith("image/") or "svg" in mime.lower():
                        continue

                    meta = imageinfo[0].get("extmetadata", {})
                    categories = meta.get("Categories", {}).get("value", "")
                    license_name = meta.get("LicenseShortName", {}).get("value", "")
                    if not re.fullmatch(r"(?:CC BY(?:-SA)? \d(?:\.\d)?|CC0(?: 1\.0)?|Public domain)", license_name, re.I):
                        continue
                    artist = re.sub('<[^<]+?>', '', meta.get("Artist", {}).get("value", "")).strip()
                    source_page = imageinfo[0].get("descriptionurl", "")
                    license_url = meta.get("LicenseUrl", {}).get("value", "")
                    if not source_page or (license_name.lower().startswith('cc by') and (not artist or not license_url)):
                        continue

                    # ── Football-only filter ──────────────────────────────
                    img_title = page.get("title", "")
                    if self._is_bad_image(url=url, title=img_title, tags=categories):
                        continue
                    # ── Named-entity filter (see _required_name_token) — catches
                    # e.g. "Diego Maradona" searches matching "Diego Forlán" /
                    # "Diego Costa" pages on first-name overlap alone.
                    if self._name_mismatch(query, title=img_title, tags=categories):
                        continue

                    from footybitez.media.relevance import metadata_matches, tokens
                    description = meta.get("ImageDescription", {}).get("value", "")
                    if not re.search(r'\b(football|soccer|futsal|fifa|uefa)\b', img_title+' '+description+' '+categories, re.I):
                        continue
                    if not metadata_matches(query, img_title, description, categories):
                        continue
                    # Without vision, require every specific query token in the
                    # file title/description, never just broad parent categories.
                    verified_by_metadata = tokens(query).issubset(tokens(img_title + " " + description))
                    if not self._vision_available() and not verified_by_metadata:
                        continue

                    fname = f"wiki_{hash(url)}.jpg"
                    fpath = os.path.join(self.download_dir, fname)
                    self._download_file(url, fpath, context_query=query, strict=not verified_by_metadata)

                    if os.path.exists(fpath) and os.path.getsize(fpath) > 5000:
                        self.used_urls.add(url)
                        source_page = imageinfo[0].get("descriptionurl", "")
                        license_url = meta.get("LicenseUrl", {}).get("value", "")
                        self._add_credit(f"Image from Wikimedia Commons: {artist} ({license_name}) — {source_page} — {license_url}; displayed in context")
                        with open(fpath + '.json','w',encoding='utf8') as sidecar:
                            json.dump({'source':'Wikimedia Commons','artist':artist,'creator':artist,
                                       'subject':query,'source_page':source_page,'license':license_name,
                                       'license_url':license_url,'role':'football context photo'},sidecar)
                        results.append(fpath)

            except Exception as e:
                print(f"Wikimedia multi-fetch error (query='{attempt_query}'): {e}")
                continue

        return results

    def _fetch_unsplash_image(self, query, count=1):
        if not self.unsplash_api_key:
            return []
        paths = []
        try:
            safe_query = self._make_football_query(query)
            url = "https://api.unsplash.com/search/photos"
            params = {
                "query": safe_query,
                "per_page": count * 4,  # Fetch more to filter bad ones
                "client_id": self.unsplash_api_key,
                "content_filter": "high",
            }
            res = requests.get(url, params=params, timeout=10)
            if res.status_code == 200:
                data = res.json()
                for photo in data.get('results', []):
                    if len(paths) >= count:
                        break
                    src = photo['urls']['regular']
                    if src in self.used_urls:
                        continue
                    # Check photo tags for bad-sport content
                    photo_tags = " ".join(t.get("title", "") for t in photo.get("tags", []))
                    alt = photo.get("alt_description") or ""
                    if self._is_bad_image(url=src, title=alt, tags=photo_tags):
                        continue
                    if self._name_mismatch(query, title=alt, tags=photo_tags):
                        continue
                    user = photo['user']['name']
                    fpath = os.path.join(self.download_dir, f"unsplash_{photo['id']}.jpg")
                    self._download_file(src, fpath, context_query=query, strict=True)
                    if os.path.exists(fpath):
                        self.used_urls.add(src)
                        paths.append(fpath)
                        self._add_credit(f"Photo by {user} on Unsplash")
                        self._write_image_meta(fpath, "Unsplash", user)
        except Exception as e:
            print(f"Unsplash error: {e}")
        return paths

    def _fetch_pixabay_image(self, query, count=1):
        if not self.pixabay_api_key:
            return []
        paths = []
        try:
            safe_query = self._make_football_query(query)
            url = "https://pixabay.com/api/"
            params = {
                "key": self.pixabay_api_key,
                "q": safe_query,
                "image_type": "photo",
                "category": "sports",  # Restrict to sports category
                "safesearch": "true",
                "per_page": count * 4,  # Fetch more to filter
            }
            res = requests.get(url, params=params, timeout=10)
            if res.status_code == 200:
                data = res.json()
                for hit in data.get('hits', []):
                    if len(paths) >= count:
                        break
                    src = hit['largeImageURL']
                    if src in self.used_urls:
                        continue
                    # Check pixabay tags field
                    tags = hit.get("tags", "")
                    if self._is_bad_image(url=src, title=tags, tags=tags):
                        continue
                    if self._name_mismatch(query, title=tags, tags=tags):
                        continue
                    user = hit['user']
                    fpath = os.path.join(self.download_dir, f"pixabay_{hit['id']}.jpg")
                    self._download_file(src, fpath, context_query=query, strict=True)
                    if os.path.exists(fpath):
                        self.used_urls.add(src)
                        paths.append(fpath)
                        self._add_credit(f"Image by {user} from Pixabay")
                        self._write_image_meta(fpath, "Pixabay", user)
        except Exception as e:
            print(f"Pixabay error: {e}")
        return paths

    def _fetch_openverse_image(self, query, count=1):
        """
        Fetches CC-licensed images from Openverse (openverse.org) — an aggregator
        that searches Flickr, Wikimedia, museum collections, and more in one call.
        No API key or account needed, so unlike API-Football this can never get
        "suspended" or run out of quota; it's a free, always-available layer to try
        before falling back to unfiltered DDG web search.
        """
        paths = []
        try:
            safe_query = self._make_football_query(query)
            url = "https://api.openverse.org/v1/images/"
            params = {
                "q": safe_query,
                "license_type": "commercial",
                "page_size": count * 4,  # fetch more to filter bad ones
            }
            headers = {'User-Agent': 'FootyBitezBot/1.0 (contact: admin@footybitez.com)'}
            res = requests.get(url, params=params, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                for hit in data.get('results', []):
                    if len(paths) >= count:
                        break
                    src = hit.get('url')
                    if not src or src in self.used_urls:
                        continue
                    title = hit.get('title') or ""
                    tags = " ".join(t.get('name', '') for t in (hit.get('tags') or []))
                    if self._is_bad_image(url=src, title=title, tags=tags):
                        continue
                    if self._name_mismatch(query, title=title, tags=tags):
                        continue
                    creator = hit.get('creator') or "Unknown"
                    license_name = (hit.get('license') or '').lower()
                    if license_name not in {'by','by-sa','cc0','pdm'}:
                        continue
                    fpath = os.path.join(self.download_dir, f"openverse_{hash(src)}.jpg")
                    # Openverse aggregates many source providers of mixed curation
                    # quality — treat like Wikimedia/DDG (fail closed on the safety
                    # check), not like Unsplash/Pixabay's own moderated feeds.
                    self._download_file(src, fpath, context_query=query, strict=True)
                    if os.path.exists(fpath):
                        self.used_urls.add(src)
                        paths.append(fpath)
                        self._add_credit(f"Image by {creator} via Openverse ({license_name.upper()}) — {hit.get('foreign_landing_url','')} — {hit.get('license_url','')}")
                        self._write_image_meta(fpath, "Openverse", creator)
        except Exception as e:
            print(f"[Openverse] Error: {e}")
        return paths

    _VALID_IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "webp", "bmp"}

    def _safe_image_ext(self, image_url: str) -> str:
        """
        Extracts a real image extension from a URL, defaulting to 'jpg' for
        anything unrecognized. The previous version blindly took the last 3
        characters after the final '.' (`ext[:3]`), which turned '.webp' into
        '.web', '.jpeg' into '.jpe', and non-extension URL tails (e.g. a domain
        ending '.com') into a bogus extension. Those mis-extensioned files were
        never matched by cleanup_public_assets()'s '.jpg/.mp3/.mp4/.json' filter,
        so they piled up as permanent debris in remotion-video/public/.
        """
        ext = image_url.split('.')[-1].split('?')[0].lower()
        return ext if ext in self._VALID_IMAGE_EXTS else "jpg"

    def _fetch_ddg_image(self, query, suffix):
        if not self._vision_available():
            return None
        """Fetches an image using DuckDuckGo as final free fallback with football-only filter."""
        if DDGS is None:
            print("[DDG] Neither 'ddgs' nor 'duckduckgo_search' is installed. Skipping.")
            return None
        try:
            safe_query = self._make_football_query(query)
            # Append negative terms in the query string (DDG supports them)
            from footybitez.media.football_scope import negative_suffix, scope_for
            ddg_query = f"{safe_query} {negative_suffix(getattr(self, '_scene_scope', None) or scope_for(safe_query))}"
            with DDGS() as ddgs:
                results = list(ddgs.images(ddg_query, safesearch='on', max_results=25))
                if results:
                    for result in results:
                        image_url = result.get('image', '')
                        title = result.get('title', '')
                        if not image_url or image_url in self.used_urls:
                            continue
                        # Filter: reject bad-sport URLs and titles
                        if self._is_bad_image(url=image_url, title=title):
                            continue
                        if self._name_mismatch(query, title=title):
                            continue
                        ext = self._safe_image_ext(image_url)
                        filename = f"ddg_{suffix}_{hash(image_url)}.{ext}"
                        filepath = os.path.join(self.download_dir, filename)
                        self._download_file(image_url, filepath, context_query=query, strict=True)
                        if os.path.exists(filepath):
                            self.used_urls.add(image_url)
                            return filepath
        except Exception as e:
            print(f"DDG Fallback error: {e}")
        return None

    def _fetch_ddg_images(self, query, suffix, count=3):
        if not self._vision_available():
            return []
        """Fetches multiple images using DuckDuckGo."""
        if DDGS is None:
            print("[DDG] Neither 'ddgs' nor 'duckduckgo_search' is installed. Skipping.")
            return []
        paths = []
        try:
            safe_query = self._make_football_query(query)
            from footybitez.media.football_scope import negative_suffix, scope_for
            ddg_query = f"{safe_query} {negative_suffix(getattr(self, '_scene_scope', None) or scope_for(safe_query))}"
            with DDGS() as ddgs:
                results = list(ddgs.images(ddg_query, safesearch='on', max_results=25))
                if results:
                    for result in results:
                        if len(paths) >= count:
                            break
                        image_url = result.get('image', '')
                        title = result.get('title', '')
                        if not image_url or image_url in self.used_urls:
                            continue
                        # Filter: reject bad-sport URLs and titles
                        if self._is_bad_image(url=image_url, title=title):
                            continue
                        if self._name_mismatch(query, title=title):
                            continue
                        ext = self._safe_image_ext(image_url)
                        filename = f"ddg_{suffix}_{len(paths)}_{hash(query)}.{ext}"
                        filepath = os.path.join(self.download_dir, filename)
                        self._download_file(image_url, filepath, context_query=query, strict=True)
                        if os.path.exists(filepath):
                            self.used_urls.add(image_url)
                            paths.append(filepath)
        except Exception as e:
            print(f"DDG Multi Fallback error: {e}")
        return paths

    def _fetch_pollinations_image(self, prompt: str, output_path: str, max_attempts: int = 2) -> bool:
        """
        Fetches an AI image from Pollinations.ai — no API key, no quota.

        Pollinations is an open, unmoderated generator, so every result is run
        through the safety+relevance MIDDLEWARE (fail-closed) before being accepted.
        Regenerates (new random seed via cache-busting) up to `max_attempts` times if
        rejected, then gives up so the caller falls back to the next source tier.

        Returns True on success, False on failure.
        """
        import urllib.parse
        encoded = urllib.parse.quote(prompt)
        headers = {'User-Agent': 'FootyBitezBot/1.0'}

        for attempt in range(max_attempts):
            try:
                # Cache-bust with a random seed so a retry actually produces a
                # different image instead of the same (rejected) one.
                seed = random.randint(1, 10_000_000)
                url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true&seed={seed}"
                r = requests.get(url, headers=headers, timeout=30)
                if r.status_code == 200 and 'image' in r.headers.get('Content-Type', ''):
                    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
                    with open(output_path, 'wb') as f:
                        f.write(r.content)
                    if os.path.getsize(output_path) <= 5000:
                        os.remove(output_path)
                        continue

                    try:
                        passed = self._check_image_safety_and_relevance(output_path, context_query=prompt, strict=True)
                    except Exception as e:
                        print(f"[Pollinations] Safety check crashed: {e}. Rejecting (fail-safe).")
                        passed = False

                    if passed:
                        print(f"[Pollinations] Generated image: {output_path} (attempt {attempt+1}/{max_attempts})")
                        return True

                    print(f"[Pollinations] Generated image REJECTED by safety/relevance check (attempt {attempt+1}/{max_attempts}). Retrying...")
                    try:
                        os.remove(output_path)
                    except Exception:
                        pass
            except Exception as e:
                print(f"[Pollinations] Error: {e}")

        return False

    def _create_solid_card(self, text: str) -> str:
        """
        Creates a solid dark gradient PIL image (1080x1920) as an ultimate fallback.
        Adds centered text. Never crashes.
        """
        try:
            from PIL import Image as PILImage, ImageDraw, ImageFont
            import numpy as np

            w, h = 1080, 1920
            # Dark gradient: #0a0a0a top to #1a1a2e bottom
            img = PILImage.new("RGB", (w, h))
            draw = ImageDraw.Draw(img)
            for y in range(h):
                r = int(10 + (16 * y / h))
                g = int(10 + (16 * y / h))
                b = int(10 + (36 * y / h))
                draw.line([(0, y), (w, y)], fill=(r, g, b))

            # Try to load font
            font = None
            font_candidates = [
                "remotion-video/public/assets/fonts/BarlowCondensed-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "C:\\Windows\\Fonts\\impact.ttf",
            ]
            for fp in font_candidates:
                if os.path.exists(fp):
                    try:
                        font = ImageFont.truetype(fp, 80)
                        break
                    except Exception:
                        continue
            if not font:
                font = ImageFont.load_default()

            # Amber accent line at top
            draw.rectangle([0, 0, w, 8], fill=(245, 166, 35))

            # Legacy callers still receive a bounded card; never crop or discard words.
            from footybitez.media.text_fit import fit_text_box
            label = re.sub(r"[*_`]", "", str(text)).upper()
            layout = fit_text_box(label, 840, 900, font_candidates, maximum=80)
            y = (h-layout['height'])/2
            for line in layout['lines']:
                box = draw.textbbox((0,0),line,font=layout['font'])
                x = (w-(box[2]-box[0]))/2-box[0]
                draw.text((x,y-box[1]),line,font=layout['font'],fill=(245,166,35))
                y += layout['line_height']
            import hashlib
            fname = 'card_' + hashlib.sha256(label.encode()).hexdigest()[:16] + '.jpg'
            fpath = os.path.join(self.download_dir, fname)
            os.makedirs(self.download_dir, exist_ok=True)
            img.save(fpath, "JPEG", quality=90)
            return fpath

        except Exception as e:
            print(f"[SolidCard] PIL card creation failed: {e}")
            # Absolute last resort — return a blank file path that VideoCreator handles
            return os.path.join(self.download_dir, "placeholder.jpg")


    # ─────────────────────────────────────────────────────────
    # AI IMAGE PROMPT BUILDER
    # ─────────────────────────────────────────────────────────

    def _build_ai_image_prompt(self, image_cue: str, is_player_topic: bool = False) -> str:
        """
        Builds an AI image generation prompt from an image cue.

        IMPORTANT: AI image models cannot reliably generate recognisable likenesses of
        real named people. Attempting to generate "Erling Haaland" produces a random person.

        For player topics: generate atmospheric context (stadium, team colors, crowd)
        and let the real image search chain (Wikimedia, Unsplash, Pixabay, DDG) handle
        actual player photos.

        For generic topics: return a photorealistic sports photography prompt.
        """
        if is_player_topic:
            return (
                f"football match atmosphere related to: {image_cue}, "
                "stadium crowd cheering, team colors and scarves, "
                "cinematic sports photography, dramatic stadium lighting, "
                "no faces visible, aerial view or wide shot, professional photo style"
            )
        else:
            return f"photorealistic, cinematic, {image_cue}, dramatic sports photography, high quality"


if __name__ == "__main__":
    sourcer = MediaSourcer()
    # Test
    # path = sourcer.get_title_card_image("Lionel Messi")
    # print(path)

