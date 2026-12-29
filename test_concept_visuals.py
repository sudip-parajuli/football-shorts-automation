import unittest
from footybitez.content.edit_direction import concept_motif
from footybitez.media.real_assets import contextual_queries
from footybitez.media.relevance import metadata_matches
from footybitez.video.short_timeline import plan_visual_beats, visual_coverage, quality_gap

EURO = 'How the European Championship qualification playoffs work. Twelve teams earn a play-off slot from Nations League performance. The top-ranked team hosts the fourth-ranked team while second hosts third in single-leg semi-finals. Winners meet in a final and the victor secures a Euro 2024 berth.'
ACADEMY = 'Why football clubs maintain youth academies. A youth academy develops talent for the first team. Coaches, scouts and analysts shape skills. Home-grown stars cut transfer costs and boost competitiveness.'

class ConceptVisualTests(unittest.TestCase):
    def test_actual_concepts_grounded_and_distinct(self):
        self.assertEqual(concept_motif('Twelve teams earn a Nations League play-off place.', EURO), 'playoff-selection')
        self.assertEqual(concept_motif('The top-ranked side hosts the fourth-ranked team.', EURO), 'playoff-seeded')
        self.assertEqual(concept_motif('Winners meet in a final for a berth.', EURO), 'playoff-final')
        self.assertEqual(concept_motif('Coaches, scouts and analysts shape skills.', ACADEMY), 'academy-staff')
        self.assertEqual(concept_motif('Home-grown stars cut transfer costs and boost competitiveness.', ACADEMY), 'academy-value')
        self.assertEqual(concept_motif('The coach discussed his youth team.', 'Football manager resigned'), '')
        self.assertEqual(concept_motif('Play-offs begin tomorrow.', 'Play-offs begin tomorrow.'), '')
    def test_query_intent_is_concrete(self):
        q,_=contextual_queries({'text':'Coaches, scouts and analysts work together.', 'visual_keyword':'long narration football illustration'}, {'title':'Why football clubs maintain youth academies','full_text':ACADEMY})
        self.assertEqual(q[0], 'youth football training')
        q,_=contextual_queries({'text':'Twelve teams earn a slot.', 'visual_keyword':'long narration football illustration'}, {'title':'How European Championship qualification playoffs work','full_text':EURO})
        self.assertEqual(q[0], 'UEFA Euro 2024 qualifying play-offs')
        self.assertTrue(metadata_matches('football youth academy','Youth academies football training'))
        self.assertFalse(metadata_matches('UEFA Euro 2024 qualifying','UEFA Euro 2016 team photo'))
    def test_gate_does_not_credit_tiny_generated_svg_as_substantive(self):
        scenes=[{'kind':'editorial','duration_frames':100,'graphic':{'artwork':{'svg':'<svg/>'}}}]
        report=visual_coverage([{'visual_scenes':scenes}]);self.assertEqual(report['weak_illustration_frames'],100);self.assertTrue(quality_gap(report))
        scenes,_,_=plan_visual_beats('Twelve teams earn a play-off slot from Nations League performance.',[],5,story_context=EURO)
        report=visual_coverage([{'visual_scenes':scenes}]);self.assertEqual(report['substantive_fraction'],1);self.assertFalse(quality_gap(report))
        self.assertTrue(all(s['graphic']['headline']=='Who earns a play-off place?' for s in scenes))

    def test_vetted_photos_are_licensed_and_topic_specific(self):
        from footybitez.media.real_assets import vetted_academy_photos
        from footybitez.media.media_sourcer import MediaSourcer
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as tmp:
            sourcer=MediaSourcer(download_dir=tmp)
            script={'title':'Why football clubs maintain youth academies','full_text':ACADEMY}
            paths=vetted_academy_photos(sourcer,{'text':'Coaches, scouts and analysts shape skills.'},script)
            self.assertEqual(len(paths),2)
            for path in paths:
                meta=json.loads(Path(path+'.json').read_text());self.assertEqual(meta['license'],'CC BY-SA 4.0');self.assertIn('commons.wikimedia.org',meta['source_page'])
            self.assertFalse(vetted_academy_photos(sourcer,{'text':'Lionel Messi trains', 'visual_entities':['Lionel Messi']},script))
            self.assertFalse(vetted_academy_photos(sourcer,{'text':'Transfer costs and competitiveness.'},script))
