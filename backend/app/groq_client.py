"""
Thin wrapper around the Groq SDK for: chat completions (streaming), vision
completions (image understanding), and Whisper transcription.

NOTE: model names are read from .env / config.py — verify current
availability at https://console.groq.com/docs/models since Groq periodically
retires/renames models.
"""
from groq import Groq
from .config import settings
from typing import List, Dict, AsyncGenerator, Optional
import base64
import asyncio

_client: Optional[Groq] = None


def get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.groq_api_key)
    return _client


def chat_completion(messages: List[Dict], model: Optional[str] = None, temperature: float = 0.2) -> str:
    client = get_client()
    resp = client.chat.completions.create(
        model=model or settings.groq_chat_model,
        messages=messages,
        temperature=temperature,
    )
    return resp.choices[0].message.content


async def chat_completion_stream(messages: List[Dict], model: Optional[str] = None, temperature: float = 0.2) -> AsyncGenerator[str, None]:
    """Wraps the (blocking) Groq streaming SDK call in a thread so FastAPI can
    stream chunks back over SSE without blocking the event loop."""
    client = get_client()

    def _run():
        return client.chat.completions.create(
            model=model or settings.groq_chat_model,
            messages=messages,
            temperature=temperature,
            stream=True,
        )

    loop = asyncio.get_event_loop()
    stream = await loop.run_in_executor(None, _run)
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def describe_image(image_path: str, prompt: str = "Describe this image in detail, including any visible text.") -> str:
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    client = get_client()
    resp = client.chat.completions.create(
        model=settings.groq_vision_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content


def transcribe_audio(file_path: str) -> dict:
    """Returns Groq Whisper verbose_json response (has 'segments' with timestamps)."""
    client = get_client()
    with open(file_path, "rb") as f:
        resp = client.audio.transcriptions.create(
            file=(file_path, f.read()),
            model=settings.groq_whisper_model,
            response_format="verbose_json",
        )
    # groq SDK returns a pydantic-like object; normalize to dict
    if hasattr(resp, "model_dump"):
        return resp.model_dump()
    return dict(resp)
