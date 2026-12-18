"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { date, Requirements, type Signals, useRead } from "./openings";
import { SkillRequirements, type JobSkills } from "./skill-requirements";
import { JobFit, type Fit } from "./job-fit";

type Saved = {
  id: string; title: string; employer: string; location: string | null;
  created_at: string; source_url: string | null; deadline: string | null; signals: Signals;
};
type Page = { items: Saved[]; total: number; next_cursor: number | null };
const root = "/api/v1/imports";

type Details = Saved & JobSkills & Fit & { description: string };

export function PrivateDetails({ job }: { job: Details }) {
  const link = job.source_url ? new URL(job.source_url) : null;
  return <>
    <h3>{job.title}</h3>
    <p>{job.employer} · {job.location || "Location unspecified"}</p>
    <p>{job.deadline ? (Date.parse(job.deadline) <= Date.now() ? "Deadline passed · " : "Deadline · ") +
      date(job.deadline) : "No deadline entered"}</p>
    <Requirements signals={job.signals} details />
    <JobFit job={job} details />
    <SkillRequirements job={job} />
    <div className="job-apply">
      <strong>Private import · Unverified</strong>
      {link?.protocol === "https:" && !link.username && !link.password ?
        <p><a href={link.href} target="_blank" rel="noopener noreferrer">Open {link.hostname} ↗</a></p> :
        <p>No source link available.</p>}
      <p>Check the role on the employer’s careers page. Never pay to apply or share a password.</p>
    </div>
    <h4>Original description</h4>
    <div className="job-copy" dir="auto">{job.description}</div>
  </>;
}

function ImportDialog({ id, csrf, close, removed }: {
  id: string; csrf: string; close: () => void; removed: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const { data, error, retry } = useRead<Details>(root + "/" + id);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  async function remove() {
    setBusy(true);
    try {
      const response = await fetch(root + "/" + id, {method: "DELETE", headers: {"X-CSRF-Token": csrf}});
      if (!response.ok) throw Error();
      removed();
    } catch {
      setMessage("Couldn’t confirm removal. Refresh your imports to check.");
      setBusy(false);
    }
  }
  return <dialog className="job-dialog" ref={ref} aria-label="Private job details"
    onCancel={event => busy ? event.preventDefault() : close()}>
    <div className="row"><small>Private import</small><button className="quiet" disabled={busy} onClick={close}>Close ×</button></div>
    {error ? <p role="alert">{error} <button className="quiet" onClick={retry}>Retry</button></p> :
      data ? <>
        <PrivateDetails job={data} />
        {confirm ? <div className="delete-import">
          <p>Delete this private import permanently?</p>
          <button className="quiet" disabled={busy} onClick={remove}>Delete permanently</button>
          <button className="quiet" disabled={busy} onClick={() => setConfirm(false)}>Cancel</button>
        </div> : <button className="quiet" onClick={() => setConfirm(true)}>Remove import</button>}
        {message && <p role="alert">{message}</p>}
      </> : <p role="status">Loading private import…</p>}
  </dialog>;
}

function Library({ csrf }: { csrf: string }) {
  const [page, setPage] = useState(1);
  const [id, setId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const pending = useRef({ body: "", key: "" });
  const { data, error, retry } = useRead<Page>(root + "?limit=5&cursor=" + page);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields: Record<string, string> = {};
    new FormData(form).forEach((value, key) => {
      if (String(value).trim()) fields[key] = String(value).trim();
    });
    if (!fields.description) return setMessage("Paste the job description first.");
    if (fields.deadline) fields.deadline = new Date(fields.deadline).toISOString();
    const body = JSON.stringify(fields);
    if (pending.current.body !== body) pending.current = { body, key: crypto.randomUUID() };
    setMessage("Analyzing your private copy…");
    setBusy(true);
    try {
      const response = await fetch("/api/v1/jobs", {
        method: "POST", body, headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf,
          "Idempotency-Key": pending.current.key },
      });
      if (response.status === 422) return setMessage("Check the fields. Use a public HTTPS link without login details, or leave it blank.");
      if ([401, 403].includes(response.status)) return setMessage("Reload and sign in again to import a job.");
      if (response.status === 429) return setMessage("Too many imports. Wait a minute and retry.");
      if (!response.ok) throw Error();
      const saved = await response.json();
      if (!saved.duplicate) form.reset();
      pending.current = { body: "", key: "" };
      setMessage(saved.duplicate ? "Already saved. Your original copy is unchanged." : "Saved to your private imports.");
      setPage(1);
      retry();
      setId(saved.job_id);
    } catch {
      setMessage("Couldn’t confirm the save. Retry the same form to check without creating a duplicate.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="import-grid">
    <form onSubmit={save}>
      <fieldset disabled={busy}>
        <legend>Paste a job</legend>
        <p>Copy the description from a job site or company page. Leave out personal details and sign-in links.</p>
        <label>Job description<textarea name="description" maxLength={30000} rows={6} required
          placeholder="Paste the title, responsibilities and requirements…" /></label>
        <label>Source URL (optional)<input name="source_url" type="url" maxLength={2083} placeholder="https://" /></label>
        <details>
          <summary>Add job details (optional)</summary>
          <label>Job title<input name="title" maxLength={240} /></label>
          <label>Employer<input name="employer" maxLength={240} /></label>
          <label>Location<input name="location" maxLength={500} /></label>
          <label>Deadline (your local time)<input type="datetime-local" name="deadline" /></label>
        </details>
        <button className="primary">{busy ? "Saving…" : "Save & analyze"}</button>
      </fieldset>
      <p role="status">{message}</p>
    </form>
    <section aria-label="Saved private jobs">
      <div className="row"><h3>Saved jobs{data ? " (" + data.total + ")" : ""}</h3>
        <button className="quiet" onClick={retry}>Refresh</button></div>
      {error ? <p role="alert">{error}</p> : !data ? <p role="status">Loading…</p> : <>
        {!data.items.length && <p>No saved imports on this page.</p>}
        {data.items.map(job => <button className="saved-import" key={job.id} onClick={() => setId(job.id)}>
          <strong>{job.title}</strong>
          <span>{job.employer} · {job.location || "Location unspecified"}</span>
          <span>{job.deadline && Date.parse(job.deadline) <= Date.now() ? "Deadline passed" : "Saved " + date(job.created_at)}</span>
          {Object.keys(job.signals.warnings).length > 0 && <span className="job-warning">Review safety warning</span>}
        </button>)}
        {(page > 1 || data.next_cursor) && <nav className="row" aria-label="Saved job pages">
          <button className="quiet" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
          <button className="quiet" disabled={!data.next_cursor} onClick={() => setPage(page + 1)}>Next</button>
        </nav>}
      </>}
    </section>
    {id && <ImportDialog id={id} csrf={csrf} close={() => setId("")} removed={() => {
      setId(""); setPage(1); retry(); setMessage("Private import removed.");
    }} />}
  </div>;
}

export default function Imports({ csrf }: { csrf: string }) {
  const [opened, setOpened] = useState(false);
  return <details id="imports" className="panel imports" onToggle={event => {
    if (event.currentTarget.open) setOpened(true);
  }}>
    <summary>Private imports · Paste or review a job</summary>
    <p>Only you can see these copies. They are separate from employer listings. We never fetch or verify pasted links.</p>
    {opened && <Library csrf={csrf} />}
  </details>;
}
