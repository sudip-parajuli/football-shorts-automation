"""Validate an approved render and publish it to FootyBitez on explicit request."""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import re
import subprocess

from footybitez.video.preflight import inspect_video

CHANNEL_ID = 'UCCTAfeAdgGqr8ylE6ve1edw'


def validate(directory, approved_sha):
    if not re.fullmatch(r'[0-9a-fA-F]{64}', approved_sha):
        raise ValueError('Provide the 64-character SHA-256 of the reviewed MP4')
    video = directory / 'short.mp4'
    with video.open('rb') as source:
        actual = hashlib.file_digest(source, 'sha256').hexdigest()
    if not hmac.compare_digest(actual, approved_sha.lower()):
        raise ValueError('The downloaded MP4 differs from the approved review file')
    episode = json.loads((directory / 'episode.json').read_text(encoding='utf-8-sig'))
    if episode.get('channel') != 'FootyBitez':
        raise ValueError('The artifact is not a FootyBitez episode')
    if not episode.get('title') or not episode.get('description'):
        raise ValueError('The review artifact is missing its publication metadata')
    info = inspect_video(video)
    dimensions = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height', '-of', 'csv=p=0', str(video),
    ], text=True).strip()
    if dimensions != '720,1280' or not 0 < info['duration_seconds'] <= 60:
        raise ValueError('The review video must be a 720×1280 Short of 60 seconds or less')
    return video, episode, actual


def publish(video, episode, digest):
    from footybitez.youtube.uploader import YouTubeUploader

    uploader = YouTubeUploader()
    if uploader.youtube is None:
        raise RuntimeError('YouTube OAuth authentication failed')
    channels = uploader.youtube.channels().list(part='id,contentDetails', mine=True).execute()['items']
    if len(channels) != 1 or channels[0]['id'] != CHANNEL_ID:
        raise RuntimeError('The credential does not resolve to the FootyBitez channel')

    marker = f'FootyBitez render: {digest}'
    playlist = channels[0]['contentDetails']['relatedPlaylists']['uploads']
    items = uploader.youtube.playlistItems().list(part='snippet,contentDetails',
                                                 playlistId=playlist, maxResults=50).execute()['items']
    video_id = next((item['contentDetails']['videoId'] for item in items
                     if marker in item['snippet'].get('description', '')), None)
    if not video_id:
        sources = '\n'.join(episode['sources'])
        description = f"{episode['description']}\n\nSources\n{sources}\n\n#Football #Shorts\n\n{marker}"
        if len(description) > 5000:
            raise ValueError('The reviewed video description is too long')
        video_id = uploader.upload_video(str(video), episode['title'], description,
                                         ['Shorts', 'Football', 'Football Rules'])
    if not video_id:
        raise RuntimeError('YouTube did not return a video ID')
    status = uploader.youtube.videos().list(part='status', id=video_id).execute()['items']
    privacy = status[0]['status'].get('privacyStatus') if status else None
    if privacy != 'public':
        raise RuntimeError(f'YouTube video {video_id} has visibility {privacy or "unknown"}')
    return video_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    video, episode, digest = validate(args.artifact, args.sha256)
    print(f"Verified {episode['title']} ({digest})")
    if args.publish:
        video_id = publish(video, episode, digest)
        print(f'https://www.youtube.com/shorts/{video_id}')


if __name__ == '__main__':
    main()
