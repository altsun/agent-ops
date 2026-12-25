// Bounded regular-file snapshot for offline DSH reader; no content logs.
import * as fs from 'node:fs'

export const MAX_COMPRESSED_BYTES = 256 * 1024 * 1024

export class SessionInputError extends Error {
  constructor(code, exitCode = 3) {
    super(code)
    this.code = code
    this.exitCode = exitCode
  }
}

function sameSnapshot(a, b) {
  return a.isFile() && b.isFile() && a.dev === b.dev && a.ino === b.ino &&
    a.size === b.size && a.mtimeNs === b.mtimeNs && a.ctimeNs === b.ctimeNs
}

function admit(stat, limit) {
  if (!stat.isFile() || stat.isSymbolicLink()) {
    throw new SessionInputError('session_not_file', 2)
  }
  if (stat.size < 0n || stat.size > BigInt(limit)) {
    throw new SessionInputError('session_too_large', 4)
  }
}

// The smaller test limit is for synthetic verification only; the CLI always
// uses the existing fixed admission limit. Never let a caller raise it.
export function readBoundedSession(file, {
  io = fs, maxBytes = MAX_COMPRESSED_BYTES, platform = process.platform,
} = {}) {
  if (!Number.isSafeInteger(maxBytes) || maxBytes < 0 || maxBytes > MAX_COMPRESSED_BYTES) {
    throw new RangeError('invalid_input_limit')
  }
  const options = { bigint: true }
  const initial = io.lstatSync(file, options)
  admit(initial, maxBytes)
  let flags = io.constants.O_RDONLY
  // POSIX refuses a final symlink and avoids a blocking special-file open.
  // Windows does not expose the same open flags; compare the opened regular
  // object with its before/after path metadata below instead.
  if (platform !== 'win32') {
    const nofollow = io.constants.O_NOFOLLOW
    const nonblock = io.constants.O_NONBLOCK
    if (!Number.isInteger(nofollow) || nofollow <= 0 || nofollow > 0x7fffffff ||
        !Number.isInteger(nonblock) || nonblock <= 0 || nonblock > 0x7fffffff || (nofollow & nonblock) !== 0) {
      throw new SessionInputError('session_input_flags_unavailable')
    }
    flags |= nofollow
    flags |= nonblock
  }
  const fd = io.openSync(file, flags)
  try {
    const opened = io.fstatSync(fd, options)
    admit(opened, maxBytes)
    if (!sameSnapshot(initial, opened)) {
      throw new SessionInputError('session_changed')
    }
    const size = Number(opened.size)
    // Allocate at most the admitted size plus one sentinel, never read the
    // file to unbounded EOF. Changing files are skipped with a diagnostic and
    // may be retried on a later explicit or scheduled import.
    const buffer = Buffer.alloc(size + 1)
    let read = 0
    while (read < buffer.length) {
      const remaining = buffer.length - read
      const count = io.readSync(fd, buffer, read, remaining, read)
      if (!Number.isInteger(count) || count < 0 || count > remaining) {
        throw new SessionInputError('session_unreadable')
      }
      if (count === 0) break
      read += count
    }
    if (read > maxBytes) throw new SessionInputError('session_too_large', 4)
    const finished = io.fstatSync(fd, options)
    const current = io.lstatSync(file, options)
    if (read !== size || !sameSnapshot(opened, finished) || !sameSnapshot(opened, current)) {
      throw new SessionInputError('session_changed')
    }
    return buffer.subarray(0, size)
  } finally {
    io.closeSync(fd)
  }
}
