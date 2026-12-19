// Read one DeepSeek Harness v4 session log and emit only allowlisted usage metadata.
// Raw message, prompt, response, tool, and attachment content never reaches stdout.
import { readFileSync, statSync } from 'node:fs'
import { zstdDecompressSync } from 'node:zlib'

const MAX_COMPRESSED_BYTES = 256 * 1024 * 1024
const MAX_DECOMPRESSED_BYTES = 512 * 1024 * 1024
const MAX_STRING = 256

function fail(code, exitCode = 2) {
  process.stderr.write(code + '\n')
  process.exit(exitCode)
}

const file = process.argv[2]
if (typeof file !== 'string' || file.length === 0) fail('usage', 64)

let raw
try {
  const stat = statSync(file)
  if (!stat.isFile()) fail('session_not_file')
  if (stat.size > MAX_COMPRESSED_BYTES) fail('session_too_large', 4)
  raw = readFileSync(file)
} catch {
  fail('session_unreadable', 3)
}

let text
try {
  if (file.endsWith('.zstd')) {
    if (typeof zstdDecompressSync !== 'function') fail('node_zstd_unavailable', 6)
    const decoded = zstdDecompressSync(raw, { maxOutputLength: MAX_DECOMPRESSED_BYTES })
    if (decoded.length > MAX_DECOMPRESSED_BYTES) fail('session_too_large', 4)
    text = decoded.toString('utf8')
  } else {
    if (raw.length > MAX_DECOMPRESSED_BYTES) fail('session_too_large', 4)
    text = raw.toString('utf8')
  }
} catch {
  fail('session_decompress_failed', 3)
}

let events = []
let header = null
try {
  const lines = text.split(/\r?\n/)
  for (const line of lines) {
    if (line.trim() === '') continue
    const value = JSON.parse(line)
    if (value === null || typeof value !== 'object' || Array.isArray(value)) {
      fail('session_invalid_record', 3)
    }
    if (header === null) {
      if (value.type !== 'session') fail('session_missing_header', 3)
      header = value
      continue
    }
    if (value.type === 'session') fail('session_duplicate_header', 3)
    if (!Number.isSafeInteger(value.seq) || value.seq !== events.length) {
      fail('session_invalid_sequence', 3)
    }
    if (typeof value.type !== 'string' || !Number.isFinite(value.time)) {
      fail('session_invalid_record', 3)
    }
    events.push(value)
  }
} catch {
  fail('session_invalid_json', 3)
}

if (header === null) fail('session_missing_header', 3)
if (header.version !== 4) fail('session_unsupported_version', 5)
if (typeof header.id !== 'string' || header.id.length === 0 || header.id.length > 128) {
  fail('session_invalid_header', 3)
}

const cwd = typeof header.cwd === 'string' && header.cwd.length > 0 && header.cwd.length <= 4096
  ? header.cwd : null

// A fork's inherited prefix duplicates the parent session's model calls. The
// current child-owned suffix starts after the last inherited cut marker.
let cut = -1
if (header.isSeeded === true) {
  cut = -2
  for (const event of events) {
    if (event.type === 'session/end-seed' && event.data && event.data.inherited === true) {
      cut = event.seq
    }
  }
  if (cut < 0) fail('session_inherited_cut_unknown', 5)
}

function textOrNull(value) {
  return typeof value === 'string' && value.length > 0 && value.length <= MAX_STRING ? value : null
}

function finiteNumberOrNull(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function allowUsage(rawUsage) {
  if (rawUsage === null || typeof rawUsage !== 'object' || Array.isArray(rawUsage)) return null
  const keys = ['inputTokens', 'outputTokens', 'cacheReadTokens', 'cacheWriteTokens',
    'reasoningTokens', 'totalTokens']
  const out = {}
  for (const key of keys) {
    if (rawUsage[key] === undefined) continue
    const value = rawUsage[key]
    // Python validates type, range, and cross-field invariants. Anything that
    // is not already a finite JSON number stays unknown instead of coerced.
    if (typeof value === 'number' && Number.isFinite(value)) out[key] = value
    else return { invalid: true }
  }
  return out
}

function streamSummary(stream) {
  let usage = null
  let finish = null
  if (!Array.isArray(stream)) return { usage, finish }
  for (const record of stream) {
    if (record === null || typeof record !== 'object' || record.type !== 'chunk') continue
    const chunk = record.chunk
    if (chunk === null || typeof chunk !== 'object') continue
    if (chunk.type === 'usage') usage = allowUsage(chunk.usage)
    if (chunk.type === 'finish') finish = chunk.reason && typeof chunk.reason === 'object'
      ? textOrNull(chunk.reason.kind) : null
  }
  return { usage, finish }
}

function statusFor(finish, interrupted) {
  if (interrupted === true) return 'cancelled'
  if (finish === 'stop' || finish === 'tool-calls' || finish === 'max-tokens') return 'completed'
  if (finish === 'error') return 'failed'
  if (finish === 'aborted') return 'cancelled'
  return 'unknown'
}

function safeTurn(value) {
  return Number.isSafeInteger(value) && value >= 0 && value <= 9007199254740991 ? value : null
}

let latestRouteProvider = null
let latestRouteModel = null
let latestEffort = null
const output = []

for (const event of events) {
  if (event.seq <= cut) continue
  const data = event.data
  if (data === null || typeof data !== 'object' || Array.isArray(data)) continue

  if (event.type === 'request/context') {
    latestRouteProvider = textOrNull(data.provider) ?? latestRouteProvider
    latestRouteModel = textOrNull(data.model) ?? latestRouteModel
    continue
  }
  if (event.type === 'request/header') {
    const config = data.header && typeof data.header === 'object' ? data.header.config : null
    if (config && typeof config === 'object' && typeof config.reasoningEffort === 'string') {
      latestEffort = textOrNull(config.reasoningEffort)
    }
    const provider = config && typeof config === 'object' ? textOrNull(config.provider) : null
    const model = config && typeof config === 'object' ? textOrNull(config.model) : null
    if (provider !== null) latestRouteProvider = provider
    if (model !== null) latestRouteModel = model
    continue
  }

  let usage = null
  let finish = null
  let interrupted = false
  let sourceProvider = null
  let sourceModel = null

  if (event.type === 'assistant/message') {
    const message = data.message && typeof data.message === 'object' ? data.message : null
    const source = message && typeof message.source === 'object' && message.source !== null
      ? message.source : null
    if (source) {
      sourceProvider = textOrNull(source.provider)
      sourceModel = textOrNull(source.model)
    }
    const summary = streamSummary(data.stream)
    usage = allowUsage(data.usage) ?? summary.usage
    finish = summary.finish
    interrupted = data.interrupted === true
  } else if (event.type === 'assistant/attempt') {
    const summary = streamSummary(data.stream)
    usage = summary.usage
    finish = summary.finish
  } else {
    continue
  }

  output.push({
    record_type: event.type,
    session_id: header.id,
    seq: event.seq,
    time_ms: event.time,
    cwd,
    turn: safeTurn(data.turn),
    step: safeTurn(data.step),
    provider: sourceProvider ?? latestRouteProvider,
    model: sourceModel ?? latestRouteModel,
    observed_effort: latestEffort,
    status: statusFor(finish, interrupted),
    usage,
  })
}

for (const record of output) process.stdout.write(JSON.stringify(record) + '\n')
