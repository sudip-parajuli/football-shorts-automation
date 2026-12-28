import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock, patch
from footybitez.video.short_timeline import plan_visual_beats, align_words, visual_theme
from footybitez.media.narration import google_payload, hume_payload, DEFAULT_GOOGLE_VOICE
from footybitez.media.real_assets import exact_entity_match, supported_entities, pexels_short_clip


class SpokenVisualTests(unittest.TestCase):
    def test_scene_changes_follow_real_word_starts_not_equal_slices(self):
        text='One two three four five six seven eight nine ten eleven twelve.'
        starts=[0,.2,.4,.6,.8,1,1.2,1.4,1.6,2,7,8]
        timing=[{'word':word,'start':start,'duration':.2} for word,start in zip(text.split(),starts)]
        scenes, words, source=plan_visual_beats(text,timing,9)
        self.assertEqual(source,'word_marks')
        self.assertEqual(sum(scene['duration_frames'] for scene in scenes),216)
        for scene in scenes[1:]:
            self.assertEqual(scene['from_frame'],round(words[scene['word_start']]['start']*24))
        self.assertTrue(all(len(scene['headline'].split())<=5 for scene in scenes))

    def test_missing_marks_preserve_anchors_and_full_coverage(self):
        timing=[{'word':'one','start':0,'duration':.2},{'word':'five','start':4,'duration':1}]
        words,source=align_words('one two three four five',timing,6)
        self.assertEqual(source,'interpolated')
        self.assertEqual(words[4]['start'],4)
        self.assertEqual(words[-1]['start']+words[-1]['duration'],6)

    def test_diagram_requires_a_matching_explanation_not_a_rotation(self):
        text='Football agents negotiate contracts and represent players in discussions about contracts with their clubs.'
        scenes,words,source=plan_visual_beats(text,[],12,offset=1)
        self.assertTrue(all(scene['kind']=='diagram' for scene in scenes))
        self.assertEqual({scene['theme'] for scene in scenes},{'contract'})
        self.assertTrue(all(not scene['src'] for scene in scenes))

    def test_squad_news_missing_images_is_not_replaced_with_generic_motion(self):
        text='Tuchel left Cole Palmer out of the squad while Jobe Bellingham got his first call up. Josh King will join the England camp.'
        scenes,_,_=plan_visual_beats(text,[],12)
        self.assertTrue(all(scene['kind']=='editorial' for scene in scenes))
        self.assertTrue(all(not scene['theme'] for scene in scenes))
        self.assertTrue(all(scene['graphic']['detail'] in scene['narration_snippet'] for scene in scenes))

    def test_available_photos_are_not_replaced_every_third_beat(self):
        text='Cole Palmer was left out of the England squad. Jobe Bellingham received a call up to join the camp. The coach explained his selection choices before the next match.'
        scenes,_,_=plan_visual_beats(text,[],15,['cole_palmer.jpg'])
        self.assertGreaterEqual(len(scenes),3)
        self.assertTrue(all(scene['kind']=='media' for scene in scenes))

    def test_unrelated_words_do_not_trigger_graphics(self):
        for text in ['The pressure is on Tuchel after his selection choices.',
                     'The agent confirmed that the player missed the match.',
                     'His transfer made the news before the World Cup.',
                     'The goalkeeper was not selected for England.',
                     'The club sold more shirts after the final.']:
            self.assertIsNone(visual_theme(text))
        self.assertEqual(visual_theme('The new shirt design uses stripes and different colours.'),'kit')

    def test_graphics_cannot_borrow_context_from_a_different_sentence(self):
        text='Agents negotiate contracts with clubs and represent the interests of their players. Cole Palmer was left out of the latest England squad announced by Tuchel.'
        scenes,_,_=plan_visual_beats(text,[],18)
        palmer=[scene for scene in scenes if 'Palmer' in scene['narration_snippet']]
        self.assertTrue(palmer)
        self.assertTrue(all(scene['kind']=='editorial' for scene in palmer))

    def test_contextual_match_cards_are_kept_but_placeholder_cards_are_not(self):
        scenes,_,_=plan_visual_beats('The home team won the match after scoring a late goal.',[],6,['card_score.jpg'])
        self.assertTrue(all(scene['kind']=='media' for scene in scenes))
        scenes,_,_=plan_visual_beats('The home team won the match after scoring a late goal.',[],6,['editorial_paragraph.jpg','placeholder.jpg'])
        self.assertTrue(all(scene['kind']=='editorial' for scene in scenes))

    def test_stock_footage_is_not_a_default_for_selection_news(self):
        from footybitez.media.real_assets import stock_query, segment_real_media
        self.assertIsNone(stock_query('Palmer was left out of the England squad.'))
        segment={'text':'Cole Palmer trained at the England camp.','visual_entities':['Cole Palmer']}
        with patch('footybitez.media.real_assets.wikipedia_primary_photo',return_value='cole_palmer.jpg'), patch('footybitez.media.real_assets.pexels_short_clip') as stock:
            self.assertEqual(segment_real_media(Mock(),segment,{},0),['cole_palmer.jpg'])
            stock.assert_not_called()

    def test_real_photos_are_used_in_the_plan(self):
        scenes,_,_=plan_visual_beats('Cristiano Ronaldo played for Manchester United. Old Trafford is the home of the club and its supporters.',[],9,['entity_ronaldo.jpg','wiki_stadium.jpg'])
        self.assertTrue(any(scene['kind']=='media' for scene in scenes))
        self.assertTrue(any(scene['src']=='entity_ronaldo.jpg' for scene in scenes))

    def test_natural_uk_ssml_keeps_all_word_marks(self):
        text='Who runs the deal? VAR changes decisions.'
        payload=google_payload(text)
        self.assertEqual(payload['voice']['name'],DEFAULT_GOOGLE_VOICE)
        self.assertEqual(payload['audioConfig']['pitch'],0)
        root=ET.fromstring(payload['input']['ssml'])
        self.assertEqual(len(root.findall('.//mark')),len(text.split()))
        self.assertEqual(len(root.findall('.//s')),2)
        self.assertEqual(root.find('.//say-as').text,'VAR')

    def test_hume_voice_id_is_a_voice_setting(self):
        utterance=hume_payload('A clear football story.','voice-123')['utterances'][0]
        self.assertEqual(utterance['voice']['id'],'voice-123')
        self.assertNotIn('voice-123',utterance['description'])

    def test_exact_football_identity_only(self):
        self.assertTrue(exact_entity_match('Manchester United',{'title':'Manchester United F.C.','extract':'An English football club.'}))
        self.assertFalse(exact_entity_match('Cristiano Ronaldo',{'title':'Ronaldo (Brazilian footballer)','extract':'A Brazilian footballer.'}))
        self.assertFalse(exact_entity_match('Ajax Amsterdam',{'title':'Ajax Amsterdam','extract':'A fictional hero in Greek mythology.'}))

    def test_only_evidenced_entities_can_supply_portraits(self):
        segment={'text':'Cristiano Ronaldo played at Manchester United.','visual_entities':['Cristiano Ronaldo','Lionel Messi']}
        entities=supported_entities(segment,{'primary_entity':''})
        self.assertEqual(entities,['Cristiano Ronaldo'])


class VisualQualityUpgradeTests(unittest.TestCase):
    def test_explicit_beach_and_womens_scope_preserves_variant(self):
        from footybitez.media.football_scope import scope_for, permitted_keywords, search_suffix
        for query, expected, term in [('FIFA Beach Soccer World Cup','beach','beach soccer'),
                                     ("2011 FIFA Women's World Cup final",'women','women'),
                                     ('UEFA Futsal tournament','futsal','futsal')]:
            scope=scope_for(query)
            self.assertEqual(scope,expected)
            self.assertIn(term,permitted_keywords(scope))
            self.assertIn(term,search_suffix(scope))
        self.assertEqual(scope_for('Manchester United transfer'),'standard')
        self.assertNotIn('nfl',permitted_keywords('beach'))

    def test_concrete_variant_query_before_prose_fragment(self):
        from footybitez.media.real_assets import contextual_queries
        segment={'text':'The Beach Soccer World Cup became a biennial tournament.',
                 'visual_entities':['FIFA Beach Soccer World Cup'],
                 'visual_keyword':'event annually transitioning international competition football illustration'}
        queries,scope=contextual_queries(segment,{'primary_entity':'FIFA Beach Soccer World Cup'})
        self.assertEqual(scope,'beach')
        self.assertEqual(queries[0],'FIFA Beach Soccer World Cup')
        self.assertIn('Beach soccer',queries)
        self.assertFalse(any('illustration' in q for q in queries))

    def test_variant_real_photos_precede_stock_and_use_licensed_fallback(self):
        from footybitez.media.real_assets import segment_real_media
        s=Mock()
        s.get_media.return_value=['relevant.jpg']
        seg={'text':'The Beach Soccer World Cup took place internationally.',
             'visual_keyword':'international beach soccer tournament'}
        with patch('footybitez.media.real_assets.wikipedia_primary_photo',return_value=None), \
             patch('footybitez.media.real_assets.pexels_short_clip') as stock:
            self.assertEqual(segment_real_media(s,seg,{'primary_entity':'Beach soccer'},0),['relevant.jpg'])
            self.assertTrue(s.get_media.call_args.kwargs['licensed_only'])
            self.assertIn('beach soccer',s.get_media.call_args.args[0].lower())
            stock.assert_not_called()

    def test_variant_filter_does_not_disable_other_sport_or_adult_filters(self):
        from footybitez.media.media_sourcer import MediaSourcer
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            s=MediaSourcer(download_dir=d)
            s._scene_scope='beach'
            self.assertIn('beach soccer',s._make_football_query('beach soccer trophy'))
            self.assertFalse(s._is_bad_image(title='FIFA Beach Soccer World Cup'))
            self.assertTrue(s._is_bad_image(title='NFL beach soccer parody'))
            self.assertTrue(s._is_bad_image(title='beach soccer pornography'))
            s._scene_scope='standard'
            self.assertTrue(s._is_bad_image(title='FIFA Beach Soccer World Cup'))

    def test_dated_topic_cannot_be_replaced_by_unrelated_event(self):
        from footybitez.content.quality import dated_topic_matches
        self.assertFalse(dated_topic_matches("Japan's 2011 Women's World Cup final", '2027 FIFA Beach Soccer World Cup'))
        self.assertFalse(dated_topic_matches('Japan 2011 final','2011 Lionel Messi career'))
        self.assertTrue(dated_topic_matches("Japan's 2011 Women's World Cup final", 'The 2011 FIFA final was won by Japan.'))

    def test_host_location_cannot_be_country_with_capital_reference(self):
        from footybitez.media.real_assets import exact_host_location_match
        self.assertTrue(exact_host_location_match('San Salvador', {'title':'San Salvador','extract':'San Salvador is the capital and largest city of El Salvador.'}))
        self.assertFalse(exact_host_location_match('El Salvador', {'title':'El Salvador','extract':'El Salvador is a country in Central America. Its capital and largest city is San Salvador.'}))

    def test_host_city_photo_matches_narrated_location(self):
        scenes,_,_=plan_visual_beats('San Salvador will host the tournament next year.',[],5,
            ['football.jpg','city.jpg'],media_subjects={'football.jpg':{'subject':'Beach Soccer World Cup'},
            'city.jpg':{'subject':'San Salvador','role':'host location'}})
        self.assertTrue(all(scene['src']=='city.jpg' for scene in scenes))

    def test_single_archive_photo_does_not_replace_explicit_calendar_graphic(self):
        scenes,_,_=plan_visual_beats('Organisers ran the tournament annually and then switched to a biennial schedule.',[],8,['archive.jpg'])
        self.assertTrue(any(scene['kind']=='editorial' and scene['graphic']['motif']=='calendar' for scene in scenes))

    def test_larger_motifs_and_visual_coverage(self):
        from footybitez.content.edit_direction import graphic_brief
        from footybitez.video.short_timeline import visual_coverage
        pairs={'The tournament changed to a biennial schedule.':'calendar',
               'The capital hosts the next edition.':'host',
               'The teams compete in the World Cup tournament.':'tournament',
               'The supporters filled the stadium.':'stadium',
               'The manager changed formation and tactics.':'tactics'}
        for text,motif in pairs.items(): self.assertEqual(graphic_brief(text)['motif'],motif)
        seg={'visual_scenes':[{'kind':'media','src':'a.jpg','duration_frames':30},
             {'kind':'editorial','graphic':{'motif':'host'},'duration_frames':40},
             {'kind':'editorial','graphic':{'detail':'unillustrated'},'duration_frames':30}]}
        coverage=visual_coverage([seg])
        self.assertEqual(coverage['media_fraction'],.3)
        self.assertEqual(coverage['illustrated_fraction'],.4)
        self.assertEqual(coverage['text_only_fraction'],.3)

if __name__=='__main__': unittest.main()
