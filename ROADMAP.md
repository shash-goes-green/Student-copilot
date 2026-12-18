# Delivery plan
54 working days at four hours per day, six days per week. External approvals may extend this estimate.

## Phase 0 · days 1–3
1. Review the vision, scope and team-project example.
2. Walk through the architecture, ER diagram, contracts and privacy controls.
3. Review scoring fixtures, confirm the GitHub owner and visibility, create the remote and publish the backlog. Begin Phase 1 only after review.

## Proposed GitHub milestones
- M1 — Foundation Ready (day 7). Authentication, database and application skeleton.
- M2 — Developer Skill Passport (day 20). GitHub analysis and evidence-backed skill graph. Your first independently demonstrable product.
- M3 — Career Discovery Platform (day 31). Real job listings and personalized job matching.
- M4 — Career Intelligence Platform (day 41). Skill gap recommendations and tailored resume generation.
- M5 — Complete Student Copilot (day 46). End-to-end application workflow.
- M6 — Public Release v1.0 (day 54). Deployed, evaluated and documented product.

## Development issues
Each row is a proposed issue. Include tests and update documentation in every change.

|Phase|Days|Milestone|Title|Acceptance check|
|---|---|---|---|---|
|1|4–7|M1|Implement GitHub login and profile persistence|Log out, sign back in and verify the same profile with a new session|
|2|8–12|M2|Build incremental repository sync|Run twice then delete a file and verify retired evidence|
|3|13–20|M2|Implement attributable skill ratings|Pass team-project and dependency-only fixtures and link each rating to commits|
|4|21–26|M3|Normalize permitted job feeds and manual imports|Merge duplicates, expire closed jobs and aim for 200 genuine active listings where available|
|5|27–31|M3|Rank eligible jobs|Reproduce the API example and isolate uncertain eligibility|
|6|32–35|M4|Simulate skill improvements|Show changed jobs and a project recommendation without mutating ratings|
|7|36–41|M4|Validate and export tailored resumes|Block invented claims and verify PDF text|
|8|42–46|M5|Track reviewed applications|Exercise email, portal and manual routes with history and reminders|
|9|47–54|M6|Pilot and deploy the installable PWA|Record evaluation results, restore backup and test a public deployment|

## Phase 1 sequence
- Day 4 — Scaffold Next.js and FastAPI, Compose and environment templates. Verify web-to-API health check.
- Day 5 — Set up PostgreSQL, pgvector, SQLAlchemy and Alembic. Test migrations up and down.
- Day 6 — Implement OAuth, logout and protected profile endpoints. Test session invalidation.
- Day 7 — Add onboarding, dashboard shell and CI. Run the returning-student scenario.

### Day 6 verification · 14 December 2026

Passed the live GitHub sign-in test on local Docker Compose. A temporary target role survived logout and a second GitHub login. Reloading after logout kept the browser signed out. PostgreSQL showed one profile, one revoked session and one new active session. The temporary field was cleared and verified after reload. The Day 7 scenario will also cover onboarding and the dashboard.

### Day 7 verification · 14 December 2026

The live returning-student scenario passed with GitHub and PostgreSQL. Verified required fields, keyboard navigation, saving, cancelling an edit, signing out, protected dashboard access and profile persistence after signing in again. Checked onboarding and dashboard widths at 360, 768 and 1440 px. Restored the original blank fields. The production build and local workflow checks passed. The first hosted CI run requires publishing the workflow.

### Day 7 hosted verification

GitHub Actions [run 49358869275](https://github.com/shash-goes-green/Student-copilot/actions/runs/49358869275) passed for dd18421 on main.

## Phase 2 · Day 8

Implemented public repository discovery, pagination and per-student selection. Verified live browsing on two pages, persistence after reload and removal. The repository list fit 360, 768 and 1440 px widths. The local API and PostgreSQL tests cover privacy, ownership, duplicate selection and GitHub failures. Next, recheck selected repositories before sync and track the last successfully processed revision.

GitHub Actions [run 49360560321](https://github.com/shash-goes-green/Student-copilot/actions/runs/49360560321) passed for Day 8 commit cf9ee25 on main.

## Day 8.5 · Multi-role career preferences

Added one to five ranked preferences, searchable suggestions, aliases and private custom titles. Verified migration, duplicate checks, profile isolation, reordering, cancellation and persistence. Tested the form at 360, 768 and 1440 px. Role-specific scoring and recommendations remain later milestones.

GitHub Actions [run 49362457380](https://github.com/shash-goes-green/Student-copilot/actions/runs/49362457380) passed for Day 8.5 commit 49ef947 on main.

## Phase 2 · Day 9 · Repository revision checks

Verified the first and repeated sync through the live browser, Celery, Redis, GitHub and PostgreSQL. Automated fixtures cover additions, edits, deletions, incomplete results, retries, request replay, cross-account isolation and removal before processing. Source parsing and evidence retirement are later Phase 2 work.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49369767213) passed for Day 9 commit a4130e0 on main.

## Phase 2 · Day 10 · Project technology reports

Added language counts, sampled dependency declarations and Python imports, with links to the analyzed revision. Sync reuses unchanged findings and removes deleted paths. Local tests used synthetic repositories for content analysis and the dashboard. A live GitHub file download remains unverified. Personal contribution assessment belongs to Phase 3.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49417164780) passed for Day 10 commit 37c04ed on main.

## Phase 2 · Day 11 · Changes in project findings

Compare dependencies and imports per file across the latest two analyzed revisions. Retire old observations from the current report and distinguish missing paths from skipped files. Keep the last comparison through unchanged syncs and failed retries. Test with simulated edits, deletions, unreadable files and sample changes.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49615972664) passed for Day 11 commit c8ef077 on main.

## Phase 2 · Day 12 · Integration and validation

The Phase 2 acceptance scenario passed on SQLite and temporary PostgreSQL tables. Three syncs used two file trees and one file download. An unchanged revision produced no duplicates. Deleting the sampled file retired its finding from the current report. Disconnecting removed the saved report. A separate two-project test verified atomic failure and recovery.

The [Day 12 walkthrough](README.md#phase-2--day-12--verify-the-sync-lifecycle) describes the simulated GitHub responses and how to repeat the tests. Live GitHub file downloads remain unverified. Phase 3 begins with distinguishing project technologies from individual contributions.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49617237976) passed for Day 12 commit 0b72c62 on main.

## Phase 3 · Day 13 · File history and account matching

Added commit links for up to two sampled Python files with recognized imports. Compare the GitHub author account with the signed-in student and label merge or uncertain results separately. Local tests simulated GitHub responses, including a teammate's work committed by the student and a temporary rate limit. Live file history remains unverified. Inspecting implementation changes and assigning skill ratings remain future steps.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49618560319) passed for Day 13 commit 2ff5a47 on main.

## Phase 3 · Day 14 · Python contribution analysis

Compare student-linked Python changes with the same file in the parent commit. Show statement counts and changes in calls and control flow alongside the commit link. Local tests used simulated GitHub responses to cover minor edits, missing paths and recovery after an incomplete tree. Live GitHub comparisons and mapping edits to individual skills remain unverified.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49621194584) passed for Day 14 commit 4414087 on main.

## Phase 3 · Day 15 · Skill-specific evidence

Added reviewable FastAPI and Flask route findings for student-linked changes, with direct links to the decorator line. Tests cover aliases, existing routes, import-only changes, account separation, refreshing older reports and repeat syncs. GitHub responses were simulated. Live repository verification, longer-term evidence history, disputes and skill ratings remain future work.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49622879544) passed for Day 15 commit 0b52cae on main.

## Phase 3 · Day 16 · Persistent route evidence

Keep original FastAPI and Flask citations across later changes. Recheck route identity when the file changes, hide unverified citations and remove those whose route or file disappears. Tests use simulated repositories and cover migration, backfill, duplicates, teammate edits, isolation, failed syncs and disconnects. Personal ratings and disputes remain future work.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49626254315) passed for Day 16 commit 420d0d8 on main.

## Phase 3 · Day 17 · Skill ratings and confidence

Derive personal FastAPI and Flask ratings from active, student-linked route citations. The dashboard shows the rationale and original code links. Local tests cover account isolation, stale evidence, dependency-only projects, fork exclusion, removal and the higher-level rules with synthetic inputs. Live test attribution, independent review and disputes remain future work.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49630986075) passed for Day 17 commit 73c0048 on main.

## Phase 3 · Day 18 · Test evidence and attribution

Link student-authored Python status assertions to active FastAPI and Flask route citations. Count distinct projects with a linked pair for Levels 2 and 3. The dashboard links both commits. Local checks simulated GitHub responses and covered attribution, mismatched requests, repeat syncs, route edits, test deletion and stale evidence. Live GitHub attribution and independent review remain unverified. Student code is never executed.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49823436204) passed for Day 18 commit 82caee6 on main.

## Phase 3 · Day 19 · Evidence review and disputes

Students can privately exclude and restore a route with its linked test. The dashboard recomputes ratings through the API and keeps excluded citations available for review. Local tests covered ownership, repeat decisions, sync persistence and restoration using synthetic repositories. Disputes are self-service and do not notify GitHub or a reviewer.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49825357506) passed for Day 19 commit 52bc48e on main.

## Phase 3 · Day 20 · Developer Skill Passport (M2)

The dashboard groups active citations by project and skill, links to original code and shows related skills backed by work in a common project. Team and dependency-only fixtures passed locally on SQLite and PostgreSQL with simulated GitHub responses. The [demo](README.md#phase-3--day-20--developer-skill-passport-demo) covers inspection, exclusion and restoration. Personal ratings currently cover FastAPI and Flask. The student cohort evaluation remains separate.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/49827897490) passed for Phase 3 Day 20 commit 596f582 on main.

## Phase 4 · Day 21 · Job storage and normalization

Store complete job snapshots with provider identities, private ownership and revision tracking. Signed-in students can query active jobs by title and location through the API. SQLite and PostgreSQL tests use synthetic records. Live feed adapters, manual input, cross-provider duplicate review and the discovery interface remain ahead.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50122900803) passed for Phase 4 Day 21 commit 7771652 on main.

## Phase 4 · Day 22 · Greenhouse integration

Read configured public boards every six hours and on demand. The first live Razorpay import saved 25 shared jobs. A second refresh kept all 25 IDs and revisions and advanced every last-seen timestamp. This is a snapshot count, not a guaranteed inventory. Offline tests cover repeat imports, edits, malformed responses, timeouts, board isolation and rollback. Lever, cross-provider duplicate review, stale listing reconciliation and the job browser remain ahead.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50124648098) passed for Phase 4 Day 22 commit a4ff2e3 on main.

## Phase 4 · Day 23 · Lever and multi-employer discovery

Imported 68 Lever postings from four employers. A second refresh preserved all IDs and revisions. The combined public query returned 93 records including 25 Greenhouse jobs. The live boards had different employers, so automated fixtures verified cross-provider grouping, uncertain matches, private isolation and separation after edits. Counts describe this run only.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50130658076) passed for Phase 4 Day 23 commit 7b7fb28 on main.

## Phase 4 · Day 24 · Job discovery dashboard

Added a responsive dashboard with filters, six results per page, details, board links, observation times and duplicate warnings. All five feeds refreshed with 93 qualifying listings during the live check. Browser scenarios used a synthetic profile and sample postings at 360, 768 and 1440 pixels. LinkedIn and foundit are external searches only.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50133156679) passed for Phase 4 Day 24 commit c21d0ac on main.

## Phase 4 · Day 25 · Job quality and student eligibility

The combined refresh returned 237 dashboard postings across 11 employers. The rules identified 18 internships and 7 fresher or entry-level roles. These counts describe the observed snapshot. Graduation-year comparisons and caution notices were tested with synthetic examples because the live postings produced no matches for those rules. A label never establishes overall eligibility. Mobile, tablet and desktop checks covered the filters and details.

[GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50135726288) passed for Phase 4 Day 25 commit b340d30 on main.

## Phase 4 · Day 26 · Private imports and phase review

Students can paste, analyze, reopen and remove unverified private jobs. Tests covered account separation, duplicate detection, retries, expiry, safe rendering and deletion. The dashboard walkthrough used an isolated student and real API handlers at three screen widths. The public refresh returned 237 results across 11 configured employers, with no private entries or repeated IDs across pages. This is a snapshot count. Current board presence does not guarantee a vacancy remains available.

Phase 4 completes job discovery. Phase 5 starts matching by identifying required and preferred skills, retaining the employer's wording and separating unknown eligibility from confirmed mismatches.

## Phase 5 · Day 27 · Job skill extraction

[Day 26 passed GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50268384189). Day 27 assigns stable identifiers to the 30 skills below. Migration 0011_job_skills fills existing jobs. Public and private details show required, preferred and uncertain mentions with the original wording. Keep version 1 reproducible for migration replay. Ship dictionary changes with a new version and a fresh extraction.

## Phase 5 · Day 28 · Skill matching and gap analysis

[Day 27 passed GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50272979305). Public openings and private imports now compare required and preferred skills against the signed-in student's current passport. The dashboard separates partial evidence, covered skills, absent evidence and skills beyond the current rating rules. Unclear mentions never affect coverage.

The Day 28 local snapshot contained 237 public openings. Only 24 had recognized required or preferred skills and none of those groups included FastAPI or Flask. Python and SQL appeared in six listings each. Recommended for Day 29 — expand evidence rules starting with authored Python work and evaluate the extraction on a sample before ranking.

## Phase 5 · Day 29 · Authored Python functions

[Day 28 passed GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50274334062). The passport now accepts Python function citations and direct test assertions. A sync can check files without framework imports. Job comparisons reflect the student's current eligible evidence.

## Phase 5 · Day 30 · SQL and PostgreSQL assessment

[Day 29 passed GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50277303225). Standalone query citations now support separate SQL and PostgreSQL ratings. Both are capped at level 1. The local sample grew from 6 to 14 openings with at least one assessable required or preferred skill.

## Phase 5 · Day 31 · Explainable job ranking

[Day 30 passed GitHub Actions](https://github.com/shash-goes-green/Student-copilot/actions/runs/50279035808). The M3 dashboard orders public openings by documented skill fit, filters explicit graduation requirements and keeps uncertain cases available for review. The score uses the two live skill components. The optional semantic component was tested with the documented fixture only. Student relevance evaluation remains pending.

Recommended Phase 6, Day 32 — preview how a proposed skill improvement changes an opening's score. Run the same scoring function on a copy of the passport and verify that the student's actual ratings and evidence remain unchanged.

## Initial taxonomy
- Programming — Python, Java, JavaScript, TypeScript, C, C++
- Frontend — React, Next.js, HTML, CSS, Tailwind
- Backend — FastAPI, Flask, Django, Spring Boot, Express
- Databases — PostgreSQL, MongoDB, MySQL, Redis, SQL
- DevOps — Docker, Kubernetes, Jenkins, GitHub Actions, Git
- AI/ML — NLP, PyTorch, scikit-learn, TensorFlow


Phases 2 and 3 feed Phase 5 alongside Phase 4. Freeze canonical skill identifiers before matching. Postpone language model integration until evidence tests pass.
