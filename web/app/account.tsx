"use client";

import { useEffect, useState } from "react";

type Profile = {
  login: string;
  degree: string | null;
  grad_year: number | null;
  location: string | null;
  role: string | null;
  csrf_token: string;
};

export default function Account() {
  const [student, setStudent] = useState<Profile | null>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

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
      const fields = profile && Object.fromEntries(Array.from(profile.entries(), ([key, value]) => {
        const text = String(value).trim();
        return [key, !text ? null : key === "grad_year" ? Number(text) : text];
      }));
      const result = await fetch(profile ? "/api/v1/me" : "/api/v1/logout", {
        method: profile ? "PATCH" : "POST",
        headers: { "X-CSRF-Token": student.csrf_token, "Idempotency-Key": crypto.randomUUID(),
          "Content-Type": "application/json" },
        body: JSON.stringify(fields),
      });
      if (result.status === 401 || result.status === 204) {
        setStudent(null);
        history.replaceState(null, "", "/");
        setMessage(result.status === 401 ? "Session expired. Sign in again." : "Signed out.");
      } else if (result.ok) {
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
    {student ? <>
      <h1>Your profile</h1>
      <p>Signed in as <strong>@{student.login}</strong></p>
      <form onSubmit={event => { event.preventDefault(); submit(new FormData(event.currentTarget)); }}>
        <fieldset disabled={busy}>
          <label>Degree<input name="degree" maxLength={100} defaultValue={student.degree ?? ""} /></label>
          <label>Graduation year<input name="grad_year" type="number" min="1900" max="2100" defaultValue={student.grad_year ?? ""} /></label>
          <label>Location<input name="location" maxLength={120} defaultValue={student.location ?? ""} /></label>
          <label>Target role<input name="role" maxLength={120} defaultValue={student.role ?? ""} /></label>
          <button>Save profile</button>
          <button type="button" className="secondary" onClick={() => submit()}>Sign out</button>
        </fieldset>
      </form>
    </> : <>
      <h1>Student sign-in</h1>
      <p>Use your GitHub account to save your degree, graduation year and target role.</p>
      <a href="/api/v1/auth/github">Continue with GitHub</a>
    </>}
    <p role="status">{message}</p>
  </>;
}
