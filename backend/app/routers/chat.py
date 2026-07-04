"""
/chat endpoint — streams the RAG-grounded answer back over SSE, and persists
both the user message and the final assistant message (with cited sources)
into the `messages` collection for durable, reload-proof chat memory.
"""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
import json

from ..models import ChatMessageIn
from ..memory import add_message
from ..rag import answer_question_stream

router = APIRouter(tags=["chat"])


@router.post("/chat")
async def chat_endpoint(body: ChatMessageIn):
    await add_message(body.chat_id, "user", body.message)

    async def event_stream():
        cited_sources = []
        full_response = ""
        async for event in answer_question_stream(body.chat_id, body.message):
            if event["type"] == "token":
                full_response += event["content"]
                yield f"data: {json.dumps({'type': 'token', 'content': event['content']})}\n\n"
            elif event["type"] == "done":
                cited_sources = event["cited_sources"]
                full_response = event.get("full_response", full_response)

        await add_message(body.chat_id, "assistant", full_response, cited_sources)
        yield f"data: {json.dumps({'type': 'done', 'cited_sources': cited_sources})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
