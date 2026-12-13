import test from "node:test";
import assert from "node:assert/strict";
import { checkApi } from "./health.mjs";

test("checks the public endpoint on each request", async () => {
  let path, cache;
  const ok = await checkApi(async (url, options) => {
    path = url.pathname;
    cache = options.cache;
    return Response.json({status: "ok"});
  });
  assert.equal(path, "/api/v1/health");
  assert.equal(cache, "no-store");
  assert.equal(ok, true);
});

test("rejects errors, unexpected bodies and connection failures", async () => {
  for (const response of [
    Response.json({status: "ok"}, {status: 503}),
    Response.json({status: "down"}),
    new Response("invalid"),
  ]) assert.equal(await checkApi(async () => response), false);
  assert.equal(await checkApi(async () => { throw Error(); }), false);
});

test("live FastAPI connection", {skip: !process.env.LIVE_API}, async () => {
  assert.equal(await checkApi(), true);
});
