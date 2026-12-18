# HTTP contract v1
Base /api/v1. JSON, UUID identifiers, ISO 8601 UTC dates. Session cookie required except login and callback. Send X-CSRF-Token on authenticated writes and Idempotency-Key on POST requests. Replaying a key with a different payload returns 409. Lists accept cursor and limit (default 20, maximum 100) and return {items,next_cursor}. Braces denote fields. Optional fields end in ?.

|Method and route|Input|Success|
|---|---|---|
|GET /auth/github|none|302 to consent|
|GET /auth/github/callback|code,state|302 to dashboard with session|
|GET /me|none|200 {id,login,degree,grad_year,location,role,target_roles,role_options,csrf_token}|
|PATCH /me|degree?, grad_year?, location?, target_roles? or legacy role?|200 updated profile|
|POST /logout|none|204|
|DELETE /me|recent sign-in|204 access revoked and deletion scheduled|
|GET /repos|cursor?,limit?,selected?|200 list of {id?,github_id,full_name,selected,head_sha,synced_at}|
|PUT /repos/{github_id}|{name} without owner prefix|200 verified selection with local id|
|POST /sync|{github_ids}|202 {task_id}|
|GET /tasks/{id}|none|200 {state,result,error_code,attempts,retry_at}|
|DELETE /repos/{id}|local repo UUID|204|
|GET /skills|none|200 list of {slug,level,confidence,rationale,related}|
|GET /skills/{slug}/evidence|none|200 list of {id,repo_id,path,sha,lines,url,kind,excluded}|
|GET /skills/review|none|200 {ratings,excluded}|
|PATCH /evidence/{id}|{excluded}|200 {id,excluded}|
|POST /jobs|{description,source_url?,title?,employer?,location?,deadline?}|202 {task_id,job_id,duplicate}|
|GET /imports|cursor?,limit?|200 {items,total,next_cursor}|
|GET /imports/{id}|none|200 private job with description|
|DELETE /imports/{id}|none|204|
|GET /jobs|role?,location?,eligibility?|200 list of {id,title,employer,deadline,score,eligibility}|
|GET /jobs/{id}|none|200 job plus requirements, source_url, apply_type, breakdown, gaps|
|POST /gaps|{role,simulate_skills?}|200 {baseline,projected,skills:[{slug,count,hours,project}]}|
|POST /resumes|{sections} or {master_id,job_id}|201 {id,version,state}|
|GET /resumes/{id}|none|200 {id,version,sections,claims:[{text,evidence_ids,validation_state}]}|
|PATCH /resumes/{id}|{version,sections,claims}|201 new version with validation|
|POST /resumes/{id}/pdf|none|202 {task_id} or 422 for unsupported claims|
|GET /resumes/{id}/pdf|none|200 application/pdf when ready|
|POST /applications|{job_id,channel,resume_id?}|201 {id,status} initially saved|
|GET /applications|status?|200 list of {id,job_id,status,deadline}|
|GET /applications/{id}|none|200 {status,events,draft,attachment_id,source_url}|
|POST /applications/{id}/events|{status,note?,confirmed}|201 {id,status,created_at}|

Tasks move queued → running → succeeded or failed. Applications support saved, applied, interview, offer, rejected and withdrawn. Opening a portal or composing email never marks applied. No automatic sending endpoint.

Planned ranking example for GET /jobs/{id} with all required skills and no preferred skills listed

```json
{"title":"Backend Intern","employer":"Example","deadline":null,"eligibility":"pass","requirements":["python"],"score":96,"breakdown":{"required":1,"preferred":null,"semantic":0.8},"gaps":[],"apply_type":"external","source_url":"https://example.org/jobs/1","id":"11111111-1111-4111-8111-111111111111"}
```

Errors return {error:{code,message,request_id,fields?}}. Use 401 for expired login, 403 for CSRF failure, 404 for absent or inaccessible records, 409 for stale versions, 422 for invalid fields and 429 with Retry-After for throttling.

GET /api/v1/health is a public liveness exception. It returns HTTP 200 with {"status":"ok"} without checking external services.

## Day 6 identity

The browser uses the web origin for all five identity routes. Public health and readiness probes are also exempt from login. GitHub sign-in uses a single-use, browser-bound state and PKCE, valid for ten minutes. The callback redirects to /dashboard. Login sessions expire after seven days. GET /me returns the CSRF token for PATCH /me and POST /logout. Include the matching Origin on both writes. Logout requires an Idempotency-Key and revokes the session, so subsequent requests with that cookie return 401. Null clears a scalar field. Omitted fields stay unchanged.

### Day 8.5 preferences

Send the complete ordered list when changing preferences, for example `{"target_roles":["Backend Developer","Data Engineer","Robotics Intern"]}`. The first entry is primary. New profiles start with an empty list. A submitted list must contain one to five distinct titles of 1–120 characters each. Case, repeated whitespace and catalog aliases are normalized for duplicate detection. Invalid sets return 422 without changing the profile. Read-only role_options contains public suggestions with name and aliases.

The legacy role field reflects the primary title. Sending both formats returns 422. An older client attempting to replace multiple preferences with one role receives 409 to prevent losing choices.

## Day 8 repository selection

GET /repos lists public repositories owned by the signed-in GitHub account. Pass selected=true to read saved selections from PostgreSQL even if GitHub is unavailable. Cursor is a one-based page number. Keep the same limit when following next_cursor. A null cursor ends the list.

PUT uses the numeric GitHub ID and verifies the public repository name and owner with GitHub. Repeating it returns the same local UUID. DELETE uses that UUID and removes only the caller's selection. Both writes require Origin and X-CSRF-Token. A missing or inaccessible repository returns 404, rate limiting returns 429 with Retry-After and upstream failure returns 502. Selection does not trigger /sync. head_sha remains null until a successful sync.

## Day 9 sync

POST /sync accepts one to five distinct positive GitHub repository IDs already selected by the caller. Include Origin, X-CSRF-Token and an Idempotency-Key of 1–128 letters, digits, dots, underscores, colons or hyphens. The same key and ID set return the original task ID. Changing the set returns 409. An unselected project or another student's task returns 404.

Poll GET /tasks/{id} with increasing delays. A queued retry includes retry_at in UTC. A successful result is a list of {github_id,head_sha,previous_sha,synced_at,files,added,modified,removed}. A batch commits together. Failed tasks return an error_code and leave all previous indexes untouched.

## Phase 2 · Day 10 · Project technologies

After a successful task, refresh GET /repos?selected=true. Each selected repository has an analysis field. It is null until a report exists. Version 1 includes version, languages (file counts by recognized extension), sources (parsed files) and skipped (eligible candidates omitted or unparseable). Each source has path, sha (Git blob ID), kind (dependency or import) and technologies (recognized names). Use the repository head_sha for GitHub file links. Raw contents are never returned. The report and file index update together.

## Phase 3 · Day 18 · Attributed tests

Rule version 2 adds a nullable `test` to each supporting route in GET /skills and GET /skills/{slug}/evidence. A match includes path, sha, line and url for the assertion, separate from the implementation commit. Null means no qualifying match was verified in the sample. A test link indicates static evidence only. It carries no execution result.

One eligible project with a matched route and test earns Level 2. Two or more distinct eligible projects with matched pairs for the same skill earn Level 3. Missing or changed versions stop supporting the higher level unless reverified. The API omits internal matching hashes.

## Phase 4 · Day 26 · Private imports

POST /jobs takes a nonblank description of up to 30,000 characters, optional public HTTPS link without login credentials, optional job labels and an optional timestamp with timezone. Include Origin, X-CSRF-Token and Idempotency-Key. The server derives ownership from the session. Analysis completes in the request. GET /tasks/{task_id} returns succeeded with {job_id,duplicate}. Reusing a key with changed inputs returns 409. A new key matching an existing private job returns duplicate=true without overwriting the job.

GET /imports defaults to 10 records per page, maximum 50. Private summaries include the source URL, save time, deadline, signals and unknown eligibility. GET /imports/{id} includes the original description. Both include expired copies. DELETE /imports/{id} requires Origin and X-CSRF-Token and deletes the owner's copy, source and import receipts. Other accounts receive 404. These routes never fetch links or expose manual records through /openings.

## Phase 4 · Day 25 · Requirements and cautions

GET /openings adds optional stage (internship or entry) and workplace (remote, hybrid or onsite). Filters apply before pagination. An unknown label is included only when its filter is unset.

Both opening endpoints include signals with stage, stage_text, workplace, experience phrases, years, graduation_text, warnings and year_check. Warnings may include payment or credentials with matching text. The session owner's current profile determines year_check (listed, not_listed or unknown). Clients cannot supply a comparison year. Overall eligibility remains unknown.

## Phase 4 · Day 24 · Dashboard openings

GET /openings requires a session. It accepts role and location substrings, exact employer, provider (greenhouse or lever), cursor (one-based page) and limit (default 8, maximum 50). The dashboard requests six per page. It returns {items,total,employers,next_cursor}. Employer choices cover all eligible boards. Each source contains provider, url and last_seen in UTC. The source filter matches either link on grouped results.

GET /openings/{id} rechecks board presence and freshness. It returns the card with description, experience and eligibility_criteria or 404 when unavailable. Both endpoints exclude private imports. The broader /jobs contract remains separate.

## Phase 4 · Day 23 · Cross-provider results

GET /jobs and GET /jobs/{id} expose possible_duplicate and a sources array. Grouping considers active public listings with the same case-insensitive employer, title and known location. For a single Greenhouse and Lever pair, descriptions must match after whitespace normalization, eligibility and deadlines must match, and specified experience and employment types must agree. Ambiguous candidates remain separate with possible_duplicate set to true.

The list retains the earliest creation time with UUID as a tie-breaker before pagination. Both active detail IDs still resolve, each with its own primary link and revision. Grouping is recalculated on read. Private imports remain separate.

## Phase 5 · Day 31 · Live ranking contract

`GET /openings?show_all=true` returns the complete filtered, ordered result with a null next_cursor. It skips pagination only. The dashboard clears the location input and omits that parameter when showing all locations. The usual board, freshness and visibility rules apply.

This section supersedes earlier placeholder score and eligibility behavior. Both authenticated lists accept `sort=match|newest`, `eligibility=pass|unknown|fail` and `ranked_only=true|false`. The default order for `GET /openings` is match. The broader `GET /jobs` defaults to newest. Match order excludes year failures unless explicitly requested, sorts scored jobs descending and appends unranked jobs. Ties preserve newest-first ordering and its UUID tie-break. Filters and ranking run before pagination. Openings also report `ranked_count` across the filtered set.

List cards and details include score, eligibility, required_year, breakdown, gaps, unassessed and unranked_reason. Import details also include these fields. Import lists remain chronological. Score ranges from 0 to 100 or null. Example for level 1 SQL with no preferred Flask evidence

```json
{"score":35,"eligibility":"unknown","required_year":null,"breakdown":{"required":0.5,"preferred":0,"semantic":null},"gaps":["sql","flask"],"unassessed":[],"unranked_reason":null}
```

Gaps list partial or missing evidence by slug. Unassessed lists skills outside the passport. Reasons for a null score include no_requirements, outside_passport, warning, graduation_year and expired for saved imports. Eligibility describes only the checked graduation constraint. A structured graduation_year or a supported explicit single-year restriction can pass or fail. Ambiguous wording and missing inputs remain unknown.

## Phase 5 · Day 30 · Database skills

Project sources can have kind `query`. A successful SQL comparison returns `kind="sql_compared"` with counts of added and removed distinct SELECT structures. History evidence carries only skill, kind, line and feature labels. Example below.

```json
{"skill":"sql","kind":"query","line":2,"features":["aggregate","filter","grouping"]}
```

Saved evidence and ratings use `kind="query"` with slugs `sql` or `postgresql`. The same line can support separate decisions. Both skills are assessable in job details and currently limited to level 1. A level 1 rating contributes half a point. Absent evidence yields `missing_evidence`.

## Phase 5 · Day 29 · Python evidence

After sync, project findings, saved evidence and rating citations can include `skill="python"` with `kind="function"`. FastAPI and Flask retain `kind="route"`. The existing skills, review and exclusion endpoints apply to both. A linked test identifies a static assertion. The app does not execute it. Job comparisons now treat Python as assessable, so a missing active citation yields `missing_evidence`. SQL and PostgreSQL remain `unassessed`.

## Phase 5 · Day 28 · Personal skill comparison

The three authenticated detail routes below also return `skill_match`. Only the session owner supplies passport evidence. List routes omit the comparison. No client-supplied student ID is accepted as an identity. Reopening a detail recalculates from active citations.

Both `required` and `preferred` contain an `items` array and fractional `coverage` from 0 to 1, or null for an empty group. Items join to `skill_requirements` by slug. Each item includes a state, nullable level and nullable citation. Covered and partial items carry one example with project, url and nullable test_url. Mentions are excluded. The separate overall score remains null.

```json
{"skill_match":{"required":{"items":[{"slug":"flask","state":"missing_evidence","level":null,"citation":null}],"coverage":0},"preferred":{"items":[],"coverage":null}}}
```

## Phase 5 · Day 27 · Job skill evidence

The existing authenticated detail routes under `/api/v1` for `jobs/{id}`, `openings/{id}` and `imports/{id}` return `skill_requirements` after their usual visibility checks. Lists omit it. An empty array means no dictionary entry matched. Each skill appears once, ordered by display name. Priority uses required, preferred, then mentioned in descending order. Line numbers start at 1 within the indicated field.

```json
{"skill_requirements":[{"slug":"javascript","name":"JavaScript","category":"Programming","priority":"required","source":"description","line":2,"original_text":"Required: JS"}]}
```

## Phase 4 · Day 21 · Active job reads

The contract table above includes future routes. Today GET /jobs supports role (title substring), location (substring), cursor (one-based page) and limit (1–100, default 20). It returns {items,next_cursor} ordered newest first with a UUID tie-breaker. Items include id, title, employer, location, employment_type, deadline, sources [{provider,url}], revision, eligibility ("unknown") and score (null).

GET /jobs/{id} adds description, experience, eligibility_criteria, apply_type and source_url. Both endpoints require a session and expose only open, unexpired shared jobs and the caller's own active imports. An unavailable job returns 404. A missing deadline is null. Eligibility filtering, scoring and skill extraction are pending.

## Phase 3 · Day 20 · Passport connections

GET /skills and GET /skills/review return a sorted array of distinct skill slugs in each rating's related field. Two skills are related when both have active evidence in at least one common repository for this account. Links are symmetric and never include the skill itself. Only eligible citations participate. Related skills do not affect level or confidence. The dashboard groups each rating's evidence by repo_id and uses project for display.

## Phase 3 · Day 19 · Evidence review

PATCH /evidence/{id} accepts only a JSON boolean in the excluded field. Send the session cookie, Origin and X-CSRF-Token. Missing sessions return 401, invalid write protection returns 403, unknown or another account’s citations return 404 and invalid bodies return 422. Repeating the same decision leaves the evidence version unchanged. The write completes synchronously because ratings are computed on read.

GET /skills/review returns the active ratings and a separate list of excluded citations from the same snapshot. GET /skills and repository saved_evidence omit excluded routes. GET /skills/{slug}/evidence includes current excluded citations for review. Exclusion covers the route and any linked test. Historical file changes remain visible.

## Phase 3 · Day 17 · Skill ratings

GET /skills returns a list for the signed-in student. Each entry contains slug, name, level, confidence, rationale, rule_version, related and evidence. Rule version 1 derives ratings on demand from active FastAPI and Flask route citations in confirmed non-fork projects. A project synced before this feature needs another sync to populate `analysis.fork`.

GET /skills/{slug}/evidence returns citations for a skill. Each includes id, skill, repo_id, project, path, sha, line, lines, kind, url and excluded. The original GitHub line link is pinned to the author commit. The web proxy accepts fastapi and flask. Both endpoints require a session and return an empty list when no matching evidence exists.

## Phase 3 · Day 16 · Saved evidence

Repository summaries include `saved_evidence`, an array scoped to the signed-in student's selection. Each entry has a stable `id`, `skill`, `kind` (route), `path`, original commit `sha` and one-based `line`. Build links with this SHA even if the latest file author differs. Only entries verified against the last successful file index are returned. Unselected repositories return an empty list. The latest-change findings remain in `analysis.file_history`.

## Phase 3 · Day 15 · Route evidence

Successful student-linked comparisons in `analysis.file_history[].change` include an `evidence` array. Each item contains a skill slug (`fastapi` or `flask`), kind `route` and the one-based decorator line. The list contains at most eight items per file. Use the enclosing history entry's commit SHA and path for the GitHub line link. No route URL, handler name or source text is saved in the evidence.

An empty array means no supported new route was detected. An older successful comparison without this field is refreshed on sync. Unavailable comparisons have no evidence array. Findings are limited to the current report and carry no personal rating.

## Phase 3 · Day 14 · Python change summary

An entry with `status=self` in `analysis.file_history` can include `change`. Older reports populate it on the next sync. A successful comparison supplies a kind, statement counts `added` and `removed`, and signed differences `calls_delta` and `flow_delta`. These are file-level counts, independent of the technology labels.

|Kind|Meaning|
|---|---|
|logic_added|The number of calls or control-flow constructs increased.|
|statements_changed|At least one new statement form was counted without a net increase in calls or control flow.|
|removed|Statements, calls or control flow decreased without added statements.|
|no_signal|The comparison found no tracked structural difference.|
|no_baseline|No eligible matching path exists in the parent index.|
|unreadable|A version could not be parsed within the limits.|
|unavailable|The comparison could not be verified. Sync again to retry.|

The last three kinds omit counts. No source text, skill rating or authorship claim for a specific library is included.

## Phase 3 · Day 13 · File history

On GET /repos?selected=true, `analysis.file_history` contains up to two entries for sampled Python files with recognized imports. Earlier reports may omit the field until synced. An empty list means no eligible sampled files. Each entry contains `path`, `status` and, when available, the file change commit `sha`. Use this SHA for the commit link. The repository head may refer to a later change elsewhere.

Statuses are `self` (author account matches the signed-in student), `other` (different user account), `merge`, `unknown` (no reliable individual account) and `unavailable` (no usable commit result). Temporary history failures such as rate limits leave the technology report usable. Sync again to retry unavailable entries. These records carry no skill rating.

## Phase 2 · Day 11 · Comparison between analyzed revisions

The optional `analysis.comparison` contains `previous_sha` and `changes`. Each change has a path, technologies and one status. Link `detected` to the current head. Link `no_longer_detected` (parsed again), `path_removed` (absent from the index) and `unchecked` (still indexed but unparsed) to the previous commit. Use only `sources` for current findings.

The first report has no comparison. An empty changes list means two reports were compared and no file-level technology changes were observed. Syncing an unchanged commit preserves the latest comparison. Failed syncs leave it intact.
