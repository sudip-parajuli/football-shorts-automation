"""Daily Shorts editorial feasibility, BEFORE script generation.

A reviewed pack is data, not a branch in the writer. Unreviewed stories must
first have two independently licensed, decodable images from an exact football
article/category. Never ask a provider to invent the visuals or the evidence.
"""
from dataclasses import dataclass, field
import hashlib
import html
import json
import logging
from pathlib import Path
import re
from urllib.parse import urlparse
import requests
from PIL import Image
from footybitez.content.reviewed_sources import pack_for_topic, reviewed_media
from footybitez.media.relevance import tokens, metadata_matches
from footybitez.media.real_assets import wikipedia_primary_photo, identity_tokens

logger = logging.getLogger(__name__)
LICENSE = re.compile(r"(?:CC BY(?:-SA)? \d(?:\.\d)?|CC0(?: 1\.0)?|Public domain)", re.I)

@dataclass
class SourcePlan:
    topic: str
    context: str = ""
    assets: list = field(default_factory=list)
    reviewed: bool = False

    @property
    def ready(self):
        return len({item["digest"] for item in self.assets}) >= 2

    def catalog(self):
        return [{k:item[k] for k in ("subject","source_page","description","role") if k in item} for item in self.assets]

    def matching(self, text, *, segment_index=None):
        """Choose from already inspected assets. No post-script search or filler."""
        wanted = tokens(text)
        pool=[]
        normalized=' '.join(re.findall(r'\w+',text.casefold()))
        for item in self.assets:
            terms=item.get("segment_terms",[])
            if terms:
                if all(re.search(r'(?<!\w)'+re.escape(' '.join(re.findall(r'\w+',term.casefold())))+r'(?!\w)',normalized) for term in terms):
                    pool.append(item)
                continue
            subject=tokens(item["subject"])
            if subject and len(subject & wanted) >= min(2,len(subject)) and len(subject & wanted)/len(subject) >= .6:
                pool.append(item)
        if segment_index is not None and pool:
            # Rotate distinct verified photos when the same subject is narrated.
            n=segment_index % len(pool)
            pool=pool[n:]+pool[:n]
        return [item["path"] for item in pool[:2]]

def verified_asset(path, *, terms=()):
    """Read provenance and decoded bytes; hash pixels so alternate names cannot pad diversity."""
    if not path:
        return None
    try:
        meta=json.loads(Path(str(path)+'.json').read_text(encoding='utf8'))
        if not LICENSE.fullmatch(str(meta.get("license",""))):
            return None
        if not meta.get("subject") or not meta.get("creator") or not meta.get("license_url"):
            return None
        if urlparse(meta.get("source_page","")).hostname != "commons.wikimedia.org":
            return None
        with Image.open(path) as raw:
            if min(raw.size)<360 or max(raw.size)<640:
                return None
            image=raw.convert("RGB")
            image.thumbnail((256,256))
            digest=hashlib.sha256(image.tobytes()).hexdigest()
        return {**meta,"path":str(path),"digest":digest,"segment_terms":list(terms)}
    except (OSError,ValueError,TypeError):
        return None

def add_asset(plan, path, *, terms=()):
    item=verified_asset(path,terms=terms)
    if item and not any(x["digest"]==item["digest"] or x["source_page"]==item["source_page"] for x in plan.assets):
        plan.assets.append(item)

def exact_evidence(topic, context):
    """Retain only similarly named, explicitly dated evidence; never an unrelated top search hit."""
    if not context or context=="__NO_CONTEXT__":
        return []
    years=set(re.findall(r'\b(?:19|20)\d{2}\b',topic))
    blocks=[]
    for block in re.split(r'\n\s*=====\s*\n',context):
        entity=re.search(r'^ENTITY:\s*(.+)$',block,re.M)
        url=re.search(r'^SOURCE URL:\s*(https?://\S+)',block,re.M)
        if not entity or not url or urlparse(url.group(1)).hostname not in {'en.wikipedia.org'}:
            continue
        title=entity.group(1)
        if not years.issubset(set(re.findall(r'\b(?:19|20)\d{2}\b',title))):
            continue
        # A tournament overview is not an exact final or knockout match.
        # Reject the specific failure observed in #799 before any writing.
        clean=lambda value:re.sub(r'[^a-z0-9]','',value.casefold())
        stage=re.search(r'\b(quarter[- ]?final|semi[- ]?final|final|round of 16|knockout)\b',topic,re.I)
        if stage and clean(stage.group(1)) not in clean(title):
            continue
        if not metadata_matches(topic,title,block):
            continue
        anchors=tokens(topic)-{'history','construction','origin','new','old','became','work','change','first','story'}
        if len(tokens(title)&anchors)<min(2,len(anchors)):
            continue
        # A modern/rebuilt venue cannot inherit a historic venue's photos.
        if re.search(r'\b(?:new|rebuilt|modern)\b',topic,re.I):
            lead=re.search(r'^SUMMARY:\s*(.+)$',block,re.M)
            first=lead.group(1).split('. ',1)[0] if lead else ''
            if re.search(r'\((?:19|18)\d{2}\)',title) or re.search(r'\b(?:former|old|demolished)\b',first,re.I):
                continue
        blocks.append((title,block))
    return blocks[:2]

def exact_article_context(topic):
    """Search multiple exact candidate pages, rather than trusting the top summary."""
    headers={"User-Agent":"FootyBitez/2.0 (football editorial automation)"}
    endpoint='https://en.wikipedia.org/w/api.php'
    try:
        # Trim the conversational prefix without adding speculative entities.
        query=re.sub(r'^(?:how|why|the history of|the story of)\s+','',topic,flags=re.I)
        search=requests.get(endpoint,params={'action':'query','format':'json','list':'search',
                            'srsearch':query,'srlimit':5},headers=headers,timeout=10)
        search.raise_for_status()
        ids=[str(item['pageid']) for item in search.json().get('query',{}).get('search',[]) if item.get('pageid')]
        if not ids:return ""
        records=requests.get(endpoint,params={'action':'query','format':'json','pageids':'|'.join(ids),
                            'prop':'extracts|info','inprop':'url','exintro':1,'explaintext':1,'exchars':2000},
                            headers=headers,timeout=12)
        records.raise_for_status()
        pages=records.json().get('query',{}).get('pages',{})
        blocks=[]
        for identifier in ids:
            page=pages.get(identifier,{})
            title,extract,url=page.get('title',''),page.get('extract',''),page.get('fullurl','')
            if not (title and extract and url):continue
            if not re.search(r'\b(?:football|soccer|UEFA|FIFA)\b',extract,re.I):continue
            block=f"ENTITY: {title}\nSOURCE URL: {url}\nSUMMARY: {extract}"
            if exact_evidence(topic,block):blocks.append(block)
        return '\n=====\n'.join(blocks[:2])
    except (requests.RequestException,ValueError,TypeError,AttributeError):
        return ""

def linked_commons_category(entity):
    """Resolve only the category linked to the EXACT Wikipedia article via P373."""
    headers={"User-Agent":"FootyBitez/2.0 (football editorial automation)"}
    try:
        r=requests.get('https://en.wikipedia.org/w/api.php',params={
            'action':'query','format':'json','titles':entity,'prop':'pageprops','redirects':1},
            headers=headers,timeout=10); r.raise_for_status()
        for page in r.json().get('query',{}).get('pages',{}).values():
            if identity_tokens(page.get('title','')) != identity_tokens(entity): continue
            qid=page.get('pageprops',{}).get('wikibase_item','')
            if not re.fullmatch(r'Q\d+',qid): continue
            w=requests.get('https://www.wikidata.org/w/api.php',params={
                'action':'wbgetentities','format':'json','ids':qid,'props':'claims'},
                headers=headers,timeout=10); w.raise_for_status()
            claim=w.json().get('entities',{}).get(qid,{}).get('claims',{}).get('P373',[])
            for item in claim:
                category=item.get('mainsnak',{}).get('datavalue',{}).get('value','')
                if isinstance(category,str) and category and set(re.findall(r'\b(?:19|20)\d{2}\b',entity)).issubset(set(re.findall(r'\b(?:19|20)\d{2}\b',category))):
                    return category
    except (requests.RequestException,ValueError,TypeError,AttributeError):
        pass
    return entity

def commons_exact_category(sourcer, entity, limit=3):
    """Exact category name AND actual file metadata, not broad parent results.

    This is an event/context photo, not proof of a narrated goal/incident.
    """
    headers={"User-Agent":"FootyBitez/2.0 (football editorial automation)"}
    category=linked_commons_category(entity)
    params={"action":"query","format":"json","generator":"categorymembers",
            "gcmtitle":"Category:"+category,"gcmtype":"file","gcmlimit":24,
            "prop":"imageinfo","iiprop":"extmetadata|url|size|mime","iiurlwidth":1280}
    out=[]
    tested=0
    try:
        r=requests.get('https://commons.wikimedia.org/w/api.php',params=params,headers=headers,timeout=12)
        r.raise_for_status()
        for page in r.json().get('query',{}).get('pages',{}).values():
            if len(out)>=limit or tested>=6: break
            title=page.get('title','')
            if not re.search(r'\.jpe?g$',title,re.I): continue
            details=next(iter(page.get('imageinfo',[])),{})
            m=details.get('extmetadata',{})
            def val(k):
                return html.unescape(re.sub('<[^>]+>','',m.get(k,{}).get('value',''))).strip()
            desc=val('ImageDescription')
            if not (metadata_matches(entity,title,desc) or metadata_matches(category,title,desc)):
                continue
            license_name=val('LicenseShortName')
            if not LICENSE.fullmatch(license_name) or not val('Artist') or not val('LicenseUrl'): continue
            url=details.get('thumburl') or details.get('url','')
            if urlparse(url).hostname not in {'upload.wikimedia.org','thumb.wikimedia.org'}: continue
            if sourcer._is_bad_image(url=url,title=title,tags=val('Categories')): continue
            path=Path(sourcer.download_dir)/('source_'+hashlib.sha256(title.encode()).hexdigest()[:16]+'.jpg')
            tested+=1
            sourcer._download_file(url,str(path),context_query=entity,strict=True)
            if not path.is_file(): continue
            meta={"source":"Wikimedia Commons exact category","subject":entity,"source_page":details.get('descriptionurl',''),
                  "creator":val('Artist'),"license":license_name,"license_url":val('LicenseUrl'),
                  "description":desc or title,"role":"documentary context photo",
                  "verification":"exact category and filename/description; not proof of a specific moment"}
            Path(str(path)+'.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
            if verified_asset(path):
                out.append(str(path))
                sourcer._add_credit(f"{entity}: {meta['creator']} / {license_name} / {meta['source_page']} / {meta['license_url']}; displayed in context")
    except (requests.RequestException,ValueError,TypeError,OSError) as error:
        logger.info("Source-first Commons search unavailable: %s",type(error).__name__)
    return out

def prepare(topic, script_generator, sourcer):
    from footybitez.media.football_scope import scope_for
    sourcer._scene_scope = scope_for(topic)
    pack=pack_for_topic(topic)
    plan=SourcePlan(topic,reviewed=bool(pack))
    if pack:
        # Verify raw source files before a reviewed script enters the pipeline.
        # Keep the approved scene mapping, rather than treating a photo of a
        # stadium as proof of an action by a specific player.
        for asset in pack.get('media',[]):
            synthetic={'text':' '.join(asset['segment_terms'])}
            for path in reviewed_media(sourcer,synthetic,{'reviewed_source_topic':topic}):
                if Path(path).name==asset['file']:
                    add_asset(plan,path,terms=asset['segment_terms'])
        return plan
    context=exact_article_context(topic) or script_generator._fetch_context(topic)
    blocks=exact_evidence(topic,context)
    plan.context='\n=====\n'.join(block for _,block in blocks)
    for entity,_ in blocks:
        if len(identity_tokens(entity))<2: continue
        # Use only the exact article lead/gallery or category, not general
        # stock footage. Both functions are license- and safety-filtered.
        for path in commons_exact_category(sourcer,entity):
            add_asset(plan,path)
        if len(plan.assets)<2:
            add_asset(plan,wikipedia_primary_photo(sourcer,entity))
        if plan.ready: break
    return plan

def rehearsal_report(script, assets):
    """Cheap estimated edit before TTS. The real frame-based gate still runs."""
    from footybitez.video.short_timeline import plan_visual_beats,visual_coverage
    chunks=[(script["hook"],assets["opening_media"])]
    chunks.extend((segment["text"],pool) for segment,pool in zip(script["segments"],assets["segment_media"]))
    if script.get("outro","").strip():
        chunks.append((script["outro"],assets["outro_media"]))
    segments=[]
    for text,pool in chunks:
        meta={}
        for path in pool:
            item=verified_asset(path)
            if item: meta[path]=item
        scenes,_,_=plan_visual_beats(text,[],max(.2,len(text.split())*.35),list(meta),media_subjects=meta,
                                     story_context=script["full_text"])
        segments.append({"visual_scenes":scenes})
    return visual_coverage(segments)
