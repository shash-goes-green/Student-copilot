# PostgreSQL schema
Use UUID primary keys, UTC timestamps and text enums with check constraints. Each table has id and created_at. Private rows carry user_id and use composite owner-aware references. Shared jobs have null user_id. Private imports never join the shared catalog.

```mermaid
erDiagram
  users ||--o{ sessions : owns
  users ||--o{ user_target_roles : prioritizes
  roles |o--o{ user_target_roles : identifies
  users ||--o{ tasks : starts
  users ||--o{ repos : selects
  repos ||--o{ evidence : yields
  skills ||--o{ evidence : labels
  users ||--o{ ratings : earns
  skills ||--o{ ratings : describes
  jobs ||--o{ sources : aggregates
  jobs ||--o{ requirements : includes
  skills ||--o{ requirements : maps
  users ||--o{ matches : sees
  jobs ||--o{ matches : receives
  users ||--o{ resumes : edits
  jobs o|--o{ resumes : targets
  resumes ||--o{ claims : contains
  claims ||--o{ citations : uses
  evidence ||--o{ citations : supports
  users ||--o{ applications : tracks
  jobs ||--o{ applications : attracts
  resumes o|--o{ applications : attaches
  applications ||--o{ events : records
```

|Table|Main fields and constraints|
|---|---|
|users|github_id bigint unique, login, degree, grad_year smallint, location, role, encrypted_token, evidence_version int|
|roles|name unique, aliases JSON. Shared suggestions only|
|user_target_roles|user_id, role_id nullable, name, name_key, priority 1–5, unique(user_id,priority), unique(user_id,name_key)|
|sessions|token_hash unique, expires_at, revoked_at|
|tasks|kind, key, state, attempts, due_at, error_code, selections JSON, result JSON, unique(user_id,kind,key)|
|repos|github_id, full_name, head_sha, synced_at, file_index JSON mapping paths to blob identifiers, nullable analysis JSON with language counts and file findings, unique(user_id,github_id)|
|skills|Phase 5 Day 27. Stable UUID from unique slug, name, category, aliases JSON|
|evidence|Day 16 stores id, repo_id, skill slug, original sha, path, line, verified_blob and fingerprint with unique(repo_id, fingerprint). The owning selection determines the student.|
|ratings|Day 17 computes level, confidence, rationale and rule_version per owner and skill on read. No separate ratings table is required.|
|jobs|user_id nullable, title, employer, location, employment_type, experience, description, eligibility JSON, signals JSON nullable, deadline nullable, status, apply_type, revision|
|sources|job_id, provider, external_key, url, last_seen, listed, unique(provider,external_key) with owner-prefixed keys for imports|
|requirements|Phase 5 Day 27. Composite primary key (job_id, skill_id), priority, original_text, source, line. Deleting a job cascades to evidence. Unmapped terms remain in the original posting.|
|matches|job_id, evidence_version, revision, model_version, eligibility, score numeric nullable, breakdown jsonb, unique(user_id,job_id)|
|resumes|job_id nullable for master, version, sections jsonb, state, unique per owner, target and version including null targets|
|claims|resume_id, text, kind, validation_state|
|citations|claim_id, evidence_id, unique(claim_id,evidence_id)|
|applications|job_id, resume_id nullable, status, channel, deadline_override, unique(user_id,job_id)|
|events|application_id, previous_status, status, note, request_key unique per owner|

Migration 0006_evidence deletes citations when the owning repository is deleted. The worker updates the file index and evidence in one transaction. A citation is visible only while verified_blob matches the indexed file at its path.

Phase 3 · Day 19 migration 0007_exclusions adds evidence.excluded with a default of false for existing and new rows. A decision locks the owned citation and increments users.evidence_version in the same transaction only when the flag changes. Ratings use active evidence on read. Downgrading drops exclusion decisions.

Phase 4 · Day 21 migration 0008_jobs indexes jobs by owner and by (status, deadline). Each source inherits ownership through job_id. Shared keys combine a lowercased board identifier and a case-sensitive external ID. Manual keys use the owner's UUID and a stable import ID. Deleting a user cascades to private jobs and their sources. Downgrading this migration removes both tables and their data.

Phase 4 · Day 24 migration 0009_board_presence adds sources.listed with a default of false. Each complete board refresh writes the current membership and job changes in one transaction scoped by provider and board. The 24-hour cutoff uses last_seen at read time. Removing an opening from the dashboard preserves its stored history.

Phase 4 · Day 25 migration 0010_job_signals adds jobs.signals. It is null until a successful import derives the listing's stage, work mode, experience phrases, graduation cohorts and warnings. Changed signals advance the job revision. The student's year and comparison result are never stored in shared job rows.

Phase 4 · Day 26 reuses jobs, sources and tasks. The manual source key starts with the account UUID and ends with a SHA-256 digest of the normalized identity. The account lock serializes duplicate checks and saves. An import task stores the request digest, job ID and duplicate flag. Pasted text stays on the job row. Removing a copy deletes its source and associated import tasks in one transaction.

Planned work includes skill IDs and job embeddings. Index matches(user_id,score DESC) and events(application_id,created_at). Use exact vector comparison initially. Cascade personal data on deletion. Removing evidence must drop citations and invalidate affected claims in the same transaction. Archive closed shared jobs referenced by applications.
