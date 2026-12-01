from dotenv import load_dotenv
import os
import certifi

load_dotenv()

os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()

import json
import uuid
import hashlib
import tempfile
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk, ToolMessage

from agent import get_agent
from database import (
    init_db,
    save_chat_message,
    get_chat_history,
    create_or_update_conversation,
    list_conversations,
    delete_conversation)

from rag import add_document_to_rag
from voice import transcribe_audio



app = FastAPI()

templates = Jinja2Templates(directory="templates")

Path("uploads").mkdir(exist_ok=True)
Path("data").mkdir(exist_ok=True)


init_db()



@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={}
    )



@app.get("/conversations")
async def conversations():
    items = list_conversations()

    return {
        "conversations": [
            {
                "thread_id": item.thread_id,
                "title": item.title,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat()
            }
            for item in items
        ]
    }

@app.delete("/conversations/{thread_id}")
async def delete_conversation_route(thread_id: str):
    deleted = delete_conversation(thread_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return {
        "success": True,
        "message": "Conversation deleted successfully."
    }



@app.get("/history/{thread_id}")
async def history(thread_id: str):
    messages = get_chat_history(thread_id)

    return {
        "messages": [
            {
                "role": msg.role,
                "content": msg.content
            }
            for msg in messages
        ]
    }



@app.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    thread_id: str = Form(...)
):
    try:
        allowed_extensions = [".pdf", ".docx", ".txt", ".md", ".py", ".csv", ".xlsx", ".xls"]

        filename = Path(file.filename or "uploaded_file").name
        suffix = Path(filename).suffix.lower()

        if suffix not in allowed_extensions:
            return JSONResponse(
                {
                    "success": False,
                    "message": "Unsupported file type. Upload PDF, DOCX, TXT, MD, PY, CSV, XLSX, or XLS."
                },
                status_code=400
            )

        file_id = str(uuid.uuid4())
        safe_filename = filename.replace(" ", "_")
        thread_folder = hashlib.sha256(thread_id.encode("utf-8")).hexdigest()[:20]
        upload_dir = Path("uploads") / thread_folder
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = upload_dir / f"{file_id}_{safe_filename}"

        content = await file.read()
        if len(content) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File is larger than 25 MB.")
        with open(file_path, "wb") as f:
            f.write(content)

        create_or_update_conversation(thread_id, "Uploaded document")

        result = add_document_to_rag(
            file_path=str(file_path),
            thread_id=thread_id
        )

        return JSONResponse({
            "success": True,
            "message": f"Uploaded {result['filename']} and created {result['chunks']} chunks."
        })

    except HTTPException:
        raise
    except Exception as e:
        return JSONResponse(
            {
                "success": False,
                "message": str(e)
            },
            status_code=500
        )

@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    if suffix.lower() not in {".webm", ".wav", ".mp3", ".m4a", ".mp4", ".ogg", ".flac", ".mpeg"}:
        raise HTTPException(status_code=400, detail="Unsupported audio format.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio is larger than 25 MB.")
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp.write(content)
            temp_path = temp.name
        text = transcribe_audio(temp_path)
        return {"text": text}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


def sse_data(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"




def should_stream_chunk(chunk, metadata) -> bool:
    metadata = metadata or {}
    node_name = str(metadata.get("langgraph_node", "")).lower()
    if "tool" in node_name or isinstance(chunk, ToolMessage):
        return False
    if not isinstance(chunk, (AIMessage, AIMessageChunk)):
        return False
    if getattr(chunk, "tool_calls", None) or getattr(chunk, "invalid_tool_calls", None):
        return False
    if getattr(chunk, "tool_call_chunks", None):
        return False
    return True


TOOL_LABELS = {
    "calculator": "Calculator",
    "search_uploaded_documents": "Document Search",
    "remember_this": "Memory Save",
    "recall_memory": "Memory Recall",
    "analyze_uploaded_data": "Data Analysis",
    "tavily_search": "Web Search",
}


def _tool_label(name: str) -> str:
    return TOOL_LABELS.get(name, name.replace("_", " ").title())


def extract_text_from_chunk(chunk) -> str:
    content = getattr(chunk, "content", "")

    if not content:
        return ""

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts = []

        for item in content:
            if isinstance(item, str):
                text_parts.append(item)

            elif isinstance(item, dict):
                if item.get("type") == "text" and isinstance(item.get("text"), str):
                    text_parts.append(item["text"])
                elif isinstance(item.get("text"), str):
                    text_parts.append(item["text"])
                elif isinstance(item.get("content"), str):
                    text_parts.append(item["content"])

        return "".join(text_parts)

    return ""


@app.post("/chat/stream")
async def chat_stream(request: Request):
    try:
        data = await request.json()
    except Exception:
        return JSONResponse(
            {"error": "Invalid JSON body."},
            status_code=400
        )

    user_message = data.get("message", "")
    thread_id = data.get("thread_id", "default")
    selected_model = data.get("model", "gemini-3.5-flash")

    if not user_message.strip():
        return JSONResponse(
            {"error": "Message is required."},
            status_code=400
        )

    agent = get_agent(selected_model)

    create_or_update_conversation(thread_id, user_message)
    save_chat_message(thread_id, "user", user_message)


    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    def event_generator():
        final_answer = ""

        try:
            inputs = {
                "messages": [
                    HumanMessage(content=user_message)
                ]
            }

            for mode, payload in agent.stream(
                inputs,
                config=config,
                stream_mode=["messages", "updates"]
            ):
                if mode == "messages":
                    chunk, metadata = payload
                    if not should_stream_chunk(chunk, metadata):
                        continue
                    token = extract_text_from_chunk(chunk)
                    if token:
                        final_answer += token
                        yield sse_data({"token": token})

                elif mode == "updates" and isinstance(payload, dict):
                    for node_name, update in payload.items():
                        messages = update.get("messages", []) if isinstance(update, dict) else []
                        if not isinstance(messages, list):
                            continue
                        if node_name == "chatbot":
                            for message in messages:
                                for call in getattr(message, "tool_calls", []) or []:
                                    name = call.get("name", "tool")
                                    yield sse_data({
                                        "tool_start": True,
                                        "tool": name,
                                        "label": _tool_label(name),
                                        "tool_call_id": call.get("id", "")
                                    })
                        elif node_name == "tools":
                            for message in messages:
                                if isinstance(message, ToolMessage):
                                    name = getattr(message, "name", None) or "tool"
                                    yield sse_data({
                                        "tool_end": True,
                                        "tool": name,
                                        "label": _tool_label(name),
                                        "tool_call_id": getattr(message, "tool_call_id", "")
                                    })

            if final_answer.strip():
                save_chat_message(thread_id, "assistant", final_answer)

            yield sse_data({"done": True})

        except Exception as e:
            yield sse_data({"error": str(e)})
            yield sse_data({"done": True})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )




if __name__ == "__main__":
   
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8080,
        reload=True
    )