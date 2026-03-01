import os
import tempfile

from openai import OpenAI
from yt_dlp import YoutubeDL

from app.core.config import get_settings
from app.services.youtube_service import extract_video_id, get_captions_transcript


settings = get_settings()
openai_client = OpenAI(api_key=settings.openai_api_key)


def download_audio_file(*, youtube_url: str) -> str:
    temporary_dir = tempfile.mkdtemp(prefix="yt_audio_")
    output_template = os.path.join(temporary_dir, "%(id)s.%(ext)s")
    ydl_options = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "quiet": True,
        "noplaylist": True,
    }

    with YoutubeDL(ydl_options) as ydl:
        extracted_info = ydl.extract_info(youtube_url, download=True)
        # Keep native downloaded format to avoid ffmpeg dependency on client machines.
        if extracted_info and extracted_info.get("requested_downloads"):
            return extracted_info["requested_downloads"][0]["filepath"]
        return ydl.prepare_filename(extracted_info)


def whisper_transcribe(*, audio_file_path: str) -> str:
    with open(audio_file_path, "rb") as audio_file:
        transcription = openai_client.audio.transcriptions.create(
            model=settings.whisper_model,
            file=audio_file,
        )
    return transcription.text.strip()


def get_video_transcript_with_fallback(*, youtube_url: str) -> tuple[str, str, str]:
    video_id = extract_video_id(youtube_url=youtube_url)

    try:
        captions_text = get_captions_transcript(video_id=video_id)
        if captions_text:
            return video_id, captions_text, "captions"
    except Exception:
        pass

    audio_file_path = download_audio_file(youtube_url=youtube_url)
    try:
        whisper_text = whisper_transcribe(audio_file_path=audio_file_path)
    finally:
        if os.path.exists(audio_file_path):
            os.remove(audio_file_path)
    return video_id, whisper_text, "whisper"
