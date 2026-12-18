"use client";

import { useEffect, useRef, useState } from "react";
import { profileComplete, profileFields } from "./profile.mjs";
import Projects from "./projects";
import Openings from "./openings";
import Imports from "./imports";
import RolePicker, { type RoleOption } from "./role-picker";

type Profile = {
  login: string;
  degree: string | null;
  grad_year: number | null;
  location: string | null;
  target_roles: string[];
  role_options: RoleOption[];
  csrf_token: string;
};

export default function Account() {
  const [student, setStudent] = useState<Profile | null>();
  const [evidenceRevision, setEvidenceRevision] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const complete = student && profileComplete(student);
  const dashboard = complete && !editing;

  useEffect(() => {
    if (student === undefined) return;
    const path = !student ? "/" : dashboard ? "/dashboard" : "/onboarding";
    history.replaceState(null, "", path);
    heading.current?.focus();
  }, [student, dashboard]);

  useEffect(() => {
    const controller = new AbortController();
    const reason = new URLSearchParams(location.search).get("signin");
    if (reason) {
      setMessage(reason === "setup" ? "GitHub sign-in needs local setup. Follow Day 6 in the README." :
        reason === "limit" ? "Too many attempts. Try again in a minute." :
        "Sign-in didn’t finish. Please try again.");
      history.replaceState(null, "", "/");
    }
    fetch("/api/v1/me", { signal: controller.signal, cache: "no-store" })
      .then(async response => {
        if (response.status === 401) setStudent(null);
        else if (response.ok) setStudent(await response.json());
        else throw new Error();
      }).catch(() => {
        if (!controller.signal.aborted) {
          setStudent(null);
          setMessage("Couldn’t load your account. Check the API connection.");
        }
      });
    return () => controller.abort();
  }, []);

  async function submit(profile?: FormData) {
    if (!student || busy) return;
    setBusy(true);
    setMessage("");
    try {
      const fields = profile && profileFields(profile);
      if (fields && !profileComplete(fields)) {
        setMessage("Complete your details and add at least one target role.");
        document.getElementById("role-search")?.focus();
        return;
      }
      const result = await fetch(profile ? "/api/v1/me" : "/api/v1/logout", {
        method: profile ? "PATCH" : "POST",
        headers: { "X-CSRF-Token": student.csrf_token, "Idempotency-Key": crypto.randomUUID(),
          "Content-Type": "application/json" },
        body: JSON.stringify(fields),
      });
      if (result.status === 401 || result.status === 204) {
        setEditing(false);
        setStudent(null);
        history.replaceState(null, "", "/");
        setMessage(result.status === 401 ? "Session expired. Sign in again." : "Signed out.");
      } else if (result.ok) {
        setEditing(false);
        setStudent(await result.json());
        setMessage("Profile saved.");
      } else throw new Error();
    } catch {
      setMessage(profile ? "Couldn’t save changes. Check the fields and try again." :
        "Couldn’t sign out. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (student === undefined) return <p role="status">Checking your session…</p>;
  return <>
    <header>
      <strong className="brand"><span aria-hidden="true">✳</span> Student workspace</strong>
      {student && <div className="account"><span>@{student.login}</span>
        <button className="quiet" disabled={busy} onClick={() => submit()}>Sign out</button></div>}
    </header>

    <section className="hero">
      <div>
        <small>{dashboard ? "Overview" : student ? editing ? "Profile settings" : "Getting started" : "Welcome"}</small>
        <h1 ref={heading} tabIndex={-1}>{dashboard ? "Your dashboard" : student ?
          editing ? "Edit your profile" : "Set up your profile" : "Student sign-in"}</h1>
        <p>{dashboard ? "Explore openings, update your career goals and review your skills." :
          student ? "Tell us what you’re studying and which roles you’d like to pursue." :
          "Sign in to save your education details and career goals."}</p>
        {dashboard && <nav className="dashboard-links" aria-label="Dashboard sections">
          <a href="#openings">Jobs</a><a href="#profile">Profile</a><a href="#ratings-title">Skills</a>
          <a href="#projects-title">Projects</a>
        </nav>}
        {!student && <a className="primary" href="/api/v1/auth/github">Continue with GitHub →</a>}
      </div>
      <svg className="art" viewBox="0 0 260 170" aria-hidden="true">
        <circle cx="153" cy="83" r="71" fill="#c8e7c0"/>
        <g fill="none" stroke="#17483e" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round">
          <path d="M27 139h214M42 126h167v13H42z" fill="#f7b369"/>
          <path d="M65 125V40q0-7 7-7h120q7 0 7 7v85Z" fill="#327862"/>
          <path d="M76 45h112v69H76z" fill="#fffdf4"/>
          <path d="m110 66-14 13 14 13m43-26 14 13-14 13m-16-34-12 42"/>
          <path d="M188 139h34l5-33h-44z" fill="#fffdf4"/>
          <path d="M205 106q-32-10-24-31 22 6 24 31 0-33 28-43 5 29-28 43Z" fill="#88bd80"/>
          <path d="M42 43v24m-12-12h24m158-33v16m-8-8h16"/>
        </g>
      </svg>
    </section>
    <p role="status">{message}</p>

    {dashboard && student && <Imports csrf={student.csrf_token} />}
    {dashboard && <Openings revision={student?.grad_year + "-" + evidenceRevision} />}
    {student && (dashboard ?
      <section className="panel" id="profile">
        <div className="row"><h2>Your profile</h2>
          <button className="quiet" disabled={busy} onClick={() => { setMessage(""); setEditing(true); }}>Edit profile</button>
        </div>
        <dl>
          <div><dt>Degree</dt><dd>{student.degree}</dd></div>
          <div><dt>Graduation year</dt><dd>{student.grad_year}</dd></div>
          <div><dt>Location</dt><dd>{student.location}</dd></div>
          <div><dt>Target roles in priority order</dt><dd>
            {student.target_roles.map((name, i) => <div key={name}>{i + 1}. {name}
              {i === 0 && <span className="badge">Primary</span>}</div>)}
          </dd></div>
        </dl>
      </section>
    : <form className="panel" onSubmit={event => {
      event.preventDefault();
      const search = event.currentTarget.querySelector<HTMLInputElement>("#role-search");
      if (search?.value.trim()) {
        search.setCustomValidity("Add the role or clear the search before saving.");
        search.reportValidity();
        search.setCustomValidity("");
        return;
      }
      submit(new FormData(event.currentTarget));
    }}>
      <fieldset disabled={busy}>
        <legend>Student details</legend>
        <p>All four fields are required.</p>
        <div className="fields">
          <label>Degree<input required name="degree" maxLength={100} placeholder="e.g. B.Tech in Computer Science" defaultValue={student.degree ?? ""} /></label>
          <label>Graduation year<input required name="grad_year" type="number" min="1900" max="2100" placeholder="e.g. 2028" defaultValue={student.grad_year ?? ""} /></label>
          <label>Location<input required name="location" maxLength={120} placeholder="e.g. Pune" defaultValue={student.location ?? ""} /></label>
        </div>
        <RolePicker initial={student.target_roles} options={student.role_options} />
        <button className="primary">{busy ? "Saving…" : editing ? "Save changes" : "Save profile and continue →"}</button>
        {editing && <button className="quiet" type="button" onClick={() => { setMessage(""); setEditing(false); }}>Cancel</button>}
      </fieldset>
    </form>)}
    {student && !editing && <Projects csrf={student.csrf_token} onEvidenceChange={() => setEvidenceRevision(n => n + 1)} />}
  </>;
}
