"""Word-anchored visual beats for Shorts. No equal-time paragraph slides."""
import math
import re
from footybitez.content.edit_direction import graphic_brief, concept_motif, CONCEPT_HEADLINES, SUBSTANTIVE_MOTIFS, STORY_MOTIFS, scoreline
from footybitez.content.staging import photo_treatment


def is_placeholder_asset(path):
    name=str(path).replace('\\','/').rsplit('/',1)[-1]
    return name.startswith(('editorial_','placeholder')) or bool(re.fullmatch(r'card_(?:-?\d+|[a-f0-9]{16})\.(?:jpg|jpeg|png)',name,re.I))


def clean_text(text):
    return re.sub(r"\\?\*", "", text).strip()


def align_words(text, timing, duration):
    words = clean_text(text).split()
    if not words or duration <= 0:
        raise ValueError("Narration and positive audio duration are required")
    normalize = lambda word: re.sub(r"\W", "", word.lower())
    anchors = {}
    cursor = 0
    for item in timing or []:
        if not isinstance(item, dict) or not isinstance(item.get("word"), str):
            continue
        try:
            start = float(item["start"])
        except (TypeError, ValueError, KeyError):
            continue
        if not math.isfinite(start) or not 0 <= start < duration:
            continue
        for index in range(cursor, min(len(words), cursor + 4)):
            if normalize(item["word"]) == normalize(words[index]):
                if not anchors or start >= max(anchors.values()):
                    anchors[index] = start
                    cursor = index + 1
                break
    exact = len(anchors) == len(words)
    anchors.setdefault(0, 0.0)
    anchors[len(words)] = duration
    starts = [0.0] * (len(words) + 1)
    indices = sorted(anchors)
    for left, right in zip(indices, indices[1:]):
        weights = [max(1, len(word.strip('.,!?'))) for word in words[left:right]]
        total = sum(weights)
        elapsed = 0
        for index, weight in zip(range(left, right), weights):
            starts[index] = anchors[left] + (anchors[right] - anchors[left]) * elapsed / total
            elapsed += weight
    starts[-1] = duration
    output = [{"word": word, "start": starts[index], "duration": max(0.001, starts[index + 1] - starts[index])}
              for index, word in enumerate(words)]
    return output, "word_marks" if exact else "interpolated"


def visual_theme(text, offset=0):
    """Select only a diagram whose actual drawing explains this spoken clause.

    No generic theme or rotation: a selection announcement, biography or result
    does not become a tactics/transfer story just because media is unavailable.
    """
    lower = text.lower()
    if re.search(r'\b(?:contract|contracts)\b',lower) and re.search(r'\b(?:negotiate|negotiates|negotiating|negotiation|sign|signs|signing|represent|represents)\b',lower):
        return 'contract'
    if re.search(r'\b(?:kit|shirt|jersey|kits|shirts|jerseys)\b',lower) and re.search(r'\b(?:design|designs|colour|color|colours|colors|stripes)\b',lower):
        return 'kit'
    return None


def plan_visual_beats(text, timing, duration, media=None, fps=24, offset=0, media_subjects=None, story_context=""):
    words, timing_source = align_words(text, timing, duration)
    groups = []
    first = 0
    for index, word in enumerate(words):
        count = index - first + 1
        spoken = word["start"] + word["duration"] - words[first]["start"]
        punctuation = bool(re.search(r"[.!?;:]$", word["word"]))
        if count >= 10 or (count >= 4 and (punctuation or spoken >= 3.2)):
            groups.append((first, index + 1))
            first = index + 1
    if first < len(words):
        if groups and len(words) - first < 3:
            groups[-1] = (groups[-1][0], len(words))
        else:
            groups.append((first, len(words)))
    total_frames = round(duration * fps)
    if total_frames < len(groups):
        raise ValueError("Audio is too short for the visual plan")
    boundaries = [0]
    for index, (start, _) in enumerate(groups[1:], 1):
        boundaries.append(min(total_frames - (len(groups) - index), max(boundaries[-1] + 1, round(words[start]["start"] * fps))))
    boundaries.append(total_frames)
    media = [path for path in (media or []) if path and not is_placeholder_asset(path)]
    scenes = []
    for index, (start, end) in enumerate(groups):
        phrase = " ".join(word["word"] for word in words[start:end])
        source = media[index % len(media)] if media else ""
        # Check the local sentence, not a different point elsewhere in the chunk.
        clauses = re.split(r'(?<=[.!?;])\s+', clean_text(text))
        local = next((clause for clause in clauses if phrase in clause), phrase)
        # Exact article subject photos follow the matching spoken clause.
        # When there is no identified photo, retain the caller's segment-level
        # selection rather than fabricating a new relevance claim.
        from footybitez.media.relevance import tokens
        matches=[]
        for candidate in media:
            meta=(media_subjects or {}).get(candidate,{})
            subject=tokens(str(meta.get('subject','')))
            score=len(subject & tokens(local))
            if subject and score >= min(2,len(subject)):
                matches.append((score,candidate))
        if matches:
            best=max(score for score,_ in matches)
            eligible=[candidate for score,candidate in matches if score==best]
            source=eligible[index%len(eligible)]
        theme = visual_theme(local)
        brief = graphic_brief(phrase)
        concept = concept_motif(text, story_context or text)
        if concept:
            brief.update(motif=concept, headline=CONCEPT_HEADLINES[concept], layout='statement', focus='', label='THE EXPLAINER')
        if not brief['motif']:
            # A beat is often a mid-sentence fragment. The containing clause
            # supplies the illustration context, while factual text stays exact.
            brief['motif'] = graphic_brief(local)['motif']
        # Archive photos cannot meaningfully illustrate a whole timeline or
        # mechanism. Use the explicit explanatory motif
        # for these clauses, rather than randomly replacing every third photo.
        process = brief['motif'] in {'calendar','host','passing','tactics','contract','recovery'} | STORY_MOTIFS
        # Alternate a verified, contextual training photo with a substantive
        # academy diagram (never substitute it for the economics explanation).
        known=(media_subjects or {}).get(source,{})
        context_subject = str(known.get('subject',known.get('query',''))).casefold()
        if (concept in {'academy-staff','academy-path'} and index % 2 == 1 and source
            and ('training' in context_subject or 'academy' in context_subject)
            and ('football' in context_subject or 'soccer' in context_subject)):
            process = False
        exact_host=(brief['motif']=='host' and known.get('role')=='host location' and bool(matches))
        result = scoreline(local)
        if result and not concept:
            teams,score=result
            brief.update(motif='scoreline',layout='scoreline',label='MATCH RESULT',
                         headline='Full time',focus=score,actors=teams,detail=local)
            source=''
            theme=None
        if source and process and not exact_host:
            source = ''
        from footybitez.media.attribution import on_screen_credit
        photo_credits = on_screen_credit(known) if source else []
        kind = 'media' if source else 'diagram' if theme and not concept else 'editorial'
        brief = brief if kind == 'editorial' else None
        scenes.append({
            "from_frame": boundaries[index], "duration_frames": boundaries[index + 1] - boundaries[index],
            "headline": " ".join(word["word"] for word in words[start:min(end, start + 5)]),
            "narration_snippet": phrase, "theme": theme or '',
            "src": source, "kind": kind,
            "photo_treatment": photo_treatment(phrase) if source else "photo",
            "photo_credits": photo_credits,
            "visual_reason": 'Relevant supplied photo/clip' if source else f'Explicit {theme} explanation in the spoken clause' if theme else 'Narration-derived editorial graphic',
            "word_start": start, "word_end": end,
            "graphic": brief,
        })
    return scenes, words, timing_source


def visual_coverage(segments):
    """Report actual visual frame coverage, not just whether a card exists."""
    frames = {'media':0,'illustrated':0,'text_only':0}
    substantive = 0
    weak = 0
    sources = set()
    photo_frames = {}
    opening_media = False
    first = True
    credited_diagrams = {}
    for segment_index,segment in enumerate(segments):
        for scene in segment.get('visual_scenes', []):
            brief = scene.get('graphic') or {}
            count = max(0,int(scene['duration_frames']))
            if first and count:
                opening_media = scene['kind']=='media' and bool(scene.get('src'))
                first = False
            if scene['kind']=='media' and scene.get('src'):
                frames['media'] += count
                sources.add(scene['src'])
                photo_frames[scene['src']] = photo_frames.get(scene['src'],0)+count
            elif scene['kind']=='diagram' or brief.get('motif') or brief.get('artwork'):
                frames['illustrated'] += count
                motif=brief.get('motif')
                signature=None
                if scene['kind']=='diagram' and visual_theme(scene.get('narration_snippet','')) == scene.get('theme') and scene.get('theme'):
                    signature=('theme',scene['theme'])
                elif motif in SUBSTANTIVE_MOTIFS and brief.get('headline') == CONCEPT_HEADLINES.get(motif):
                    signature=('concept',motif)
                elif motif=='scoreline' and scoreline(brief.get('detail','')) == (brief.get('actors'),brief.get('focus')):
                    signature=('score',tuple(brief['actors']),brief['focus'])
                if signature and credited_diagrams.setdefault(signature,segment_index)==segment_index:
                    substantive += count
                else:
                    weak += count
            else:
                frames['text_only'] += count
    total = sum(frames.values())
    report = {name+'_frames':value for name,value in frames.items()}
    report.update(substantive_diagram_frames=substantive, weak_illustration_frames=weak,
                  substantive_fraction=(frames['media']+substantive)/max(1,total),
                  distinct_media=len(sources), opening_media=opening_media,
                  largest_media_fraction=max(photo_frames.values(),default=0)/max(1,total), total_frames=total, media_fraction=frames['media']/max(1,total),
                  illustrated_fraction=frames['illustrated']/max(1,total),
                  text_only_fraction=frames['text_only']/max(1,total))
    return report


def quality_gap(report, source_first=False):
    if report['text_only_fraction'] > .40:
        return 'More than 40% of the Short is text-only.'
    if report['substantive_fraction'] < .60:
        return 'Fewer than 60% of frames contain real media or a substantive explanatory diagram.'
    if source_first:
        if not report.get('opening_media'):
            return 'The opening has no prequalified documentary photo.'
        if report.get('distinct_media',0)<2 or report.get('media_fraction',0)<.35:
            return 'Too few distinct verified photos in the actual edit.'
        if report.get('largest_media_fraction',1)>.60:
            return 'One photo dominates more than 60% of the edit.'
    return ''
