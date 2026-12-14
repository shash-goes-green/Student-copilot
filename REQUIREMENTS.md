# Product requirements
Primary user — a student applying for Indian internships or entry-level software jobs with individual or shared projects. Success means they can explain every claim to an interviewer.

## MVP acceptance tests
|ID|Student action|Observable result|
|---|---|---|
|F1|Sign in with GitHub, enter degree, graduation year, location and one to five ranked target roles, then sign in again|Profile and order persist and logout invalidates the old session|
|F1a|Search suggestions, add a custom role, promote, reorder and remove roles|The first choice is primary. Duplicate choices and a sixth role are rejected. Custom entries stay private.|
|F2|Select public repositories and resync|Only selected repositories are processed. Unchanged revisions create no duplicates|
|F3|Inspect a skill and dispute an attribution|Show contribution links, rating, confidence and rationale. Excluded evidence stops affecting downstream results|
|F4|Browse permitted Greenhouse and Lever listings or paste a description|Show source, role, location, eligibility and deadline. Merge duplicates and hide closed jobs|
|F5|Inspect a ranked job|Explain eligibility, score components, matched skills and evidence gaps. Keep unknown eligibility visible for review|
|F6|Choose a role and simulate adding a skill|Show affected jobs, effort estimate and a project suggestion without altering verified skills|
|F7|Edit a master resume and tailor it to one job|Review each claim and export a versioned PDF. Block unsupported technical claims|
|F8|Review an email draft and attachment, open an official portal or record a manual application|Only confirmed actions change status. Show history, counts and upcoming deadlines|
|F9|Install the PWA, disconnect a repository or delete account|Mobile flow works and removed evidence cannot support future claims|

## Quality goals
Test at 360, 768 and 1440 px with keyboard navigation and labelled controls. Proposed budgets on a seeded 200-job dataset are p95 under 500 ms for cached lists and under one second to acknowledge sync. Measure at ten concurrent students. Show retryable failures and last successful sync. Require owner isolation and zero unsupported claims in audited exports.

## Boundaries
Manual drafting and sending always work. Direct Gmail sending depends on approval and per-message consent. Defer private repository access, advanced simulation, extensions, push alerts, Telegram, two-week study plans and native apps. Exclude payments, social feeds, multi-college administration, automatic portal submission and invented accomplishments.
