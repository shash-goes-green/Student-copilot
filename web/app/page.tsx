import { checkApi } from "../health.mjs";
import Account from "./account";

export const dynamic = "force-dynamic";

export default async function Home() {
  const online = await checkApi();
  return (
    <main>
      <small>PHASE 01 / DEVELOPMENT</small>
      {online ? <Account /> : <h1>API unavailable</h1>}
      <footer>{online ? "API connected" : "Check that FastAPI is running."} · <a href="/">Check again</a></footer>
    </main>
  );
}
