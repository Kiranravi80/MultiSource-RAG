"""
Audio (MP3/WAV/M4A) and video (MP4/MOV) ingestion.

Audio: transcribed directly via Groq Whisper (whisper-large-v3), producing
timestamped segments used both for chunking and for citation ("00:03:21").

Video: audio track extracted (moviepy/ffmpeg) then transcribed the same way;
optionally samples key frames and runs them through the vision model for
extra visual context, which is merged into the same chunked knowledge base.
"""
from typing import List, Dict
import tempfile, os

from ..groq_client import transcribe_audio, describe_image


def _fmt_ts(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def transcribe_audio_file(content: bytes, filename: str) -> List[Dict]:
    suffix = os.path.splitext(filename)[1] or ".mp3"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        result = transcribe_audio(tmp_path)
    finally:
        os.unlink(tmp_path)

    segments = result.get("segments") or []
    chunks = []
    if segments:
        # group ~5 segments per chunk (~30-60s of speech) for reasonable chunk size
        group_size = 5
        for i in range(0, len(segments), group_size):
            group = segments[i : i + group_size]
            text = " ".join(seg.get("text", "").strip() for seg in group)
            start_ts = _fmt_ts(group[0].get("start", 0))
            end_ts = _fmt_ts(group[-1].get("end", 0))
            chunks.append({"text": text, "metadata": {"timestamp": f"{start_ts}-{end_ts}"}})
    else:
        text = result.get("text", "")
        if text:
            chunks.append({"text": text, "metadata": {"timestamp": "00:00:00"}})
    return chunks


def extract_audio_from_video(content: bytes, filename: str) -> bytes:
    from moviepy.editor import VideoFileClip

    suffix = os.path.splitext(filename)[1] or ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as vid_tmp:
        vid_tmp.write(content)
        vid_path = vid_tmp.name

    audio_path = vid_path + ".wav"
    try:
        clip = VideoFileClip(vid_path)
        clip.audio.write_audiofile(audio_path, logger=None)
        clip.close()
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
    finally:
        os.unlink(vid_path)
        if os.path.exists(audio_path):
            os.unlink(audio_path)
    return audio_bytes


def sample_video_frames_descriptions(content: bytes, filename: str, num_frames: int = 3) -> List[Dict]:
    """Samples a few evenly-spaced frames and describes them via the vision model,
    tagged with their timestamp for citation. Best-effort — failures are swallowed
    (video ingestion still succeeds via audio transcript alone)."""
    from moviepy.editor import VideoFileClip
    import tempfile as _tf

    suffix = os.path.splitext(filename)[1] or ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as vid_tmp:
        vid_tmp.write(content)
        vid_path = vid_tmp.name

    results = []
    try:
        clip = VideoFileClip(vid_path)
        duration = clip.duration or 0
        if duration <= 0:
            return []
        timestamps = [duration * (i + 1) / (num_frames + 1) for i in range(num_frames)]
        for ts in timestamps:
            frame_path = vid_path + f"_{int(ts)}.jpg"
            clip.save_frame(frame_path, t=ts)
            try:
                desc = describe_image(frame_path, "Describe what is visually happening in this video frame.")
                results.append({"text": desc, "metadata": {"timestamp": _fmt_ts(ts), "type": "visual_frame"}})
            except Exception:
                pass
            finally:
                if os.path.exists(frame_path):
                    os.unlink(frame_path)
        clip.close()
    except Exception:
        pass
    finally:
        if os.path.exists(vid_path):
            os.unlink(vid_path)
    return results
