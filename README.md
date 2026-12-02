# Elhadad_GPT

Elhadad_GPT is a fully integrated Agentic AI application engineered to go beyond traditional chatbots. It features a tool-orchestrated architecture built with LangGraph, enabling autonomous task routing, contextual reasoning, and interaction with multiple specialized capabilities.

The system brings together Retrieval-Augmented Generation (RAG), conversation-aware memory, real-time web research, structured data analysis, and speech recognition in one unified platform. It also implements persistent agent state, conversation isolation, vector-based retrieval, streaming responses, and containerized deployment with an automated CI/CD pipeline on AWS.

More than a conversational interface, Elhadad_GPT is an end-to-end implementation of an extensible AI application — from agent orchestration and data pipelines to backend services, interactive UI, and cloud infrastructure.
---

## Table of contents

1. [Features](#features)
2. [Architecture](#architecture)
3. [Project structure](#project-structure)
4. [Tech stack](#tech-stack)
5. [Quick start (local)](#quick-start-local)
6. [Environment variables](#environment-variables)
7. [API reference](#api-reference)
8. [How the agent works](#how-the-agent-works)
9. [Data & persistence](#data--persistence)
10. [Docker](#docker)
11. [Deploy to AWS (CI/CD)](#deploy-to-aws-cicd)
12. [Troubleshooting](#troubleshooting)
13. [Security notes](#security-notes)
14. [License](#license)

---

## Features

| Feature | Details |
|---|---|
| Single LangGraph agent | One agent + 6 tools (not a multi-agent system) |
| Streaming | Token-by-token answers over Server-Sent Events, plus live "tool started / tool finished" events |
| RAG | PDF, DOCX, TXT, MD, PY, CSV, XLSX, XLS. PDF chunks keep their 1-based page number |
| Web search | Tavily (`search_depth="advanced"`, 5 results) for anything time-sensitive |
| Long-term memory | `remember_this` / `recall_memory` stored in SQLite |
| Data analysis | pandas: overview, preview, missing values, stats, filter, group-by, quick Mermaid charts |
| Calculator | Safe AST-based evaluator (no `eval`) |
| Voice | Browser records audio, Faster-Whisper transcribes it on the server |
| UI | Arabic/English toggle, RTL support, Markdown tables/code, Mermaid diagrams, chat history sidebar |
| Models | `gemini-3.5-flash`, `gemini-3.8-flash`, `gemini-3.5-flash-lite` (selectable from the UI) |

## Architecture

```text
Browser (templates/index.html)
   │  POST /chat/stream  (SSE)      POST /upload      POST /transcribe
   ▼
FastAPI  (app.py)
   ├── agent.py  ──►  LangGraph:  START → chatbot ⇄ tools → END
   │                      │              └── tools.py
   │                      │                    ├── calculator
   │                      │                    ├── search_uploaded_documents ─► rag.py ─► ChromaDB
   │                      │                    ├── remember_this / recall_memory ─► database.py ─► SQLite
   │                      │                    ├── analyze_uploaded_data ─► data_analysis.py ─► pandas
   │                      │                    └── tavily_search ─► Tavily API
   │                      └── Gemini (langchain-google-genai)
   ├── database.py ──► data/chatbot_memory.db        (conversations, messages, memories)
   ├── agent.py    ──► data/langgraph_checkpoints.sqlite (agent state per thread)
   ├── rag.py      ──► chroma_db/                    (vector store)
   └── voice.py    ──► Faster-Whisper (local model)
```

**Request flow for one chat message**

1. The browser sends `{message, thread_id, model}` to `POST /chat/stream`.
2. `app.py` saves the user message, then streams `agent.stream(...)`.
3. The `chatbot` node calls Gemini with the system prompt + history.
4. If Gemini asks for a tool, the `tools` node runs it and the result goes back to `chatbot` (loop).
5. When Gemini answers without a tool call, tokens are streamed to the browser and the final answer is saved.

## Project structure

```text
Elhadad_Gpt/
├── app.py                 # FastAPI app: routes, SSE streaming, upload, transcribe
├── agent.py               # LangGraph agent, system prompt, model selection, checkpointer
├── tools.py               # The 6 tools exposed to the agent
├── rag.py                 # Load → split → embed → store → retrieve documents
├── data_analysis.py       # analyze_uploaded_data tool (pandas, bounded and safe)
├── database.py            # SQLAlchemy models + CRUD (conversations, messages, memory)
├── voice.py               # Faster-Whisper speech-to-text
├── test.py                # Small script to test the agent from the terminal
├── templates/index.html   # Whole frontend (HTML + CSS + JS in one file)
├── requirements.txt       # Pinned Python dependencies
├── Dockerfile             # Container image definition
├── .dockerignore          # Files excluded from the Docker build context
├── .env.example           # Template for environment variables
├── .github/workflows/cicd.yaml   # GitHub Actions: build → ECR → deploy to EC2
├── uploads/               # Uploaded files (one sub-folder per conversation)  [runtime]
├── data/                  # SQLite databases                                   [runtime]
└── chroma_db/             # Vector store                                       [runtime]
```

## Tech stack

- **Backend:** Python 3.11, FastAPI, Uvicorn, Jinja2
- **Agent:** LangChain, LangGraph, `langgraph-checkpoint-sqlite`
- **LLM & embeddings:** Google Gemini (`langchain-google-genai`, `gemini-embedding-001`)
- **Vector DB:** ChromaDB (`langchain-chroma`)
- **Search:** Tavily (`langchain-tavily`)
- **Data:** pandas, openpyxl, xlrd, pypdf, docx2txt, SQLAlchemy
- **Speech:** faster-whisper (+ ffmpeg in Docker)
- **Frontend:** vanilla JS, `marked`, `DOMPurify`, `mermaid` (CDN)
- **DevOps:** Docker, GitHub Actions, Amazon ECR, Amazon EC2

## Quick start (local)

```bash
# 1. Clone
git clone https://github.com/abdullah-elhadad/Elhadad_Gpt.git
cd Elhadad_Gpt

# 2. Virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Dependencies
pip install -r requirements.txt

# 4. Environment
cp .env.example .env             # then fill in your keys

# 5. Run
python app.py
```

Open <http://localhost:8080>.

Quick agent test without the UI:

```bash
python test.py
```

## Environment variables

Create a `.env` file (never commit it):

```env
GOOGLE_API_KEY=your_google_api_key
GOOGLE_MODEL=gemini-3.5-flash
TAVILY_API_KEY=your_tavily_api_key

LANGSMITH_TRACING=false
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=elhadadgpt

# Optional (voice)
WHISPER_MODEL=small
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
```

| Variable | Required | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | yes | Gemini chat + embeddings |
| `GOOGLE_MODEL` | no | Default model. Must be one of the allowed models in `agent.py`, otherwise a fallback is used |
| `TAVILY_API_KEY` | yes (for web search) | Tavily search |
| `LANGSMITH_*` | no | Tracing/observability |
| `WHISPER_MODEL` | no | `tiny`, `base`, `small`, `medium`… (default `small`) |
| `WHISPER_DEVICE` | no | `cpu` (default) or `cuda` |
| `WHISPER_COMPUTE_TYPE` | no | `int8` on CPU, `float16` on GPU |

The Whisper model is downloaded on first use and cached in `HF_HOME` (`/app/model_cache` in Docker).

## API reference

| Method | Path | Body / params | Returns |
|---|---|---|---|
| GET | `/` | — | The chat page (`index.html`) |
| GET | `/conversations` | — | List of conversations (newest first) |
| DELETE | `/conversations/{thread_id}` | — | Deletes the conversation, its messages and its memories |
| GET | `/history/{thread_id}` | — | Saved messages of a conversation |
| POST | `/upload` | form-data: `file`, `thread_id` | Saves the file (max 25 MB) and indexes it into Chroma |
| POST | `/transcribe` | form-data: `file` (audio) | `{ "text": "..." }` |
| POST | `/chat/stream` | JSON: `message`, `thread_id`, `model` | SSE stream |

**SSE events** (each line is `data: {json}`):

```json
{"token": "Hello"}
{"tool_start": true, "tool": "tavily_search", "label": "Web Search", "tool_call_id": "..."}
{"tool_end": true,   "tool": "tavily_search", "label": "Web Search", "tool_call_id": "..."}
{"error": "..."}
{"done": true}
```

## How the agent works

`agent.py` builds a small LangGraph:

```text
START ──► chatbot ──(tool call?)──► tools ──► chatbot ──► … ──► END
```

- **chatbot** prepends `SYSTEM_PROMPT` to the conversation and calls Gemini (temperature 0.3, tools bound).
- **tools** is LangGraph's `ToolNode`; it executes whichever tool Gemini requested.
- `tools_condition` decides: tool call → `tools`, otherwise → end.
- A `SqliteSaver` checkpointer stores the state under `thread_id`, so each conversation keeps its own context.
- One compiled agent is cached per model in `_AGENT_CACHE`.

### Tools

| Tool | When the agent uses it |
|---|---|
| `calculator` | Math. Only digits and `+ - * / % ( )`; max 100 chars |
| `search_uploaded_documents` | Questions about uploaded files (RAG) |
| `remember_this` | "Remember that…" |
| `recall_memory` | Questions about saved facts/preferences |
| `analyze_uploaded_data` | Questions about an uploaded CSV/Excel file |
| `tavily_search` | Latest news / current information |

### RAG pipeline

```text
upload → save to uploads/<hash(thread_id)>/ → extract text (per page for PDF)
       → RecursiveCharacterTextSplitter (900 chars, 150 overlap)
       → Gemini embeddings → Chroma (metadata: thread_id, source, page)
question → similarity_search(k=4, filter thread_id) → "[Source i: file, page n] chunk"
```

## Data & persistence

| Path | Content | Created by |
|---|---|---|
| `data/chatbot_memory.db` | `conversations`, `chat_messages`, `long_term_memory` | `database.py` |
| `data/langgraph_checkpoints.sqlite` | Agent state per thread | `agent.py` |
| `chroma_db/` | Document vectors | `rag.py` |
| `uploads/<folder>/` | Raw uploaded files | `app.py` |
| `model_cache/` | Whisper model files | `voice.py` (via `HF_HOME`) |

These folders are excluded from Git and from the Docker image. In production they are mounted as Docker volumes so they survive redeployments.

## Docker

```bash
# Build
docker build -t elhadad-gpt .

# Run locally (reads secrets from your .env)
docker run -d \
  --name elhadad-gpt \
  --restart always \
  -p 8080:8080 \
  --env-file .env \
  elhadad-gpt
```

Open <http://localhost:8080>.

To keep data between runs, add volumes:

```bash
-v "$(pwd)/data:/app/data" \
-v "$(pwd)/uploads:/app/uploads" \
-v "$(pwd)/chroma_db:/app/chroma_db" \
-v "$(pwd)/model_cache:/app/model_cache"
```

## Deploy to AWS (CI/CD)

Pipeline: **GitHub push → GitHub Actions (build image) → Amazon ECR (store image) → EC2 self-hosted runner (pull + run).**

### One-time setup

1. **IAM user** with `AmazonEC2ContainerRegistryFullAccess` (and `AmazonEC2FullAccess` if the tutorial requires it; use a tighter custom policy in production). Create an **access key** for it.
2. **ECR repository** (e.g. `elhadad-gpt`). Save only the *name* as `ECR_REPO`, not the full URI.
3. **EC2 instance**: Ubuntu, at least 4 GB RAM and 20+ GB disk recommended (ChromaDB, Whisper and the image are heavy). Security group inbound: `22` (SSH, your IP only) and `8080` (app).
4. **Install Docker on EC2**:
   ```bash
   sudo apt-get update -y && sudo apt-get upgrade -y
   curl -fsSL https://get.docker.com -o get-docker.sh && sudo sh get-docker.sh
   sudo usermod -aG docker ubuntu && newgrp docker
   docker --version
   ```
5. **Self-hosted runner**: GitHub repo → *Settings → Actions → Runners → New self-hosted runner* → Linux → run the shown commands on EC2, then:
   ```bash
   sudo ./svc.sh install && sudo ./svc.sh start   # keeps the runner alive after you disconnect
   ```
6. **GitHub Secrets** (*Settings → Secrets and variables → Actions*):

   | Secret | Example |
   |---|---|
   | `AWS_ACCESS_KEY_ID` | from the IAM access key |
   | `AWS_SECRET_ACCESS_KEY` | from the IAM access key |
   | `AWS_DEFAULT_REGION` | `us-east-1` |
   | `ECR_REPO` | `elhadad-gpt` |
   | `GOOGLE_API_KEY` | your key |
   | `GOOGLE_MODEL` | `gemini-3.5-flash` |
   | `TAVILY_API_KEY` | your key |
   | `LANGSMITH_TRACING` | `false` |
   | `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` |
   | `LANGSMITH_API_KEY` | your key |
   | `LANGSMITH_PROJECT` | `elhadadgpt` |

### Every deployment

Just push to `main` (or run the workflow manually from the *Actions* tab).

`.github/workflows/cicd.yaml` runs two jobs:

| Job | Runs on | Steps |
|---|---|---|
| `Continuous-Integration` | GitHub-hosted `ubuntu-latest` | checkout → AWS login → ECR login → `docker build` → `docker push` (tag = commit SHA) |
| `Continuous-Deployment` | your EC2 (`self-hosted`) | AWS login → ECR login → `docker pull` → create `/opt/elhadad-gpt/*` folders → stop & remove old container → `docker run` with volumes and secrets → `docker image prune` |

App URL: `http://<EC2-public-IP>:8080`

## Troubleshooting

| Problem | Likely cause / fix |
|---|---|
| Workflow job "Continuous-Deployment" stays *Queued* | The self-hosted runner on EC2 is offline. Check `sudo ./svc.sh status` |
| `permission denied` on `docker` in EC2 | User not in the `docker` group. Run `sudo usermod -aG docker ubuntu`, then log out/in |
| `no basic auth credentials` on pull | ECR login failed — check AWS secrets and region |
| `RepositoryNotFoundException` | `ECR_REPO` is wrong (use the name only) or the repo is in a different region |
| Page doesn't open from the browser | Security group is missing inbound TCP `8080` |
| Container exits right away | `docker logs elhadad-gpt` — usually a missing API key |
| Build/run is killed (out of memory) | Instance too small; use ≥ 4 GB RAM |
| Disk full | `docker system df`, then `docker image prune -a` |
| Web search not working | `TAVILY_API_KEY` missing |
| Model name ignored | It must be in `ALLOWED_MODELS` in `agent.py` |

Useful commands on EC2:

```bash
docker ps                      # running containers
docker logs -f elhadad-gpt     # live logs
docker restart elhadad-gpt
df -h && free -h               # disk and memory
```

## Security notes

- Never commit `.env`, API keys or AWS keys. They live in `.env` locally and in GitHub Secrets in production.
- The app has **no login**: anyone who has the URL can use it (and spend your API quota). For public use, add authentication or restrict the security group to your IP.
- Open port `22` only for your own IP.
- Prefer a restricted IAM policy (ECR push/pull only) over the `FullAccess` policies.
- Port `8080` is plain HTTP. Put the app behind a reverse proxy with HTTPS for real usage.

## License

See [LICENSE](LICENSE).
