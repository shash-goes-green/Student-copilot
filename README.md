# Student Copilot (working title)

The product name and tagline are undecided.

An Indian engineering student can select GitHub projects, inspect evidence for each skill, find internships and fresher roles, and prepare an application they control.

## First demo
Connect a team project. Imagine you wrote the FastAPI routes while a teammate configured Redis. Open FastAPI to inspect your commit. Redis should appear only as project context. A job requiring both should highlight the Redis evidence gap. Export a resume and check that it credits you only for the routes.

## Design baseline · 13 December 2026
Phase 0 contains planning documents only. Start with [scope](REQUIREMENTS.md) and [milestones](ROADMAP.md). Review [architecture](ARCHITECTURE.md), [data model](DATABASE.md) and [API](API_SPEC.md) together. Apply the [privacy rules](SECURITY.md) and [evaluation gates](EVALUATION.md) to each issue.

Working assumptions for review include public repositories first, a private project repository, manual sending by default and provisional scoring weights. Phase 1 begins after design review. No runtime or credentials are needed to read this repository.

## Phase 1 local development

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
