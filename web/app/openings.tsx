"use client";
import { SkillRequirements, type JobSkills } from "./skill-requirements";
import { JobFit, type Fit } from "./job-fit";

import { useEffect, useRef, useState } from "react";

const providers = { greenhouse: "Greenhouse", lever: "Lever" };
const stages = { internship: "Internship", entry: "Fresher / entry level" };
const modes = { remote: "Remote", hybrid: "Hybrid", onsite: "On-site" };
export type Signals = {
  stage: keyof typeof stages | null; stage_text?: string; workplace: keyof typeof modes | null;
  experience: string[]; graduation_text: string[]; year_check: "listed" | "not_listed" | "unknown";
  warnings: { payment?: string; credentials?: string };
};
type Source = { provider: keyof typeof providers; url: string; last_seen: string };
type Job = Fit & {
  id: string; title: string; employer: string; location: string | null;
  employment_type: string | null; deadline: string | null; possible_duplicate: boolean;
  sources: Source[];
  signals?: Signals;
};
type Details = Job & JobSkills & { description: string; experience: string | null };
type Page = { items: Job[]; total: number; ranked_count: number; employers: string[]; next_cursor: number | null };
const root = "/api/v1/openings";
const size = 6;

export function date(value: string) {
  return new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (response.status === 401) throw Error("Your session expired. Reload to sign in.");
  if (response.status === 404) throw Error("This opening is no longer available. Refresh the results.");
  if (!response.ok) throw Error("Couldn’t load openings. Please try again.");
  return response.json();
}

export function useRead<T>(path: string, revision = "") {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    read<T>(path, signal).then(data => {
      if (!signal.aborted) setState({ path, data });
    }).catch(error => {
      if (!signal.aborted) setState({ path, error: error instanceof TypeError ?
        "Couldn’t connect. Check your network and try again." : error.message });
    });
    return () => controller.abort();
  }, [path, attempt, revision]);
  return { ...(state?.path === path ? state : {}), retry: () => {
    setState(undefined);
    setAttempt(n => n + 1);
  } };
}

export function Requirements({ signals, details }: { signals: Signals; details: boolean }) {
  const { stage, workplace, experience, graduation_text, year_check, warnings } = signals;
  return <>
    {(stage || workplace) && <div className="job-tags">
      {stage && <span>{stages[stage]}</span>}
      {workplace && <span>{modes[workplace]}</span>}
    </div>}
    {details && <div className="job-requirements">
      <h4>What the posting says</h4>
      {signals.stage_text && <p>“{signals.stage_text}”</p>}
      <p><strong>Experience</strong> · {experience.join(" · ") || "No clear requirement detected"}</p>
      <p><strong>Graduation</strong> · {graduation_text.join(" · ") || "No clear year detected"}</p>
      <p>Check the full description for exceptions and other eligibility requirements.</p>
    </div>}
    {!details && experience.length > 0 && <p>{experience[0]}</p>}
    {year_check === "listed" && <p>Your graduation year is mentioned.</p>}
    {year_check === "not_listed" && <p className="job-warning">Your graduation year differs from the listed years. Check the requirements.</p>}
    {(warnings.payment || warnings.credentials) && <aside className="job-risk">
      <strong>Pause before applying</strong>
      {warnings.payment && <p>Possible payment request · “{warnings.payment}”</p>}
      {warnings.credentials && <p>Possible request for private information · “{warnings.credentials}”</p>}
      <p>Verify with the employer independently. Do not send money, passwords or one-time codes.</p>
    </aside>}
  </>;
}

function JobTitle({ job, details = false }: { job: Job; details?: boolean }) {
  return <>
    <div className="job-company"><span aria-hidden="true">{job.employer[0]}</span>{job.employer}</div>
    <h3>{job.title}</h3>
    <p>{job.location || "Location unspecified"}{job.employment_type && " · " + job.employment_type}</p>
    <JobFit job={job} details={details} />
    {job.signals && <Requirements signals={job.signals} details={details} />}
    {job.possible_duplicate && <p className="job-warning">Possible duplicate · Compare both postings before applying.</p>}
  </>;
}

export function JobCard({ job, open }: { job: Job; open: () => void }) {
  return <article className="job-card">
    <JobTitle job={job} />
    <footer>
      <div>{job.sources.map(s => <div key={s.provider}>{providers[s.provider]} · Seen {date(s.last_seen)}</div>)}</div>
      <button className="quiet" onClick={open} aria-label={"View " + job.title + " at " + job.employer}>View details →</button>
    </footer>
  </article>;
}

export function JobDetails({ job }: { job: Details }) {
  return <>
    <JobTitle job={job} details />
    <p>{job.experience && job.experience + " · "}{job.deadline ? "Deadline " + date(job.deadline) : "No deadline provided"}</p>
    <div className="job-apply">
      {job.sources.map(s => <div key={s.provider}>
        <a className="primary" href={s.url} target="_blank" rel="noopener noreferrer">
          View &amp; apply on {providers[s.provider]} ↗
        </a>
        <p>{new URL(s.url).hostname} · Last seen {date(s.last_seen)}</p>
      </div>)}
      <p>Confirm the role and eligibility on the employer’s board. Never pay to apply or share a one-time password.</p>
    </div>
    <SkillRequirements job={job} />
    <h4>Job description</h4>
    <div className="job-copy" dir="auto">{job.description}</div>
  </>;
}

function JobDialog({ id, close }: { id: string; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const { data, error, retry } = useRead<Details>(root + "/" + id);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return <dialog className="job-dialog" ref={ref} onCancel={close} aria-label="Job details">
    <div className="row"><small>Job details</small><button className="quiet" onClick={close}>Close ×</button></div>
    {error ? <p role="alert">{error} <button className="quiet" onClick={retry}>Retry</button></p> :
      data ? <JobDetails job={data} /> : <p role="status">Checking the posting…</p>}
  </dialog>;
}

export default function Openings({ revision }: { revision: string }) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [id, setId] = useState("");
  const [companies, setCompanies] = useState<string[]>([]);
  const locationInput = useRef<HTMLInputElement>(null);
  const allLocations = new URLSearchParams(query).has("show_all");
  const results = useRef<HTMLDivElement>(null);
  const { data, error, retry } = useRead<Page>(root + "?limit=" + size + "&cursor=" + page + query, revision);
  useEffect(() => { if (data) setCompanies(data.employers); }, [data]);

  function move(number: number) {
    setPage(number);
    results.current?.focus();
    results.current?.scrollIntoView({ block: "start" });
  }
  return <section className="panel job-browser" id="openings" aria-labelledby="openings-heading">
    <small>Career discovery</small>
    <div className="row">
      <h2 id="openings-heading">Job openings</h2>
      <button className="quiet" onClick={retry}>Refresh results</button>
    </div>
    <p>Listed on employer boards within the past 24 hours. The default order shows your best skill matches first.</p>
    <form role="search" aria-label="Search job openings" onSubmit={event => {
      event.preventDefault();
      const filters = new URLSearchParams();
      if ((event.nativeEvent as SubmitEvent).submitter?.getAttribute("name") === "show_all") {
        if (locationInput.current) locationInput.current.value = "";
        filters.set("show_all", "true");
      }
      new FormData(event.currentTarget).forEach((value, key) => {
        if (String(value).trim()) filters.set(key, String(value).trim());
      });
      setQuery(filters.size ? "&" + filters.toString() : "");
      setPage(1);
      retry();
    }} onReset={() => { setQuery(""); setPage(1); retry(); }}>
      <label>Job title<input name="role" maxLength={240} placeholder="e.g. Engineer" /></label>
      <label>Location<input ref={locationInput} name="location" maxLength={500} placeholder="All locations" /></label>
      <label>Employer<select name="employer"><option value="">All employers</option>
        {companies.map(name => <option key={name}>{name}</option>)}</select></label>
      <label>Source<select name="provider"><option value="">All boards</option>
        <option value="greenhouse">Greenhouse</option><option value="lever">Lever</option></select></label>
      <label>Career stage<select name="stage"><option value="">All stages</option>
        <option value="internship">Internship</option><option value="entry">Fresher / entry level</option></select></label>
      <label>Work mode<select name="workplace"><option value="">All work modes</option>
        <option value="remote">Remote</option><option value="hybrid">Hybrid</option>
        <option value="onsite">On-site</option></select></label>
      <label>Order<select name="sort"><option value="match">Best skill fit</option>
        <option value="newest">Newest first</option></select></label>
      <label>Graduation requirement<select name="eligibility"><option value="">Use order settings</option>
        <option value="pass">Year matches</option><option value="unknown">Needs review</option>
        <option value="fail">Year mismatch</option></select></label>
      <label>Scoring<select name="ranked_only"><option value="">Include unranked</option>
        <option value="true">Scored jobs only</option></select></label>
      <button type="submit" className="primary">Search</button>
      <button type="submit" name="show_all" className="all-locations">Show all locations</button>
      <button type="reset" className="quiet">Clear</button>
    </form>
    <p className="job-hint">Show all locations clears the city and displays all matches on one page. Search returns to paged results.</p>
    <p className="job-hint">Best skill fit hides confirmed year mismatches by default. Newest first includes them.
      Check eligibility means the graduation requirement is uncertain. Open a job to see the calculation.</p>
    <div tabIndex={-1} ref={results} className="job-results">
      {error ? <p role="alert">{error} <button className="quiet" onClick={retry}>Retry</button></p> :
      !data ? <p role="status">Finding openings…</p> : <>
        <p role="status">{data.total} {data.total === 1 ? "opening" : "openings"}
          {data.ranked_count != null && " · " + data.ranked_count + " scored"}
          {allLocations ? " · All locations" : data.items.length > 0 && " · Page " + page + " of " + Math.ceil(data.total / size)}</p>
        {!data.items.length && <p>{query ? "No matching openings. Try fewer filters." :
          "No current openings on this page. Refresh or check back after the next board update."}</p>}
        <div className="job-grid">{data.items.map(job =>
          <JobCard key={job.id} job={job} open={() => setId(job.id)} />)}</div>
        {(page > 1 || data.next_cursor) && <nav className="row" aria-label="Job pages">
          <button className="pick" disabled={page === 1} onClick={() => move(page - 1)}>← Previous</button>
          <button className="pick" disabled={!data.next_cursor} onClick={() => move(page + 1)}>Next →</button>
        </nav>}
      </>}
    </div>
    <p className="job-external">Search separately on{" "}
      <a href="https://in.linkedin.com/jobs" target="_blank" rel="noopener noreferrer">LinkedIn ↗</a> or{" "}
      <a href="https://www.foundit.in/" target="_blank" rel="noopener noreferrer">foundit ↗</a>.
      These sites open in a new tab.</p>
    {id && <JobDialog id={id} close={() => setId("")} />}
  </section>;
}
