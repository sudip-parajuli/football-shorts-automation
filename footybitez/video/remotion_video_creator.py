import os
import json
import logging
from moviepy.editor import AudioFileClip
import shutil
import subprocess

logger = logging.getLogger(__name__)

class MissingVisualError(ValueError):
    """The story could not be illustrated with relevant assets."""


class RemotionVideoCreator:
    def __init__(self, output_dir="footybitez/output", remotion_dir="remotion-video"):
        from footybitez.video.preflight import require_media_tools
        require_media_tools()
        self.output_dir = output_dir
        self.remotion_dir = remotion_dir
        self.remotion_public = os.path.join(remotion_dir, "public")
        
        os.makedirs(output_dir, exist_ok=True)
        os.makedirs(self.remotion_public, exist_ok=True)
        
        from footybitez.media.voice_generator import VoiceGenerator
        from footybitez.media.sfx_manager import SFXManager
        self.voice_gen = VoiceGenerator(key_pool="shorts")
        self.sfx_man = SFXManager()

    def _copy_to_public(self, filepath, fallback=""):
        if not filepath or not os.path.exists(filepath):
            return fallback
        filename = os.path.basename(filepath)
        dest = os.path.join(self.remotion_public, filename)
        shutil.copy2(filepath, dest)
        # Preserve only source identity/provenance for visual beat matching.
        # No additional private metadata is exposed to the renderer.
        if os.path.splitext(str(filepath))[1].lower() in ('.jpg','.jpeg','.png','.webp','.mp4','.mov','.webm'):
            try:
                with open(str(filepath)+'.json',encoding='utf-8') as source:
                    meta=json.load(source)
                if isinstance(meta.get('subject'),str):
                    with open(dest+'.json','w',encoding='utf-8') as output:
                        json.dump({key:meta[key] for key in ('subject','role','creator','artist','license','source_page','license_url') if key in meta},output)
            except (OSError,ValueError,TypeError):
                pass
        return filename

    def cleanup_public_assets(self):
        """
        Deletes old generated or copied images, audios, and temporary files from the public folder.
        Preserves static assets like fonts and necessary templates.
        """
        logger.info("Cleaning up old assets in remotion public folder...")
        
        # Prefixes used by MediaSourcer/RemotionVideoCreator for every transient,
        # per-run downloaded/generated/copied asset. Matching on prefix (regardless
        # of extension) catches files whose extension came out non-standard — e.g. a
        # source URL ending in a fragment like ".webp"/".com" used to leave behind
        # ".web"/".com" files that the old extension-only filter below never matched,
        # so they piled up as permanent debris instead of being cleaned each run.
        _TRANSIENT_PREFIXES = (
            "ddg_", "poll_", "wiki_", "unsplash_", "pixabay_", "tsdb_",
            "apifootball_", "openverse_", "card_", "ai_title_", "hook", "segment_", "outro",
        )

        # 1. Clean public root
        if os.path.exists(self.remotion_public):
            for filename in os.listdir(self.remotion_public):
                file_path = os.path.join(self.remotion_public, filename)
                if os.path.isfile(file_path):
                    # Preserved files
                    if filename in ["dummy.jpg", "dummy_verif.jpg", "metadata.json"]:
                        continue
                    # Delete old jpg/mp3/mp4/json (case-insensitive — DDG-sourced
                    # files sometimes carry an uppercase extension like ".JPG"),
                    # OR any file matching a known transient-source prefix regardless
                    # of its extension.
                    lower_name = filename.lower()
                    if lower_name.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".mp3", ".mp4", ".json")) \
                            or filename.startswith(_TRANSIENT_PREFIXES):
                        try:
                            os.remove(file_path)
                        except Exception as e:
                            logger.warning(f"Failed to delete {filename}: {e}")
                            
        # 2. Clean assets/images
        images_dir = os.path.join(self.remotion_public, "assets", "images")
        if os.path.exists(images_dir):
            for filename in os.listdir(images_dir):
                file_path = os.path.join(images_dir, filename)
                if os.path.isfile(file_path):
                    try:
                        os.remove(file_path)
                    except Exception as e:
                        logger.warning(f"Failed to delete {filename} in assets/images: {e}")

        # 3. Clean assets/audio
        audio_dir = os.path.join(self.remotion_public, "assets", "audio")
        if os.path.exists(audio_dir):
            for filename in os.listdir(audio_dir):
                if filename in ["hook.json", "outro.json", "segment_0.json", "segment_1.json"]:
                    continue
                file_path = os.path.join(audio_dir, filename)
                if os.path.isfile(file_path):
                    try:
                        os.remove(file_path)
                    except Exception as e:
                        logger.warning(f"Failed to delete {filename} in assets/audio: {e}")

        # 4. Clean public/music
        music_dir = os.path.join(self.remotion_public, "music")
        if os.path.exists(music_dir):
            for filename in os.listdir(music_dir):
                file_path = os.path.join(music_dir, filename)
                if os.path.isfile(file_path):
                    try:
                        os.remove(file_path)
                    except Exception as e:
                        logger.warning(f"Failed to delete {filename} in public/music: {e}")

    def create_video(self, script_data, visual_assets, background_music_path=None):
        from footybitez.content.quality import short_errors
        errors = short_errors(script_data)
        if errors:
            raise ValueError("Cannot render script: " + "; ".join(errors))
        logger.info("Starting Remotion Video Creation...")
        
        # Clean public directory first to ensure no stale cached assets are reused
        self.cleanup_public_assets()
        
        # 1. Flatten Script chunks (Hook, Segments, Outro)
        chunks = []
        chunks.append({"type": "hook", "text": script_data.get("hook", ""), "is_title": True})
        
        segments = script_data.get("segments", [])
        for i, seg in enumerate(segments):
            text = seg['text'] if isinstance(seg, dict) else seg
            chunks.append({"type": f"segment_{i}", "text": text, "is_title": False, "index": i})
        
        if script_data.get("outro", "").strip():
            chunks.append({"type": "outro", "text": script_data["outro"], "is_title": False})

        # 2. Setup Remotion Data Structure
        remotion_props = {
            "title_card": self._copy_to_public(visual_assets.get("title_card")),
            "profile_image": self._copy_to_public(visual_assets.get("profile_image")),
            "background_music": self._copy_to_public(background_music_path),
            "club_logos": [self._copy_to_public(path) for path in visual_assets.get('club_logos',[])],
            "segments": []
        }

        # 3. Process Audio & Timings
        current_time = 0.0
        recovery_sourcer = None
        
        for i, chunk in enumerate(chunks):
            # Generate Audio
            audio_path = self.voice_gen.generate(chunk['text'], f"{chunk['type']}.mp3")
            if not audio_path or not os.path.isfile(audio_path):
                raise ValueError(f"Narration generation failed for {chunk['type']}")
            json_path = audio_path.replace('.mp3', '.json')
            
            # Get duration
            audio_duration = 0
            if os.path.exists(audio_path):
                clip = AudioFileClip(audio_path)
                audio_duration = clip.duration
                clip.close()

            if audio_duration <= 0.1:
                raise ValueError(f"Empty narration for {chunk['type']}")

            # Load word timings
            timing_data = []
            if os.path.exists(json_path):
                with open(json_path, 'r', encoding='utf-8') as f:
                    try:
                        timing_data = json.load(f)
                        # Ensure timings are relative to this segment
                        for t in timing_data:
                            # EdgeTTS outputs absolute time within the generated chunk!
                            # Since we play the chunk in a <Sequence> via Remotion, `start` is relative to Sequence.
                            pass
                    except:
                        logger.warning(f"Failed to parse timing JSON for {chunk['type']}")
            
            # Prepare Visual Media List
            media_files = []
            if chunk["is_title"]:
                media_files = ([self._copy_to_public(p) for p in visual_assets.get("opening_media", [])]
                               if visual_assets.get("source_first") else
                               [remotion_props["title_card"]] if remotion_props["title_card"] else [])
            elif chunk["type"] == "outro":
                # Use custom outro image if provided, otherwise reuse title card
                if visual_assets.get("source_first"):
                    media_files = [self._copy_to_public(p) for p in visual_assets.get("outro_media", [])]
                elif visual_assets.get("outro_image"):
                    media_files = [self._copy_to_public(visual_assets.get("outro_image"))]
                else:
                    media_files = [remotion_props["title_card"]] if remotion_props["title_card"] else []
            else:
                segment_media_pool = visual_assets.get('segment_media', [])
                if segment_media_pool:
                    idx = chunk.get("index", 0)
                    if idx < len(segment_media_pool):
                        pool = segment_media_pool[idx]
                        if not isinstance(pool, list): pool = [pool]
                        media_files = [self._copy_to_public(p) for p in pool if p]
                
            from footybitez.video.short_timeline import is_placeholder_asset
            media_files = [path for path in media_files if path and not is_placeholder_asset(path)]
            if not media_files and chunk.get('index') is not None and not visual_assets.get('source_first'):
                # Older news/match callers use broad visual queries. Recover
                # actual named subjects using the same sourcing as daily Shorts.
                from footybitez.media.real_assets import segment_real_media
                if recovery_sourcer is None:
                    from footybitez.media.media_sourcer import MediaSourcer
                    recovery_sourcer = MediaSourcer(download_dir=os.path.join(self.output_dir,'recovered_media'))
                segment = script_data['segments'][chunk['index']]
                recovered = segment_real_media(recovery_sourcer, segment, script_data, chunk['index'])
                media_files = [self._copy_to_public(path) for path in recovered if path]
            from footybitez.video.short_timeline import plan_visual_beats
            media_subjects = {}
            for filename in media_files:
                try:
                    with open(os.path.join(self.remotion_public,filename+'.json'),encoding='utf-8') as source:
                        media_subjects[filename]=json.load(source)
                except (OSError,ValueError,TypeError):
                    pass
            scenes, timing_data, timing_source = plan_visual_beats(
                chunk["text"], timing_data, audio_duration, media_files, offset=i, media_subjects=media_subjects,
                story_context=" ".join([script_data.get("title", ""), script_data.get("full_text", ""),
                                         *[item.get("text", "") for item in script_data.get("segments", [])]]))
            missing = [scene for scene in scenes if scene['kind']=='unavailable']
            if missing:
                report_path=os.path.join(self.output_dir,'visual-gaps.json')
                with open(report_path,'w',encoding='utf-8') as report:
                    json.dump({'segment':chunk['type'],'missing_scenes':missing},report,indent=2)
                raise MissingVisualError(f"No context-matching visual for {chunk['type']}; refusing unrelated filler. See visual-gaps.json")

            voice_info = {}
            if os.path.isfile(audio_path + ".voice.json"):
                with open(audio_path + ".voice.json", encoding="utf-8") as voice_file:
                    voice_info = json.load(voice_file)
                timing_source = voice_info.get("timing_source", timing_source)
            # Append segment
            remotion_props["segments"].append({
                "type": chunk["type"],
                "text": chunk["text"],
                "start": current_time,
                "duration": audio_duration,
                "media": media_files,
                "timing": timing_data,
                "timing_source": timing_source,
                "voice": voice_info,
                "visual_scenes": scenes,
                "audio_path": self._copy_to_public(audio_path)
            })

            current_time += audio_duration

        from footybitez.content.svg_director import SvgDirector
        svg_report = SvgDirector().enrich([scene for segment in remotion_props['segments'] for scene in segment['visual_scenes']])
        with open(os.path.join(self.output_dir, 'svg-report.json'), 'w', encoding='utf-8') as report:
            json.dump(svg_report, report, indent=2)

        from footybitez.video.short_timeline import visual_coverage, quality_gap
        coverage_report = visual_coverage(remotion_props['segments'])
        with open(os.path.join(self.output_dir, 'visual-coverage.json'), 'w', encoding='utf-8') as coverage:
            json.dump(coverage_report, coverage, indent=2)
        if gap := quality_gap(coverage_report, source_first=visual_assets.get("source_first",False)):
            raise MissingVisualError(gap + ' Try a better-sourced story rather than uploading sparse cards.')
        from footybitez.media.edit_audio import make_edit_sounds, plan_sound_cues
        sounds = make_edit_sounds(os.path.join(self.output_dir,'edit_sounds'))
        remotion_props['edit_sounds'] = {name:self._copy_to_public(path) for name,path in sounds.items()}
        remotion_props['sound_cues'] = plan_sound_cues(remotion_props['segments'])

        # 4. Save props.json
        props_path = os.path.join(self.remotion_dir, "props.json")
        with open(props_path, 'w', encoding='utf-8') as f:
            json.dump(remotion_props, f, indent=2)
            
        import shutil as _shutil
        _shutil.copy2(props_path, os.path.join(self.output_dir, "render-props.json"))
        with open(os.path.join(self.output_dir, "visual-plan.json"), "w", encoding="utf-8") as plan:
            json.dump({"segments": [{key: segment[key] for key in ("type", "duration", "timing_source", "visual_scenes")} for segment in remotion_props["segments"]]}, plan, indent=2)
        with open(os.path.join(self.output_dir, "narration-report.json"), "w", encoding="utf-8") as voice_report:
            json.dump([{ "segment":segment["type"], **segment["voice"], "timing_source":segment["timing_source"] } for segment in remotion_props["segments"]], voice_report, indent=2)
        logger.info(f"Saved properties to {props_path}")

        # 5. Render Video via Remotion CLI
        # Use relative path for output to avoid absolute path quirks in CI/containers
        output_rel_path = os.path.join("..", self.output_dir, "final_short.mp4")
        output_abs_path = os.path.abspath(os.path.join(self.output_dir, "final_short.mp4"))
        
        # Execute remotion process
        cmd = [
            "npx", "remotion", "render", 
            "src/index.ts", "Main", 
            output_rel_path, 
            "--props=props.json"
        ]
        
        # On POSIX (Linux), shell=True requires the command to be a single string
        import platform
        if platform.system() != "Windows":
             import shlex
             cmd_str = shlex.join(cmd)
             logger.info(f"Linux/Mac detected. Using shlex joined command.")
        else:
             # On Windows, joins with spaces
             cmd_str = " ".join(cmd)

        try:
            logger.info(f"Environment: {platform.platform()} | CWD: {os.getcwd()}")
            logger.info(f"Target Render Directory: {os.path.abspath(self.remotion_dir)}")
            logger.info(f"Executing Rendering Command: {cmd_str}")

            # Capture output for debugging in CI
            process = subprocess.run(
                cmd_str, 
                cwd=self.remotion_dir, 
                check=True, 
                shell=True,
                capture_output=True,
                text=True
            )
            
            with open(os.path.join(self.output_dir, "remotion-render.log"), "w", encoding="utf-8") as render_log:
                render_log.write(process.stdout or "")
                render_log.write(process.stderr or "")
            if process.stdout:
                logger.info("Remotion render summary (full output in remotion-render.log):\n%s", "\n".join(process.stdout.splitlines()[-15:]))
            if process.stderr:
                logger.warning(f"Remotion Render Warnings/Errors: {process.stderr}")
                
            logger.info("Remotion rendering completed successfully.")
            
            # Post-render check
            if os.path.exists(output_abs_path):
                logger.info(f"Verified: Output file exists at {output_abs_path}")
            else:
                raise ValueError(f"Output file missing: {output_abs_path}")
                
            from footybitez.video.preflight import inspect_video
            report = inspect_video(output_abs_path)
            from footybitez.media.attribution import credit_text
            displayed = set(scene['src'] for segment in remotion_props['segments']
                            for scene in segment['visual_scenes'] if scene['kind']=='media' and scene.get('src'))
            credits = []
            for src in sorted(displayed):
                try:
                    with open(os.path.join(self.remotion_public, src+'.json'),encoding='utf-8') as source:
                        credit=credit_text(json.load(source))
                    if credit:
                        credits.append(credit)
                except (OSError,ValueError,TypeError):
                    pass
            with open(output_abs_path+'.visual-credits.txt','w',encoding='utf-8') as output:
                output.write('\n'.join(dict.fromkeys(credits)))

            from footybitez.video.visual_review import try_review_render
            try_review_render(output_abs_path, os.path.join(self.output_dir,'visual-review'),remotion_props,report['duration_seconds'])
            with open(output_abs_path + ".quality.json", "w", encoding="utf-8") as f:
                json.dump({"script": script_data, "media": visual_assets, "render": report}, f, indent=2)
            return output_abs_path
        except subprocess.CalledProcessError as e:
            logger.error(f"Remotion Render Failed (Code {e.returncode})")
            logger.error(f"RENDER STDOUT: {e.stdout}")
            logger.error(f"RENDER STDERR: {e.stderr}")
            raise Exception(f"Remotion failed to render video: {e.stderr}")
