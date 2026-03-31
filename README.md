# 📄 AutoDoc Agent

> Autonomous AI agent that watches your repository for code changes and automatically updates documentation — READMEs, API references, changelogs, and inline comments — without manual intervention.

![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)
![License MIT](https://img.shields.io/badge/license-MIT-blue.svg)

---

## Architecture

```
GitHub Push Event
       │
       ▼
┌──────────────┐   HMAC-SHA256    ┌───────────────┐
│ POST /webhook │ ──────────────▶ │ Event Queue   │
│ (FastAPI)     │   validated      │ (asyncio)     │
└──────────────┘                  └───────┬───────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │ LangGraph Agent  │
                                 │ ┌─────────────┐  │
                                 │ │ Diff Parser  │  │
                                 │ │ Classifier   │  │
                                 │ │ RAG Retriever│  │
                                 │ │ Doc Rewriter │  │
                                 │ │ Judge (0-1)  │  │
                                 │ └─────────────┘  │
                                 └────────┬─────────┘
                                          │
                               ┌──────────┴──────────┐
                               ▼                      ▼
                        ┌────────────┐        ┌──────────────┐
                        │ Open PR    │        │ Auto-Merge   │
                        │ (< 0.85)   │        │ (≥ 0.85)     │
                        └────────────┘        └──────────────┘
```

## Quick Start

### 1. Clone & Create Virtual Environment

```bash
git clone <repo-url>
cd AutoDoc
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -e ".[dev]"
```

### 3. Configure Environment

```bash
copy .env.example .env
# Edit .env with your GitHub webhook secret
```

### 4. Run the Server

```bash
uvicorn autodoc.main:app --reload --port 8000
```

### 5. Verify

```bash
curl http://localhost:8000/health
# → {"status": "ok", "version": "0.1.0", "queue_size": 0}
```

## Project Structure

```
AutoDoc/
├── pyproject.toml          # Dependencies & metadata
├── .env.example            # Environment template
├── src/autodoc/
│   ├── main.py             # FastAPI app + lifespan
│   ├── config.py           # Pydantic Settings
│   ├── webhook/
│   │   ├── router.py       # POST /webhook endpoint
│   │   ├── security.py     # HMAC-SHA256 verification
│   │   ├── models.py       # GitHub event Pydantic models
│   │   └── processor.py    # Background event consumer
│   └── utils/
│       └── queue.py        # Async event queue
└── tests/                  # pytest test suite
```

## Running Tests

```bash
pytest tests/ -v
```

## Tech Stack

| Category            | Technology                 |
| ------------------- | -------------------------- |
| Agent Orchestration | LangGraph                  |
| LLM                 | Azure OpenAI (GPT-4o-mini) |
| Embeddings          | text-embedding-3-small     |
| Vector Store        | Chroma → Qdrant            |
| Web Framework       | FastAPI                    |
| Cache               | Redis                      |
| Deployment          | Docker + Digital Ocean     |

## License

MIT
