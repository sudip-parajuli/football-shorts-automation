import tempfile
import unittest
from pathlib import Path
from footybitez.content.reviewed_sources import pack_for_topic, reviewed_script, reviewed_media
from footybitez.content.edit_direction import concept_motif
from footybitez.content.quality import short_errors,grounding_errors
from footybitez.video.short_timeline import plan_visual_beats,visual_coverage

TOPIC='Why Athletic Bilbao recruits players from the Basque region'
class MockSourcer:
    def __init__(self, root): self.download_dir=root; self.credits=[]
    def _is_bad_image(self,**kw): return False
    def _add_credit(self,c): self.credits.append(c)

class ReviewedSourcesTest(unittest.TestCase):
    def test_exact_topic_and_facts(self):
        self.assertFalse(pack_for_topic('Athletic Bilbao transfer 2026'))
        self.assertTrue(pack_for_topic(TOPIC))
        data=reviewed_script(TOPIC,lambda d,c:not(short_errors(d) or grounding_errors(d,c)))
        self.assertIsNotNone(data)
        self.assertEqual(data['reviewed_source_topic'],TOPIC)
        self.assertIn('age 15',data['full_text'])
        self.assertNotIn('only signs Basque-born',data['title'])
        self.assertFalse(reviewed_script(TOPIC,lambda d,c:False))
        with tempfile.TemporaryDirectory() as d:
            sourcer=MockSourcer(d)
            media=[reviewed_media(sourcer,s,data) for s in data['segments']]
            self.assertEqual([len(i) for i in media],[1,0,1])
            self.assertIn('athletic-laporte',media[0][0]);self.assertIn('athletic-san-mames',media[2][0])
            self.assertTrue(all(Path(i+'.json').exists() for pool in media for i in pool))
            self.assertFalse(reviewed_media(sourcer,{'text':'Unrelated player from France'},data))
        self.assertEqual(concept_motif(data['segments'][1]['text'],data['full_text']),'eligibility-two-paths')
        self.assertEqual(concept_motif('Basque club academy',data['full_text']),'')
        segments=[]
        for i,txt in enumerate([data['hook'],*[s['text'] for s in data['segments']],data['outro']]):
            paths=[['laporte.jpg'],['laporte.jpg'],[],['san-mames.jpg'],['laporte.jpg']][i]
            scenes,_,_=plan_visual_beats(txt,[],len(txt.split())*0.4,paths,story_context=data['full_text'])
            segments.append({'visual_scenes':scenes})
        coverage=visual_coverage(segments)
        self.assertEqual(coverage['distinct_media'],2)
        self.assertGreater(coverage['substantive_fraction'],0.6)
