# Student Copilot (working title)

The product name and tagline are undecided.

An Indian engineering student can select GitHub projects, inspect evidence for each skill, find internships and fresher roles, and prepare an application they control.

## Product vision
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

Expect ready, revision 0011_job_skills and [1,2]. /api/v1/health checks the process only. The API runs migrations after the database accepts connections. This startup policy is for a single local API instance. Use a separate migration job and restricted runtime credentials before production. PostgreSQL stays on the private Compose network. The pgdata volume survives docker compose down. Avoid down -v as that deletes the database.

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

VS Code uses the project’s `.venv` so Pylance can find packages such as Celery locally. Docker has its own Python installation. If VS Code remembers a different interpreter, run **Python: Select Interpreter** and select `.venv\Scripts\python.exe`.

In a second PowerShell terminal from the root run

```powershell
Set-Location web
$env:LIVE_API = "1"
node --test health.test.mjs
npm.cmd install
npm.cmd run dev
```

The server uses API_ORIGIN (default http://127.0.0.1:8000). The live test needs the running API. Stop the API and click Check again to verify the failure state.

## Day 6 · GitHub login

Use [localhost](http://localhost:3000) consistently in a browser that supports Secure cookies on localhost. Switching between localhost and 127.0.0.1 breaks the browser session. Use HTTPS outside local development.

1. [Register a GitHub OAuth App](https://github.com/settings/applications/new) under your account. A temporary name such as Student Copilot Local is fine. Leave device flow off.
2. Set the homepage to `http://localhost:3000` and the authorization callback to `http://localhost:3000/api/v1/auth/github/callback`. For a custom WEB_PORT, change both URLs to match.
3. Generate a client secret. Add `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` as separate key=value lines in the existing root .env. Preserve POSTGRES_PASSWORD. Keep values out of chat, Git, terminal history and screenshots. Only the API container receives the GitHub settings.
4. Run `docker compose up -d --build --wait` from the project root. After credential-only changes, `docker compose up -d --wait api` suffices. Avoid printing the resolved Compose configuration or callback URLs with query strings.
5. Choose **Continue with GitHub**, approve access, complete the four profile fields, then sign out. Open /api/v1/me on the web origin and expect 401. Sign in again and confirm the profile is still there.

### How sign-in works

Next.js forwards only the account routes to FastAPI, keeping browser requests on the same origin. GitHub handles the password. A temporary cookie and one-time state connect the callback to the browser that started login. PKCE pairs a public challenge with a private verifier so FastAPI can redeem the login code. FastAPI requests no extra scopes, reads the public account ID and username, and discards the GitHub token. See [GitHub's OAuth flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps).

PostgreSQL stores a hash of a new random session token. The browser keeps the token in an HttpOnly cookie. The profile page sends a separate CSRF token on writes, and the server checks the browser origin. Logout revokes the database session and clears the cookie. Profile data remains attached to the numeric GitHub ID.

Pending logins and rate limits live in one API process. Restarting it cancels unfinished logins. The local proxy shares a login limit across its users. Before deploying multiple instances, move this state to shared storage and configure trusted client IP forwarding.

### Automated checks

From the project root in PowerShell with the containers running, run the following. The identity tests simulate GitHub and never require real credentials. The final test starts an isolated Next server inside the web container and checks cookie and redirect forwarding.

```powershell
docker compose exec -T api python -m unittest
$env:LIVE_API = "1"
npm.cmd --prefix web test
Get-Content -Raw web/identity.test.mjs | docker compose exec -T web node --input-type=module -
```

## Day 7 · Onboarding and dashboard

Open [the student workspace](http://localhost:3000). After GitHub login, the web app checks the signed-in profile using GET /api/v1/me. Students with a missing degree, graduation year, location or target role see /onboarding. Saving all four fields opens /dashboard. The saved values determine which screen to show on the next visit. No extra onboarding flag is needed. FastAPI checks the session on every profile request.

Use **Edit profile** to update your details. **Cancel** discards the unsaved changes.

### Continuous integration

[GitHub Actions](.github/workflows/ci.yml) runs automated checks when this workflow is present on a push or pull request. A fresh runner builds the Compose stack with a temporary database password. The web build uses npm ci to install the exact versions in package-lock.json. GitHub login is simulated so the runner needs no OAuth credentials.

To reproduce the checks locally, build the stack as above and run the Day 6 automated checks plus the commands below. The PostgreSQL suite repeats the identity tests with temporary tables copied from the migrated schema. The connection closes after each test and discards its data.

```powershell
docker compose exec -T api python -m unittest postgres_identity
docker compose exec -T api alembic current --check-heads
docker compose exec -T -e LIVE_API=1 web npm test
```

For the manual browser check, try an empty submission, finish onboarding, edit a field and cancel, then save an edit. Sign out and open /dashboard to verify the sign-in screen. Sign in again and check that the updated profile appears without another setup step.

## Phase 2 · Day 8 · Choose GitHub projects

After signing in, find **GitHub projects** below the setup form or dashboard. Choose **Browse public repositories** to fetch ten names at a time. Use **Select** to save a project, reload and open **My selections** to check it was saved. **Remove** clears the local selection and leaves GitHub untouched.

The browser talks to FastAPI through Next.js. FastAPI uses the signed-in student's GitHub username and checks the numeric owner ID. The [public repository endpoint](https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user) lists repositories owned by this account. Organization projects and projects owned by teammates are outside this first version. GitHub's [unauthenticated request limit](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) is shared by clients on the same public IP. Saved selections can still be viewed and removed locally.

The repos table stores one row per student and selected GitHub repository. Repeated selections reuse the same row. A saved name may become stale if ownership or visibility changes. The worker rechecks access for each sync.

## Day 8.5 · Career preferences

On [the setup form](http://localhost:3000/onboarding) or through **Edit profile**, choose one to five target roles. Search by title or alias. Select a suggestion or use **Add** to enter a custom title. Use **Make primary**, **Up**, **Down** and **Remove** to arrange your choices. Removing the primary promotes the next role. Save the profile to apply changes. The dashboard lists your roles in priority order.

The roles table holds shared suggestions. Each student has an ordered list in user_target_roles. A standard choice links to the shared catalog, so two students can choose the same role independently. A custom title stays on that student's row. Priority 1 is primary. The API replaces the list in one database transaction so invalid changes leave the original order intact.

Migration 0003_target_roles copies a previous role to first place and leaves an empty profile empty. The original users.role column mirrors the primary for older clients. Downgrading to 0002_repos retains only the primary role. Back up preferences before any downgrade.

## Phase 2 · Day 9 · Check a repository for changes

Start the full stack with `docker compose up -d --build --wait`. In [the workspace](http://localhost:3000), select a public project, open **My selections** and choose **Sync**. The first successful check shows a file count and a link to the commit. Repeat the check without changing the project to see **Already up to date**. Refresh the list to see the last successful time after leaving the page.

### Follow the code in VS Code

1. [projects.tsx](web/app/projects.tsx) sends the selected GitHub ID and polls for progress. A request key lets the API recognize a repeated submission.
2. [sync.py](api/sync.py) checks the signed-in student and records a queued task in PostgreSQL. The browser gets a task ID immediately.
3. [worker.py](api/worker.py) uses Celery Beat and Redis to wake the worker every three seconds. The worker claims a due task and verifies the project is still selected, public and owned by the student.
4. The worker reads the [default branch commit](https://docs.github.com/en/rest/commits/commits#list-commits). A commit SHA identifies one revision. If it changes, the worker fetches the [Git tree](https://docs.github.com/en/rest/git/trees#get-a-tree) for that exact revision. Each file has its own identifier. A new path counts as added, a missing path counts as removed and a different identifier at the same path counts as modified. A rename counts as a removal and an addition.
5. [database.py](api/database.py) defines the saved path-to-identifier map. The worker saves the new index, commit, time and result together. A failed check leaves the last complete index intact.

Day 9 recorded file metadata only. The index skips symlinks, common generated directories, credential filenames and some binary extensions. Truncated trees and trees above 20,000 entries are rejected. Removing a project deletes its local index and report. Completed task summaries remain in the local database.

Run the focused tests with `docker compose exec -T api python -m unittest test_sync`. Run the PostgreSQL checks with `docker compose exec -T api python -m unittest postgres_identity`. The worker and Redis must be running for browser syncs.

## Phase 2 · Day 10 · Identify project technologies

Open **GitHub projects → My selections**, choose **Sync** on a selected public repository, then expand **Project technologies**. Sync once to populate an older selection even if the commit has stayed the same.

1. [The worker](api/sync.py) checks the latest commit. Each file has a Git identifier that changes when its contents change. Matching paths and identifiers let us reuse previous results. Deleted files drop out of the next successful report.
2. [The analyzer](api/analysis.py) counts recognized file extensions across eligible paths. It samples up to six files of at most 64 KiB each, prioritizing package.json, requirements.txt and pyproject.toml before Python source. It verifies each downloaded file against its Git identifier and discards the contents without running them.
3. [The dashboard](web/app/projects.tsx) distinguishes a package declared in a dependency list from a library imported in Python. Follow a file link to inspect the exact commit. A team project can declare FastAPI even if a teammate wrote the entire backend. Individual skill ratings require separate evidence.

The sample and technology catalog are limited. A missing label can mean the file was skipped or the library was unrecognized. Run `docker compose exec -T api python -m unittest test_analysis test_sync` to check the behavior with artificial repositories.

## Phase 2 · Day 11 · Compare project findings

Day 10 showed what the project uses now. Day 11 compares the last two different revisions you successfully analyzed. Open **GitHub projects → My selections → Project technologies → Changes in dependencies and imports** after syncing.

For example, suppose `app.py` switches from `import pandas` to `import flask`. The report links Flask to the current file and pandas to the previous file. Another file can still use pandas. These labels describe what the analyzer saw in each file.

|Dashboard label|Meaning|
|---|---|
|Newly detected|The current sample shows this technology at this path for the first time since the previous report.|
|No longer detected|Both versions were parsed and the newer one lacks this finding.|
|File left the index|The old path disappeared, for example after deletion or renaming.|
|File skipped or unreadable|The path still exists. The sample limit, file size or a parsing problem prevented a fresh check.|

[compare_sources](api/analysis.py) compares the technology names at each path. [The sync worker](api/sync.py) saves the latest comparison alongside the current report. Syncing the same commit preserves it. The next different revision replaces it. Removing the project clears both. Historical findings are excluded from the current list.

Run `docker compose exec -T api python -m unittest test_analysis test_sync` and `docker compose exec -T web npm test` to check the comparison and dashboard with synthetic examples.

## Phase 2 · Day 12 · Verify the sync lifecycle

Day 11 shows what changed. Day 12 tests whether the saved report stays accurate after repeated syncs, deletions and failures. [The sync tests](api/test_sync.py) call the API and run the worker's processing function directly. Simulated GitHub responses make the same changes reproducible without modifying a real repository.

|Action in the test|Expected result|
|---|---|
|Sync a project with `stats.py`, `index.ts` and `.env`|The reader verifies the Python file's size and Git identifier. The report shows pandas. The index excludes `.env`.|
|Sync the same revision again|The report stays identical. The worker skips the file tree and file download.|
|Delete `stats.py` in the simulated repository and sync|Only TypeScript remains. The comparison records where pandas used to appear. The current findings contain no pandas.|
|Disconnect the project|The selection, index, comparison and current report disappear. Task summaries contain no source paths.|

A separate test interrupts a two-project sync with an incomplete file list. Both projects keep their previous reports. A later successful sync updates both together. This all-or-nothing behavior is called **atomicity**.

Run the sync tests from the project root with the current API image running. The first command uses SQLite in memory. The second uses temporary PostgreSQL tables that disappear after each test.

```powershell
docker compose exec -T api python -m unittest -v test_sync
docker compose exec -T api python -m unittest -v postgres_identity.PostgreSQLSyncTest
```

These checks do not exercise live GitHub downloads or the Celery scheduler. Each finding describes a project. Phase 3 will address who contributed the code.

## Phase 3 · Day 13 · Inspect the latest author of a file

In **GitHub projects → My selections**, sync a selected public project and expand **Project technologies → Latest file changes**. Older reports gain history on the next sync, even if the repository has no new commits.

Phase 2 identified libraries in a sample of files. Now you can inspect the latest change to up to two sampled Python files containing recognized imports. For example, if a teammate wrote a FastAPI route and you fixed a typo yesterday, GitHub may list you as the latest author. Click **View commit** to see which lines changed. The report never awards a skill rating from that link alone.

1. [The worker](api/sync.py) asks [GitHub for commits](https://docs.github.com/en/rest/commits/commits#list-commits) for each eligible path, starting at the analyzed revision. This keeps the report consistent if new commits arrive during sync.
2. It compares the author’s numeric account ID with the signed-in student's GitHub ID. The committer may be someone else who applied the change. Names, email addresses and commit messages are discarded.
3. [The dashboard](web/app/projects.tsx) shows the account match and links to the file's latest commit. Merge commits and unclear authorship get separate labels. Dependency declarations alone are ineligible. Repeated syncs reuse available history for the same revision.

Run `docker compose exec -T api python -m unittest test_sync` and `docker compose exec -T web npm test` to verify the worker and rendered reports with synthetic examples.

## Phase 3 · Day 14 · Inspect a Python code change

Day 13 linked a file to its latest author. Day 14 looks at the change itself. Sync under **My selections**, expand **Project technologies → Latest file changes** and look for a commit linked to your account. Use **View commit** to review the actual edit.

For example, adding the following block introduces an `if` statement and a function call. The dashboard shows two added statements, one more call and one more control-flow construct.

```python
if ready:
    fetch()
```

[The worker](api/sync.py) considers up to two sampled Python files with recognized imports. For a student-linked commit, it checks the same path in the parent commit, which is the revision immediately before that change. This can differ from the last revision you synced. It checks Git identifiers, rejects incomplete trees and limits each file version to 64 KiB. An initial commit starts with an empty file. A missing path in an existing parent could mean a rename, so the worker leaves that comparison unresolved.

[The analyzer](api/contributions.py) uses Python's abstract syntax tree, a structured description of the code. It counts statements without executing the file. It ignores comments, formatting, imports, standalone constants and `pass`. Replacing one statement can count as one removal and one addition. Moving the same statements or changing their order can go undetected. A count measures neither correctness nor skill. The report saves counts and a category without saving source text.

Run `docker compose exec -T api python -m unittest test_contributions test_sync` to repeat the simulated comparisons. Run `docker compose exec -T web npm test` for the dashboard checks.

## Phase 3 · Day 15 · Review skill evidence from Python routes

Day 14 counted changes in Python code. Day 15 looks for one specific contribution in those changes, a new FastAPI or Flask route. A route connects a request such as GET /status to the function that handles it.

```python
from fastapi import FastAPI
app = FastAPI()

@app.get("/status")
def status():
    return {"ready": True}
```

Suppose the first two lines already existed and your latest commit added the rest. The analyzer follows the import to the app object, finds the new handler and links to line 4, where the decorator registers the route. A commit that only imports FastAPI or edits the old handler's response produces no new route finding.

Sync a selected public project and open **Project technologies → Latest file changes → Skill evidence for review**. The line link opens the exact file revision. Use **View commit** to check what changed. A result is a candidate for review. It does not establish correctness, authorship of every line or proficiency.

[The route detector](api/route_evidence.py) checks up to two sampled Python files whose latest change is linked to your account. It needs a recognized app or router constructed in the same file, a literal path, a new top-level handler name and a direct return with a value. It skips ambiguous names and can miss dynamic paths, cross-file setup, existing handler edits and returns inside nested blocks. It keeps up to eight findings per file. These belong to the latest change only and can disappear after another edit.

Run `docker compose exec -T api python -m unittest test_contributions test_sync` and `docker compose exec -T web npm test` to test detection, report updates and line links.

## Phase 3 · Day 16 · Keep evidence across edits

Under **My selections**, sync a public project and expand **Project technologies → Saved skill evidence**. Suppose you added a Flask route on line 12. Later a teammate adds comments above it. **Latest file changes** can now show the teammate while the saved link still opens line 12 in your original commit.

[The evidence table](api/migrations/versions/0006_evidence.py) holds that citation separately from the latest report. [The worker](api/evidence.py) identifies the route by a fingerprint computed from its file path, framework, decorator method and literal route pattern. The table stores no source text or literal route pattern.

|What happens on sync|What you see|
|---|---|
|Same file or matching route after an edit|One citation with the original link|
|Changed file outside the sample or unreadable|Citation hidden until the route can be checked|
|Route absent from a parsed file or file removed from the index|Citation retired|
|Sync fails|Last successful report and citations preserved|
|Project disconnected|Associated citations deleted|

The first sync can import findings still present in a Day 15 report. Earlier findings already overwritten by Day 15 cannot be recovered automatically. The detector treats a file rename or changed route pattern as a different route. Matching patterns do not establish who wrote the current handler body. Skill ratings are still pending.

Run `docker compose exec -T api python -m unittest test_sync postgres_identity.PostgreSQLSyncTest` to exercise both database backends using synthetic repositories.

## Phase 3 · Day 17 · Understand your skill ratings

Day 16 saved individual contributions. Day 17 groups eligible citations by framework and explains the resulting level. Open **Dashboard → Skill ratings → View supporting code** to inspect the original lines. Sync older projects once to record their fork status. A completed sync or removal refreshes ratings automatically.

Suppose you added two FastAPI routes and a teammate configured Redis. The dashboard can show **FastAPI · Level 1 · Medium confidence** with two links. Redis stays unscored. Adding a third route gives you another example of implementation. Progressing to Level 2 requires evidence that you also tested that work.

|Level|Evidence required for the same skill|
|---|---|
|1|An implementation linked to your account|
|2|Implementation and tests attributable to you in the same project|
|3|Implementation and attributable tests in at least two distinct projects|

Confidence describes how strongly the evidence supports the attribution. Linked implementation earns medium confidence. Independent review is required for high confidence. Unclear authorship stays unscored. The levels describe only the work observed in selected projects.

[The rating engine](api/ratings.py) calculates the current result from saved citations each time it is requested. Removing the last qualifying route removes the rating on refresh. Imports and dependency declarations alone cannot earn a rating. Forks and projects with unknown fork status are excluded while upstream comparisons are unavailable.

Day 17 supported Level 1 from live data. Run `docker compose exec -T api python -m unittest test_ratings postgres_identity.PostgreSQLRatingTest` to check the rules and account isolation.

## Phase 3 · Day 18 · Link a test to a route

After syncing, expand **Skill ratings → View supporting code**. Each qualifying implementation has a route link. A matching test adds a separate link to its assertion, the line that checks the expected result. Each link opens the commit that supplied that evidence.

Suppose you implemented a FastAPI GET route for `/status` in `main.py`. The following addition to `test_main.py` can support Level 2 when GitHub links both changes to you.

```python
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_status():
    response = client.get("/status")
    assert response.status_code == 200
```

[The detector](api/route_tests.py) reads Python syntax without importing or executing submitted code. It matches the application module and object, framework, HTTP method and literal path. A test for another endpoint, an unrelated assertion or a teammate’s test cannot raise your level. Level 3 requires a qualifying pair in two distinct eligible projects for the same skill. Confidence remains medium pending independent review. The rating describes test code found in the repository. It cannot tell whether the test passed.

The six-file sample reserves room for implementation and tests when available. History covers up to two Python files, including one eligible `test_*.py` or `*_test.py` file. The detector handles new, undecorated, parameterless `test_` functions using FastAPI TestClient or Flask test_client and a direct status-code equality assertion. It skips fixtures, dynamic URLs, routers with unresolved prefixes and edits to existing tests. A new file needs a clear baseline, such as an initial commit or a head commit without file removals or a matching parent blob.

Sync again after editing a project. The worker rechecks changed file versions, and removing the last matching test lowers the rating. It stores derived identifiers and citations without saving the test body. Run `docker compose exec -T api python -m unittest test_route_tests test_sync test_ratings` to repeat the simulated checks.

## Phase 3 · Day 19 · Correct a skill attribution

Day 18 linked a route and a matching test to your account. A commit can still give a misleading impression of who did the work. Day 19 lets you decide which contributions count.

1. Open [the dashboard](http://localhost:3000/dashboard) and expand **View supporting code** under a rated skill.
2. Check the route and test links. Each opens the original line on GitHub.
3. Choose **Exclude from ratings** if the work was credited incorrectly. This removes the route and its linked test together. The decision stays private. GitHub history stays intact.
4. Open **Excluded evidence** and choose **Restore to ratings** to reverse it. This list remains available even when the last rating disappears.

For example, start with three FastAPI projects, two with linked tests and one with only a route. Excluding each tested project’s only route in turn lowers Level 3 to 2 and then 1. Excluding the final route leaves the skill unrated. Restoring all three brings back Level 3 if the evidence is still current.

[The dashboard](web/app/projects.tsx) sends the desired exclusion state. [The API](api/ratings.py) verifies ownership and saves the choice. It calculates ratings from the remaining evidence on the next read, so there is no waiting for a sync. [The worker](api/evidence.py) preserves the decision while the same route citation exists. Deleting the route or removing the project retires that citation. A new citation starts included.

## Phase 3 · Day 20 · Developer Skill Passport demo

Day 19 let you correct individual contributions. Day 20 puts those same contributions into a project map. The graph answers two questions. Which projects support my rating? Which other skills did I demonstrate in the same project?

1. Sign in at [the dashboard](http://localhost:3000/dashboard). Under GitHub projects, select and sync a public, non-fork project with a supported FastAPI or Flask route you authored. A project with only dependencies should leave the passport empty.
2. In **Developer skill passport**, compare the project and route totals. Three routes from one repository count as one project. A route with a matching test counts once in each route total.
3. Under **Skill graph**, expand the route count beside a skill. Follow a file link to the original commit and line. A test link opens its own revision. The analyzer reads code without running the test.
4. Select the skill name to jump to its level, confidence and rationale. When two skills share a project, the rating links to the other skill. Sharing a project adds no points.
5. Open **View supporting code** and exclude a route. Its branch disappears if it was the last active route for that skill in the project. Restore it from **Excluded evidence**. The totals and links update with each decision.

### Demonstrate attribution without a GitHub account

With the local Docker stack running, use these simulated repositories for a repeatable demonstration.

```powershell
docker compose exec -T api python -m unittest -v test_sync.SyncTest.test_passport_team_project test_sync.SyncTest.test_passport_manifest_only test_ratings.RatingTest.test_related_requires_active_evidence_in_the_same_project
```

The team project credits the student's FastAPI route and links to line 3. The teammate's Flask route and Redis dependency remain project context. The second project lists all three packages and earns no rating. The last test shows how excluding the final shared route removes the connection while both skills still have evidence elsewhere.

Follow the data from [repository sync](api/sync.py) through [rating rules](api/ratings.py) to [the graph](web/app/passport.tsx). The API compares sets of project IDs for each pair of skills. The dashboard groups active citations by project ID and then skill. This keeps the graph in sync with the same evidence used to calculate ratings.

## Phase 4 · Day 21 · Job discovery foundation

Phase 3 built the student's skill passport. Phase 4 starts the other side of a future match by giving jobs from different sources a common format.

Imagine a board posts a Backend Intern opening in Pune with ID 42. A second download may have extra spaces in the title or express the same deadline in a different time zone. [Posting](api/jobs.py) cleans up labels and converts deadlines to UTC. The [database](api/migrations/versions/0008_jobs.py) separates the role from the source that supplied it.

|Incoming record|Result|
|---|---|
|Same provider, board and ID with equivalent content|Update the last-seen time and keep the revision|
|Same source with a changed description|Update the job and increase its revision|
|Different board using ID 42|Keep a separate job|
|A student's private import|Only that account can see it|
|Explicit closure or elapsed deadline|Hide the job from both list and detail reads|

After signing in, open [the job API](http://localhost:3000/api/v1/jobs?role=Intern&location=Pune). An empty list is expected before ingestion. Day 21 provides an internal storage function and read-only API. The provider connectors, private paste form, job browser and matching scores are future work.

Run the [sample scenarios](api/test_jobs.py) on temporary PostgreSQL tables with the stack running.

```powershell
docker compose exec -T api python -m unittest -v postgres_identity.PostgreSQLJobTest
```

## Phase 4 · Day 22 · Greenhouse job discovery

Day 21 provided shared storage. Day 22 supplies real openings from the [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs). The first board was [Razorpay Software Private Limited](https://job-boards.greenhouse.io/razorpaysoftwareprivatelimited). See Day 25 for additional defaults. Only configured public boards are read. No student information, application or API key is sent to Greenhouse.

1. Start the stack and run the first refresh with the commands below. The six-hour timer starts with the worker. The local timer resets when the worker container is recreated.
2. Sign in and open [all active jobs](http://localhost:3000/api/v1/jobs?limit=100) or [Bengaluru jobs](http://localhost:3000/api/v1/jobs?location=Bengaluru&limit=100). These are JSON responses. The dashboard job browser is future work.
3. Look at a listing's sources and open its original employer link to verify availability. The catalog includes all seniority levels. A listing does not imply eligibility.

```powershell
docker compose up -d --build --wait
docker compose exec -T worker python -m greenhouse
```

The command prints the number of accepted posts per board, including unchanged posts. A null count means that board failed and the command returns a nonzero exit code. Run it again to retry. The next scheduled refresh also retries configured boards.

To choose boards, set `GREENHOUSE_BOARDS` in the local ignored .env file. Use semicolon-separated `token=Employer name` entries for permitted boards. Omitting the variable selects the default. Set it to an empty string to disable new imports. Apply changes with `docker compose up -d --no-deps worker`. Removing a board from configuration leaves previously saved jobs in place.

The [importer](api/greenhouse.py) requests published postings with descriptions, converts HTML to plain text and skips general prospect pools. Each board saves in one database transaction. Repeating an unchanged posting updates its last-seen time. Timeouts, invalid records and incomplete responses leave that board's prior data intact. Missing posts alone do not close jobs, so some listings may stay visible after removal. This version does not infer deadlines, experience or eligibility from prose.

Run the [offline scenarios](api/test_greenhouse.py) with `docker compose exec -T api python -m unittest -v test_greenhouse postgres_identity.PostgreSQLGreenhouseTest`.

## Phase 4 · Day 23 · Lever and shared job discovery

Day 22 connected Greenhouse. Day 23 adds [Lever's public Postings API](https://github.com/lever/postings-api) to the same job list. [The adapter](api/lever.py) reads up to 50 postings per page on the global endpoint, validates the hosted links and keeps job descriptions, lists and closing text. [Shared feed code](api/feeds.py) saves a board only after all its pages succeed. A repeated post ID or failed later page cancels that board's refresh.

The worker refreshes both providers every six hours while running. The default Lever sites are [CRED](https://jobs.lever.co/cred), [Zeta](https://jobs.lever.co/zeta), [Fam](https://jobs.lever.co/fampay) and [Smarsh](https://jobs.lever.co/smarsh). To override them, set `LEVER_BOARDS` in the local ignored .env file. Use entries like `cred=CRED;fampay=Fam` or an empty value to disable new Lever imports. Use the same employer label on both providers for a shared employer.

```powershell
docker compose up -d --build --wait
docker compose exec -T worker python -m lever
docker compose exec -T api python -m unittest test_lever test_jobs postgres_identity.PostgreSQLLeverTest postgres_identity.PostgreSQLJobTest
```

After signing in, open [all jobs](http://localhost:3000/api/v1/jobs?limit=100) or [Bengaluru jobs](http://localhost:3000/api/v1/jobs?location=Bengaluru&limit=100). The JSON includes all seniority levels. Locations are employer labels, so searching Bengaluru does not include Bangalore.

### Why two sources can appear under one result

Imagine the same employer advertises a Pune internship on both boards. [The catalog](api/jobs.py) compares active public listings with matching employer, title and location. A single pair with matching description and compatible details appears once with both links. Several similar openings or different descriptions stay separate with `possible_duplicate` set to true. Private imports never participate.

This grouping happens before pagination and preserves each source record. If one description changes, both jobs can reappear separately. Even an exact text match is a heuristic, so check the original links before applying. A listing missing from a later feed can remain visible until reconciled.

## Phase 4 · Day 24 · Job discovery dashboard

Day 23 combined the feeds. Day 24 adds a signed-in [job browser](http://localhost:3000/dashboard#openings) and a stricter rule for what appears there.

1. Search by title and location, optionally choose an employer and source, then select **Search**. Clear restores all results. Location is a text match, so try both Bangalore and Bengaluru.
2. Select **View details** to request the current record. Review the job description, any duplicate warning, the destination host and the last time the feed contained the listing. Escape closes the dialog.
3. Follow the employer board link to check availability and apply yourself. The app never submits an application. LinkedIn and foundit open separate searches. They do not supply the cards.

[The dashboard API](api/openings.py) requires an active public job from a configured employer board, a matching provider URL and posting ID, and a successful observation within 24 hours. Only the latest complete snapshot counts. A successful empty feed clears that board from the dashboard. Failed downloads preserve the prior snapshot until it ages out. Refresh results reads the database. The worker checks providers every six hours while running.

After migration, earlier records stay hidden until refreshed. To refresh immediately after setup or a long shutdown, run the following in the project directory.

```powershell
docker compose up -d --build --wait
docker compose exec -T worker python -m greenhouse
docker compose exec -T worker python -m lever
```

The older /jobs catalog still includes history and private imports under its original access rules. Use /openings for dashboard results. A source check does not establish recruiter identity or guarantee hiring status. Confirm details on the company's careers page and never pay to apply.

## Phase 4 · Day 25 · Student job requirements

Day 24 checked where a posting came from. Day 25 helps you interpret what the employer asks for. The default Greenhouse list now also includes CloudSEK, Instawork, Zinnov, Enterpret, Karya and CommerceIQ. An existing GREENHOUSE_BOARDS override still takes precedence.

1. Open [Job openings](http://localhost:3000/dashboard#openings). Set **Career stage** to Internship or Fresher / entry level. Choose **Work mode** if needed and select **Search**. Clear filters to include jobs with missing or ambiguous wording.
2. Open **View details**. Compare the experience phrases and graduation wording with the full description. A student whose saved year is 2027 will see a mention for “Batch of 2026–2028”. A matching year alone cannot establish eligibility.
3. Check the external posting. The app highlights some requests for fees or private credentials before the application link. An absent warning cannot prove safety. See the [FTC guide to job scams](https://consumer.ftc.gov/consumer-alerts/2025/07/job-scammers-are-looking-hire-you).

[The extractor](api/job_signals.py) runs locally on import. It looks for explicit internship titles, fresher wording, selected experience ranges starting at zero, graduation cohorts and workplace descriptions. The provider's work mode takes precedence. An interview held remotely does not establish remote work. The signed-in student's year is compared only when reading the dashboard. A different year never hides the job.

These rules cover selected English phrases and can miss requirements or misinterpret exceptions. The raw description remains available. The Day 24 refresh commands populate older records after migration. Repeat the offline examples with `docker compose exec -T api python -m unittest test_job_signals test_openings`.

## Phase 4 · Day 26 · Private job imports

Day 25 analyzed opportunities from public boards. Day 26 lets you use the same checks for a job you find elsewhere, including LinkedIn, foundit, Naukri, Internshala or a company's careers page.

1. Sign in and expand **Private imports** above [Job openings](http://localhost:3000/dashboard). Paste a description you are allowed to save. Omit personal details and private sign-in links.
2. Optionally enter a public HTTPS source URL. Use **Add job details** to supply a title, employer, location and deadline in your local time. Explicit fields take priority. Otherwise the app looks for labelled lines and uses the first line as the fallback title.
3. Select **Save & analyze**. Compare the original wording with the extracted requirements and any warnings. The app stores a private copy and never visits the pasted URL. Confirm availability and authenticity independently before applying.
4. Reopen the saved job after refreshing. Select **Remove import**, then **Delete permanently** to delete your copy. An expired copy remains in your library with a deadline warning and leaves the active job list.

Try this fictional description without a source link.

```text
Backend Intern
Company: Example Labs
Location: Pune
Class of 2027
0–1 year of experience
Work mode: hybrid
```

[The import API](api/manual_jobs.py) looks for an existing private copy using the source URL without common tracking parameters or, if no URL is supplied, normalized title, employer, location and description. A duplicate opens the saved copy and leaves its text unchanged. Imports with and without a link use separate identities. The same job saved by another student is independent. [The library](web/app/imports.tsx) keeps these unverified copies separate from the public boards.

Run the private import checks without touching student data.

```powershell
docker compose exec -T api python -m unittest test_manual_jobs postgres_identity.PostgreSQLImportTest
```

## Phase 5 · Day 27 · Read the skills in a job

Day 26 let you save a private posting. Now open a saved import or a public opening and expand a skill under **Skills in this posting**. Check the quoted title or description line against the full listing.

Try a description with “Required: JS, SQL” and “Preferred: Docker” on separate lines. The dictionary in [skill_rules_v1.py](api/skill_rules_v1.py) gives JS and JavaScript the same ID so a future comparison counts the skill once. The strongest label wins when a skill repeats. A plain mention, negation or alternative can land in the uncertain group. English wording and headings are clues and complex lists can be misread. Unrecognized words stay in the original text.

[jobs.py](api/jobs.py) updates the evidence when the title or description changes. [SkillRequirements](web/app/skill-requirements.tsx) displays it on both screens. Job text never awards personal skills or changes your eligibility. Match scores come later.

## Phase 5 · Day 28 · Compare a job with your passport

Day 27 identified skills in a posting. Day 28 checks what your own projects demonstrate for each required and preferred skill. Open a public job or private import and expand a skill to compare the original wording with the passport evidence. If you exclude or restore a citation, reopen the job to recalculate.

To try the comparison, paste these lines as a private practice listing. This example is fictional.

```text
Practice backend internship
Company: Example
Required: FastAPI, Python
Preferred: Flask
Our stack: Docker
```

With one level 1 FastAPI rating and no Python or Flask evidence, required coverage is 25%. FastAPI contributes half a point and Python contributes zero across two required skills. Preferred coverage is 0% for Flask. Docker is a mention and stays out of both groups.

Day 28 assessed FastAPI and Flask. Day 29 adds Python. **Not assessed** means the tool lacks a rating rule. **No current evidence** means it has a rule but found no eligible citation. Neither tells you what a student cannot do. When a whole group is outside the passport, the dashboard explains that limitation in place of a percentage.

[matching.py](api/matching.py) reads current ratings after the API checks access to the posting. [skill-requirements.tsx](web/app/skill-requirements.tsx) shows one example route and a linked test when available. No personal data is written to shared jobs. Coverage measures documented evidence only. Eligibility, ordering and the overall fit score remain unchanged.

## Phase 5 · Day 29 · Python in the Developer Skill Passport

Day 28 could recognize Python in a job. Now a project sync can also find Python work linked to your GitHub account. Sync a selected project, expand Python in the passport and check the original commit. Exclude mistaken attributions in Skill ratings. Reopen a job to see the updated comparison.

For example, consider this function in `calc.py`.

```python
def cap(value):
    return value if value < 5 else 5
```

It reads an argument, makes a decision and returns a result. [The Python detector](api/python_evidence.py) reads the syntax tree, a structured representation of the code. It compares function names and bodies with the previous version of the file. Renaming the same body, importing a package or adding a comment earns no new evidence.

A new test in `test_calc.py` can provide a second citation.

```python
from calc import cap

def test_cap():
    assert cap(9) == 5
```

[The test matcher](api/route_tests.py) connects the imported function to a direct equality check against a literal. The app does not run student code. Level 1 requires a qualifying implementation. Level 2 requires a linked test attributed to the student. Level 3 requires tested work in two projects. With level 2 Python, the Day 28 example rises from 25% to 75% required coverage.

**Limits.** Sync samples up to six files of at most 64 KiB each and checks the latest file commit for at most two paths. It can miss older work. It compares a regular commit with the same path in its parent, or a root commit with an empty baseline. Missing implementation paths in a parent, merges and ambiguous authorship cannot establish attribution. A GitHub author link cannot establish originality. The current rule targets undecorated, synchronous, top-level functions. It can miss methods and changes to existing functions. A rewritten body may invalidate earlier evidence.

## Phase 5 · Day 30 · SQL and PostgreSQL evidence

Day 29 assessed Python functions. Day 30 uses the same GitHub authorship checks on standalone SQL. Sync a selected project, open **Project technologies** and review **Latest file changes**. The passport links to the original query. You can exclude SQL and PostgreSQL attributions independently.

This example counts applications per employer.

```sql
SELECT employer, count(*)
FROM applications
WHERE submitted_at IS NOT NULL
GROUP BY employer;
```

The filter, aggregate and grouping support SQL. A join can also qualify. The example below selects each employer's latest application using a PostgreSQL dialect feature.

```sql
SELECT DISTINCT ON (employer) employer, submitted_at
FROM applications
ORDER BY employer, submitted_at DESC;
```

The second query can support SQL and PostgreSQL. Both skills link to the same implementation, counted once in the passport. DISTINCT ON and selected JSONB functions suggest PostgreSQL usage. They cannot verify the actual engine.

[The detector](api/sql_evidence.py) uses pglast to read statement structure without running queries. It compares normalized queries with the parent file, ignoring comments, formatting and literal-only edits. It retains hashes and short feature labels instead of query text or values. It skips comparisons where a previous SELECT disappeared, and skips SELECTs starting on the same line as another SELECT.

The six-file sample allows up to 64 KiB per file. History checks cover up to two Python files plus one qualifying SQL file. A newly added SQL path requires an unambiguous addition at the checked revision or a root commit. Detection currently covers standalone SELECT statements parsed by PostgreSQL's grammar. Embedded strings, ORM calls, writes and other dialects may go unrecognized. Query test linking is unavailable, so each database skill can earn level 1 at most.

## Phase 5 · Day 31 · Explainable job ranking

Select **Show all locations** to clear the city and see all matching openings in one list. The other filters and sort order stay in effect. **Search** returns to paged results. To include graduation-year mismatches too, choose **Newest first** with the default graduation filter.

Day 30 added SQL and PostgreSQL evidence. Day 31 turns the passport comparison into an ordered list. On the [dashboard](http://localhost:3000/dashboard#openings), choose **Best skill fit** and **Scored jobs only**, then select **Search**. Open a job to inspect the weights, evidence gaps, posting text and links to your code. Use **Newest first** to see the full catalog, including year mismatches.

For a job requiring SQL and PostgreSQL and preferring Flask, suppose you have level 1 in both database skills and no Flask evidence. Required coverage is 50% and preferred coverage is 0%. The score rounds (50 × 60 + 0 × 25) / 85 to **35%**. If the posting had no preferred skills, required coverage would carry the entire score. The planned semantic comparison has no live input yet.

**0%** means at least one listed skill can be assessed and the passport currently shows no credit. **Unranked** can mean the posting has no clear skill priorities, all listed skills are outside the passport, or a warning or eligibility restriction applies. An expired private import also stays unranked. A score measures documented skill evidence. It cannot predict hiring outcomes.

**Year matches** checks an explicit single graduation year only. **Check eligibility** keeps uncertain cases visible, including preferences, ranges and missing profile data. A plain “Class of 2027” stays uncertain. “Class of 2027 only” can rule out a student graduating in 2028. Always check other conditions, such as degree, work authorization and experience, on the employer's page.

[ranking.py](api/ranking.py) calculates scores per request and sorts before pagination. [job-fit.tsx](web/app/job-fit.tsx) explains them. A profile year change, completed sync, project removal or evidence decision refreshes dashboard rankings. Private imports stay separate from the public openings dashboard.

## Git in this workspace

This workspace restricts writes to .git. The local repository uses .local-history instead. From the project root in PowerShell use

```powershell
git --git-dir=.local-history --work-tree=. status
git --git-dir=.local-history --work-tree=. log --oneline
```

Use the same options for add and commit. Keep .local-history with this folder. The GitHub remote is configured as origin.
