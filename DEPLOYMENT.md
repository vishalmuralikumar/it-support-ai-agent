# Relay on a second computer

## Use the hosted Jira workspace

Open [Relay IT Support Desk](https://relay-it-workspace.vercel.app/) on either computer. This is the authenticated Jira workspace for the `IT` service project, separate from the fictional public demo below. No installation is needed on the second computer.

1. On the backend owner's computer, sign in to [Render](https://dashboard.render.com/) and open the `relay-guide-test` service. Under **Environment**, copy the value of `RELAY_LOGIN_OWNER`. This is the personal **Relay user token** for the `owner` account. Do not copy `JIRA_TOKEN_OWNER` or `RELAY_GUIDE_TOKEN` into the browser.
2. On the second computer, open the workspace link above, paste the Relay user token into **User token**, and select **Sign in**. Keep the token private. The browser keeps it for that tab session; signing out clears it.
3. Use **Ticket Queue** to open Jira requests, **New Ticket** to submit one, and the conversation composer to send a public reply or an agent-only internal note. **Open in Jira** links to the authoritative request. The free Render service may need time to wake after inactivity; refresh if the first request times out.

The hosted assistant currently uses bundled support guides and Jira lookup. It has no hosted language model, and device or account changes are routed to human support. Before using real customer data or inviting other users, rotate any credential shared outside the server, configure a distinct Jira account and Relay login for each person, and complete tenant-level access and load checks.

## Public frontend demo

Open [the demo](https://relay-it-support-demo.vercel.app/) in a browser. Use fictional information only. Each browser profile has its own tickets. The demo has no connection to the assistant or Jira.

To rebuild the isolated demo and check the published version from Windows with Node.js and Edge installed, run from the repository root in PowerShell.

```powershell
npm.cmd ci --prefix frontend
npm.cmd --prefix frontend run build:demo
$env:DESK_DEMO_URL = 'https://relay-it-support-demo.vercel.app/'
node frontend/desk-test.mjs
Remove-Item Env:DESK_DEMO_URL
```

Only the generated files in `build/relay-it-support-demo` belong in the demo project. The root Vercel configuration builds the authenticated application and requires a separate project and backend.

## Choose how the second computer will connect

### Hosted Jira desk with individual sign-in

Keep the database URL in Render. Set `FRONTEND_ORIGIN` to the exact HTTPS Vercel workspace origin without a trailing slash. Set `SUPPORT_AGENTS` to the comma-separated staff IDs. New identities default to customer permissions.

Set `RELAY_JIRA_CONFIG` in Render to the contents of a private copy of `deploy/jsm.example.json`. Include the Jira site's `cloud_id`, use the real project, service desk and request type IDs, and remove every account's `token` property. Use a permanent lowercase login ID for each account and never reuse it. Adding this configuration disables the shared guide login, even if the configuration is incomplete. Keep it separate from the public demo.

For an account named `owner`, generate a unique 32-byte random secret in `RELAY_LOGIN_OWNER` for personal sign-in. Store the corresponding [scoped Jira API token](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/) in `JIRA_TOKEN_OWNER`. For another account use its own uppercase suffix on both variable names. Never reuse either secret. Replace the login secret to revoke the old login. Revoke Jira credentials separately in Atlassian when removing access.

The Jira scopes for the configured agent are `read:jira-user`, `read:jira-work`, `write:jira-work`, `read:servicedesk-request` and `write:servicedesk-request`. Use the narrowest permissions for each account. Keep portal users separate from staff.

Deploy the backend and check `/ready`. The `jira-guides` response checks PostgreSQL and local configuration. Signing in to the workspace checks the Jira account ID and loads Jira requests. Verify with a fictional ticket, customer reply, staff note and customer visibility check before allowing real tickets. This mode uses local guides and Jira lookup, with simulated device actions disabled. Never run automated traffic tests against a shared live Jira tenant.

### Single-user guide test on Render and Supabase

Use an isolated test project with fictional messages only. This profile serves the assistant directly from Render. It uses bundled Markdown guides and disables simulated device actions. It has no hosted language model or Jira connection. Keep the public Vercel demo separate.

1. In Supabase open the project and click **Connect**. Copy the **Session pooler** PostgreSQL URI on port 5432. Substitute the URL-encoded database password locally. Keep this URI out of Git, chat, logs and frontend settings.
2. [Deploy the Render Blueprint](https://render.com/deploy?repo=https://github.com/vishalmuralikumar/it-support-ai-agent). Confirm the free web service and enter the URI only in the **RELAY_DATABASE_URL** secret. The service uses a private schema named `relay_private`. Leave it outside the Supabase Data API exposed schemas. Use a dedicated test database without other applications or real data.
3. Check `/ready` on Render's service URL. Expect `{"status":"ready","mode":"guides-only"}`. The basic `/health` route only checks that the process is running.
4. Copy **RELAY_GUIDE_TOKEN** from the Render service's **Environment** to the sign-in form on the service URL. Keep it private. Anyone with this token can read the same test history. Ask about VPN troubleshooting and check that the conversation survives a service restart.

Render generates the token. Rotate it in the service environment if exposed. Keep the service at one instance. This setup starts a fresh database and does not migrate local SQLite data. The local SQLite setup remains the default without `RELAY_DATABASE_URL` or `APP_ENV=guide-test`.

- **Use an existing service.** Open the HTTPS address your administrator provides and sign in with your own Relay token. Use `/assistant` for private AI chats. There is no client software to install. A localhost URL on your first PC is only available there.
- **Run a separate local copy.** Follow the next section. A clone contains source code and sample data. It does not contain accounts, chat history, tokens, Jira credentials or downloaded models.
- **Host the shared service.** Use the production section. A Jira Cloud site, a persistent Docker host and a domain are required for that setup. The Vercel build is the frontend only.

## Start a separate copy on Windows

Install [Git](https://git-scm.com/downloads) and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). Start Docker Desktop in Linux container mode. In PowerShell, from a folder where you want the project, run

```powershell
git clone https://github.com/vishalmuralikumar/it-support-ai-agent.git
Set-Location it-support-ai-agent
Copy-Item .env.example .env
docker compose up --build -d
docker compose logs -f ollama-models
```

The first run downloads the models and may take several minutes. Exit the log view with Ctrl+C. When the agent is healthy, create your personal account once.

```powershell
docker compose ps
docker compose exec agent python -m ai_agent.access create alex
docker compose exec agent python -m ai_agent.tickets grant alex INC-1001
```

Save the printed `usr_` token privately. You can substitute your own ID for `alex` in both commands. Visit [the assistant](http://127.0.0.1:8001/assistant), paste the token and ask “How can I troubleshoot my VPN connection?” or “Check INC-1001”. The [local desk](http://127.0.0.1:8001/) uses fictional data. Never enter real customer information in demo mode.

On macOS or Linux use `cd it-support-ai-agent` and `cp .env.example .env` in place of the two PowerShell commands. Other commands are unchanged. For later starts use `docker compose up -d`; for a normal stop use `docker compose down`. Keep the volumes. To migrate history, use the backup and restore procedure in [README](README.md) with a fresh volume on the destination. Never commit a backup.

## Configure Jira Service Management Cloud

1. Create a test service project and four portal request types. Record the site hostname, project key, service desk ID and request type IDs. The sample values in [the template](deploy/jsm.example.json) must be replaced. Configure each type to accept summary and description. See [Atlassian service desk API](https://developer.atlassian.com/cloud/jira/service-desk/rest/api-group-servicedesk/) and [request API](https://developer.atlassian.com/cloud/jira/service-desk/rest/api-group-request/).
2. On the backend computer only, create `secrets/jsm.json` from the template. Keep this file readable only by the operator and the backend container (UID 10001). Docker Compose file secrets may retain host permissions. Do not copy secrets into Vercel or Git. Each Relay user ID maps to its own Jira Cloud account ID, display name, email and API token. Use a Jira credential compatible with the direct site URL and [Atlassian basic authentication](https://developer.atlassian.com/cloud/jira/platform/basic-auth-for-rest-apis/). Do not use shared administrator credentials for customers. This adapter requires API-capable Atlassian accounts. Validate the account mapping with each tester before onboarding.
3. Map workflow names in `status_map` and configure Jira priority names. The optional `fields` object maps `type`, `subcategory`, `asset_id`, `software`, `assigned_group`, `resolution_code` or `sla_due_at` to Jira custom field IDs such as `customfield_10123`. Only use fields accepting plain strings or ISO dates. Required fields, complex workflows, native SLA policies, historical audit data and asset inventory depend on the tenant. Use **Open in Jira** for the authoritative record, attachments and unsupported fields. New requests include unmapped details and requested priority in the description. Jira sets actual priority and routing.
4. Configure `SUPPORT_AGENTS=alex` in the private backend `.env`. The user must also have Jira agent permissions. Unlisted users see their own requests. Staff can access requests visible to their mapped Jira identity for this project. The role switcher is disabled. Browser tokens are scoped to a tab. Token revocation takes effect on the next request. Explicitly rotate Jira credentials as needed.
5. The production integration uses Jira for desk operations and assistant ticket lookups. Simulated account, device, VPN and Jira actions are disabled. An assistant request for an unsupported action creates a local human escalation. Staff retrieve these through authenticated `GET /escalations`. Use the desk's **New Ticket** form to submit an actual Jira request. Local escalation does not notify external staff automatically.

### Staging check on localhost

On a separate machine or under a separate Compose project and data volume, test the real mappings before exposing a public endpoint. From the project root on PowerShell, with the private configuration in place, run

```powershell
docker compose -f docker-compose.yml -f docker-compose.jira.yml up --build -d
docker compose exec agent python -m ai_agent.access create alex
docker compose exec agent python -m ai_agent.access create sam
```

Use the two tokens in separate browser profiles on the local desk. Test creation, assignment, a workflow change, a public comment, a private note, files and CSAT against the test project. The sign-in page must reject an unregistered token. Check that the requester cannot see private notes. Verify the Jira records independently. Never repeat a write after a network failure without checking Jira first. Bulk edits run sequentially and can partially succeed. Ratings depend on Jira feedback being enabled.

## Public hosting with Vercel and Docker

1. Provision a persistent Linux host suitable for the Ollama models. Point an API hostname such as `api.example.org` to that server. Permit public TCP ports 80 and 443 for [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https/). Keep 8001 and 11434 private. Use a separate production checkout and volume, with no sample accounts.
2. Clone this repository, create the private configuration described above and set these backend `.env` entries. Replace all examples.

```dotenv
AGENT_SITE=api.example.org
FRONTEND_ORIGIN=https://desk.example.org
SUPPORT_AGENTS=alex
SUPPORT_ADMINS=
SUPPORT_REVIEWERS=
```

3. After the staging checks pass and you are ready to publish, run these commands on the backend host. Use the same Compose files for subsequent production operations.

```sh
docker compose -f docker-compose.yml -f docker-compose.public.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.public.yml up --build -d
docker compose -f docker-compose.yml -f docker-compose.public.yml ps
docker compose -f docker-compose.yml -f docker-compose.public.yml exec agent python -m ai_agent.access create alex
```

Create one personal token per mapped user. Send each person only their own token over a private channel. Never use `start.bat` on this host. It starts the local demo configuration.

4. Import this GitHub project into Vercel. Leave the root at the repository root and use Other as the framework. The included `vercel.json` builds the static site. Set only `API_ORIGIN=https://api.example.org` on Vercel. Do not include a trailing slash. Assign the frontend domain matching `FRONTEND_ORIGIN`. The browser makes authenticated HTTPS calls directly to that one backend. Preview deployments have no access unless specifically configured. You can also use the backend's own HTTPS origin as the frontend and skip Vercel.
5. Confirm `https://api.example.org/health` responds, unauthenticated `/desk` returns 401, and only the intended browser origin passes CORS. Test the live flow with non-sensitive data and verify private-note isolation and denial of revoked tokens. Set up monitoring, retention, private off-host backups and a restore drill. Keep one API worker and one backend replica. The SQLite cache is designed for a small guide collection. Benchmark your traffic and hardware before opening access more broadly.

## Release verification

```powershell
uv sync --frozen --python 3.12
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
$env:RUN_REVIEW_BROWSER='1'
uv run --no-sync python -m unittest discover -s tests -v
```

Browser tests use Edge by default. Set `BROWSER_CHANNEL=chrome` for installed Chrome. The automated integration suite uses a fake Jira transport, real loopback HTTP, disposable bearer tokens and temporary databases. The concurrency smoke test covers authenticated reads and quota enforcement. Neither substitutes for tenant verification or production load testing.
