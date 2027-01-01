# Local IT Support Agent

**[Set up another computer or deploy the Jira edition](DEPLOYMENT.md)**

**[Project guide (PDF): architecture, frameworks, workflows and release status](docs/Relay_IT_Support_Project_Guide.pdf)**

Relay combines a React support desk with a FastAPI and LangGraph assistant. Docker starts a private local demo by default. The separate Jira Service Management Cloud profile requires a private account mapping and derives permissions on the server. It can be served directly behind Caddy or with the static frontend on Vercel. Test the integration against your own Jira project before going live.

Local Markdown retrieval uses Ollama embeddings cached in SQLite. An upgrade leaves existing Chroma files alone. The new cache is populated on the first semantic search. Docker enables fast exact-guide matching by default. Set `FAST_GUIDES=0` for local semantic retrieval tests.

## Relay support desk

Open [Relay](http://127.0.0.1:8001/) for the React, TypeScript and Tailwind desk demo. Switch between **Agent** and **End-User** to try both sides of a ticket. The portal represents Olivia Bennett. Press Ctrl+K or Cmd+K for search and actions. Open **Shortcuts** for the keyboard reference.

The demo stores fictional tickets, conversation entries and files in IndexedDB on this browser and origin. Anyone using this profile can switch roles. The portal hides private notes in its UI. There is no server authorization for demo data, cross-device sync or external delivery. Use fictional information only. **Settings → Reset demo data** replaces local demo tickets and attachments.

Open [AI assistant](http://127.0.0.1:8001/assistant) for the existing token-authenticated service. Search or filter your granted tickets and select one to see its status, assigned team and private AI conversation. **Chats** opens general support conversations. The assistant uses separate server data.

The compiled frontend ships in `src/ai_agent/static/` alongside FastAPI. Run `npm ci` in `frontend/`, edit the desk in `desk.tsx` and related modules or the assistant in `main.jsx`, then run `npm run build` and include the generated assets with the source changes. Run `npm test` with Edge installed, or set `BROWSER_CHANNEL=chrome` for Chrome. Rebuild the agent image if using Docker.

## LangGraph support workflow

The authenticated `/assistant` and `POST /chat` use the same persistent graph. The Relay demonstration role selector has no effect on server permissions. Keep one API worker per deployment. The service uses in-process thread locks, LangGraph SQLite checkpoints in `agent_memory.sqlite` and an independent SQLite store in `support.sqlite` under `AGENT_DATA_DIR`. Protect both databases and backups. New turns are masked before checkpointing. Existing historical checkpoints are unchanged. Regex redaction is best effort. Never submit real secrets.

Run the examples and inspect aggregate scores using the same data directory. These examples write sample profiles and a local escalation. Use a temporary data directory for isolated runs.

```powershell
uv run python -m ai_agent.main
uv run python -m ai_agent.evals
uv run python -m unittest discover -s tests
```

The examples work without a running model. Local demo requests use MCP for granted tickets, SQLite and Ollama for guide retrieval, and an extractive Ollama draft checked against the evidence. Device checks, VPN resets, Jira creation, account disabling and device wipes are simulations. The graph allows three retries after the initial attempt. A simplified local Markdown lookup runs only if appropriate and within budget. Unresolved cases create local review records. No ticket or notification is sent externally.

### Permissions and review

Configure comma-separated user IDs in `SUPPORT_ADMINS` and `SUPPORT_AGENTS` on the server. Both lists default to empty. Only assign trusted staff because these roles can review escalations and write trusted resolutions. All API requests below require an individual bearer token.

- `POST /chat` accepts a message and optionally a conversation ID or granted ticket ID. Responses include the conversation ID, trace ID, status, budget usage and any pending approval.
- Only an administrator can request a simulated wipe or disable. With `SUPPORT_REVIEWERS` empty, the requester confirms their own simulation. To require a separate administrator, set `SUPPORT_ADMINS=initiator,reviewer` and `SUPPORT_REVIEWERS=reviewer` using real user IDs, then restart the service. Provide at least one reviewer distinct from each requester. Reopening the conversation restores a pending interrupt.
- Designated administrators open **Reviews** in `/assistant` to fetch the masked requests from `GET /reviews`. The inbox is pull-based. Refresh to see new requests. The reviewer can approve or decline without access to the requester's history. The requester uses **Check decision** to reload the result.
- `POST /conversations/{conversation_id}/approval` accepts `{"trace_id":"<32 hex digits>","approved":true}`. Use false to decline. The requester and deciding reviewer can retrieve the durable decision, reviewer ID and UTC timestamp via `GET /reviews/{trace_id}`. The decision records authorization separately from the tool outcome.
- `GET /escalations` returns the latest 100 local handoffs for staff. Diagnostic logs contain error categories and attempted actions.
- `POST /feedback` takes `{"trace_id":"<32 hex digits>","csat":2}` or a `thumbs` value of `up` or `down`. Owners can rate their own traces. Staff can submit a reviewed `correction` string for the original user. Negative ratings and corrections enter the evaluation dataset. A negative rating alone never supplies a trusted answer. Verified corrections can be reused for similar non-sensitive knowledge questions from that user.

### End-to-end review test

The HTTP test runs in normal unittest discovery. It starts a loopback Uvicorn server with disposable bearer tokens and temporary databases. It restarts the server between submission, review and audit verification. The optional browser test uses two independent Playwright sessions against the real API. Both actions are simulations. From the project root on Windows with Edge installed, run

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:RUN_REVIEW_BROWSER = '1'
uv run python -m unittest discover -s tests -p test_review_e2e.py -v
```

### Monitoring

Docker enables `SUPPORT_JSON_LOGS=1` for JSON OpenTelemetry span records on stderr. User IDs are pseudonymized in spans. The local store retains account IDs for ownership. No external collector is required. Each turn allows ten actions and an estimated USD 0.50 by default. `SUPPORT_TOKEN_USD` sets the estimated rate per chat token. Actual model usage is used when available, otherwise a character estimate is used. Local tools and embeddings have no separate dollar charge. These checks occur before each call and cannot predict final generation length.

Evaluation reports use verified responses as a completion proxy and compare answers to tool evidence. The default tool metric measures agreement with the planned tool set. For independent evaluation, supply a mapping of trace IDs to reference tool lists to `ai_agent.evals.evaluate(labels)`. These scores do not establish that the user's device was repaired.

## Run with Docker Compose

Docker Compose starts the app and a private Ollama service. On the first start, it downloads `qwen3.5:9b` and `nomic-embed-text` into a persistent Docker volume. This can take a while and needs several gigabytes of free disk space. Later starts reuse the downloaded models.

1. Install and start Docker Desktop.
2. Open a terminal in this project folder.
3. Configure the backend environment as described under **Sharing the agent** below.

4. Start the services. On Windows, run `start.bat` from File Explorer or use this terminal command:

   ```powershell
   .\start.bat
   ```

   This starts Docker Compose and opens the Docker app at <http://127.0.0.1:8001/>. The direct development command `uv run uvicorn ai_agent.api:app --reload --port 8001` also uses port 8001.

5. Follow startup and model-download progress when starting for the first time:

   ```powershell
   docker compose logs -f ollama-models
   ```

6. Open <http://127.0.0.1:8001/> for the demo or <http://127.0.0.1:8001/assistant> to enter your individual user token. Assistant conversations and token hashes persist in the agent data volume.

To see all service status and logs:

```powershell
docker compose ps
docker compose logs -f agent
```

To stop the services while retaining saved conversations and downloaded models:

```powershell
docker compose down
```

To use the optional NVIDIA GPU Compose settings, if Docker Desktop is configured to pass an NVIDIA GPU into containers:

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

The default Compose setup uses CPU inference. GPU support depends on the host's Docker and NVIDIA configuration.

## Run directly on the computer

With Python 3.12+, `uv`, and Ollama installed, pull the models and run the API:

```powershell
ollama pull qwen3.5:9b
ollama pull nomic-embed-text
uv sync
uv run uvicorn ai_agent.api:app --reload --port 8001
```

Open <http://127.0.0.1:8001/>. API documentation is at <http://127.0.0.1:8001/docs>.
Use one server at a time. Stop the Docker agent with `docker compose stop agent` before using this direct command. New Windows VS Code terminals in this project default to 8001 even without `--port`. The direct server uses local data and Ollama. Docker uses its own volumes. Stop the direct server with Ctrl+C before using ` .\start.bat`.

## Sharing the agent

Run the backend on a machine you administer. Give each user the web URL and their own token. Serve the loopback-bound app through an HTTPS reverse proxy for remote users. Keep Ollama, the database volume, the Docker socket and the backend environment private.

1. Local Ollama needs no provider credential. For a trusted Ollama-compatible HTTPS provider, inject `PROVIDER_API_KEY` and `OLLAMA_BASE_URL` using the host's deployment secrets or server-only environment. The backend attaches the credential to model and embedding requests. Configure model names supported by that endpoint. Compose forwards the server environment to the agent. Never distribute the host's environment file or volumes.
2. Run `docker compose up --build -d` on the server. Create a user with `docker compose exec agent python -m ai_agent.access create alice`. Copy the printed token once and deliver it privately to Alice. Use a distinct user ID for each person. Revoke with `docker compose exec agent python -m ai_agent.access revoke alice`. Reissue to the same person under the same ID to retain their chats. Never recycle a user ID for someone else.
3. Users sign in with their own token in the browser. API clients send `Authorization: Bearer <USER_TOKEN>` to the backend. The browser remembers the user token for its tab session. Sign out clears it. Revocation applies on the next request.
The optional terminal client uses the same backend. Run `uv run ai-agent "Check ticket INC-1001" --server https://agent.example.org` and enter your personal token at the hidden prompt.

4. The default quota is 30 protected requests per user per rolling minute. Set `REQUESTS_PER_MINUTE` on the server to change it. Requests over 16 KiB receive 413. Chat messages must contain 1–2,000 characters after trimming. Legacy chats without an assigned user stay in the database and are hidden from shared accounts.

## Configuration

The chat model and Ollama connection can be changed with environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` for direct runs | Ollama server address |
| `OLLAMA_CHAT_MODEL` | `qwen3.5:9b` | Local chat model |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Local embedding model |
| `OLLAMA_KEEP_ALIVE` | `30m` | How long to keep the chat model loaded |
| `OLLAMA_NUM_CTX` | `4096` | Context window configured for the chat model |
| `OLLAMA_NUM_PREDICT` | `256` | Maximum answer tokens |

## Current scope and deployment limits

User access tokens protect the service. Support guides are shared. Sample tickets require an explicit grant. Conversation history is private to each user ID.

## Private release and recovery

All default ports bind to loopback. On the backend host, grant the relevant tickets after creating a user:

    docker compose exec agent python -m ai_agent.tickets grant alice INC-1001
    docker compose exec agent python -m ai_agent.tickets revoke alice INC-1001

Both the ticket endpoint and chat tool enforce grants. Existing accounts keep their tokens and initially have no ticket grants. Revocation stops future lookups. A previously delivered answer can still exist in its recipient's chat history.

To run private HTTPS in PowerShell:

    $env:AGENT_SITE = "localhost"
    docker compose -f docker-compose.yml -f docker-compose.https.yml up --build -d --wait

Open https://localhost:8443/. Caddy uses its local certificate authority. To validate HTTPS without changing your computer's trust settings, export only the public CA certificate and supply it to a TLS client:

    docker cp aiagent-gateway-1:/data/caddy/pki/authorities/local/root.crt ./local-agent-ca.crt
    curl.exe --cacert local-agent-ca.crt https://localhost:8443/ready

The container name above assumes the default project name. Browsers require trusting that public CA separately. Keep the gateway data volume private. A future public deployment requires a domain you control, DNS to the server, reachable ports 80/443, and gateway bind and port overrides. The default private deployment requires none of these.

One API worker accepts at most two concurrent chats. Additional requests get 429 and a retry interval. CHAT_CONCURRENCY and CHAT_TIMEOUT_SECONDS are server settings (defaults 2 and 180). The deadline returns 504 to the client. The worker keeps its slot until it exits and may finish saving the chat. The async model node has a 60-second local deadline and a 12-second deadline in Jira mode. The model transport also has an I/O timeout. Keep a single API worker for this single-host configuration.

/health checks the API process. /ready checks writable SQLite storage, Ollama connectivity and the presence of the configured chat and embedding models. Docker monitors /ready. Pinning the Ollama image digest makes runtime updates explicit.

Run automated tests from the project directory with uv run python -m unittest discover -s tests -v. GitHub Actions runs them on pushes and pull requests. The deterministic tests replace inference with a fixture and exercise the real graph and MCP ticket subprocess.

Back up during a maintenance window, from the Compose project directory. This briefly stops the API so SQLite, WAL files and the vector index are captured together, then starts it again. Choose a private path outside the repository:

    python scripts/volume_backup.py backup C:/private-backups/agent-2026-12-30.tar.gz
    python scripts/volume_backup.py restore C:/private-backups/agent-2026-12-30.tar.gz --volume agent-recovery-20261230

Restore accepts a trusted backup and a fresh named volume. It leaves the running deployment in place. To switch to a verified recovery volume, use a Compose override defining volumes.agent_data.external as true and volumes.agent_data.name as the new volume name, then recreate the agent with that override. Review token revocations and ticket grants made since the backup before allowing traffic. Store backups privately with disk encryption and an off-host copy. This backup covers application data. Supply backend environment secrets separately, pull model weights again, and preserve the private gateway volume separately to retain its local CA.
