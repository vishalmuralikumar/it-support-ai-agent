# Local IT Support Agent — OpenCode project context

## Project
- Name: `ai-agent` (v0.1.0)
- Language: Python 3.12+, package managed with `uv`
- Entry: `uv run uvicorn ai_agent.api:app --reload --port 8001` (dev) or `docker compose up` (port 8001)
- Source: `src/ai_agent/`

## Source layout
- `graph.py` — LangGraph workflow and approvals
- `agent.py` — Ollama, MCP and conversation adapters
- `jira.py` — Jira Service Management Cloud adapter
- `frontend/` — React and TypeScript sources. Rebuild with `npm --prefix frontend run build`.
- `api.py` — FastAPI app, per-user bearer authentication
- `knowledge.py` — RAG over local Markdown guides (SQLite vector cache + Ollama embeddings)
- `tickets.py` — fictional sample ticket lookup
- `mcp_server.py` — MCP tool server exposing ticket lookup

## Configuration
See README for backend environment variables and per-user token management.

## Git
Never commit `.env`, account credentials, local databases, backups or the `secrets/` directory.

## Notes
- Local-first deployment with per-user bearer tokens and conversation ownership
- Requires Ollama models `qwen3.5:9b` and `nomic-embed-text`
- See `README.md` for full run/deploy instructions
