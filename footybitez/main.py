import argparse
import os
import sys
from PIL import Image

# Monkeypatch for MoviePy 1.0.3 compatibility with Pillow 10+
if not hasattr(Image, 'ANTIALIAS'):
    Image.ANTIALIAS = Image.LANCZOS
import logging
import random
from datetime import datetime
from dotenv import load_dotenv

# Ensure the project root is in sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from footybitez.content.history import ContentHistory, DuplicateContent
from footybitez.content.topic_generator import TopicGenerator, TopicPoolExhausted
from footybitez.content.script_generator import ScriptGenerator
from footybitez.media.media_sourcer import MediaSourcer
from footybitez.video.remotion_video_creator import RemotionVideoCreator
from footybitez.youtube.uploader import YouTubeUploader
from footybitez.socials.social_orchestrator import SocialOrchestrator


# Setup Logging
os.makedirs("footybitez/logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(f"footybitez/logs/automation_{datetime.now().strftime('%Y%m%d')}.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def main(argv=None):
    parser=argparse.ArgumentParser(description='Create a football Short from a requested or automatically selected topic.')
    parser.add_argument('--topic',default='',help='Specific football topic. Leave empty for automatic selection.')
    parser.add_argument('--category',default='General',help='Editorial angle for a custom topic, e.g. pre-match preview or post-match analysis.')
    args=parser.parse_args(argv)
    requested_topic=' '.join(args.topic.split())
    requested_category=' '.join(args.category.split()) or 'General'
    load_dotenv()
    
    try:
        from footybitez.video.preflight import require_media_tools
        require_media_tools()
        logger.info("Starting FootyBitez Automation...")
        
        publishing=any(os.getenv(name,'false').lower()=='true' for name in ('ENABLE_UPLOAD','ENABLE_SOCIAL_PUBLISHING'))
        if requested_topic and publishing and ContentHistory().is_duplicate(requested_topic):
            raise DuplicateContent(f'Requested topic has already been published: {requested_topic}')

        # A manual request must never silently change to an unrelated topic.
        topic_gen = TopicGenerator()
        script_gen = ScriptGenerator()
        
        from footybitez.video.remotion_video_creator import MissingVisualError
        tried = set()
        had_script = False
        had_source_plan = False
        attempts=1 if requested_topic else 5
        media_sourcer = MediaSourcer()
        for attempt in range(1, attempts+1):
            if requested_topic:
                topic,category=requested_topic,requested_category
            else:
                try:
                    topic,category=topic_gen.get_random_topic(excluded_topics=tried)
                except TopicPoolExhausted as error:
                    logger.warning("No unused daily topic left: %s", error)
                    if os.getenv("GITHUB_OUTPUT"):
                        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                            output.write("skipped=true\n")
                    return
            if not requested_topic and topic in tried:
                continue
            tried.add(topic)
            logger.info("Attempt %s/%s: %s", attempt, attempts, topic)
            # Source feasibility comes before writing or narration. Reviewed
            # source packs and dynamic exact-article/category sources use the
            # same plan and visual-quality gate.
            from footybitez.content.source_first import prepare, rehearsal_report
            plan = prepare(topic, script_gen, media_sourcer)
            if not plan.ready:
                logger.warning("Holding %s before script: fewer than two verified distinct source photos.", topic)
                media_sourcer.cleanup()
                continue
            had_source_plan = True
            if plan.reviewed:
                script = script_gen.generate_script(topic, category)
            else:
                script = script_gen.generate_script(topic, category, context=plan.context,
                                                    visual_catalog=plan.catalog())
            if not script:
                media_sourcer.cleanup()
                continue
            had_script = True
            import json
            os.makedirs("footybitez/output", exist_ok=True)
            with open("footybitez/output/script.json", "w", encoding="utf-8") as report:
                json.dump({"topic": topic, "category": category, "script": script}, report, indent=2)
            logger.info(f"Script Generated: {script['full_text']}")
            segment_media = [plan.matching(segment['text'],segment_index=index+1)
                             for index,segment in enumerate(script.get('segments', []))]
            opening = plan.matching(script['hook'],segment_index=0)
            closing = plan.matching(script.get('outro',''),segment_index=len(segment_media)+1)
            visual_assets = {
                "title_card": opening[0] if opening else None,
                "opening_media": opening,
                "outro_media": closing,
                "profile_image": opening[0] if opening else None,
                "segment_media": segment_media,
                "source_first": True,
            }
            with open("footybitez/output/source-plan.json", "w", encoding="utf-8") as report:
                json.dump({"topic":topic,"reviewed":plan.reviewed,"sources":plan.catalog(),
                           "opening":bool(opening),"covered_segments":[bool(p) for p in segment_media],
                           "ending":bool(closing)},report,indent=2)
            if not opening or len({path for pool in [opening,*segment_media,closing] for path in pool}) < 2:
                logger.warning("Holding %s: script does not match the prequalified source photos.",topic)
                media_sourcer.cleanup()
                continue

            from footybitez.video.short_timeline import quality_gap
            estimate=rehearsal_report(script,visual_assets)
            if gap:=quality_gap(estimate,source_first=True):
                logger.warning("Holding %s before narration: %s",topic,gap)
                media_sourcer.cleanup()
                continue
            # 3.1 Get Random Music (NEW)
            from footybitez.media.music_selector import select_music
            background_music = select_music(script.get("music_mood", "neutral"))

            # 4. Create Video
            video_creator = RemotionVideoCreator()
            try:
                video_path = video_creator.create_video(script, visual_assets, background_music_path=background_music)
            except MissingVisualError as error:
                logger.warning("Skipping %s: %s", topic, error)
                media_sourcer.cleanup()
                continue
            break
        else:
            if had_source_plan and not had_script:
                if requested_topic:
                    raise RuntimeError(f'No grounded script passed editorial checks for requested topic: {requested_topic}')
                raise RuntimeError("All candidate topics failed editorial or research checks")
            logger.warning("No topic had both verified sources and a grounded visual edit. Skipping upload.")
            if os.getenv("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                    output.write("skipped=true\n")
            return
        logger.info("Video created at %s", video_path)

        # 5. Metadata
        title = str(script.get("title") or topic).strip()[:100]
        description = (
            f"{title}\n\n"
            f"{script['full_text']}\n\n"
            "#football #soccer #didyouknow #footybitez #shorts"
        )
        tags = ["football", "soccer", "shorts", "footybitez", "facts"]
        if os.path.isfile(media_sourcer.credits_file):
            description += '\n\nVisual credits:\n' + open(media_sourcer.credits_file,encoding='utf-8').read()
        
        # 6. Upload (Optional flag)
        # Check for upload flag or environment variable, default to True if API available
        # But we need to be careful not to spam if testing.
        should_upload = os.getenv("ENABLE_UPLOAD", "false").lower() == "true"
        if should_upload:
            logger.info("Attempting upload to YouTube...")
            uploader = YouTubeUploader()
            video_id = uploader.upload_video(video_path, title, description, tags, topic=topic)
            if video_id:
                logger.info(f"Successfully uploaded video: {video_id}")
            else:
                raise RuntimeError("YouTube upload failed")
        else:
            logger.info("Upload skipped (ENABLE_UPLOAD not set to true).")

        # 6.1 Publish to Social Platforms (Facebook, Instagram, TikTok)
        should_publish_socials = os.getenv("ENABLE_SOCIAL_PUBLISHING", "false").lower() == "true"
        if should_publish_socials:
            logger.info("Attempting upload to Meta (Facebook/Instagram) and TikTok...")
            orchestrator = SocialOrchestrator()
            orchestrator.publish_to_all(video_path, title, description, topic=topic)
        else:
            logger.info("Social publishing skipped (ENABLE_SOCIAL_PUBLISHING not set to true).")


        # 7. Cleanup (NEW)
        logger.info("Starting cleanup of temporary assets...")
        media_sourcer.cleanup()
        
        # Cleanup temp_text folder
        temp_text_path = os.path.join("footybitez/output", "temp_text")
        if os.path.exists(temp_text_path):
            import shutil
            shutil.rmtree(temp_text_path)
            os.makedirs(temp_text_path, exist_ok=True)
            logger.info("Cleaned up temp_text directory.")

        logger.info("Workflow completed successfully.")
        
    except DuplicateContent as error:
        logger.info("Skipping repeated content: %s", error)
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
                output.write('skipped=true\n')
    except Exception as e:
        logger.error(f"Critical workflow error: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
