"""Bounded GH CLI response projection. No credentials read and no writes.

The bounds cover this adapter's subprocess invocations and locally captured
stdout, not GitHub's internal HTTP redirects, retries or server behavior.
"""
from __future__ import annotations

import re
import subprocess
import threading
from urllib.parse import parse_qsl, urlencode, urlsplit

MAX_PAGE_BYTES = 1024 * 1024
MAX_COLLECTION_BYTES = 4 * 1024 * 1024
MAX_HEADER_BYTES = 16384
READ_SECONDS = 30
MAX_PAGES = 20


class ReadHold(RuntimeError):
    pass


def need(ok, reason):
    if not ok:
        raise ReadHold(reason)


def bounded_capture(command, limit):
    """Read at most limit+1 bytes in-process, discard stderr and stop on fault."""
    need(type(limit) is int and 0 < limit <= MAX_PAGE_BYTES, "GITHUB_BYTE_LIMIT")
    proc = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    result = []

    def read():
        try:
            result.append(proc.stdout.read(limit + 1))
        except OSError:
            result.append(None)

    worker = threading.Thread(target=read, daemon=True)
    worker.start()
    worker.join(READ_SECONDS)
    if worker.is_alive():
        # This owns only the direct child, not arbitrary descendants. A
        # descendant retaining the pipe is unconfirmed, never a retry.
        proc.kill()
        proc.wait(timeout=2)
        worker.join(1)
        if not worker.is_alive():
            proc.stdout.close()
        raise ReadHold("GITHUB_READ_TIMEOUT")
    try:
        need(len(result) == 1 and type(result[0]) is bytes, "GITHUB_READ_FAILED")
        if len(result[0]) > limit:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=2)
            raise ReadHold("GITHUB_BYTE_LIMIT")
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
            raise ReadHold("GITHUB_READ_TIMEOUT") from None
        need(proc.returncode == 0, "GITHUB_READ_FAILED")
        return result[0]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
        proc.stdout.close()


def query_pairs(query):
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise ReadHold("PAGINATION_LINK_UNKNOWN") from None
    need(len(pairs) == len({key for key, _ in pairs}), "PAGINATION_LINK_UNKNOWN")
    return dict(pairs)


def split_endpoint(path):
    parsed = urlsplit(path)
    need(not parsed.scheme and not parsed.netloc and not parsed.fragment
         and parsed.path.startswith("repos/"), "INVALID_ENDPOINT")
    query = query_pairs(parsed.query)
    need(query.get("per_page") == "100" and "page" not in query,
         "PAGINATION_LINK_UNKNOWN")
    return parsed.path, query


def included_response(raw, route, query, page):
    """Parse one exact 200 response; Link is never used as a request URL."""
    sep = b"\r\n\r\n" if b"\r\n\r\n" in raw else b"\n\n"
    head, match, body = raw.partition(sep)
    need(match and len(head) <= MAX_HEADER_BYTES, "GITHUB_HEADER_UNKNOWN")
    lines = head.decode("ascii", errors="strict").splitlines()
    need(lines and bool(re.fullmatch(r"HTTP/(?:1\.[01]|2(?:\.0)?|3(?:\.0)?) 200(?: .*)?",
                                      lines[0])), "GITHUB_HEADER_UNKNOWN")
    links = []
    for line in lines[1:]:
        name, colon, value = line.partition(":")
        need(colon and bool(re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name)),
             "GITHUB_HEADER_UNKNOWN")
        if name.casefold() == "link":
            links.append(value.strip())
    need(len(links) <= 1, "PAGINATION_LINK_UNKNOWN")
    if not links:
        return body, False
    relations = {}
    for part in links[0].split(","):
        link = re.fullmatch(r'<([^<>\s]+)>;\s*rel="(next|prev|first|last)"', part.strip())
        need(link is not None, "PAGINATION_LINK_UNKNOWN")
        uri, relation = link.groups()
        need(relation not in relations, "PAGINATION_LINK_UNKNOWN")
        parsed = urlsplit(uri)
        # Conservative: numeric aliases/cursor formats are unverified; HOLD.
        need(parsed.scheme == "https" and parsed.netloc == "api.github.com"
             and parsed.path == "/" + route and not parsed.fragment,
             "PAGINATION_LINK_UNKNOWN")
        params = query_pairs(parsed.query)
        raw_index = params.pop("page", "")
        need(bool(re.fullmatch(r"[1-9][0-9]{0,5}", raw_index))
             and params == query, "PAGINATION_LINK_UNKNOWN")
        index = int(raw_index)
        need((relation == "next" and index == page + 1)
             or (relation == "prev" and page > 1 and index == page - 1)
             or (relation == "first" and index == 1)
             or (relation == "last" and index >= page), "PAGINATION_LINK_UNKNOWN")
        relations[relation] = index
    return body, "next" in relations


def explicit_pages(path, read, decoder):
    route, query = split_endpoint(path)
    rows = []
    used = 0
    for index in range(1, MAX_PAGES + 1):
        limit = min(MAX_PAGE_BYTES, MAX_COLLECTION_BYTES - used)
        need(limit > 0, "GITHUB_BYTE_LIMIT")
        # Never follow the supplied URL. The next command is reconstructed
        # from the exact original endpoint and the verified sequential index.
        endpoint = route + "?" + urlencode({**query, "page": index})
        raw = read(endpoint, limit)
        need(type(raw) is bytes and len(raw) <= limit, "GITHUB_BYTE_LIMIT")
        used += len(raw)
        body, more = included_response(raw, route, query, index)
        rows.append(decoder(body.decode("utf-8", errors="strict")))
        if not more:
            return rows
    raise ReadHold("PAGINATION_LIMIT")
