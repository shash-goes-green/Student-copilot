import { checkApi } from "../health.mjs";

export const dynamic = "force-dynamic";

export default async function Home() {
  const online = await checkApi();
  return (
    <main>
      <small>PHASE 01 / DEVELOPMENT</small>
      <h1>{online ? "API connected" : "API unavailable"}</h1>
      <p>{online ? "The web server reached FastAPI and received a healthy response."
        : "Check that FastAPI is running and the web server can reach it."}</p>
      <a href="/">Check again</a>
    </main>
  );
}
