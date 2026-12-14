# System design
Use one modular Python backend with a separate worker process. Shared SQL transactions keep evidence and claim links consistent. Deploy workers independently when parsing or PDF generation slows interactive requests.

```mermaid
flowchart TD
  UI["Next.js PWA"] -->|same origin /api| API["FastAPI"]
  API -->|session and data| DB[("PostgreSQL + pgvector")]
  API -->|durable requests| DB
  Beat["Celery Beat"] -->|wake worker| Q["Redis queue"]
  Q --> W["Celery worker"]
  W -->|claim work and save results| DB
  W --> Sources["GitHub and permitted boards"]
  W --> PDF["PDF renderer"]
  API --> Auth["GitHub OAuth"]
```

## Module boundaries
- web uses TypeScript, Tailwind and shadcn/ui. Keep credentials server-side. Poll task status with backoff.
- identity owns OAuth, sessions and profile. FastAPI resolves the student from the session. SQLAlchemy repositories enforce ownership. Alembic owns migrations.
- ingestion indexes manifests, workflows, Dockerfiles, README context, source, tests and commit authorship. Compare branch head with the last successful SHA. Parse changed paths with Python AST or Tree-sitter and retire deleted paths. Never run student code.
- evidence maps observations to canonical skills and derives a NetworkX view from SQL. Keep rules deterministic. A dependency alone earns no rating. Attributable implementation earns level 1, implementation with attributable tests earns 2, and tested work across two projects earns 3. Confidence is high for linked authorship plus reviewed implementation, medium for linked implementation alone and low for ambiguous authorship. Low confidence stays unscored.
- radar refreshes permitted boards every six hours. Normalize employer, title, location and source IDs. Keep source aliases. Flag uncertain duplicates. Expire explicit closures or elapsed deadlines. A failed fetch cannot close a job. Use spaCy plus aliases for extraction and local Sentence Transformers MiniLM for 384-dimensional embeddings.
- ranking applies eligibility before scoring. See EVALUATION.md. Simulate on a copy. Count changed matches by role and recommend a testable project improvement.
- resumes rank projects by supported requirements. Use templates first. A provider-independent optional language model can suggest wording after deterministic validation is available. Validate again after edits. Render Jinja2 HTML with Playwright in isolation.
- applications record user actions and immutable events together. Derive in-app reminders and counts from deadlines and events.

## Reliability and deployment
Commit task records before enqueue. Reconcile stranded queued tasks periodically. Use a unique task key and transactional writes. Retry transient errors three times with backoff, honoring provider retry times. Keep previous complete results until successful replacement. Invalidate matches and recheck resume claims after evidence changes.

Local Docker Compose runs web, API, worker, scheduler, Redis and Postgres. GitHub Actions runs lint, pytest and Playwright. Proposed deployment uses Vercel with an API proxy, Railway for Python processes and Redis, and Neon for Postgres. Confirm worker, browser and cost limits in Phase 9.
