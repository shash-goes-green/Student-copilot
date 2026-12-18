"use client";

import { useEffect, useRef, useState } from "react";
import { Passport, implementation, skillNames, type Rating, type Contribution } from "./passport";

const changeLabels = {
  detected: "Newly detected",
  no_longer_detected: "No longer detected",
  path_removed: "File left the index",
  unchecked: "File skipped or unreadable",
};

const authorLabels = {
  self: "GitHub lists you as the author",
  other: "GitHub lists another account as the author",
  merge: "Merge commit · individual authorship unclear",
  unknown: "No confirmed individual author",
  unavailable: "History unavailable · sync again to retry",
};

const codeLabels = {
  sql_compared: "SQL query comparison",
  logic_added: "More calls or control flow detected",
  statements_changed: "Python statements changed",
  removed: "Fewer statements, calls or control structures",
  no_signal: "No structural change detected beyond imports or documentation",
  no_baseline: "No matching file in the parent commit. This file may be new or renamed.",
  unreadable: "The file versions could not both be parsed within the size limit.",
  unavailable: "Comparison unavailable. Sync again to retry.",
};

type CodeEvidence = { skill: keyof typeof skillNames; kind: "route" | "function" | "query"; line: number; features?: string[] };

type CodeChange = { kind: "no_baseline" | "unreadable" | "unavailable" } |
  { kind: "sql_compared"; added: number; removed: number; evidence: CodeEvidence[] } | {
  kind: "logic_added" | "statements_changed" | "removed" | "no_signal";
  added: number;
  removed: number;
  calls_delta: number;
  flow_delta: number;
  evidence?: CodeEvidence[];
};

function CodeSummary({ change }: { change?: CodeChange }) {
  if (!change) return <p>Sync to compare this file with its previous version.</p>;
  const signed = (value: number) => value > 0 ? "+" + value : String(value);
  return <div className="code-summary">
    <strong>{codeLabels[change.kind]}</strong>
    {change.kind === "sql_compared" && <div>Distinct SELECT queries · {change.added} added · {change.removed} removed</div>}
    {"calls_delta" in change && change.kind !== "no_signal" && <>
      <div>Statements · {change.added} added · {change.removed} removed</div>
      <div>Net change · Calls {signed(change.calls_delta)} · Control flow {signed(change.flow_delta)}</div>
    </>}
  </div>;
}

type Repo = {
  id: string | null;
  github_id: number;
  full_name: string;
  selected: boolean;
  head_sha: string | null;
  synced_at: string | null;
  saved_evidence?: (CodeEvidence & { id: string; path: string; sha: string })[];
  analysis: {
    fork?: boolean | null;
    languages: Record<string, number>;
    sources: { path: string; kind: "dependency" | "import" | "query"; technologies: string[] }[];
    skipped: number;
    file_history?: { path: string; status: keyof typeof authorLabels; sha?: string; change?: CodeChange }[];
    comparison?: {
      previous_sha: string;
      changes: { path: string; status: keyof typeof changeLabels; technologies: string[] }[];
    };
  } | null;
};
type Page = { items: Repo[]; next_cursor: number | null };
type View = "public" | "saved";

function fileLink(name: string, revision: string, path: string, line?: number) {
  const encoded = path.split("/").map(encodeURIComponent).join("/");
  const anchor = line ? "#L" + line : "";
  return <a href={`https://github.com/${name}/blob/${revision}/${encoded}${anchor}`}
    target="_blank" rel="noreferrer">{line ? path + " · line " + line : path}</a>;
}

function RouteFindings({ name, path, revision, change }: {
  name: string; path: string; revision: string; change: CodeChange;
}) {
  if (!("added" in change)) return null;
  if (change.kind === "sql_compared" && !change.evidence.length) return <p>No clear new query to attribute. Replacements and ambiguous lines are skipped.</p>;
  if (!change.evidence) return <p>Sync to check for new Python functions and web routes.</p>;
  if (!change.evidence.length) return <p>No qualifying Python functions or web routes detected in this change.</p>;
  return <div className="route-evidence">
    <strong>Skill evidence for review</strong>
    <p>This history includes excluded evidence. Check Skill ratings to see what counts.</p>
    {change.evidence.map(item => <div key={item.skill + "-" + item.line}>
      New {skillNames[item.skill]} {item.kind} · {fileLink(name, revision, path, item.line)}
      {item.features?.length ? <div>Detected · {item.features.join(", ")}</div> : null}
    </div>)}
  </div>;
}

export function ProjectReport({ repo }: { repo: Repo }) {
  const report = repo.analysis;
  const head = repo.head_sha;
  if (!report || !head) return null;
  const comparison = report.comparison;
  const languages = Object.entries(report.languages);
  const recognized = report.sources.filter(source => source.technologies.length > 0);
  return <details className="report">
    <summary>Project technologies</summary>
    <p>{repo.analysis?.fork === true ? "Forks are excluded from skill ratings." :
      repo.analysis?.fork !== false ? "Sync again to check whether this project qualifies for ratings." :
      "Only saved implementations linked to your account count toward your skill ratings."}</p>
    <h4>Saved skill evidence</h4>
    {repo.saved_evidence?.length ? <>
      <p>These implementations are still present. Each link opens your original contribution, even if the file has changed.</p>
      {repo.saved_evidence.map(item => <div className="route-evidence" key={item.id}>
        <strong>{skillNames[item.skill]} {item.kind}</strong>
        <div>{fileLink(repo.full_name, item.sha, item.path, item.line)} · <code>{item.sha.slice(0, 8)}</code></div>
      </div>)}
    </> : <p>No active evidence verified in this revision. Check excluded evidence or sync again.</p>}
    <h4>Latest file changes</h4>
    {!report.file_history ? <p>Sync this project to check file history.</p> :
      report.file_history.length === 0 ? <p>No eligible Python or SQL files in this sample.</p> : <>
        <p>We check up to two Python files and one SQL file. The latest author may have
          changed just one line. Open the commit to see what changed.</p>
        {report.file_history.map(entry => <div className="finding" key={entry.path}>
          <strong>{entry.path}</strong>
          <div>{authorLabels[entry.status]}</div>
          {entry.status === "self" && <CodeSummary change={entry.change} />}
          {entry.status === "self" && entry.sha && entry.change &&
            <RouteFindings name={repo.full_name} path={entry.path} revision={entry.sha} change={entry.change} />}
          {entry.sha && <a href={`https://github.com/${repo.full_name}/commit/${entry.sha}`}
            target="_blank" rel="noreferrer">View commit {entry.sha.slice(0, 8)}</a>}
        </div>)}
      </>}
    <h4>Changes in project technologies</h4>
    {!comparison ? <p>Sync after the next commit to compare findings.</p> : <>
      <p>Comparing <code>{comparison.previous_sha.slice(0, 8)}</code> with <code>{head.slice(0, 8)}</code></p>
      {comparison.changes.length === 0 ? <p>No changes detected in the sample.</p> :
        comparison.changes.map(change => {
          const current = change.status === "detected";
          return <div className="finding" key={change.status + ":" + change.path}>
            <strong>{changeLabels[change.status]} · {change.technologies.join(", ")}</strong>
            <div>{current ? "Current file · " : "Previous file · "}
              {fileLink(repo.full_name, current ? head : comparison.previous_sha, change.path)}
            </div>
          </div>;
        })}
    </>}
    <h4>Languages by file extension</h4>
    <div className="languages">{languages.length ? languages.map(([name, count]) =>
      <span key={name}>{name} · {count}</span>) : "No recognized extensions."}</div>
    <h4>Dependencies, imports and queries</h4>
    {recognized.length ? recognized.map(source => {
      return <div className="finding" key={source.path}>
        <strong>{source.technologies.join(", ")}</strong>
        <div>{source.kind === "dependency" ? "Declared in " : source.kind === "query" ? "Query syntax in " : "Imported in "}
          {fileLink(repo.full_name, head, source.path)}
        </div>
      </div>;
    }) : <p>No recognized packages or queries in the files checked.</p>}
    <p>{report.sources.length} {report.sources.length === 1 ? "file" : "files"} parsed ·{" "}
      {report.skipped} eligible {report.skipped === 1 ? "file" : "files"} skipped</p>
  </details>;
}

function failure(response: Response) {
  switch (response.status) {
    case 401: return "Your session expired. Reload to sign in again.";
    case 403: return "Reload the page to refresh your session.";
    case 404: return "This project or account is unavailable. Refresh the list.";
    case 429: return "Request limit reached. Try again in " + (response.headers.get("retry-after") || "60") + " seconds.";
    default: return "Couldn’t reach the repository service. Please try again.";
  }
}

type Review = { ratings: Rating[]; excluded: Contribution[] };
type Controls = { busy: boolean; decide: (item: Contribution) => void };

export function RatingList({ ratings, excluded = [], busy, decide }: Review & Controls) {
  function contribution(item: Contribution) {
    return <li key={item.id}>
      <strong>{item.excluded && skillNames[item.skill] + " · "}{item.project}</strong>
      <div>{implementation(item.skill) === "query" ? "Query" : item.skill === "python" ? "Function" : "Route"} · <a href={item.url} target="_blank" rel="noreferrer">
        {item.path} · line {item.line}
      </a>{" "}<code>{item.sha.slice(0, 8)}</code></div>
      {item.test ? <div>Test assertion · <a href={item.test.url} target="_blank" rel="noreferrer">
        {item.test.path} · line {item.test.line}
      </a>{" "}<code>{item.test.sha.slice(0, 8)}</code></div> :
        <div>{implementation(item.skill) === "query" ? "Query test linking is unavailable." : "No matching test linked to your account."}</div>}
      <button className="quiet" disabled={busy} onClick={() => decide(item)}>
        {item.excluded ? "Restore to ratings" : "Exclude from ratings"}
      </button>
    </li>;
  }
  return <>
    {!ratings.length && (excluded.length ? <p>All current evidence is excluded.</p> :
      <p>Sync a project to check for Python functions, web routes and SQL queries linked to you.
        Imports alone and forked repositories do not earn a rating.</p>)}
    {ratings.map(rating => <article key={rating.slug} id={"rating-" + rating.slug} tabIndex={-1} className="skill-rating">
    <div className="row">
      <h3>{rating.name}</h3>
      <strong>Level {rating.level} of 3</strong>
      <span>{rating.confidence} confidence</span>
    </div>
    <p>{rating.rationale}</p>
    {rating.related?.length > 0 && <p>Also demonstrated in the same project
      {rating.related.map(slug => <a className="related-skill" key={slug} href={"#rating-" + slug}>{skillNames[slug]}</a>)}
    </p>}
    <details>
      <summary>View supporting code ({rating.evidence.length})</summary>
      <p>Incorrect attribution? Exclude the implementation and its linked test from your ratings.
        You can restore them later. Your GitHub project stays unchanged.</p>
      <ul>{rating.evidence.map(contribution)}</ul>
    </details>
  </article>)}
  {excluded.length > 0 && <details className="skill-rating">
    <summary>Excluded evidence ({excluded.length})</summary>
    <ul>{excluded.map(contribution)}</ul>
  </details>}
  </>;
}

function SkillRatings({ busy, decide, decision }: Controls & { decision: string }) {
  const [ratings, setRatings] = useState<Review | null>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function read() {
      try {
        const result = await fetch("/api/v1/skills/review", { cache: "no-store", signal: controller.signal });
        if (!result.ok) throw new Error();
        const data = await result.json();
        if (!controller.signal.aborted) setRatings(data);
      } catch {
        if (!controller.signal.aborted) setRatings(null);
      }
    }
    read();
    return () => controller.abort();
  }, [attempt]);
  return <section className="panel ratings" aria-labelledby="ratings-title">
    <small>GitHub contributions</small>
    <div className="row">
      <h2 id="ratings-title">Developer skill passport</h2>
      <button className="quiet" disabled={busy || ratings === undefined} onClick={() => {
        setRatings(undefined);
        setAttempt(n => n + 1);
      }}>Refresh ratings</button>
    </div>
    {decision && <p role="status">{decision}</p>}
    {ratings === undefined ? <p role="status">Checking saved evidence…</p> :
      ratings === null ? <p role="alert">Couldn’t load ratings. Refresh ratings or sign in again.</p> :
      <>
        <Passport ratings={ratings.ratings} />
        <h3>Skill ratings</h3>
        <RatingList {...ratings} busy={busy} decide={decide} />
      </>}
    <details className="rating-guide">
      <summary>How ratings work</summary>
      <p>Level 1 requires linked implementation. Level 2 requires your tests for that work.
        Level 3 requires tested work in two projects.</p>
      <p>Confidence describes the supporting evidence. Linked implementation earns medium confidence.
        High confidence requires independent review. Unclear authorship stays unscored.</p>
      <p>Python evidence requires a new top-level function that uses an input, branches or loops, and returns a result.
        A matching test directly compares a call to the imported function with an expected literal.</p>
      <p>SQL queries can reach level 1. PostgreSQL requires additional syntax such as DISTINCT ON or JSONB functions.
        A single query may support both skills. We count its implementation once.</p>
      <p>A matching route test must request the same route and check its response status.
        We inspect the code without running it. A link does not confirm the test passed.</p>
    </details>
  </section>;
}

export default function Projects({ csrf, onEvidenceChange }: { csrf: string; onEvidenceChange: () => void }) {
  const [revision, setRevision] = useState(0);
  function refreshEvidence() {
    setRevision(n => n + 1);
    onEvidenceChange();
  }
  const [decision, setDecision] = useState("");
  const [view, setView] = useState<View>();
  const [page, setPage] = useState<Page>();
  const [cursor, setCursor] = useState(1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const polling = useRef<AbortController | null>(null);
  useEffect(() => () => polling.current?.abort(), []);

  async function decide(item: Contribution) {
    setBusy(true);
    setDecision("Updating evidence…");
    try {
      const result = await fetch("/api/v1/evidence/" + item.id, {
        method: "PATCH", headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
        body: JSON.stringify({ excluded: !item.excluded }),
      });
      if (!result.ok) {
        setDecision(result.status === 404 ? "Evidence unavailable. Refresh ratings." : failure(result));
        return;
      }
      setDecision(item.excluded ? "Evidence restored." : "Evidence excluded. Open Excluded evidence to restore it.");
      refreshEvidence();
      if (view) await load(view, cursor);
    } catch {
      setDecision("Couldn’t confirm the change. Refresh ratings to check.");
    } finally {
      setBusy(false);
    }
  }

  async function sync(repo: Repo) {
    if (!view) return;
    const controller = new AbortController();
    polling.current = controller;
    const signal = controller.signal;
    setBusy(true);
    setMessage("Requesting sync for " + repo.full_name + "…");
    try {
      const start = await fetch("/api/v1/sync", {
        method: "POST", signal,
        headers: { "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID(),
          "Content-Type": "application/json" },
        body: JSON.stringify({ github_ids: [repo.github_id] }),
      });
      if (!start.ok) return setMessage(failure(start));
      const { task_id } = await start.json();
      for (let attempt = 0; attempt < 20; attempt++) {
        if (signal.aborted) return;
        const response = await fetch("/api/v1/tasks/" + task_id, { signal, cache: "no-store" });
        if (!response.ok) return setMessage(failure(response));
        const task = await response.json();
        if (task.state === "failed") {
          const problems: Record<string, string> = {
            access_changed: "GitHub no longer lists this project as public and owned by you.",
            selection_removed: "This selection was removed. Refresh your projects.",
            empty_repository: "This project has no commits yet.",
            incomplete_tree: "GitHub returned an incomplete file list. The previous sync is unchanged.",
            tree_limit: "This project exceeds the current limit of 20,000 tree entries.",
            newer_sync: "Another sync completed first. Refresh your projects.",
            rate_limit: "GitHub’s request limit was reached. Please try later.",
          };
          return setMessage(problems[task.error_code] ?? "Sync failed. Try again when GitHub is available.");
        }
        if (task.state === "succeeded") {
          refreshEvidence();
          const result = task.result[0];
          const summary = result.head_sha === result.previous_sha ? "Already up to date." :
            result.previous_sha ? result.added + " added, " + result.modified + " modified, " + result.removed + " removed." :
              result.files + " files indexed.";
          await load(view, cursor, repo.full_name + " · " + summary);
          return;
        }
        setMessage(task.state === "running" ? "Checking the commit and analyzing project files…" :
          task.attempts ? "Waiting to retry at " + new Date(task.retry_at).toLocaleTimeString() :
          "Sync queued for " + repo.full_name + "…");
        await new Promise(resolve => setTimeout(resolve, Math.min(500 * 2 ** attempt, 4000)));
      }
      setMessage("Sync is still pending. Refresh your selections later to check the latest commit.");
    } catch {
      if (!signal.aborted) setMessage("Couldn’t confirm the sync. Refresh your selections and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function load(mode: View, number = 1, success = "") {
    setBusy(true);
    setView(mode);
    setCursor(number);
    setPage(undefined);
    setMessage("Loading projects…");
    try {
      const query = new URLSearchParams({ cursor: String(number), limit: "10", selected: String(mode === "saved") });
      const response = await fetch("/api/v1/repos?" + query, { cache: "no-store" });
      if (!response.ok) return setMessage(failure(response));
      const data: Page = await response.json();
      setPage(data);
      setMessage(data.items.length ? success : mode === "saved" ?
        "No selections yet. Browse your public repositories to choose a project." :
        "No public repositories found on this page. Only repositories you own can be listed.");
    } catch {
      setMessage("Couldn’t load projects. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function toggle(repo: Repo) {
    if (!page) return;
    setBusy(true);
    setMessage("");
    try {
      const remove = repo.selected;
      const response = await fetch("/api/v1/repos/" + (remove ? repo.id : repo.github_id), {
        method: remove ? "DELETE" : "PUT",
        headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
        body: remove ? undefined : JSON.stringify({ name: repo.full_name.split("/")[1] }),
      });
      if (!response.ok) return setMessage(failure(response));
      if (remove) refreshEvidence();
      if (view === "saved") {
        await load("saved", page.items.length === 1 && cursor > 1 ? cursor - 1 : cursor);
        return;
      }
      const updated = remove ? { ...repo, selected: false, id: null, analysis: null, saved_evidence: [],
        head_sha: null, synced_at: null } : await response.json();
      setPage({ ...page, items: page.items.map(item => item.github_id === repo.github_id ? updated : item) });
      setMessage(repo.full_name + (remove ? " removed from your selections." : " selected."));
    } catch {
      setMessage("Couldn’t confirm the change. Refresh the list to check your selections.");
    } finally {
      setBusy(false);
    }
  }

  return <>
  <SkillRatings key={revision} busy={busy} decide={decide} decision={decision} />
  <section className="panel projects" aria-labelledby="projects-title">
    <small>Project selection</small>
    <h2 id="projects-title">GitHub projects</h2>
    <p>Sync a selected public project to identify technologies and check the latest changes.
      Each sync can sample six small files and check the latest author of up to two Python files
        and one SQL file.
      For commits linked to you, we also check the previous file version.
      We keep the findings and discard file contents.</p>
    <div className="project-actions">
      <button className="primary" disabled={busy} aria-pressed={view === "public"}
        onClick={() => load("public")}>Browse public repositories</button>
      <button className="quiet" disabled={busy} aria-pressed={view === "saved"}
        onClick={() => load("saved")}>My selections</button>
    </div>
    <p role="status">{message}</p>
    {view && !busy && !page && <button className="quiet" onClick={() => load(view, cursor)}>Retry</button>}
    {page && view && <>
      <div className="row">
        <h3>{view === "saved" ? "My selections" : "Public repositories"}</h3>
        <button className="quiet" disabled={busy} onClick={() => load(view, cursor)}>Refresh</button>
      </div>
      <ul>
        {page.items.map(repo => <li key={repo.github_id}>
          <div><strong>{repo.full_name}</strong>{repo.selected && <span>
            {repo.head_sha && repo.synced_at ? <>
              <a href={"https://github.com/" + repo.full_name + "/commit/" + repo.head_sha}
                target="_blank" rel="noreferrer">{repo.head_sha.slice(0, 8)}</a>
              {" · Last synced " + new Date(repo.synced_at).toLocaleString()}
            </> : "Selected · Not synced yet"}
          </span>}</div>
          <div className="repo-controls">
          {repo.selected && <button className="pick" disabled={busy}
            aria-label={"Sync " + repo.full_name} onClick={() => sync(repo)}>Sync</button>}
          <button className={repo.selected ? "quiet" : "pick"} disabled={busy}
            aria-label={(repo.selected ? "Remove " : "Select ") + repo.full_name}
            onClick={() => toggle(repo)}>{repo.selected ? "Remove" : "Select"}</button>
          </div>
          {repo.selected && <ProjectReport repo={repo} />}
        </li>)}
      </ul>
      {(cursor > 1 || page.next_cursor) && <div className="row">
        <button className="quiet" disabled={busy || cursor === 1} onClick={() => load(view, cursor - 1)}>Previous</button>
        Page {cursor}
        <button className="quiet" disabled={busy || !page.next_cursor} onClick={() => load(view, page.next_cursor!)}>Next</button>
      </div>}
    </>}
  </section>
  </>;
}
