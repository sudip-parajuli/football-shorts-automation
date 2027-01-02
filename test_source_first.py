"""Regress actual false-pass and verify source-first feasibility for fresh stories."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch
from PIL import Image
from footybitez.content.source_first import prepare,verified_asset,SourcePlan,add_asset,exact_evidence
from footybitez.content.script_generator import ScriptGenerator
from footybitez.content.reviewed_sources import available_topics
from footybitez.content.edit_direction import scoreline
from footybitez.video.short_timeline import visual_coverage,quality_gap,plan_visual_beats
from footybitez.media.media_sourcer import MediaSourcer

FRESH = {
    "How the San Siro stadium became home to two clubs",
    "Morocco's 2022 World Cup quarterfinal against Portugal",
}

class SourceFirstTests(unittest.TestCase):
    def test_actual_production_false_pass_is_held(self):
        old=json.loads(Path('tests/fixtures/actual-run-799-visual-plan.json').read_text())
        report=visual_coverage(old['segments'])
        self.assertEqual(report['total_frames'],738)
        self.assertEqual(report['media_frames'],0)
        self.assertEqual(report['substantive_diagram_frames'],0)
        self.assertTrue(quality_gap(report))
        self.assertTrue(quality_gap(report,True))

    def test_repeated_diagram_only_one_chunk_counts(self):
        motif={'motif':'eligibility-two-paths','headline':'Two routes to eligibility'}
        scene={'kind':'editorial','duration_frames':100,'graphic':motif}
        report=visual_coverage([{'visual_scenes':[scene]} for _ in range(3)])
        self.assertEqual(report['substantive_diagram_frames'],100)
        self.assertTrue(quality_gap(report))

    def test_scoreline_has_exact_names_and_score(self):
        self.assertEqual(scoreline('Morocco beat Portugal 1-0 to qualify.'),(['Morocco','Portugal'],'1-0'))
        self.assertIsNone(scoreline('Portugal beat Morocco 0-1.'))
        self.assertIsNone(scoreline('The tournament was held in 1988.'))
        scenes,_,_=plan_visual_beats('Morocco beat Portugal 1-0 to qualify.',[],4)
        self.assertTrue(all(s['graphic']['actors']==['Morocco','Portugal'] for s in scenes))
        report=visual_coverage([{'visual_scenes':scenes}])
        self.assertEqual(report['substantive_fraction'],1)

    def test_ready_packs_are_real_before_writing_and_plan_substantive_edit(self):
        self.assertTrue(FRESH.issubset(available_topics()))
        gen=ScriptGenerator()
        for topic in FRESH:
            with self.subTest(topic=topic), TemporaryDirectory() as tmp:
                # No provider or web search needed for locally reviewed assets.
                with patch.object(gen,'_fetch_context',side_effect=AssertionError('unexpected research')):
                    plan=prepare(topic,gen,MediaSourcer(tmp))
                    self.assertTrue(plan.ready)
                    self.assertEqual(len(plan.assets),3)
                    script=gen.generate_script(topic,'General')
                    self.assertIsNotNone(script)
                    chunks=[script['hook'],*[s['text'] for s in script['segments']],script['outro']]
                    segments=[]
                    for index,chunk in enumerate(chunks):
                        pool=plan.matching(chunk,segment_index=index)
                        meta={path:json.loads(Path(path+'.json').read_text()) for path in pool}
                        scenes,_,_=plan_visual_beats(chunk,[],len(chunk.split())*.35,pool,media_subjects=meta,story_context=script['full_text'])
                        segments.append({'visual_scenes':scenes})
                    report=visual_coverage(segments)
                    self.assertFalse(quality_gap(report,True),report)
                    self.assertGreaterEqual(report['distinct_media'],3)

    def test_dynamic_exact_source_and_duplicate_bytes_are_checked_before_script(self):
        topic='St James Park Newcastle United stadium'
        context='ENTITY: St James Park\nSOURCE URL: https://en.wikipedia.org/wiki/St_James_Park\nSUMMARY: St James Park is Newcastle United stadium.'
        self.assertTrue(exact_evidence(topic,context))
        self.assertFalse(exact_evidence('Newcastle United stadium 2020',context))
        self.assertFalse(exact_evidence('Barcelona Champions League final 2015',context))
        overview='ENTITY: UEFA Euro 1988\nSOURCE URL: https://en.wikipedia.org/wiki/UEFA_Euro_1988\nSUMMARY: Netherlands won the tournament against the Soviet Union in the final.'
        self.assertFalse(exact_evidence("The Netherlands' Euro 1988 final against the Soviet Union",overview))
        old='ENTITY: Wembley Stadium (1923)\nSOURCE URL: https://en.wikipedia.org/wiki/Wembley_Stadium_(1923)\nSUMMARY: The old Wembley Stadium hosted football from 1923 to 2000. The new Wembley Stadium was built on this site.'
        park='ENTITY: Wembley Park\nSOURCE URL: https://en.wikipedia.org/wiki/Wembley_Park\nSUMMARY: Wembley Park contains the new Wembley Stadium and its construction sites.'
        self.assertFalse(exact_evidence('The construction of the new Wembley Stadium',old))
        self.assertFalse(exact_evidence('The construction of the new Wembley Stadium',park))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            def photo(name,c,license='CC BY 4.0'):
                path=root/(name+'.jpg');Image.new('RGB',(640,720),c).save(path)
                path.with_suffix('.jpg.json').write_text(json.dumps({
                    'subject':'St James Park','license':license,'creator':'Fixture author',
                    'license_url':'https://creativecommons.org/licenses/by/4.0/',
                    'source_page':'https://commons.wikimedia.org/wiki/File:'+name+'.jpg'}))
                return str(path)
            a,b,c=photo('one','red'),photo('two','red'),photo('three','blue')
            invalid=photo('bad','green','All rights reserved')
            self.assertIsNone(verified_asset(invalid))
            gen=Mock();gen._fetch_context.return_value=context
            exact=patch('footybitez.content.source_first.exact_article_context',return_value='');exact.start();self.addCleanup(exact.stop)
            with patch('footybitez.content.source_first.commons_exact_category',return_value=[a,b,invalid]),patch('footybitez.content.source_first.wikipedia_primary_photo',return_value=None):
                plan=prepare(topic,gen,Mock())
                self.assertFalse(plan.ready)
            with patch('footybitez.content.source_first.commons_exact_category',return_value=[a,c]):
                plan=prepare(topic,gen,Mock())
                self.assertTrue(plan.ready)
                self.assertEqual(len(plan.matching('St James Park was built as a stadium.')),2)
                self.assertFalse(plan.matching('Unrelated Arsenal forward.'))
            gen.generate_script.assert_not_called()

    def test_daily_gate_blocks_reused_photo_or_missing_opening(self):
        photo=lambda src,n: {'kind':'media','duration_frames':n,'src':src}
        report=visual_coverage([{'visual_scenes':[photo('one.jpg',80),photo('two.jpg',20)]}])
        self.assertTrue(quality_gap(report,True))
        report=visual_coverage([{'visual_scenes':[photo('one.jpg',50),photo('two.jpg',50)]}])
        self.assertFalse(quality_gap(report,True))
