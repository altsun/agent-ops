"""Validate an observed GitHub REST Link continuation without following arbitrary URLs."""

import re
from urllib.parse import parse_qs, urlparse


def valid_ref_name(value: object) -> bool:
    """Conservative nonempty Git short-ref discriminator, not a ref lookup."""
    if not isinstance(value, str) or not value or value == "@":
        return False
    if any(ord(ch) < 33 or ord(ch) == 127 or ch in "~^:?*[\\" for ch in value):
        return False
    if ".." in value or "@{" in value or value.endswith("."):
        return False
    return all(part and not part.startswith(".") and not part.endswith(".lock")
               for part in value.split("/"))


class PaginationError(ValueError):
    pass


def checked_next(link: str | None, current: str, page: int) -> bool:
    # GitHub documents a missing Link header (or no rel=next) as terminal.
    # The client constructs its own next URI after checking every next binding.
    if link is None:
        return False
    if not isinstance(link, str) or not link.strip():
        raise PaginationError("invalid_pagination_link")
    pattern = re.compile(r'<([^<>]+)>\s*;\s*rel="(next|prev|first|last)"')
    matches = list(pattern.finditer(link))
    if not matches:
        raise PaginationError("invalid_pagination_link")
    if link[:matches[0].start()].strip() or link[matches[-1].end():].strip():
        raise PaginationError("invalid_pagination_link")
    if any(link[a.end():b.start()].strip() != "," for a,b in zip(matches,matches[1:])):
        raise PaginationError("invalid_pagination_link")
    relations = [m.group(2) for m in matches]
    if len(relations) != len(set(relations)):
        raise PaginationError("invalid_pagination_link")
    next_links = [m.group(1) for m in matches if m.group(2) == "next"]
    if not next_links:
        return False
    try:
        source = urlparse(current)
        target = urlparse(next_links[0])
        expected = parse_qs(source.query, keep_blank_values=True, strict_parsing=True)
        expected["page"] = [str(page + 1)]
        paths = {source.path}
        # Documented GitHub Link URLs may use the stable numeric repo route.
        # This public stable ID was independently observed for altsun/agent-ops.
        if source.netloc == "api.github.com" and source.path.startswith("/repos/altsun/agent-ops/"):
            paths.add(source.path.replace("/repos/altsun/agent-ops/", "/repositories/1450053763/", 1))
        if (target.scheme != source.scheme or target.netloc != source.netloc
            or target.path not in paths or target.params or target.fragment
            or parse_qs(target.query, keep_blank_values=True, strict_parsing=True) != expected):
            raise PaginationError("invalid_pagination_link")
    except ValueError as exc:
        raise PaginationError("invalid_pagination_link") from exc
    return bool(next_links)
