# CortexAI-Agent — Phase 1

CortexAI-Agent Phase 1 is a streaming web chatbot built with React, FastAPI, and LangChain. It intentionally keeps conversations stateless so that memory, RAG, tools, workflows, authentication, and persistence can be added behind clear boundaries in later phases.

## Project layout

```text
CortexAI-Agent/
├── backend/
│   ├── app/
│   │   ├── api/          # HTTP routes and dependencies
│   │   ├── core/         # configuration and app-wide concerns
│   │   ├── llm/          # model construction and prompts
│   │   ├── schemas/      # request/response contracts
│   │   ├── services/     # use-case orchestration
│   │   └── main.py       # FastAPI application factory
│   ├── .env.example
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/   # reusable chat and UI components
    │   ├── lib/          # API client and utilities
    │   └── types/        # frontend domain types
    ├── .env.example
    └── package.json
```

## Prerequisites

- Python 3.11 or later
- Node.js 20 or later
- An API key and model endpoint compatible with the OpenAI Chat Completions API

## 1. Configure the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`:

```dotenv
LLM_API_KEY=your_api_key
LLM_MODEL=gpt-4.1-mini
# Leave blank for OpenAI. Set this for an OpenAI-compatible provider.
LLM_BASE_URL=
MEMORY_MAX_MESSAGES=20
DATABASE_PATH=data/cortexai.db
UPLOAD_DIR=storage/documents
MAX_UPLOAD_SIZE=26214400
CHUNK_SIZE=1000
CHUNK_OVERLAP=200
CHROMA_PATH=data/chroma
COLLECTION_NAME=documents
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
# Optional; inherits LLM_API_KEY and LLM_BASE_URL when omitted.
EMBEDDING_API_KEY=
EMBEDDING_BASE_URL=
TOP_K=5
SEARCH_TYPE=similarity
MIN_SIMILARITY_SCORE=0.3
ENABLE_RAG=true
ENABLE_LANGGRAPH=true
ENABLE_TOOLS=true
ENABLE_TAVILY=true
ENABLE_DUCKDUCKGO=true
ENABLE_CALCULATOR=true
ENABLE_WIKIPEDIA=true
ENABLE_GITHUB=true
ENABLE_YOUTUBE=true
TAVILY_API_KEY=
GITHUB_TOKEN=
YOUTUBE_API_KEY=
TOOL_TIMEOUT_SECONDS=12
TOOL_MAX_RESULTS=5
TOOL_RESULT_MAX_CHARACTERS=8000
AGENT_MAX_STEPS=4
AGENT_MAX_TOOL_CALLS_PER_STEP=1
AGENT_PLANNER_MODEL=
AGENT_PLANNER_TEMPERATURE=0
AGENT_PLANNER_TIMEOUT_SECONDS=12
AGENT_PLANNER_MAX_RETRIES=0
FRONTEND_ORIGINS=http://localhost:5173
```

## 2. Configure the frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

`frontend/.env` defaults to the local API:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

## 3. Run CortexAI-Agent

In one terminal:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm run dev
```

Open the URL Vite prints, normally `http://localhost:5173`.

## API

### `POST /chat`

```json
{ "message": "Hello" }
```

```json
{
  "response": "Hi! How can I help you?",
  "thread_id": "a625ecc4-69c7-495d-a11c-132b1a3d0ac2"
}
```

### `POST /chat/stream`

Uses the same request body and returns plain UTF-8 text chunks. The frontend consumes this endpoint for a responsive, token-by-token response.
Supply an optional `thread_id` UUID in either request to continue a conversation. If omitted, the API creates one; the streaming endpoint returns it in the `X-Thread-ID` response header.

Set `mode` to `"documents"` to use indexed PDFs:

```json
{
  "message": "What work experience does this resume describe?",
  "thread_id": "a625ecc4-69c7-495d-a11c-132b1a3d0ac2",
  "mode": "documents"
}
```

To limit document chat to specific PDFs, include their IDs from `GET /documents`:

```json
{
  "message": "Summarize this resume.",
  "mode": "documents",
  "document_ids": ["a625ecc4-69c7-495d-a11c-132b1a3d0ac2"]
}
```

When `document_ids` is omitted or empty, CortexAI-Agent searches all completed documents.

Document mode generates a query embedding, retrieves up to `TOP_K` relevant chunks from the existing persistent Chroma collection, and streams a grounded answer. The sources are available in the `X-RAG-Sources` response header for streaming and in the JSON `sources` field for `POST /chat`. When no indexed context meets `MIN_SIMILARITY_SCORE`, CortexAI-Agent responds: `I couldn't find that information in your uploaded documents.`

### Saved chats

- `GET /chats` lists saved conversations, newest first.
- `POST /chats` creates an empty saved chat.
- `GET /chats/{thread_id}` returns a chat and its stored messages.
- `DELETE /chats/{thread_id}` permanently removes a saved chat and its messages.

### Document indexing (Phase 2.1)

- `POST /upload/pdf` accepts one PDF as multipart form-data under the `file` field (maximum 25 MB), saves it locally, loads its pages, splits text, creates embeddings, and stores vectors in persistent Chroma.
- `GET /documents` lists document metadata and indexing status.
- `GET /documents/{id}` returns one document's metadata.
- `GET /documents/{id}/chunks` returns every stored chunk with its order, page, character count, and text for the local chunk viewer.
- `DELETE /documents/{id}` removes the PDF, SQLite metadata, and its Chroma vectors.

Embedding providers are selected through `EMBEDDING_PROVIDER`. `openai` supports an OpenAI-compatible embeddings endpoint through `EMBEDDING_BASE_URL`. `huggingface_api` uses the Hugging Face Inference client with the `hf-inference` provider; configure its token in `EMBEDDING_API_KEY` and leave `EMBEDDING_BASE_URL` blank. Add future provider adapters in `backend/app/rag/embeddings.py` without modifying the ingestion flow.

`SEARCH_TYPE` is currently limited to `similarity`. `TOP_K` controls the number of retrieved chunks (default 5), `MIN_SIMILARITY_SCORE` filters weak matches, and `ENABLE_RAG=false` disables document mode without changing normal chat.

## LangGraph orchestration (Phase 3)

Phase 3 moves backend chat orchestration to dependency-injected LangGraph `StateGraph` nodes without changing the frontend or existing chat APIs.

```text
START → Load Conversation → Select Mode
                              ├─ Normal → Build Normal Prompt
                              └─ Documents → Retrieve → Build Document Prompt
                                      ↓
                            Generate Response → Save Memory → Stream Response → END
```

The preparation graph runs before a streaming response starts, preserving the existing citation header. The execution graph emits the same plain text tokens consumed by the current frontend while the `GenerateResponse`, `SaveMemory`, and `StreamResponse` nodes complete. Retrieval failures safely produce the existing document-mode fallback instead of answering from outside the uploaded documents.

`ENABLE_LANGGRAPH` defaults to `true` and should remain enabled for Phase 3. No frontend changes, database migrations, or API request changes are required for this migration.

## Tool-enabled assistant (Phase 4)

Phase 4 adds a registry-driven tool layer to the existing LangGraph preparation graph. It keeps the `/chat` and `/chat/stream` request bodies unchanged, so normal chat, document chat, streaming, memory, and document citations continue to work as before.

```text
START → Load Conversation → Select Mode → Retrieve Documents (document mode)
      → Tool Decision → Tool Execution → Build Prompt → Generate → Save → Stream → END
```

The tool registry is created once in `api/dependencies.py`. Each provider validates its Pydantic input, performs an availability check, uses a timeout, caps result sizes, and returns a serializable execution record. The available providers are:

- **Calculator** — safe AST-based math only: `+ - * / % ^`, parentheses, `sqrt`, `log`, `sin`, `cos`, `tan`, `pi`, and `e`. It never evaluates Python or shell code.
- **Tavily Search** — primary web search when `TAVILY_API_KEY` is configured.
- **DuckDuckGo Search** — automatic fallback if Tavily is unavailable, rate-limited, or fails.
- **Wikipedia** — concise factual summaries through LangChain's Wikipedia wrapper.
- **GitHub Search** — public repositories, users, code, and issues through GitHub REST. A token is optional but avoids low anonymous rate limits.
- **YouTube Search** — videos through YouTube Data API v3, requiring `YOUTUBE_API_KEY`.

Set `ENABLE_TOOLS=false` to retain the original LLM/RAG-only behavior. Individual `ENABLE_*` flags disable only their matching provider. Tavily falls back to DuckDuckGo whenever possible. Provider failures are stored as a non-fatal tool record; the graph continues and the model receives only safe, bounded result data.

Tool metadata is saved per assistant message in SQLite: tool name, validated input, bounded output, sources, elapsed time, fallback source, and error state. It is returned from `GET /chats/{thread_id}` as `tool_executions`, appears after a chat is reopened, and is included in `POST /chat` responses. For streams the same data is supplied in the exposed `X-Tool-Executions` JSON header, alongside the existing `X-RAG-Sources` header.

Tools are selected by a planner LLM, not by question-specific routes. It uses native LangChain tool calling when the configured OpenAI-compatible provider supports it and falls back to validated JSON planning otherwise. After each execution, the planner receives the bounded observation and can either request the next dependent tool or mark the evidence sufficient for the final-answer model. `AGENT_PLANNER_MODEL` can point to a stronger tool-capable model while normal response generation keeps using `LLM_MODEL`. `AGENT_MAX_STEPS` and `AGENT_MAX_TOOL_CALLS_PER_STEP` are safety limits that prevent loops, timeouts, and unbounded API cost; they do not encode business rules for individual questions.

For multi-hop work such as research followed by calculation, configure `AGENT_PLANNER_MODEL` to a stronger model from the same OpenAI-compatible provider than a low-latency chat model. CortexAI-Agent validates every planned tool call before it executes; when a planner produces an invalid or unsupported action, it fails closed and lets the final model respond rather than running unsafe or fabricated inputs.

Example `POST /chat` response additions:

```json
{
  "response": "The result is 270.",
  "thread_id": "a625ecc4-69c7-495d-a11c-132b1a3d0ac2",
  "tool_executions": [
    {
      "tool_name": "calculator",
      "display_name": "Calculator",
      "input": {"expression": "2*(45+90)"},
      "output": [{"expression": "2*(45+90)", "result": 270}],
      "sources": [],
      "execution_time_ms": 1.2,
      "success": true,
      "error": null,
      "fallback_from": null
    }
  ]
}
```

## Architecture

`api` contains transport concerns only. It validates requests and delegates to `services.ChatService`, which orchestrates the chat use case. `llm` owns prompts and construction of the LangChain `ChatOpenAI` client. `repositories/ConversationRepository` persists a bounded message history and chat metadata per thread in SQLite, and is the replaceable persistence boundary for a future multi-user store.

The frontend lists saved chats in the sidebar and loads their full history when selected. Choose **New chat** to create another saved thread. SQLite data is persisted at `DATABASE_PATH`, but is currently shared by the single local application user; authentication and user-scoped storage are future work.

The RAG module separates retrieval (`rag/retriever.py`), prompt construction (`rag/prompt.py`), and generation (`rag/generator.py`). The LangGraph module owns execution state, conditional routing, memory loading, prompt construction, generation, persistence, and streaming. Citations and retrieved contexts are saved with assistant messages in SQLite, so they reappear when a saved chat is reopened.

Future phases can add source adapters for GitHub, Notion, Confluence, Office files, Markdown, and web search without changing the document-chat pipeline. LangGraph, agents, tool calling, hybrid retrieval, reranking, authentication, and multi-user support remain out of scope.
