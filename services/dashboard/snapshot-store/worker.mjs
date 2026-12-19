import {
  admitSnapshot, FRESHNESS_MS, MAX_SNAPSHOT_BYTES, SNAPSHOT_PATH,
} from "../snapshot-site/snapshot.mjs";

const KEY = "snapshot-v1";
const BEARER = /^Bearer ([A-Za-z0-9_-]{42}[AEIMQUYcgkosw048])$(?![\s\S])/;
const FINGERPRINT = /^[0-9a-f]{64}$(?![\s\S])/;
const HOST = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$(?![\s\S])/;
const JSON_TYPE = /^application\/json(?:;\s*charset=utf-8)?$(?![\s\S])/i;
const HEADERS = {
  "Cache-Control": "no-store, max-age=0",
  "CDN-Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "X-Robots-Tag": "noindex, noarchive",
};
const hidden = (status) => new Response(null, { status, headers: HEADERS });

class BodyLimit extends Error {}

async function readBounded(stream) {
  if (!stream) return new Uint8Array();
  const reader = stream.getReader();
  const chunks = [];
  let bytes = 0;
  let reads = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      if (!(value instanceof Uint8Array) || value.byteLength > MAX_SNAPSHOT_BYTES - bytes ||
          ++reads > 1024) {
        // Do not await cancellation: a delegated source need not settle its cancel.
        void reader.cancel().catch(() => {});
        throw new BodyLimit();
      }
      bytes += value.byteLength;
      if (value.byteLength) chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const result = new Uint8Array(bytes);
  let offset = 0;
  for (const chunk of chunks) {
    result.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return result;
}

function bytesFromHex(value) {
  return Uint8Array.from(value.match(/../g), (byte) => Number.parseInt(byte, 16));
}

// Runtime primitives are supplied by the Worker adapter. The verifier uses
// Node's native equal-length byte comparator, not a string comparator.
export async function serveSnapshot(request, env, { now, digest, sameBytes }) {
  const host = env?.SNAPSHOT_HOST;
  if (typeof host !== "string" || host.length > 253 || !HOST.test(host)) return hidden(503);
  if (request.url !== `https://${host}${SNAPSHOT_PATH}`) return hidden(404);
  if (request.method !== "GET" && request.method !== "PUT") return hidden(405);

  const read = env.SNAPSHOT_READ_TOKEN_SHA256;
  const write = env.SNAPSHOT_WRITE_TOKEN_SHA256;
  if (typeof read !== "string" || typeof write !== "string" ||
      !FINGERPRINT.test(read) || !FINGERPRINT.test(write) ||
      typeof env.SNAPSHOT?.get !== "function" || typeof env.SNAPSHOT?.put !== "function") return hidden(503);
  const readDigest = bytesFromHex(read);
  const writeDigest = bytesFromHex(write);
  try {
    if (sameBytes(readDigest, writeDigest)) return hidden(503);
    const token = BEARER.exec(request.headers.get("Authorization") ?? "")?.[1];
    if (!token) return hidden(401);
    const actual = await digest(new TextEncoder().encode(token));
    const expected = request.method === "GET" ? readDigest : writeDigest;
    if (!sameBytes(expected, actual)) return hidden(401);

    if (request.method === "GET") {
      const stored = await env.SNAPSHOT.get(KEY, { type: "stream", cacheTtl: 30 });
      if (!stored) return hidden(404);
      const bytes = await readBounded(stored);
      if (!admitSnapshot(bytes, now())) return hidden(404);
      return new Response(bytes, {
        status: 200,
        headers: { ...HEADERS, "Content-Type": "application/json; charset=utf-8" },
      });
    }

    if (!JSON_TYPE.test(request.headers.get("Content-Type") ?? "") ||
        request.headers.has("Content-Encoding")) return hidden(415);
    const length = request.headers.get("Content-Length");
    if (length !== null && !/^(?:0|[1-9][0-9]{0,8})$(?![\s\S])/.test(length)) return hidden(400);
    if (length !== null && Number(length) > MAX_SNAPSHOT_BYTES) return hidden(413);

    const bytes = await readBounded(request.body);
    if (length !== null && bytes.byteLength !== Number(length)) return hidden(400);
    const time = now();
    const snapshot = admitSnapshot(bytes, time);
    if (!snapshot) return hidden(422);
    const expiration = Math.floor((Date.parse(snapshot.capturedAt) + FRESHNESS_MS) / 1000);
    // KV rejects expiration under 60s. Leave a small transport margin; never
    // extend retention past the capture-based expiry to satisfy the minimum.
    if (expiration - time.getTime() / 1000 < 65) return hidden(422);
    await env.SNAPSHOT.put(KEY, bytes.buffer, { expiration });
    return hidden(204);
  } catch (error) {
    return hidden(error instanceof BodyLimit && request.method === "PUT" ? 413 : 503);
  }
}

export default {
  fetch(request, env) {
    return serveSnapshot(request, env, {
      now: () => new Date(),
      digest: async bytes => new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
      sameBytes: (a, b) => crypto.subtle.timingSafeEqual(a, b),
    });
  },
};
