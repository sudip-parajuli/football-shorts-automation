"""Real entity photos and illustrative stock footage with source provenance."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse, unquote
import requests


def identity_tokens(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"\([^)]*\)", "", value)
    return set(re.findall(r"[a-z0-9]+", value)) - {"fc", "f", "c", "afc", "a", "football", "club", "cf", "the"}


def exact_entity_match(entity, page):
    expected = identity_tokens(entity)
    actual = identity_tokens(page.get("title", ""))
    extract = page.get("extract", "").lower()
    return bool(expected and expected == actual and any(term in extract for term in
        ("football", "soccer", "stadium", "fifa", "uefa", "goalkeeper", "footballer")))



def exact_host_location_match(entity, page):
    """Only city/municipality articles, not country pages with a capital mention."""
    extract=page.get('extract','')
    first=re.split(r'(?<=[.!?])\s+',extract,maxsplit=1)[0]
    return (identity_tokens(entity)==identity_tokens(page.get('title',''))
            and bool(re.search(r'\bis\s+(?:the|a|an)\s+(?:(?:largest|major|historic)\s+)?(?:capital|city|municipality)\b',first,re.I)))

def wikipedia_primary_photo(sourcer, entity, host_location=False):
    """Find a real photo on an exact football article, including its gallery.

    The lead image may be a logo, an undersized thumbnail, or absent. Gallery
    candidates must match the subject in their actual file name, not just an
    unrelated parent category. The same image safety checks still run.
    """
    expected = identity_tokens(entity)
    if len(expected) < 2:
        return None
    headers = {"User-Agent":"FootyBitez/2.0 (football documentary automation)"}
    params = {"action":"query", "format":"json", "redirects":1, "titles":entity,
              "prop":"pageimages|extracts|images", "piprop":"original", "exintro":1,
              "explaintext":1, "exchars":900, "imlimit":30}
    try:
        response = requests.get("https://en.wikipedia.org/w/api.php", params=params,
                                headers=headers, timeout=12)
        response.raise_for_status()
        for page in response.json().get("query", {}).get("pages", {}).values():
            is_location = host_location and exact_host_location_match(entity,page)
            if not is_location and not exact_entity_match(entity,page):
                continue
            original = page.get("original", {}).get("source", "")
            lead = unquote(urlparse(original).path.rsplit('/',1)[-1]) if urlparse(original).hostname == "upload.wikimedia.org" else ""
            files = [("File:"+lead,True)] if lead else []
            # Most infobox images are flags/logos. Restrict additional candidates
            # to photos whose names describe the very same article subject.
            core = expected - {"fifa","uefa"}
            for item in page.get('images',[]):
                title = item.get('title','')
                name = title.removeprefix('File:')
                if core and core.issubset(identity_tokens(name.replace('_',' '))) and re.search(r'\.jpe?g$',name,re.I):
                    if all(title!=existing for existing, _ in files):
                        files.append((title,False))
            files = [(title,is_lead) for title,is_lead in files if re.search(r'\.jpe?g$',title,re.I)][:4]
            if not files:
                continue
            info = requests.get('https://commons.wikimedia.org/w/api.php',
                params={'action':'query','format':'json','titles':'|'.join(title for title,_ in files),
                        'prop':'imageinfo','iiprop':'extmetadata|url|size|mime','iiurlwidth':1280},
                headers=headers, timeout=12)
            info.raise_for_status()
            candidates = {item.get('title','').replace('_',' '):item for item in info.json().get('query',{}).get('pages',{}).values()}
            for title, is_lead in files:
                item = candidates.get(title.replace('_',' '),{})
                details = next(iter(item.get('imageinfo',[])),{})
                metadata = details.get('extmetadata',{})
                def value(key):
                    return re.sub('<[^>]+>', '', metadata.get(key,{}).get('value','')).strip()
                license_name = value('LicenseShortName')
                if not re.fullmatch(r"(?:CC BY(?:-SA)? \d(?:\.\d)?|CC0(?: 1\.0)?|Public domain)", license_name, re.I):
                    continue
                if license_name.startswith('CC BY') and (not value('Artist') or not value('LicenseUrl')):
                    continue
                url = details.get('thumburl') or details.get('url') or (original if is_lead else '')
                if urlparse(url).hostname not in {"upload.wikimedia.org","thumb.wikimedia.org"} or sourcer._is_bad_image(url=url,title=title,tags=value('Categories')):
                    continue
                width = details.get('thumbwidth',details.get('width',0))
                height = details.get('thumbheight',details.get('height',0))
                if width and height and (min(width,height)<360 or max(width,height)<640):
                    continue
                path = Path(sourcer.download_dir) / f"entity_{hashlib.sha256(url.encode()).hexdigest()[:16]}.jpg"
                # Only exact article portraits or exact-name gallery photos are
                # trusted metadata fallbacks, never arbitrary search results.
                sourcer._download_file(url, str(path), context_query=entity + (' host city landmark for football tournament' if is_location else ''), strict=False)
                # A thumbnail failure sometimes leaves an otherwise licensed
                # original available. Keep the host allowlist and safety checks.
                full_url = details.get('url','')
                if not path.is_file() and full_url != url and urlparse(full_url).hostname == "upload.wikimedia.org" and not sourcer._is_bad_image(url=full_url,title=title,tags=value('Categories')):
                    url = full_url
                    path = Path(sourcer.download_dir) / f"entity_{hashlib.sha256(url.encode()).hexdigest()[:16]}.jpg"
                    sourcer._download_file(url,str(path),context_query=entity + (' host city landmark for football tournament' if is_location else ''),strict=False)
                if path.is_file():
                    page_url = "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_")
                    meta = {"source":"Wikipedia exact article photo", "subject":entity, "url":url,
                            "source_page":details.get('descriptionurl',page_url), "license":license_name,
                            "license_url":value('LicenseUrl'), "creator":value('Artist'),
                            "verification":"exact article identity; context photo, not proof of a specific match",
                            "role":"host location" if is_location else "football context photo"}
                    Path(str(path)+".json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
                    sourcer._add_credit(f"{entity}: {meta['creator']} / {license_name} / {meta['source_page']} / {meta['license_url']}; displayed in context")
                    return str(path)
    except (requests.RequestException, ValueError, TypeError, OSError):
        pass
    return None


def supported_entities(segment, script):
    """Only source people/places actually mentioned in narration or evidence."""
    allowed = " ".join([segment.get("text", ""), *segment.get("source_quotes", []), script.get("research_context", "")]).lower()
    candidates = list(segment.get("visual_entities", []))
    primary = script.get("primary_entity", "")
    if primary and primary.lower() in allowed:
        candidates.append(primary)
    output = []
    for entity in candidates:
        if isinstance(entity, str) and len(identity_tokens(entity)) >= 2 and entity.lower() in allowed and entity not in output:
            output.append(entity)
    return output[:3]


def stock_query(text):
    lower = text.lower()
    if 'contract' in lower and any(term in lower for term in ('sign', 'negotiat')):
        return "contract signing"
    if any(term in lower for term in ("stadium", "crowd", "fans")):
        return "soccer stadium"
    if any(term in lower for term in ("kit", "shirt", "jersey")):
        return "soccer jersey"
    if any(term in lower for term in ('training', 'practice', 'drill')) or ('coach' in lower and 'skills' in lower):
        return "soccer training"
    return None


def pexels_short_clip(sourcer, query, index=0):
    if not query or not sourcer.pexels_api_key:
        return None
    try:
        response = requests.get("https://api.pexels.com/v1/videos/search",
            headers={"Authorization":sourcer.pexels_api_key},
            params={"query":query,"orientation":"portrait","per_page":6},timeout=15)
        response.raise_for_status()
        videos = response.json().get("videos", [])
        # Rotate candidates to avoid showing one stock clip for every segment.
        videos = videos[index % len(videos):] + videos[:index % len(videos)] if videos else []
        for video in videos:
            files = [item for item in video.get("video_files", []) if item.get("file_type")=="video/mp4"
                     and item.get("height",0)>=720 and item.get("width",0)>=480]
            files.sort(key=lambda item: (item.get("width",0)*item.get("height",0)))
            if not files:
                continue
            file = files[0]
            path = Path(sourcer.download_dir) / f"pexels_video_{video['id']}.mp4"
            # Pexels is a curated stock source; this is visibly labelled
            # illustrative footage, never presented as a specific named event.
            with requests.get(file["link"], stream=True, timeout=45) as download:
                download.raise_for_status()
                with path.open("wb") as output:
                    for chunk in download.iter_content(65536):
                        output.write(chunk)
            if path.stat().st_size < 10000:
                path.unlink(missing_ok=True)
                continue
            meta = {"source":"Pexels", "source_page":video.get("url", ""), "query":query,
                    "creator":video.get("user", {}).get("name", ""), "license":"Pexels License", "role":"illustrative stock footage"}
            Path(str(path)+".json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
            sourcer._add_credit(f"Video: {meta['creator']} / Pexels — {meta['source_page']} (Pexels License)")
            return str(path)
    except (requests.RequestException, ValueError, KeyError, TypeError, OSError):
        pass
    return None


def contextual_queries(segment, script):
    """Search concrete subjects before prose-like AI image prompts."""
    from footybitez.media.football_scope import scope_for
    text = str(segment.get('text',''))
    context = ' '.join((text, str(script.get('primary_entity','')), str(script.get('full_text',''))))
    scope = scope_for(context)
    entities = supported_entities(segment, script)
    queries = list(entities)
    from footybitez.content.edit_direction import topic_text
    story = topic_text(' '.join((context, str(script.get('title','')))))
    local = topic_text(text)
    if scope == 'standard':
        if re.search(r'\byouth academ(?:y|ies)\b', story) or 'youth football' in story:
            if re.search(r'\b(coaches?|scouts?|analysts?|skills|training|youngster)\b',local):
                queries.extend(['youth football training', 'football academy training'])
            else:
                queries.extend(['football youth academy', 'youth football training'])
        if ('euro 2024' in story or 'european championship' in story) and re.search(r'\bplay offs?\b|\bplayoffs?\b',story):
            # Prefer this exact competition and year, never label an unrelated
            # tournament image as a play-off photograph.
            if 'euro 2024' in story:
                queries.extend(['UEFA Euro 2024 qualifying play-offs', 'UEFA Euro 2024 qualifying'])

    from footybitez.media.relevance import tokens
    evidence = str(script.get('research_context',''))
    spoken = tokens(' '.join((text,str(script.get('full_text','')))))
    for title in re.findall(r'^ENTITY:\s*(.+)$',evidence,re.M):
        specific = tokens(title) - {'world','cup','fifa','uefa','final'}
        years = set(re.findall(r'\b(?:19|20)\d{2}\b',title))
        if specific and specific.intersection(spoken) and years.issubset(spoken):
            queries.append(title)
    # A series of real photographs from the same sport is more informative than
    # searching a ten-word narration fragment plus "illustration".
    if scope == 'beach':
        queries.extend(['FIFA Beach Soccer World Cup', 'Beach soccer'])
    elif scope == 'futsal':
        queries.extend(['FIFA Futsal World Cup', 'Futsal'])
    elif scope == 'women' and 'world cup' in context.lower():
        queries.append("FIFA Women's World Cup")
    keyword = str(segment.get('visual_keyword','')).strip()
    if keyword and keyword.lower() not in ('football soccer','football','soccer'):
        queries.append(re.sub(r'\b(?:illustration|illustrated|graphic|portrait)\b', '', keyword, flags=re.I).strip())
    return list(dict.fromkeys(q for q in queries if q))[:5], scope



def vetted_academy_photos(sourcer, segment, script):
    """A small reviewed context library for this exact generic concept only.

    No fake named-club association. Credit each original CC BY-SA photo in the
    production credits and preserve the source/license in the sidecar.
    """
    from footybitez.content.edit_direction import topic_text, concept_motif
    story = ' '.join((str(script.get('title','')),str(script.get('full_text',''))))
    concept = concept_motif(segment.get('text',''),story)
    if concept not in {'academy-path','academy-staff'} or supported_entities(segment,script) and any(
            'academ' not in entity.lower() for entity in supported_entities(segment,script)):
        return []
    if not re.search(r'\b(youth academy|coaches|scouts|training|skills)\b',topic_text(segment.get('text',''))):
        return []
    import shutil
    root=Path(__file__).resolve().parents[2]/'remotion-video/scripts/fixtures'
    result=[]
    for number in ('19','22'):
        source=root/f'academy-training-{number}.jpg'
        if not source.is_file():
            continue
        if sourcer._is_bad_image(title='Youth training at a football field',tags='association football academy training'):
            continue
        path=Path(sourcer.download_dir)/source.name
        if not path.is_file():
            shutil.copyfile(source,path)
            meta={'source':'Wikimedia Commons','subject':'youth football training','creator':'Alameen khalid200',
                  'license':'CC BY-SA 4.0','license_url':'https://creativecommons.org/licenses/by-sa/4.0',
                  'source_page':f'https://commons.wikimedia.org/wiki/File:Youth_training_at_a_football_field_{number}.jpg',
                  'role':'football context photo','verification':'reviewed source photo; depicts academy training only'}
            Path(str(path)+'.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
            sourcer._add_credit(f"Youth academy training: {meta['creator']} / {meta['license']} / {meta['source_page']} / {meta['license_url']}; displayed in context")
        result.append(str(path))
    return result


def segment_real_media(sourcer, segment, script, index):
    paths = []
    queries, scope = contextual_queries(segment, script)
    old_scope = getattr(sourcer,'_scene_scope',None)
    sourcer._scene_scope = scope
    try:
        if scope == 'standard':
            from footybitez.content.reviewed_sources import reviewed_media
            if script.get('reviewed_source_topic'):
                # No unrelated fallback for a reviewed pack: supplied scene media
                # or an explanatory diagram is the intended visual.
                return reviewed_media(sourcer, segment, script)
            paths = vetted_academy_photos(sourcer, segment, script)
            if paths:
                return paths
        # Exact entity photographs are verified from their article and license.
        # Reuse a verified subject rather than spending quota on identical searches.
        cache = getattr(sourcer,'_verified_context_photos',None)
        if not isinstance(cache,dict):
            cache = {}
            sourcer._verified_context_photos = cache
        entities = supported_entities(segment,script)
        for entity in queries:
            # The narrative search phrase is not a Wikipedia entity.
            if entity not in entities and entity == queries[-1] and len(entity.split()) > 5:
                continue
            location = entity in entities and entity.casefold() in segment.get('text','').casefold() and bool(re.search(r'\b(?:host|hosts|hosting|capital|hosted)\b',segment.get('text',''),re.I))
            key = (scope,entity.casefold(),location)
            if key not in cache:
                cache[key] = (wikipedia_primary_photo(sourcer,entity,host_location=True) if location
                              else wikipedia_primary_photo(sourcer,entity))
            path = cache[key]
            if not path and entity in entities:
                from footybitez.media.football_assets import sports_entity_image
                path = sports_entity_image(sourcer,entity)
            if path and path not in paths:
                paths.append(path)
            if len(paths)>=2:
                break
        # A short subject query yields better photos than the full prose prompt.
        # Do not use generic men's football footage for beach/women/futsal stories.
        if not paths:
            for query in queries[:2] or [segment.get('visual_keyword','football soccer')]:
                media_cache = getattr(sourcer,'_context_media_cache',None)
                if not isinstance(media_cache,dict):
                    media_cache = {}
                    sourcer._context_media_cache = media_cache
                key = (scope,query.casefold())
                if key not in media_cache:
                    media_cache[key] = sourcer.get_media(query,count=2,licensed_only=True)
                paths = media_cache[key]
                if paths:
                    break
        if not entities and scope == 'standard':
            clip = pexels_short_clip(sourcer, stock_query(segment.get('text','')), index)
            if clip:
                paths.append(clip)
        return paths
    finally:
        sourcer._scene_scope = old_scope
