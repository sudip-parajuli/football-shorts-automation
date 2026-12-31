"""No-publish visual preview built from the actual source-first planner.

No narration provider, music, external APIs, publication history writes or
uploads. The test drives the production evidence, asset, timeline and gate path.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from footybitez.content.source_first import prepare
from footybitez.content.script_generator import ScriptGenerator
from footybitez.media.media_sourcer import MediaSourcer
from footybitez.video.short_timeline import plan_visual_beats,visual_coverage,quality_gap

TOPICS={'san-siro':'How the San Siro stadium became home to two clubs',
        'morocco-2022':"Morocco's 2022 World Cup quarterfinal against Portugal"}

def main():
    root=Path('remotion-video')
    output=root/'out';output.mkdir(exist_ok=True)
    assets=root/'public'/'assets';assets.mkdir(parents=True,exist_ok=True)
    gen=ScriptGenerator()
    for name,topic in TOPICS.items():
        with TemporaryDirectory() as tmp:
            plan=prepare(topic,gen,MediaSourcer(tmp))
            if not plan.ready: raise RuntimeError('Reviewed sources not ready')
            script=gen.generate_script(topic,'General')
            if not script: raise RuntimeError('Reviewed script not grounded')
            props={'title_card':'','profile_image':'','background_music':'','club_logos':[],'segments':[]}
            chunks=[('hook',script['hook']),*[(f'segment_{i}',s['text']) for i,s in enumerate(script['segments'])],('outro',script['outro'])]
            elapsed=0
            for i,(kind,text) in enumerate(chunks):
                paths=plan.matching(text,segment_index=i)
                media=[];meta={}
                for path in paths:
                    target=assets/Path(path).name
                    shutil.copy2(path,target)
                    source='assets/'+target.name
                    media.append(source);meta[source]=json.loads(Path(path+'.json').read_text())
                duration=round(len(text.split())*.35*24)/24
                scenes,timing,_=plan_visual_beats(text,[],duration,media,media_subjects=meta,story_context=script['full_text'])
                props['segments'].append(dict(type=kind,text=text,start=elapsed,duration=duration,media=media,timing=timing,visual_scenes=scenes))
                elapsed+=duration
            report=visual_coverage(props['segments'])
            if (gap:=quality_gap(report,source_first=True)): raise RuntimeError(gap)
            (output/f'source-ready-{name}.json').write_text(json.dumps(props,ensure_ascii=False,indent=2))
            (output/f'source-ready-{name}-coverage.json').write_text(json.dumps(report,indent=2))
            print(name,report)

if __name__=='__main__':main()
