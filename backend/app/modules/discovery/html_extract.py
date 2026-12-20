"""Read a saved job page: visible text plus schema.org `JobPosting` objects (JSON-LD).

Uses only the standard library HTML parser. The page is untrusted data: nothing in it is
executed or interpreted as an instruction; we only read text and JSON values.
"""

import json
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

_SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "head"}
_BLOCK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section",
    "article", "header", "footer", "table",
}  # fmt: skip


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.json_ld: list[str] = []
        self._skip_depth = 0
        self._in_json_ld = False
        self._json_buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and ("type", "application/ld+json") in [
            (k, (v or "").lower()) for k, v in attrs
        ]:
            self._in_json_ld = True
            self._json_buffer = []
            return
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._in_json_ld and tag == "script":
            self.json_ld.append("".join(self._json_buffer))
            self._in_json_ld = False
            return
        if tag in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._json_buffer.append(data)
        elif not self._skip_depth:
            self.text_parts.append(data)


@dataclass
class ExtractedPage:
    text: str
    job_postings: list[dict[str, Any]] = field(default_factory=list)


def html_to_text(html: str) -> str:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    return _clean("".join(parser.text_parts))


def extract_page(html: str) -> ExtractedPage:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    postings: list[dict[str, Any]] = []
    for block in parser.json_ld:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue  # malformed JSON-LD is common; ignore it rather than fail the import
        postings.extend(_find_job_postings(data))
    return ExtractedPage(text=_clean("".join(parser.text_parts)), job_postings=postings)


def _find_job_postings(node: Any) -> list[dict[str, Any]]:
    if isinstance(node, list):
        return [p for item in node for p in _find_job_postings(item)]
    if not isinstance(node, dict):
        return []
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    if "JobPosting" in kinds:
        return [node]
    return _find_job_postings(node.get("@graph", []))


def _clean(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()
