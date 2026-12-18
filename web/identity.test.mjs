// Run against a production Next build. The fake API listens on loopback only.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { setTimeout as wait } from "node:timers/promises";

test("Next forwards OAuth redirects, both cookies and authenticated writes", {timeout: 30000}, async t => {
  const requests = [];
  const api = createServer(async (req, res) => {
    let body = "";
    for await (const chunk of req) body += chunk;
    requests.push({ url: req.url, headers: req.headers, method: req.method, body });
    if (req.url === "/api/v1/auth/github") {
      res.writeHead(302, { Location: "https://github.com/login/oauth/authorize?state=demo",
        "Set-Cookie": "__Host-github=flow; Path=/; Secure; HttpOnly; SameSite=Lax" });
    } else if (req.url.startsWith("/api/v1/auth/github/callback")) {
      res.writeHead(302, { Location: "http://localhost:3000/dashboard", "Set-Cookie": [
        "__Host-github=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax",
        "__Host-student=session; Path=/; Secure; HttpOnly; SameSite=Lax",
      ] });
    } else if (req.url === "/api/v1/logout") {
      res.writeHead(204, { "Set-Cookie": "__Host-student=; Max-Age=0; Path=/; Secure; HttpOnly" });
    } else {
      res.writeHead(401);
    }
    res.end();
  });
  api.listen(0, "127.0.0.1");
  await once(api, "listening");
  t.after(() => api.close());
  const port = 31987;
  const server = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start",
    "-H", "127.0.0.1", "-p", String(port)], {
    env: { ...process.env, API_ORIGIN: "http://127.0.0.1:" + api.address().port },
    stdio: "inherit",
  });
  t.after(() => server.kill());
  const call = (route, options) => fetch("http://127.0.0.1:" + port + "/api/v1/" + route,
    { redirect: "manual", ...options });
  for (let i = 0; i < 100; i++) {
    if (server.exitCode !== null) assert.fail("Next exited during startup");
    try { await call("me"); break; } catch { await wait(150); }
  }
  const start = await call("auth/github");
  assert.equal(start.status, 302);
  assert.match(start.headers.get("location"), /^https:\/\/github\.com\//);
  assert.match(start.headers.get("set-cookie"), /__Host-github=flow/);
  const callback = await call("auth/github/callback?state=demo&code=sample", {
    headers: { cookie: "__Host-github=flow; unrelated=private" }
  });
  assert.equal(requests.at(-1).headers.cookie, "__Host-github=flow");
  assert.equal(requests.at(-1).url, "/api/v1/auth/github/callback?state=demo&code=sample");
  assert.equal(callback.status, 302);
  assert.equal(callback.headers.getSetCookie().length, 2);
  assert.match(callback.headers.get("set-cookie"), /__Host-student=session/);
  const logout = await call("logout", { method: "POST", headers: {
    origin: "http://localhost:3000", cookie: "__Host-student=session",
    "x-csrf-token": "demo", "idempotency-key": "unique"
  } });
  assert.equal(logout.status, 204);
  assert.match(logout.headers.get("set-cookie"), /Max-Age=0/);
  assert.equal(requests.at(-1).headers["x-csrf-token"], "demo");
  assert.equal(requests.at(-1).headers.origin, "http://localhost:3000");
  assert.equal(requests.at(-1).headers["idempotency-key"], "unique");
  assert.equal(requests.at(-1).headers.cookie, "__Host-student=session");
  await call("repos?cursor=2&limit=10&selected=true&user_id=other");
  assert.equal(requests.at(-1).url, "/api/v1/repos?cursor=2&limit=10&selected=true");
  await call("repos/123", {method: "PUT", body: JSON.stringify({name: "demo"})});
  assert.equal(requests.at(-1).method, "PUT");
  assert.equal(requests.at(-1).url, "/api/v1/repos/123");
  await call("repos/01234567-89ab-cdef-0123-456789abcdef", {method: "DELETE"});
  assert.equal(requests.at(-1).method, "DELETE");
  assert.equal((await call("repos/123", {method: "DELETE"})).status, 404);
  assert.equal((await call("repos/other", {method: "PUT"})).status, 404);
  await call("sync", {method: "POST", headers: {"idempotency-key": "one"},
    body: JSON.stringify({github_ids: [15]})});
  assert.equal(requests.at(-1).url, "/api/v1/sync");
  assert.equal(requests.at(-1).headers["idempotency-key"], "one");
  await call("tasks/01234567-89ab-cdef-0123-456789abcdef");
  assert.equal(requests.at(-1).url, "/api/v1/tasks/01234567-89ab-cdef-0123-456789abcdef");
  assert.equal((await call("tasks/not-an-id")).status, 404);
  await call("jobs?cursor=1&limit=10&role=Intern&location=Pune&user_id=other&selected=true");
  assert.equal(requests.at(-1).url, "/api/v1/jobs?cursor=1&limit=10&role=Intern&location=Pune");
  const job = "jobs/01234567-89ab-cdef-0123-456789abcdef";
  await call(job + "?user_id=other", { headers: { cookie: "__Host-student=session" } });
  assert.equal(requests.at(-1).url, "/api/v1/" + job);
  assert.equal(requests.at(-1).headers.cookie, "__Host-student=session");
  assert.equal((await call("jobs/invalid")).status, 404);
  const paste = JSON.stringify({description: "Private trainee role"});
  await call("jobs?user_id=other", {method: "POST", body: paste, headers: {
    "content-type": "application/json", "x-csrf-token": "demo", "idempotency-key": "save-1",
    origin: "http://localhost:3000", cookie: "__Host-student=session"
  }});
  assert.equal(requests.at(-1).url, "/api/v1/jobs");
  assert.equal(requests.at(-1).body, paste);
  assert.equal(requests.at(-1).headers["idempotency-key"], "save-1");
  await call("imports?cursor=2&limit=6&role=private&user_id=other");
  assert.equal(requests.at(-1).url, "/api/v1/imports?cursor=2&limit=6");
  const imported = job.replace("jobs/", "imports/");
  await call(imported, {method: "DELETE", headers: {"x-csrf-token": "demo"}});
  assert.equal(requests.at(-1).method, "DELETE");
  assert.equal(requests.at(-1).headers["x-csrf-token"], "demo");
  assert.equal((await call(job, {method:"DELETE"})).status, 404);
  assert.equal((await call("imports/not-an-id", {method:"DELETE"})).status, 404);
  assert.equal((await call(job, { method: "PATCH" })).status, 404);
  await call("openings?role=Intern&location=Pune&employer=Team&provider=lever&stage=internship&workplace=remote&year=2030&user_id=other");
  assert.equal(requests.at(-1).url, "/api/v1/openings?role=Intern&location=Pune&employer=Team&provider=lever&stage=internship&workplace=remote");
  await call("openings?sort=match&eligibility=unknown&ranked_only=true&score=100&user_id=other");
  assert.equal(requests.at(-1).url, "/api/v1/openings?sort=match&eligibility=unknown&ranked_only=true");
  await call("openings?show_all=true&role=Developer&user_id=other");
  assert.equal(requests.at(-1).url, "/api/v1/openings?role=Developer&show_all=true");
  const opening = job.replace("jobs/", "openings/");
  await call(opening + "?url=fake");
  assert.equal(requests.at(-1).url, "/api/v1/" + opening);
  assert.equal((await call(opening, { method: "POST" })).status, 404);
  const evidence = "evidence/01234567-89ab-cdef-0123-456789abcdef";
  const body = JSON.stringify({excluded: true});
  await call(evidence + "?user_id=other", {method: "PATCH", body, headers: {
    cookie: "__Host-student=session", "x-csrf-token": "demo", origin: "http://localhost:3000",
    "content-type": "application/json"
  }});
  const write = requests.at(-1);
  assert.equal(write.url, "/api/v1/" + evidence);
  assert.equal(write.method, "PATCH");
  assert.equal(write.headers.cookie, "__Host-student=session");
  assert.equal(write.headers["x-csrf-token"], "demo");
  assert.equal(write.body, body);
  assert.equal((await call(evidence)).status, 404);
  assert.equal((await call("evidence/unknown", {method: "PATCH"})).status, 404);
  for (const path of ["skills", "skills/review", "skills/fastapi/evidence", "skills/flask/evidence"]) {
    await call(path + "?user_id=other", { headers: { cookie: "__Host-student=session" } });
    assert.equal(requests.at(-1).url, "/api/v1/" + path);
    assert.equal(requests.at(-1).headers.cookie, "__Host-student=session");
    assert.equal((await call(path, { method: "POST" })).status, 404);
  }
});
