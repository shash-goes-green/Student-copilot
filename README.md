# Student Copilot (working title)

The product name and tagline are undecided.

An Indian engineering student can select GitHub projects, inspect evidence for each skill, find internships and fresher roles, and prepare an application they control.

## First demo
Connect a team project. Imagine you wrote the FastAPI routes while a teammate configured Redis. Open FastAPI to inspect your commit. Redis should appear only as project context. A job requiring both should highlight the Redis evidence gap. Export a resume and check that it credits you only for the routes.

## Design baseline · 13 December 2026
Phase 0 contains planning documents only. Start with [scope](REQUIREMENTS.md) and [milestones](ROADMAP.md). Review [architecture](ARCHITECTURE.md), [data model](DATABASE.md) and [API](API_SPEC.md) together. Apply the [privacy rules](SECURITY.md) and [evaluation gates](EVALUATION.md) to each issue.

Working assumptions for review include public repositories first, a private project repository, manual sending by default and provisional scoring weights. Phase 1 begins after design review. No runtime or credentials are needed to read this repository.

## Phase 1 local development

Day 5 adds PostgreSQL 16 and pgvector. From the project root, generate a local secret once. If .env already exists, keep its contents and make sure POSTGRES_PASSWORD is set. Never commit .env.

```powershell
if (!(Test-Path .env)) {
    $secret = [guid]::NewGuid().ToString("N")
    "POSTGRES_PASSWORD=$secret" | Set-Content .env -Encoding ascii
}
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/ready
docker compose exec api alembic current
docker compose exec db psql -U copilot -d copilot -c "SELECT '[1,2]'::vector;"
```

Expect ready, revision 0001_identity and [1,2]. /api/v1/health checks the process only. The API runs migrations after the database accepts connections. This startup policy is for a single local API instance. Use a separate migration job and restricted runtime credentials before production. PostgreSQL stays on the private Compose network. The pgdata volume survives docker compose down. Avoid down -v as that deletes the database.

To verify persistence, compare the cluster identifier before and after recreating the containers. Run only when a brief local interruption is convenient.

```powershell
docker compose exec db psql -U copilot -d copilot -c "SELECT system_identifier FROM pg_control_system();"
docker compose down
docker compose up -d --wait
docker compose exec db psql -U copilot -d copilot -c "SELECT system_identifier FROM pg_control_system();"
```

The native setup below tests the web and API health route alone. For full database support use Compose.

Day 4 adds a server-rendered connection check. Run `docker compose up --build` from the project root and open http://localhost:3000. Expect "API connected". Optional host port overrides are in .env.example. Stop with `docker compose down`.

For a native setup, use Python 3.12 and Node 22. In PowerShell from the root run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s api
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir api --no-access-log
```

In a second PowerShell terminal from the root run

```powershell
Set-Location web
$env:LIVE_API = "1"
node --test health.test.mjs
npm.cmd install
npm.cmd run dev
```

The server uses API_ORIGIN (default http://127.0.0.1:8000). The live test needs the running API. Stop the API and click Check again to verify the failure state.

## Git in this workspace

This workspace restricts writes to .git. The local repository uses .local-history instead. From the project root in PowerShell use

```powershell
git --git-dir=.local-history --work-tree=. status
git --git-dir=.local-history --work-tree=. log --oneline
```

Use the same options for add and commit. Keep .local-history with this folder. Remote owner and visibility remain undecided.
