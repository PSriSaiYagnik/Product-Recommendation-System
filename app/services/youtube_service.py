import re
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi


def extract_video_id(*, youtube_url: str) -> str:
    parsed = urlparse(youtube_url)

    if parsed.hostname in {"youtu.be"}:
        return parsed.path.strip("/")

    if parsed.hostname and "youtube.com" in parsed.hostname:
        query_data = parse_qs(parsed.query)
        if "v" in query_data and query_data["v"]:
            return query_data["v"][0]
        match = re.search(r"/shorts/([^/?]+)", parsed.path)
        if match:
            return match.group(1)

    raise ValueError("Unable to extract a valid YouTube video id from URL.")


def get_captions_transcript(*, video_id: str) -> str:
    transcript_items = YouTubeTranscriptApi.get_transcript(video_id)
    transcript_text = " ".join(item.get("text", "") for item in transcript_items)
    return transcript_text.strip()
