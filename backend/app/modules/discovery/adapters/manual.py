"""Manual import adapter: pasted text, a saved job page (HTML) or a link with optional fields.

Precedence for each field: what the user typed > the page's JSON-LD > rules over the text.
Dates: JSON-LD `datePosted` is `confirmed`; a date typed by the user or relative text
("hace 3 días") is `estimated`; otherwise `unknown` (ADR-0015).
A pasted URL is stored as the posting link; it is never fetched.
"""

from app.modules.discovery.adapters.json_ld import candidate_from_json_ld
from app.modules.discovery.dates import at_local_midnight, parse_relative
from app.modules.discovery.html_extract import extract_page
from app.modules.discovery.ports import ParseContext, RawItem
from app.modules.discovery.schemas import ManualImportIn, PostingCandidate


class ManualAdapter:
    name = "manual"

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        data = ManualImportIn.model_validate(item.payload)
        text = data.text or ""
        structured: PostingCandidate | None = None
        if data.html:
            page = extract_page(data.html)
            text = text or page.text
            for posting in page.job_postings:
                structured = candidate_from_json_ld(posting, ctx)
                if structured is not None:
                    break

        base = structured or PostingCandidate(
            title=_first_line(text) or "Vacante sin título", description=text
        )
        updates: dict[str, object] = {}
        if not base.description:
            updates["description"] = text
        if data.title:
            updates["title"] = data.title
        if data.company:
            updates["company"] = data.company
        if data.location:
            updates["location"] = data.location
        if data.work_mode:
            updates["work_mode"] = data.work_mode
        if data.url:
            updates["url"] = str(data.url)
        if data.apply_url:
            updates["apply_url"] = str(data.apply_url)
        if data.apply_email:
            updates["apply_email"] = data.apply_email

        if base.date_confidence != "confirmed":
            if data.posted_on:
                updates |= {
                    "posted_at": at_local_midnight(data.posted_on, ctx.timezone),
                    "date_confidence": "estimated",
                    "date_source": "user_input",
                }
            elif (relative := parse_relative(text, ctx.now)) is not None:
                updates |= {
                    "posted_at": relative,
                    "date_confidence": "estimated",
                    "date_source": "relative_text",
                }
        return base.model_copy(update=updates)


def _first_line(text: str) -> str | None:
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:150]
    return None
