"""Discovery use cases: ingest postings from any source, list them, discard and restore.

`ingest()` is the shared pipeline (acquire -> parse -> prepare -> quality -> dedup/store).
Every source goes through it; it never commits, so a caller (an import now, a search run in
Iteration 3) decides the transaction boundary.

Deduplication (docs/DATA_MODEL.md): same source + external id, then same link key (ATS id or
canonical URL), then same fingerprint (only when the company is known), then identical
content (the same text pasted twice). A match adds a
sighting and may update the posting; it never creates a second posting (CA-QUAL-1/2).
"""

import hashlib
import json
import uuid
from dataclasses import dataclass, replace
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError, NotFoundError
from app.modules.discovery.adapters.manual import ManualAdapter
from app.modules.discovery.models import (
    Company,
    JobPosting,
    JobSighting,
    PostingDiscard,
    RawDocument,
    Source,
)
from app.modules.discovery.pipeline import (
    CONFIDENCE_RANK,
    CONTENT_FIELDS,
    PreparedPosting,
    bounded_id,
    derive,
    prepare,
)
from app.modules.discovery.ports import ParseContext, RawItem, SourceAdapter
from app.modules.discovery.quality import assess
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import (
    DiscardOut,
    IngestOutcome,
    ManualImportIn,
    MatchedBy,
    PostingCandidate,
    PostingDetailOut,
    PostingListOut,
    PostingSummaryOut,
    PostingView,
    SightingOut,
)

MANUAL_SOURCE_KEY = "manual"
# A newer confirmed publication date counts as a repost only beyond this margin
# (sources sometimes shift timestamps by hours when re-indexing).
REPOST_MIN_GAP = timedelta(days=1)
# Columns copied from a prepared posting to the row (content + derived identity).
_COPIED = (*CONTENT_FIELDS, "title_normalized", "seniority", "location_normalized",
           "canonical_url", "link_key", "fingerprint", "content_hash", "apply_channel")  # fmt: skip


@dataclass(frozen=True)
class IngestResult:
    posting_id: uuid.UUID
    outcome: IngestOutcome
    matched_by: MatchedBy | None
    discard_reason: str | None
    title: str


class DiscoveryService:
    def __init__(
        self, session: Session, clock: Clock | None = None, timezone: str | None = None
    ) -> None:
        self.session = session
        self.repo = DiscoveryRepository(session)
        self.clock = clock or SystemClock()
        self.timezone = ZoneInfo(timezone or get_settings().app_timezone)

    # --- manual import ---
    def import_manual(self, data: ManualImportIn) -> IngestResult:
        result = self._ingest_manual(data)
        self.session.commit()
        return result

    def import_batch(self, items: list[ManualImportIn]) -> list[IngestResult]:
        results = [self._ingest_manual(item) for item in items]
        self.session.commit()
        return results

    def _ingest_manual(self, data: ManualImportIn) -> IngestResult:
        source = self._require_source(MANUAL_SOURCE_KEY)
        payload = data.model_dump(mode="json", exclude_none=True)
        item = RawItem(payload=payload, url=payload.get("url"))
        return self.ingest(source, ManualAdapter(), item)

    # --- shared pipeline ---
    def ingest(
        self,
        source: Source,
        adapter: SourceAdapter,
        item: RawItem,
        search_run_id: uuid.UUID | None = None,
        candidate: PostingCandidate | None = None,
    ) -> IngestResult:
        """Store one raw item and merge it into the postings. `candidate` skips re-parsing."""
        now = self.clock.now()
        raw = self._store_raw(source, item)
        if candidate is None:
            candidate = adapter.parse(item, self.parse_context())
        prepared = prepare(candidate)
        company = self._company_for(prepared)

        existing, matched_by = self._match(source, prepared)
        if existing is None:
            posting = self._create(source, prepared, company)
            verdict = assess(candidate)
            outcome: IngestOutcome = "new"
            if verdict is not None:
                posting.status = "closed" if verdict.reason == "closed" else "discarded"
                posting.closed_at = now if verdict.reason == "closed" else None
                self.session.flush()
                self.repo.add(
                    PostingDiscard(
                        job_posting_id=posting.id,
                        reason=verdict.reason,
                        detail=verdict.detail,
                        rule_ref=verdict.rule_ref,
                        discarded_at=now,
                    )
                )
                outcome = "discarded"
            change = "new"
        else:
            posting = existing
            change = self._update(
                posting,
                prepared,
                company,
                # Only the same item re-sent by its source (same external id) is a source
                # update allowed to overwrite; any other match (another source, a second
                # manual paste) only fills missing fields.
                overwrite=matched_by == "external_id",
                reopen=assess(candidate) is None,
            )
            outcome = change

        self.session.flush()
        self.repo.add(
            JobSighting(
                job_posting_id=posting.id,
                source_id=source.id,
                raw_document_id=raw.id,
                search_run_id=search_run_id,
                external_id=prepared.external_id,
                source_url=prepared.url,
                seen_at=now,
                change=change,
                matched_by=matched_by,
            )
        )
        self.session.flush()
        active = self.repo.active_discard(posting.id)
        return IngestResult(
            posting_id=posting.id,
            outcome=outcome,
            matched_by=matched_by,
            discard_reason=active.reason if active else None,
            title=posting.title,
        )

    def parse_context(self) -> ParseContext:
        return ParseContext(now=self.clock.now(), timezone=self.timezone)

    def _store_raw(self, source: Source, item: RawItem) -> RawDocument:
        canonical = json.dumps(item.payload, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        raw = self.repo.get_raw(source.id, digest)
        if raw is None:
            raw = RawDocument(
                source_id=source.id,
                external_id=bounded_id(item.external_id),
                url=item.url,
                content_hash=digest,
                fetched_at=self.clock.now(),
                payload=item.payload,
            )
            self.repo.add(raw)
            self.session.flush()
        return raw

    def _company_for(self, p: PreparedPosting) -> Company | None:
        if not p.company_normalized:
            return None
        company = self.repo.find_company(p.company_normalized)
        if company is None:
            company = Company(name=p.company_name_raw, name_normalized=p.company_normalized)
            self.repo.add(company)
            self.session.flush()
        return company

    def _match(
        self, source: Source, p: PreparedPosting
    ) -> tuple[JobPosting | None, MatchedBy | None]:
        if p.external_id and (found := self.repo.find_by_external_id(source.id, p.external_id)):
            return found, "external_id"
        if p.link_key and (found := self.repo.find_by_link_key(p.link_key)):
            return found, "link"
        # Without a company the fingerprint is too weak (two recruiters, same generic title).
        if p.company_normalized:
            found = self.repo.find_by_fingerprint(p.fingerprint)
            if found is not None and self._may_be_same(found, source, p):
                return found, "fingerprint"
        found = self.repo.find_by_content_hash(p.content_hash)
        if found is not None and self._may_be_same(found, source, p):
            return found, "content"
        return None, None

    def _may_be_same(self, found: JobPosting, source: Source, p: PreparedPosting) -> bool:
        """Weak matches (fingerprint, content) never join postings with distinct identities.

        Companies often publish the same title several times (another team, another opening):
        two different ATS ids, or two different ids from the same source, are two postings.
        """
        both_strong = _link_strength(p.link_key) == 2 == _link_strength(found.link_key)
        if both_strong and p.link_key != found.link_key:
            return False
        return not (
            p.external_id and self.repo.has_other_external_id(found.id, source.id, p.external_id)
        )

    def _create(self, source: Source, p: PreparedPosting, company: Company | None) -> JobPosting:
        now = self.clock.now()
        posting = JobPosting(
            source_id=source.id,
            company_id=company.id if company else None,
            **{name: getattr(p, name) for name in _COPIED},
            posted_at=p.posted_at,
            source_updated_at=p.source_updated_at,
            date_confidence=p.date_confidence,
            date_source=p.date_source,
            first_discovered_at=now,
            last_seen_at=now,
            status="open",
            link_status="unchecked",
            missing_snapshot_count=0,
        )
        self.repo.add(posting)
        self.session.flush()
        return posting

    def _update(
        self,
        posting: JobPosting,
        p: PreparedPosting,
        company: Company | None,
        overwrite: bool,
        reopen: bool,
    ) -> IngestOutcome:
        """Merge a new sighting into an existing posting; return the sighting change."""
        now = self.clock.now()
        posting.last_seen_at = now
        change: IngestOutcome = "unchanged"
        active = self.repo.active_discard(posting.id)

        # A rule judged the stored content "not a job"; this sighting passes the rules, so the
        # new content replaces it and the automatic discard is reverted. Discards made by the
        # user ("manual") are never undone automatically.
        replaces_rejected = reopen and active is not None and active.reason == "not_a_job"
        if replaces_rejected:
            active.reverted_at, active.reverted_by = now, "rule"
            posting.status = "open"
            change = "updated"

        merged = _merge(posting, p, overwrite=overwrite or replaces_rejected)
        if merged.content_hash != posting.content_hash:
            for name in _COPIED:
                setattr(posting, name, getattr(merged, name))
            change = "updated"
        elif _link_strength(merged.link_key) > _link_strength(posting.link_key):
            posting.link_key, posting.canonical_url = merged.link_key, merged.canonical_url
        if company is not None and posting.company_id is None:
            posting.company_id = company.id
        if p.source_updated_at and p.source_updated_at != posting.source_updated_at:
            posting.source_updated_at = p.source_updated_at
            change = "updated"

        # Dates: a newer confirmed publication date is a repost; a better-confidence date
        # for the same publication just upgrades the record (never "new").
        if (
            p.date_confidence == "confirmed"
            and posting.date_confidence == "confirmed"
            and p.posted_at
            and posting.posted_at
            and p.posted_at - posting.posted_at > REPOST_MIN_GAP
            and (posting.reposted_at is None or p.posted_at > posting.reposted_at)
        ):
            posting.reposted_at = p.posted_at
            change = "reposted"
        elif CONFIDENCE_RANK[p.date_confidence] > CONFIDENCE_RANK[posting.date_confidence]:
            posting.posted_at = p.posted_at
            posting.date_confidence = p.date_confidence
            posting.date_source = p.date_source

        # Seen again after being detected as closed: it reappeared, so it was reposted.
        if reopen and posting.status == "closed" and active and active.reason == "closed":
            active.reverted_at, active.reverted_by = now, "rule"
            posting.status = "open"
            posting.closed_at = None
            posting.reposted_at = p.posted_at if p.date_confidence == "confirmed" else now
            change = "reposted"
        return change

    # --- queries ---
    def list_postings(
        self, view: PostingView, query: str | None = None, limit: int = 50, offset: int = 0
    ) -> PostingListOut:
        items, total = self.repo.list_postings(view, query, limit, offset)
        reasons = self.repo.active_discard_reasons([p.id for p in items])
        return PostingListOut(
            items=[posting_summary(p, reasons.get(p.id)) for p in items],
            total=total,
            counts=self.repo.count_by_view(),
        )

    def get_posting(self, posting_id: uuid.UUID) -> PostingDetailOut:
        posting = self._require_posting(posting_id)
        active = self.repo.active_discard(posting.id)
        summary = posting_summary(posting, active.reason if active else None)
        return PostingDetailOut(
            **summary.model_dump(),
            description=posting.description,
            employment_type=posting.employment_type,
            apply_channel=posting.apply_channel,
            apply_url=posting.apply_url,
            apply_email=posting.apply_email,
            source_updated_at=posting.source_updated_at,
            last_seen_at=posting.last_seen_at,
            closed_at=posting.closed_at,
            date_source=posting.date_source,  # type: ignore[arg-type]
            link_status=posting.link_status,
            sightings=[
                SightingOut(
                    id=s.id,
                    source_key=s.source.key,
                    source_label=s.source.label,
                    source_url=s.source_url,
                    seen_at=s.seen_at,
                    change=s.change,  # type: ignore[arg-type]
                    matched_by=s.matched_by,  # type: ignore[arg-type]
                )
                for s in self.repo.list_sightings(posting.id)
            ],
            discards=[DiscardOut.model_validate(d) for d in self.repo.list_discards(posting.id)],
        )

    # --- discard / restore (RF-Q6: every discard is reversible) ---
    def discard(self, posting_id: uuid.UUID, detail: str | None = None) -> PostingDetailOut:
        posting = self._require_posting(posting_id)
        if self.repo.active_discard(posting.id) is not None:
            raise ConflictError("posting is already discarded")
        self.repo.add(
            PostingDiscard(
                job_posting_id=posting.id,
                reason="manual",
                detail=detail,
                rule_ref="user",
                discarded_at=self.clock.now(),
            )
        )
        posting.status = "discarded"
        self.session.commit()
        return self.get_posting(posting.id)

    def restore(self, posting_id: uuid.UUID) -> PostingDetailOut:
        posting = self._require_posting(posting_id)
        active = self.repo.active_discard(posting.id)
        if active is None:
            raise ConflictError("posting is not discarded")
        active.reverted_at, active.reverted_by = self.clock.now(), "user"
        posting.status = "open"
        posting.closed_at = None
        self.session.commit()
        return self.get_posting(posting.id)

    # --- rule discards owned by other modules (e.g. matching's preference filters) ---
    def apply_rule_discard(
        self, posting: JobPosting, reason: str, detail: str, rule_ref: str
    ) -> bool:
        """Discard an open posting by a rule. Never overrides an active discard, and never
        repeats one the user already reverted (the user's decision wins). Does not commit."""
        if posting.status != "open" or self.repo.active_discard(posting.id) is not None:
            return False
        if self.repo.user_reverted(posting.id, reason, rule_ref):
            return False
        self.repo.add(
            PostingDiscard(
                job_posting_id=posting.id,
                reason=reason,
                detail=detail,
                rule_ref=rule_ref,
                discarded_at=self.clock.now(),
            )
        )
        posting.status = "discarded"
        return True

    def revert_rule_discard(self, posting: JobPosting, rule_prefix: str) -> bool:
        """Undo an active discard made by a rule whose `rule_ref` starts with `rule_prefix`
        (the rule no longer applies, e.g. the user changed preferences). Does not commit."""
        active = self.repo.active_discard(posting.id)
        if active is None or not (active.rule_ref or "").startswith(rule_prefix):
            return False
        active.reverted_at, active.reverted_by = self.clock.now(), "rule"
        posting.status = "open"
        return True

    # --- helpers ---
    def _require_source(self, key: str) -> Source:
        source = self.repo.get_source(key)
        if source is None:
            raise NotFoundError(f"source '{key}' is not configured")
        return source

    def _require_posting(self, posting_id: uuid.UUID) -> JobPosting:
        posting = self.repo.get_posting(posting_id)
        if posting is None:
            raise NotFoundError("posting not found")
        return posting


def _link_strength(link_key: str | None) -> int:
    """0: no link, 1: plain canonical URL, 2: ATS/platform id (survives URL variations)."""
    if not link_key:
        return 0
    return 1 if link_key.startswith("url:") else 2


def _merge(posting: JobPosting, p: PreparedPosting, overwrite: bool) -> PreparedPosting:
    """Combine the stored posting with a new extraction and re-derive identity fields."""
    values: dict[str, object] = {}
    for name in CONTENT_FIELDS:
        current, incoming = getattr(posting, name), getattr(p, name)
        empty_current = current in (None, "", "unknown")
        empty_incoming = incoming in (None, "", "unknown")
        values[name] = incoming if not empty_incoming and (overwrite or empty_current) else current
    merged = derive(replace(p, **values, url=p.url or posting.canonical_url))  # type: ignore[arg-type]
    # Keep the posting's link identity unless the new one is stronger (e.g. ATS id vs. URL).
    if _link_strength(posting.link_key) >= _link_strength(merged.link_key):
        merged = replace(merged, link_key=posting.link_key, canonical_url=posting.canonical_url)
    return merged


def posting_summary(p: JobPosting, discard_reason: str | None) -> PostingSummaryOut:
    return PostingSummaryOut(
        id=p.id,
        title=p.title,
        company=p.company.name if p.company else p.company_name_raw,
        location=p.location,
        work_mode=p.work_mode,  # type: ignore[arg-type]
        seniority=p.seniority,
        posted_at=p.posted_at,
        reposted_at=p.reposted_at,
        first_discovered_at=p.first_discovered_at,
        date_confidence=p.date_confidence,  # type: ignore[arg-type]
        status=p.status,  # type: ignore[arg-type]
        source_key=p.source.key,
        canonical_url=p.canonical_url,
        salary_min=p.salary_min,
        salary_max=p.salary_max,
        salary_currency=p.salary_currency,
        salary_period=p.salary_period,
        discard_reason=discard_reason,
    )
