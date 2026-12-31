"""Locally reviewed evergreen source packs; exact topic and verified source identity."""
import copy
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'data' / 'reviewed_sources'

def normalize(value):
    return ' '.join(re.findall(r'\w+', str(value).casefold()))

def available_topics():
    return {json.loads(path.read_text(encoding="utf-8"))["topic"] for path in ROOT.glob("*.json")}

def pack_for_topic(topic):
    for path in sorted(ROOT.glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        if normalize(data['topic']) == normalize(topic):
            return data
    return None

def reviewed_script(topic, validator):
    """Never use a pack for a different, similar, or explicitly dated topic."""
    pack = pack_for_topic(topic)
    if not pack:
        return None
    from footybitez.content.short_writer import evidence_catalog, prepare_script
    context = '\n=====\n'.join(
        f"ENTITY: {item['entity']}\nSOURCE URL: {item['url']}\nSUMMARY: {item['summary']}"
        for item in pack['sources']
    )
    records, context = evidence_catalog(context)
    data, errors = prepare_script(copy.deepcopy(pack['script']), records, context)
    if errors or not data or not validator(data, context):
        return None
    data['research_context'] = context
    data['reviewed_source_topic'] = pack['topic']
    return data

def reviewed_media(sourcer, segment, script):
    pack = pack_for_topic(script.get('reviewed_source_topic',''))
    if not pack:
        return []
    text = normalize(segment.get('text',''))
    output = []
    for media in pack.get('media',[]):
        if not all(re.search(r'(?<!\w)'+re.escape(normalize(term))+r'(?!\w)',text) for term in media['segment_terms']):
            continue
        asset = ROOT / media['file']
        if not asset.is_file() or hashlib.sha1(asset.read_bytes()).hexdigest() != media['sha1']:
            continue
        if sourcer._is_bad_image(title=media['description'],tags='football'):
            continue
        import shutil
        target = Path(sourcer.download_dir) / asset.name
        shutil.copyfile(asset,target)
        meta = {k:media[k] for k in ['subject','creator','license','license_url','source_page','description']}
        meta.update(source='Wikimedia Commons',role='football context photo',verification='reviewed exact source; historical context')
        Path(str(target)+'.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
        sourcer._add_credit(f"{meta['description']}: {meta['creator']} / {meta['license']} / {meta['source_page']} / {meta['license_url']}; displayed in context (scaled/cropped if needed)")
        output.append(str(target))
    return output
