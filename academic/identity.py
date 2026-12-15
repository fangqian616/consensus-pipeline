"""Bibliographic identity shared by search, report generation and verification."""

import re


def canonical_doi(value):
    return re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
        "",
        (value or "").strip().casefold(),
    ).rstrip(".")


def paper_key(paper):
    get = (
        paper.get if isinstance(paper, dict) else lambda key: getattr(paper, key, None)
    )
    doi = canonical_doi(get("doi"))
    if doi:
        return ("doi", doi)
    return (
        "title",
        " ".join((get("title") or "").casefold().split()),
        str(get("year") or ""),
        tuple(get("authors") or []),
    )


def bind_cache(entries, papers):
    """Never interpret a report number as a position in a search result."""
    matches = {}
    for entry in entries:
        if entry.index in matches:
            raise ValueError(f"Duplicate reference [{entry.index}]")
        if entry.doi:
            candidates = [
                p
                for p in papers
                if canonical_doi(p.get("doi")) == canonical_doi(entry.doi)
            ]
        else:
            candidates = [
                p
                for p in papers
                if p.get("title")
                and p["title"].rstrip(".").casefold() in entry.raw_text.casefold()
            ]
        if len(candidates) != 1:
            raise ValueError(
                f"Reference [{entry.index}] has {len(candidates)} cache matches. Check DOI/title."
            )
        matches[entry.index] = candidates[0]
    return matches
