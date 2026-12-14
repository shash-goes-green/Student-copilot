"use client";

import { useEffect, useRef, useState } from "react";

type Repo = {
  id: string | null;
  github_id: number;
  full_name: string;
  selected: boolean;
  head_sha: string | null;
  synced_at: string | null;
};
type Page = { items: Repo[]; next_cursor: number | null };
type View = "public" | "saved";

function failure(response: Response) {
  switch (response.status) {
    case 401: return "Your session expired. Reload to sign in again.";
    case 403: return "Reload the page to refresh your session.";
    case 404: return "This project or account is unavailable. Refresh the list.";
    case 429: return "Request limit reached. Try again in " + (response.headers.get("retry-after") || "60") + " seconds.";
    default: return "Couldn’t reach the repository service. Please try again.";
  }
}

export default function Projects({ csrf }: { csrf: string }) {
  const [view, setView] = useState<View>();
  const [page, setPage] = useState<Page>();
  const [cursor, setCursor] = useState(1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const polling = useRef<AbortController | null>(null);
  useEffect(() => () => polling.current?.abort(), []);

  async function sync(repo: Repo) {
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
          const result = task.result[0];
          setPage(current => current && ({ ...current, items: current.items.map(item =>
            item.id === repo.id ? { ...item, head_sha: result.head_sha, synced_at: result.synced_at } : item) }));
          const summary = result.head_sha === result.previous_sha ? "Already up to date." :
            result.previous_sha ? result.added + " added, " + result.modified + " modified, " + result.removed + " removed." :
              result.files + " files indexed.";
          setMessage(repo.full_name + " · " + summary);
          return;
        }
        setMessage(task.state === "running" ? "Checking the latest GitHub commit…" :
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

  async function load(mode: View, number = 1) {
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
      setMessage(data.items.length ? "" : mode === "saved" ?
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
      if (view === "saved") {
        await load("saved", page.items.length === 1 && cursor > 1 ? cursor - 1 : cursor);
        return;
      }
      const updated = remove ? { ...repo, selected: false, id: null } : await response.json();
      setPage({ ...page, items: page.items.map(item => item.github_id === repo.github_id ? updated : item) });
      setMessage(repo.full_name + (remove ? " removed from your selections." : " selected."));
    } catch {
      setMessage("Couldn’t confirm the change. Refresh the list to check your selections.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel projects" aria-labelledby="projects-title">
    <small>Project selection</small>
    <h2 id="projects-title">GitHub projects</h2>
    <p>Select a public repository you own, then sync to check its latest commit and file changes. Your GitHub files stay untouched.</p>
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
        </li>)}
      </ul>
      {(cursor > 1 || page.next_cursor) && <div className="row">
        <button className="quiet" disabled={busy || cursor === 1} onClick={() => load(view, cursor - 1)}>Previous</button>
        Page {cursor}
        <button className="quiet" disabled={busy || !page.next_cursor} onClick={() => load(view, page.next_cursor!)}>Next</button>
      </div>}
    </>}
  </section>;
}
