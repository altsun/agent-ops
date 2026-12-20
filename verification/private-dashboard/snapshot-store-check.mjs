import assert from "node:assert/strict";
import { createHash, timingSafeEqual } from "node:crypto";
import { readFile } from "node:fs/promises";
import { serveSnapshot } from "../../services/dashboard/snapshot-store/worker.mjs";

const host = "snapshot.example.test";
const endpoint = `https://${host}/v1/snapshot`;
const encoder = new TextEncoder();
const instant = new Date("2026-12-19T12:00:00.000Z").getTime();
const sha = (value) => createHash("sha256").update(value).digest();
const digest = async (bytes) => new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
const roleTokens = Object.fromEntries(["reader", "writer", "other"].map((name, index) =>
  [name, Buffer.alloc(32, index + 1).toString("base64url")]));
const defaults = {
  SNAPSHOT_HOST: host,
  SNAPSHOT_READ_TOKEN_SHA256: sha(roleTokens.reader).toString("hex"),
  SNAPSHOT_WRITE_TOKEN_SHA256: sha(roleTokens.writer).toString("hex"),
};
const primitives = { now: () => new Date(instant), digest, sameBytes: timingSafeEqual };

function snapshot(captured = instant - 3_600_000 + 75_000, published = captured + 1200) {
  return {
    schema_version: 1, month: "2026-12",
    captured_at: new Date(captured).toISOString(), published_at: new Date(published).toISOString(),
    usage: {
      totals: { usage_events: "5", input_tokens: "20", output_tokens: null },
      rows: [{ model: "GPT", usage_events: "5", input_tokens: "20", output_tokens: null }],
    },
    costs: {
      totals: { unpriced_events: "2" },
      rows: [{ model: "GPT", known_amount: "0.005", currency: "USD", priced_events: "3", unpriced_events: "2" }],
    },
  };
}
const valid = JSON.stringify(snapshot());
const old = JSON.stringify(snapshot(instant - 3_600_000));

function store(initial = valid, failures = false) {
  const effects = [];
  const values = new Map(initial === null ? [] : [["snapshot-v1", initial]]);
  const kv = {
    async get(key, opts) {
      assert.deepEqual(opts, { type: "stream", cacheTtl: 30 });
      effects.push(["read", key]);
      if (failures) throw new Error("private store failure should never escape");
      return values.has(key) ? new Response(values.get(key)).body : null;
    },
    async put(key, value, opts) {
      effects.push(["write", key, opts.expiration]);
      if (failures) throw new Error("private store failure should never escape");
      values.set(key, new TextDecoder().decode(value));
    },
  };
  return { effects, values, env: { ...defaults, SNAPSHOT: kv } };
}

function request(method, role, url = endpoint, body = valid, extra = {}) {
  const headers = new Headers(extra);
  if (role) headers.set("Authorization", `Bearer ${roleTokens[role] ?? role}`);
  if (method === "PUT" && !headers.has("Content-Type")) headers.set("Content-Type", "application/json; charset=utf-8");
  return new Request(url, { method, headers, ...(method === "PUT" ? { body, duplex: "half" } : {}) });
}

async function expect(implementation, req, fixture, status, effects = []) {
  const response = await implementation(req, fixture.env, primitives);
  assert.equal(response.status, status);
  assert.equal(response.headers.get("cache-control"), "no-store, max-age=0");
  assert.equal(response.headers.get("cdn-cache-control"), "no-store");
  assert.equal(response.headers.get("access-control-allow-origin"), null);
  assert.deepEqual(fixture.effects.map(x => x.slice(0, 2)), effects);
  const body = await response.text();
  if (status !== 200) assert.equal(body, "");
  else {
    assert.equal(body, valid);
    assert.equal(response.headers.get("content-type"), "application/json; charset=utf-8");
  }
}

const resources = [
  { addr: endpoint, belongs: true },
  { addr: endpoint + "?x=1", belongs: false },
  { addr: endpoint + "?", belongs: false },
  { addr: endpoint + "/", belongs: false },
  { addr: endpoint.replace(host, "wrong.example.test"), belongs: false },
  { addr: endpoint.replace("https:", "http:"), belongs: false },
];
// Independent capability lattice: roles declare granted operations, and
// write/read effects follow distinct admission and availability conditions.
const permissions = { reader: new Set(["GET"]), writer: new Set(["PUT"]), other: new Set() };
const verbs = new Set(["GET", "PUT"]);
let cases = 0;
let witnesses = 0;
for (const { addr, belongs } of resources) for (const method of ["GET", "PUT", "HEAD", "POST"]) {
  for (const role of [null, "reader", "writer", "other", "+not+canonical"]) {
    for (const provisioned of ["distinct", "same", "missing"]) {
      for (const previous of [valid, old, null]) for (const body of [valid, old]) {
        const fixture = store(previous);
        if (provisioned === "same") fixture.env.SNAPSHOT_WRITE_TOKEN_SHA256 = defaults.SNAPSHOT_READ_TOKEN_SHA256;
        if (provisioned === "missing") delete fixture.env.SNAPSHOT_WRITE_TOKEN_SHA256;
        const allowed = belongs && provisioned === "distinct" && permissions[role]?.has(method);
        const read = allowed && method === "GET";
        const write = allowed && method === "PUT" && body === valid;
        const status = !belongs ? 404 : !verbs.has(method) ? 405 : provisioned !== "distinct" ? 503 :
          !allowed ? 401 : read ? (previous === valid ? 200 : 404) : (write ? 204 : 422);
        const effects = read ? [["read", "snapshot-v1"]] : write ? [["write", "snapshot-v1"]] : [];
        await expect(serveSnapshot, request(method, role, addr, body), fixture, status, effects);
        assert.equal(fixture.values.get("snapshot-v1"), write ? valid : (previous ?? undefined));
        if (write) {
          const cutoff = Math.floor((Date.parse(JSON.parse(body).captured_at) + 3_600_000) / 1000);
          assert.equal(fixture.effects[0][2], cutoff);
        }
        if (status === 200 || status === 204) witnesses++;
        cases++;
      }
    }
  }
}
assert.ok(witnesses > 0);

await expect(serveSnapshot, request("PUT", "writer", endpoint, "x".repeat(65_537)), store(), 413);
await expect(serveSnapshot, request("PUT", "writer", endpoint, valid, { "Content-Length": "999999" }), store(), 413);
await expect(serveSnapshot, request("PUT", "writer", endpoint, valid, { "Content-Length": "1" }), store(), 400);
await expect(serveSnapshot, request("PUT", "writer", endpoint, valid, { "Content-Length": "01" }), store(), 400);
await expect(serveSnapshot, request("PUT", "writer", endpoint, valid, { "Content-Type": "text/plain" }), store(), 415);
await expect(serveSnapshot, request("PUT", "writer", endpoint, valid, { "Content-Encoding": "gzip" }), store(), 415);
const invalidUtf8 = Uint8Array.from([0xc0, 0xaf]);
await expect(serveSnapshot, request("PUT", "writer", endpoint, invalidUtf8), store(), 422);
const aliases = snapshot();
aliases.usage.rows[0].model = "Private model ID";
await expect(serveSnapshot, request("PUT", "writer", endpoint, JSON.stringify(aliases)), store(), 422);
const opaque = snapshot();
opaque.usage.rows[0].device = "Private device ID";
await expect(serveSnapshot, request("PUT", "writer", endpoint, JSON.stringify(opaque)), store(), 422);
await expect(serveSnapshot, request("GET", "reader"), store(JSON.stringify(opaque)), 404, [["read", "snapshot-v1"]]);
const shortLived = JSON.stringify(snapshot(instant - 3_600_000 + 64_999));
await expect(serveSnapshot, request("PUT", "writer", endpoint, shortLived), store(), 422);
const exact = JSON.stringify(snapshot(instant - 3_600_000 + 65_000));
const exactFixture = store();
const exactResult = await serveSnapshot(request("PUT", "writer", endpoint, exact), exactFixture.env, primitives);
assert.equal(exactResult.status, 204);
assert.deepEqual(exactFixture.effects, [["write", "snapshot-v1", instant / 1000 + 65]]);
await expect(serveSnapshot, request("GET", "reader"), store(valid, true), 503, [["read", "snapshot-v1"]]);
await expect(serveSnapshot, request("PUT", "writer"), store(valid, true), 503, [["write", "snapshot-v1"]]);

// Drive cancellation with a streaming upload that exceeds the limit before EOF.
let cancelled = false;
const upload = new ReadableStream({
  start(controller) { controller.enqueue(encoder.encode("x".repeat(65_537))); },
  cancel() { cancelled = true; },
});
await expect(serveSnapshot, request("PUT", "writer", endpoint, upload), store(), 413);
assert.equal(cancelled, true);
await expect(serveSnapshot, request("GET", "reader"), store("x".repeat(65_537)), 503, [["read", "snapshot-v1"]]);

const file = new URL("../../services/dashboard/snapshot-store/worker.mjs", import.meta.url);
const validator = new URL("../snapshot-site/snapshot.mjs", file).href;
const source = (await readFile(file, "utf8")).replace("../snapshot-site/snapshot.mjs", validator);
const mutants = [
  ["read-as-write", "request.method === \"GET\" ? readDigest : writeDigest", "readDigest",
    () => request("PUT", "reader"), () => store(), 401, []],
  ["accept-query", "request.url !== `https://${host}${SNAPSHOT_PATH}`", "!request.url.startsWith(`https://${host}${SNAPSHOT_PATH}`)",
    () => request("GET", "reader", endpoint + "?list=1"), () => store(), 404, []],
  ["serve-expired", "if (!admitSnapshot(bytes, now())) return hidden(404);", "",
    () => request("GET", "reader"), () => store(old), 404, [["read", "snapshot-v1"]]],
  ["allow-duplicate-digest", "if (sameBytes(readDigest, writeDigest)) return hidden(503);", "",
    () => request("GET", "reader"), () => { const f = store(); f.env.SNAPSHOT_WRITE_TOKEN_SHA256 = defaults.SNAPSHOT_READ_TOKEN_SHA256; return f; }, 503, []],
];
for (const [name, from, to, make, fixture, status, effects] of mutants) {
  assert.ok(source.includes(from), `missing mutation target: ${name}`);
  const changed = source.replace(from, to);
  const altered = (await import("data:text/javascript;base64," + Buffer.from(changed).toString("base64"))).serveSnapshot;
  await expect(serveSnapshot, make(), fixture(), status, effects);
  await assert.rejects(expect(altered, make(), fixture(), status, effects), { code: "ERR_ASSERTION" });
}
console.log(JSON.stringify({ cases, witnesses, boundaryChecks: 16, mutantsRejected: mutants.length }));
