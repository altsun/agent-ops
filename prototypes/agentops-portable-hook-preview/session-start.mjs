import { readSync } from 'node:fs';
import { posix } from 'node:path';

const MAX_BYTES = 16 * 1024;
const CONTEXT = 'Agent Ops portable hook preview (synthetic only; no telemetry or approval changes).';

function accept(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) return false;
  if (input.hook_event_name !== 'SessionStart') return false;
  if (typeof input.session_id !== 'string' || input.session_id.length === 0) return false;
  const cwd = input.cwd;
  if (typeof cwd !== 'string' || cwd.includes('\0')) return false;
  // A drive-relative or current-drive-root-relative Windows path is not fully qualified.
  return posix.isAbsolute(cwd) || /^[A-Za-z]:[/\\]/.test(cwd)
    || /^\\\\[^\\/]+[\\/][^\\/]+/.test(cwd);
}

function main() {
  const inputBytes = Buffer.alloc(MAX_BYTES + 1);
  let length = 0;
  while (length < inputBytes.length) {
    const read = readSync(0, inputBytes, length, inputBytes.length - length, null);
    if (read === 0) break;
    length += read;
  }
  if (length > MAX_BYTES) return;
  const raw = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
    .decode(inputBytes.subarray(0, length));
  const input = JSON.parse(raw);
  if (accept(input)) process.stdout.write(JSON.stringify({ additional_context: CONTEXT }));
}

try {
  main();
} catch {
  // The no-op response is zero bytes, not an empty object or a diagnostic dump.
}
