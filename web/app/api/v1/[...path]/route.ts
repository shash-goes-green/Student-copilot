import { NextRequest } from "next/server";

const routes: Record<string, string[]> = {
  "auth/github": ["GET"],
  "auth/github/callback": ["GET"],
  me: ["GET", "PATCH"],
  repos: ["GET"],
  jobs: ["GET"],
  openings: ["GET"],
  skills: ["GET"],
  "skills/review": ["GET"],
  "skills/fastapi/evidence": ["GET"],
  "skills/flask/evidence": ["GET"],
  sync: ["POST"],
  logout: ["POST"],
};

async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const path = (await context.params).path.join("/");
  const repositoryWrite =
    (request.method === "PUT" && /^repos\/[1-9]\d{0,18}$/.test(path)) ||
    (request.method === "DELETE" && /^repos\/[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(path));
  const detailRead = request.method === "GET" && /^(tasks|jobs|openings)\/[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(path);
  const decision = request.method === "PATCH" && /^evidence\/[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(path);
  if (!decision && !detailRead && !repositoryWrite && (!Object.hasOwn(routes, path) || !routes[path].includes(request.method))) {
    return new Response(null, { status: 404 });
  }
  const url = new URL("/api/v1/" + path, process.env.API_ORIGIN || "http://127.0.0.1:8000");
  if (path === "auth/github/callback") url.search = request.nextUrl.search;
  if (path === "repos" || path === "jobs" || path === "openings") {
    const filters = path === "openings" ? ["role", "location", "employer", "provider", "stage", "workplace"] :
      path === "jobs" ? ["role", "location"] : ["selected"];
    for (const key of ["cursor", "limit", ...filters]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) url.searchParams.set(key, value);
    }
  }
  const headers = new Headers();
  for (const key of ["origin", "x-csrf-token", "idempotency-key", "content-type"]) {
    const value = request.headers.get(key);
    if (value) headers.set(key, value);
  }
  headers.set("cookie", request.cookies.getAll()
    .filter(c => ["__Host-student", "__Host-github"].includes(c.name))
    .map(c => c.name + "=" + encodeURIComponent(c.value)).join("; "));

  const output = new Headers({ "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" });
  let result;
  try {
    result = await fetch(url, {
      method: request.method, headers, redirect: "manual", cache: "no-store",
      signal: AbortSignal.timeout(20000),
      body: path === "sync" || ["PATCH", "PUT"].includes(request.method) ? await request.text() : undefined,
    });
  } catch {
    result = new Response(null, { status: 502 });
  }
  if (path.startsWith("auth/") && result.status !== 302) {
    const reason = path === "auth/github" && result.status === 503 ? "setup" :
      result.status === 429 ? "limit" : "failed";
    output.set("Location", "/?signin=" + reason);
    return new Response(null, { status: 303, headers: output });
  }
  for (const key of ["location", "content-type", "retry-after"]) {
    const value = result.headers.get(key);
    if (value) output.set(key, value);
  }
  for (const cookie of result.headers.getSetCookie()) output.append("Set-Cookie", cookie);
  return new Response(result.body, { status: result.status, headers: output });
}

export { forward as GET, forward as PATCH, forward as POST, forward as PUT, forward as DELETE };
