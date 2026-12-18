import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ProjectReport, RatingList } from "./.next/report-test/projects.js";
import { Passport } from "./.next/report-test/passport.js";
import { JobCard, JobDetails } from "./.next/report-test/openings.js";
import { PrivateDetails } from "./.next/report-test/imports.js";

test("pasted jobs stay unverified, render safe text and label expired deadlines", () => {
  const job = {title: "Trainee", employer: "Example", source_url: "https://example.org/jobs/1",
    deadline: "2020-01-01T00:00:00Z", description: "<script>unsafe()</script>",
    signals: {experience: [], graduation_text: [], warnings: {payment: "Pay a registration fee"}}};
  const html = renderToStaticMarkup(createElement(PrivateDetails, {job}));
  assert.match(html, /Private import · Unverified/);
  assert.match(html, /Deadline passed/);
  assert.match(html, /Open example.org/);
  assert.match(html, /Pay a registration fee/);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /<script>|View &amp; apply/);
  job.source_url = null;
  assert.doesNotMatch(renderToStaticMarkup(createElement(PrivateDetails, {job})), /href=/);
});

test("both detail views group skills and safely quote evidence", () => {
  const job = {title: "Engineer", employer: "Team", description: "Example", sources: [],
    signals: {experience: [], graduation_text: [], warnings: {}},
    skill_requirements: [{slug: "javascript", name: "JavaScript", category: "Programming",
      priority: "preferred", source: "description", line: 4, original_text: "JS preferred <script>"}]};
  for (const component of [JobDetails, PrivateDetails]) {
    const html = renderToStaticMarkup(createElement(component, {job}));
    assert.match(html, /Preferred.*JavaScript.*Description · line 4.*JS preferred &lt;script&gt;/);
    assert.doesNotMatch(html, /<script>|<h5>Required/);
    assert.match(renderToStaticMarkup(createElement(component, {job: {...job, skill_requirements: []}})),
                 /No skills recognized/);
  }
});

test("passport comparison distinguishes partial, unsupported and absent evidence on both screens", () => {
  const job = {title: "Developer", employer: "Team", description: "Example", sources: [],
    signals: {experience: [], graduation_text: [], warnings: {}},
    skill_requirements: ["fastapi", "docker", "flask", "python"].map((slug, i) => ({
      slug, name: slug, priority: ["required", "required", "preferred", "mentioned"][i],
      source: "description", line: 1, original_text: slug
    })),
    skill_match: {
      required: {coverage: .25, items: [
        {slug: "fastapi", state: "partial", level: 1, citation: {project: "me/demo", url: "https://github.com/me/demo"}},
        {slug: "docker", state: "unassessed"}
      ]},
      preferred: {coverage: 0, items: [{slug: "flask", state: "missing_evidence"}]}
    }};
  for (const component of [JobDetails, PrivateDetails]) {
    const html = renderToStaticMarkup(createElement(component, {job}));
    assert.match(html, /25% evidence coverage/);
    assert.match(html, /Partial evidence.*View route in me\/demo.*Not assessed.*No current evidence/);
    assert.equal((html.match(/skill-state /g) || []).length, 3);
  }
  job.skill_match.required.items[0] = {slug: "fastapi", state: "covered", level: 2,
    citation: {project: "me/demo", url: "https://github.com/me/demo", test_url: "https://github.com/me/demo/test"}};
  job.skill_match.required.coverage = .5;
  assert.match(renderToStaticMarkup(createElement(JobDetails, {job})), /Covered.*View linked test/);
  job.skill_requirements = job.skill_requirements.slice(1, 2);
  job.skill_match.required = {coverage: 0, items: [{slug: "docker", state: "unassessed"}]};
  job.skill_match.preferred = {coverage: null, items: []};
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /Outside current passport coverage/);
  assert.doesNotMatch(html, /0% evidence coverage/);
});

test("cards and details explain scores, zero evidence and excluded years", () => {
  const job = {title: "Developer", employer: "Demo", sources: [], score: 35, eligibility: "unknown",
    gaps: ["fastapi", "sql"], breakdown: {required: .5, preferred: 0, semantic: null}};
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /35% skill fit.*Check eligibility.*FastAPI, SQL.*50% coverage × 60\/85.*0% coverage × 25\/85/);
  const card = renderToStaticMarkup(createElement(JobCard, {job: {...job, score: 0}}));
  assert.match(card, /0% skill fit/);
  assert.doesNotMatch(card, /Unranked/);
  const failed = renderToStaticMarkup(createElement(JobCard, {job: {...job, score: null, eligibility: "fail",
    required_year: 2026, unranked_reason: "graduation_year"}}));
  assert.match(failed, /Unranked.*Year mismatch.*2026/);
  assert.doesNotMatch(failed, /% skill fit/);
});

test("job cards show source freshness and warn about possible duplicates", () => {
  const job = { title: "Engineer", employer: "Team", possible_duplicate: true,
    sources: [{ provider: "lever", url: "https://jobs.lever.co/team/abc", last_seen: "2026-01-01T12:00:00Z" }] };
  const html = renderToStaticMarkup(createElement(JobCard, {job}));
  assert.match(html, /Possible duplicate/);
  assert.match(html, /Lever · Seen/);
  assert.match(html, /View Engineer at Team/);
  assert.doesNotMatch(html, /href=/);
});

test("details escape employer text and identify external links", () => {
  const job = { title: "Engineer", employer: "Team", description: "<img src=x onerror=bad()>",
    sources: [{ provider: "greenhouse", url: "https://job-boards.greenhouse.io/team/jobs/9",
      last_seen: "2026-01-01T12:00:00Z" }] };
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /&lt;img/);
  assert.doesNotMatch(html, /<img/);
  assert.match(html, /job-boards.greenhouse.io · Last seen/);
  assert.match(html, /noopener noreferrer/);
});

test("student clues show requirements without claiming eligibility", () => {
  const job = { title: "Engineer", employer: "Team", description: "Example", sources: [],
    signals: {stage: "entry", stage_text: "Freshers welcome", workplace: "hybrid",
      experience: ["0–2 years of experience"], graduation_text: ["Class of 2027"],
      year_check: "not_listed", warnings: {payment: "pay a registration fee", credentials: "share your OTP"}} };
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /Fresher \/ entry level/);
  assert.match(html, /Hybrid/);
  assert.match(html, /Freshers welcome/);
  assert.match(html, /0–2 years of experience/);
  assert.match(html, /Class of 2027/);
  assert.match(html, /graduation year differs/);
  assert.match(html, /pay a registration fee/);
  assert.match(html, /share your OTP/);
  assert.doesNotMatch(html, /You are eligible/);
  job.signals.year_check = "unknown";
  job.signals.warnings = {};
  const card = renderToStaticMarkup(createElement(JobCard, {job}));
  assert.doesNotMatch(card, /graduation year differs|Pause before applying/);
});

const head = "a".repeat(40);
const previous = "b".repeat(40);

test("passport groups shared projects once, counts active routes and links to code and ratings", () => {
  const route = { id: "a", repo_id: "1", project: "student/team", skill: "fastapi",
    path: "main.py", line: 3, sha: head, url: "https://github.com/student/team/blob/" + head + "/main.py#L3" };
  const check = { path: "test_main.py", line: 6, sha: previous,
    url: "https://github.com/student/team/blob/" + previous + "/test_main.py#L6" };
  const ratings = [
    { slug: "fastapi", name: "FastAPI", related: ["flask"], evidence: [{ ...route, test: check },
      { ...route, id: "b", line: 7, url: route.url.replace("L3", "L7") }] },
    { slug: "flask", name: "Flask", related: ["fastapi"], evidence: [
      { ...route, id: "c", skill: "flask", line: 9, url: route.url.replace("L3", "L9") }] },
  ];
  const html = renderToStaticMarkup(createElement(Passport, { ratings }));
  assert.equal(html.match(/<strong>student\/team<\/strong>/g).length, 1);
  for (const [name, count] of [["Projects", 1], ["Rated skills", 2], ["Implementations", 3], ["With tests", 1]]) {
    assert.ok(html.includes("<dt>" + name + "</dt><dd>" + count + "</dd>"));
  }
  assert.ok(html.includes(route.url) && html.includes(check.url));
  const cards = renderToStaticMarkup(createElement(RatingList, { ratings }));
  for (const { slug } of ratings) {
    assert.ok(html.includes('href="#rating-' + slug + '"'));
    assert.ok(cards.includes('id="rating-' + slug + '"') && cards.includes('href="#rating-' + slug + '"'));
  }
  assert.equal(renderToStaticMarkup(createElement(Passport, { ratings: [] })), "");
});
test("one query can support two skills with a single implementation and a clear limitation", () => {
  const query = {project: "sample/demo", repo_id: "r", path: "report.sql", sha: head, line: 2,
    kind: "query", url: "https://github.com/sample/demo/blob/" + head + "/report.sql#L2"};
  const ratings = ["sql", "postgresql"].map(slug => ({slug, name: slug, level: 1,
    evidence: [{...query, skill: slug, id: slug}]}));
  const passport = renderToStaticMarkup(createElement(Passport, {ratings}));
  assert.match(passport, /<dt>Implementations<\/dt><dd>1<\/dd>/);
  assert.equal(passport.match(/1 query/g).length, 2);
  const history = render([], [{path: query.path, status: "self", sha: head,
    change: {kind: "sql_compared", added: 1, removed: 0, evidence: [
      {...query, skill: "sql", features: ["filter"]}, {...query, skill: "postgresql", features: ["DISTINCT ON"]}
    ]}}]);
  assert.match(history, /New SQL query.*filter.*New PostgreSQL query.*DISTINCT ON/);
  const job = {title: "Analyst", employer: "Team", description: "SQL required", sources: [],
    skill_requirements: [{slug: "sql", name: "SQL", priority: "required", source: "description",
      category: "Databases", original_text: "SQL required", line: 1}],
    skill_match: {required: {coverage: .5, items: [{slug: "sql", state: "partial", level: 1, citation: query}]},
                  preferred: {coverage: null, items: []}}};
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /View query in sample\/demo.*limited to level 1/);
  assert.doesNotMatch(html, /Add a test/);
});

function render(changes, history, saved = []) {
  const repo = {
    full_name: "sample/demo", head_sha: head, saved_evidence: saved,
    analysis: {
      languages: {}, sources: [], skipped: 0, file_history: history,
      comparison: changes && { previous_sha: previous, changes },
    },
  };
  return renderToStaticMarkup(createElement(ProjectReport, { repo }));
}

test("saved citations stay pinned to the original author after a teammate edits the file", () => {
  const item = { id: "1", skill: "flask", kind: "route", path: "api/#1.py", sha: previous, line: 12 };
  const latest = [{ path: item.path, status: "other", sha: head }];
  const html = render([], latest, [item]);
  assert.match(html, /Saved skill evidence/);
  assert.match(html, /another account/);
  assert.ok(html.includes(`/blob/${previous}/api/%231.py#L12`));
  assert.ok(!html.includes(`/blob/${head}/`));
  assert.doesNotMatch(render([], latest), /#L12/);
});

test("file history points to the actual change and separates authorship from skills", () => {
  const html = render([], [
    { path: "api/main.py", status: "self", sha: previous },
    { path: "other.py", status: "other", sha: head },
  ]);
  assert.ok(html.includes(`https://github.com/sample/demo/commit/${previous}`));
  assert.match(html, /GitHub lists you as the author/);
  assert.match(html, /another account/);
  assert.match(html, /Sync again to check/);
});

test("Python contributions are functions in the passport, ratings and opening", () => {
  const item = {id: "1", project: "student/demo", repo_id: "a", path: "calc.py", sha: "abc",
    line: 1, skill: "python", kind: "function", url: "https://github.com/student/demo/blob/abc/calc.py#L1"};
  const ratings = [{slug: "python", name: "Python", level: 1, evidence: [item]}];
  assert.match(renderToStaticMarkup(createElement(Passport, {ratings})), /1 function/);
  assert.match(renderToStaticMarkup(createElement(RatingList, {ratings})), /Function ·/);
  const job = {title: "Engineer", employer: "Team", description: "Python required", sources: [],
    skill_requirements: [{slug: "python", name: "Python", priority: "required", source: "description",
      category: "Programming", original_text: "Python required", line: 1}],
    skill_match: {required: {coverage: .5, items: [{slug: "python", state: "partial", level: 1, citation: item}]},
                  preferred: {coverage: null, items: []}}};
  const html = renderToStaticMarkup(createElement(JobDetails, {job}));
  assert.match(html, /50% evidence coverage.*View function in student\/demo.*Add a test for this function/);
});

test("ratings explain the level, confidence and original citation", () => {
  const url = `https://github.com/sample/demo/blob/${previous}/main.py#L7`;
  const rating = { slug: "fastapi", name: "FastAPI", level: 1, confidence: "medium",
    rationale: "GitHub links you to 1 FastAPI route.",
    evidence: [{ id: "1", project: "sample/demo", path: "main.py", sha: previous, line: 7, url }] };
  const html = renderToStaticMarkup(createElement(RatingList, { ratings: [rating] }));
  assert.match(html, /Level 1 of 3/);
  assert.match(html, /medium confidence/);
  assert.ok(html.includes(rating.rationale));
  assert.ok(html.includes(url));
  assert.match(html, /main.py · line 7/);
  assert.match(html, /No matching test linked/);
  assert.doesNotMatch(html, /Test assertion/);
});

test("a tested route links implementation and assertion to their respective commits", () => {
  const url = `https://github.com/sample/demo/blob/${previous}/main.py#L7`;
  const check = { path: "test_main.py", line: 12, sha: head,
    url: `https://github.com/sample/demo/blob/${head}/test_main.py#L12` };
  const rating = { slug: "fastapi", name: "FastAPI", level: 2, confidence: "medium",
    rationale: "Test results are unverified.",
    evidence: [{ id: "1", project: "sample/demo", path: "main.py", sha: previous, line: 7, url, test: check }] };
  const html = renderToStaticMarkup(createElement(RatingList, { ratings: [rating] }));
  assert.match(html, /Level 2 of 3/);
  assert.match(html, /Test assertion/);
  assert.ok(html.includes(url) && html.includes(check.url));
  assert.match(html, /Test results are unverified/);
  assert.match(html, /Exclude from ratings/);
});

test("the last excluded contribution can still be reviewed and restored", () => {
  const item = { id: "1", excluded: true, skill: "flask", project: "sample/demo",
    path: "main.py", sha: previous, line: 7, url: "https://github.com/sample/demo" };
  const html = renderToStaticMarkup(createElement(RatingList, { ratings: [], excluded: [item] }));
  assert.match(html, /Excluded evidence \(1\)/);
  assert.match(html, /Flask · sample\/demo/);
  assert.match(html, /Restore to ratings/);
  assert.doesNotMatch(html, /Level |Sync a project|Exclude from ratings/);
});

test("unscored accounts explain how to qualify without showing a zero score", () => {
  const html = renderToStaticMarkup(createElement(RatingList, { ratings: [] }));
  assert.match(html, /Sync a project/);
  assert.doesNotMatch(html, /Level|confidence/);
});

test("only student-linked commits show structural change counts", () => {
  const change = { kind: "logic_added", added: 3, removed: 1, calls_delta: 2, flow_delta: -1 };
  const row = { path: "app.py", status: "self", sha: head, change };
  const html = render([], [row]);
  assert.match(html, /3 added · 1 removed/);
  assert.match(html, /Calls \+2 · Control flow -1/);
  for (const status of ["other", "unknown", "merge"]) {
    assert.doesNotMatch(render([], [{ ...row, status }]), /Statements ·/);
  }
});

test("route links use the file commit and exact line, only for the student's changes", () => {
  const evidence = [{ skill: "fastapi", kind: "route", line: 17 }, { skill: "flask", kind: "route", line: 29 }];
  const change = { kind: "logic_added", added: 4, removed: 0, calls_delta: 2, flow_delta: 0, evidence };
  const row = { path: "api/user #1.py", status: "self", sha: previous, change };
  const html = render([], [row]);
  assert.match(html, /New FastAPI route/);
  assert.match(html, /New Flask route/);
  for (const line of [17, 29]) {
    assert.ok(html.includes(`/blob/${previous}/api/user%20%231.py#L${line}`));
  }
  for (const status of ["other", "merge", "unknown"]) {
    assert.doesNotMatch(render([], [{ ...row, status }]), /Skill evidence|#L17/);
  }
  change.evidence = [];
  assert.match(render([], [row]), /No qualifying Python functions or web routes/);
  delete change.evidence;
  assert.match(render([], [row]), /Sync to check for new/);
});

test("a missing parent path and a minor edit have distinct explanations", () => {
  const summary = kind => render([], [{ path: "app.py", status: "self", sha: head, change: { kind } }]);
  assert.match(summary("no_baseline"), /new or renamed/);
  assert.match(summary("no_signal"), /No structural change/);
  assert.match(summary("unavailable"), /Sync again to retry/);
});

test("distinguishes old reports, ineligible files and temporarily missing history", () => {
  assert.match(render(), /Sync this project to check file history/);
  assert.match(render([], []), /No eligible Python or SQL files in this sample/);
  const html = render([], [{ path: "app.py", status: "unavailable" }]);
  assert.match(html, /sync again to retry/);
  assert.doesNotMatch(html, /View commit/);
});

test("distinguishes a baseline from two revisions with matching findings", () => {
  assert.match(render(), /Sync after the next commit/);
  assert.match(render([]), /No changes detected in the sample/);
});

test("changes link to the revision where each finding was observed", () => {
  const html = render([
    { status: "detected", path: "src/new #1.py", technologies: ["Flask"] },
    { status: "path_removed", path: "old.py", technologies: ["FastAPI"] },
    { status: "unchecked", path: "other.py", technologies: ["pandas"] },
    { status: "no_longer_detected", path: "main.py", technologies: ["Celery"] },
  ]);
  assert.ok(html.includes(`/blob/${head}/src/new%20%231.py`));
  for (const path of ["old.py", "other.py", "main.py"]) {
    assert.ok(html.includes(`/blob/${previous}/${path}`));
  }
  assert.match(html, /File skipped or unreadable · pandas/);
  assert.match(html, /No longer detected · Celery/);
});
