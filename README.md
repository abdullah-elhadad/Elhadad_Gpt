# Elhadad_GPT

A single-agent conversational assistant built with FastAPI, LangGraph, Gemini, RAG, Tavily Search, memory, and optional data-analysis and speech-to-text tools.

## Run locally

1. Use your existing Python environment if it already contains the project dependencies.
2. Install any missing packages from `requirements.txt` after checking the current environment.
3. Create a `.env` file based on `.env.example`.
4. Run:

```bash
python app.py
```

Open `http://localhost:8080`.

## Environment variables

```env
GOOGLE_API_KEY=your_google_api_key
GOOGLE_MODEL=gemini-2.5-flash
TAVILY_API_KEY=your_tavily_api_key
LANGSMITH_TRACING=false
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=Elhadad_GPT
WHISPER_MODEL=small
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
```

Whisper downloads its model on first use. CPU inference is configured by default; CUDA can be selected with `WHISPER_DEVICE=cuda` when the compatible runtime is installed.

## Features

- Single LangGraph agent with tools (not a multi-agent system).
- Streaming assistant responses and actual LangGraph tool start/end events.
- RAG for PDF, DOCX, TXT, Markdown, Python, CSV, and Excel files; PDF chunks retain 1-based page numbers.
- CSV/Excel analysis with pandas (overview, preview, missing values, descriptive statistics, and basic group-by).
- Speech-to-text through Faster-Whisper; the browser records audio and Python transcribes it.
- Arabic/English text direction and Markdown tables/code/ Mermaid diagrams.

## Notes

- URL Reader is intentionally not included in this version.
- The first PDF upload after this update stores page metadata; older Chroma records remain searchable but do not gain page numbers retroactively.
- Markdown and Mermaid rendering use browser-side CDN libraries, so those enhanced renderers require an internet connection.
- Uploaded files are scoped to a conversation folder under `uploads/`.
- The update ZIP excludes `.env`, local databases, Chroma data, and uploaded files. Keep those folders from your original project to preserve your conversations, checkpoints, and document index.
