export async function checkApi(request = fetch) {
  const origin = process.env.API_ORIGIN || "http://127.0.0.1:8000";
  try {
    const response = await request(new URL("/api/v1/health", origin), {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    return response.status === 200 && (await response.json())?.status === "ok";
  } catch {
    return false;
  }
}
