"""Export use cases: the filtered list as CSV and the HTML report of one search."""

import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.clock import Clock, SystemClock
from app.core.errors import NotFoundError
from app.modules.dashboard.exports import (
    Row,
    local,
    opportunities_csv,
    render_report,
    report_posting,
)
from app.modules.dashboard.repository import DashboardRepository
from app.modules.dashboard.schemas import OpportunityFilters, ReportSavedOut, SortOrder
from app.modules.discovery.models import SearchRun
from app.modules.discovery.schemas import PostingView
from app.modules.discovery.search import run_out
from app.modules.tracker.service import TrackerService

# The CSV exports the whole filtered list, not one page; this cap keeps a request bounded.
MAX_EXPORT_ROWS = 5000

RUN_STATUS_LABELS = {
    "queued": "En cola",
    "running": "En curso",
    "succeeded": "Completada",
    "partial": "Parcial (alguna fuente falló)",
    "failed": "Fallida",
    "interrupted": "Interrumpida",
}
SOURCE_STATUS_LABELS = {
    "pending": "Pendiente",
    "running": "En curso",
    "succeeded": "Completada",
    "failed": "Falló",
    "skipped": "Omitida",
}
RUN_MODE_LABELS = {"incremental": "Incremental", "custom": "Personalizada"}


class ReportService:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        reports_dir: Path | None = None,
        timezone: str | None = None,
    ) -> None:
        settings = get_settings()
        self.session = session
        self.clock = clock or SystemClock()
        self.repo = DashboardRepository(session)
        self.reports_dir = reports_dir or settings.private_data_dir / "reports"
        self.tz = ZoneInfo(timezone or settings.app_timezone)

    def opportunities_csv(
        self, view: PostingView, filters: OpportunityFilters, sort: SortOrder
    ) -> str:
        rows, _ = self.repo.opportunities(view, filters, sort, MAX_EXPORT_ROWS, 0)
        return opportunities_csv(self._with_status(rows), self.tz)

    def search_report(self, run_id: uuid.UUID) -> str:
        run = self.session.get(SearchRun, run_id)
        if run is None:
            raise NotFoundError("Búsqueda no encontrada.")
        out = run_out(run)
        postings = [
            report_posting(p, ev, status, self.tz)
            for p, ev, status in self._with_status(self.repo.brought_by_run(run_id))
        ]
        open_postings = [p for p in postings if p.posting_status == "Abierta"]
        return render_report(
            {
                "generated_at": local(self.clock.now(), self.tz, with_time=True),
                "timezone": self.tz.key,
                "run_started": local(out.created_at, self.tz, with_time=True),
                "run_finished": local(out.finished_at, self.tz, with_time=True),
                "run_mode": RUN_MODE_LABELS.get(out.mode, out.mode),
                "run_status": RUN_STATUS_LABELS.get(out.status, out.status),
                "error_summary": out.error_summary,
                "sources": [
                    s.model_copy(update={"status": SOURCE_STATUS_LABELS.get(s.status, s.status)})
                    for s in out.sources
                ],
                "postings": postings,
                "open_postings": open_postings,
                "other_postings": [p for p in postings if p.posting_status != "Abierta"],
                "high_count": sum(1 for p in open_postings if p.priority_key == "high"),
            }
        )

    def save_search_report(self, run_id: uuid.UUID) -> ReportSavedOut:
        """Write the report under `data/private/reports/` (gitignored: it has personal data)."""
        html = self.search_report(run_id)
        run = self.session.get(SearchRun, run_id)
        assert run is not None  # checked by search_report
        started = run.created_at.astimezone(self.tz).strftime("%Y%m%d-%H%M")
        filename = f"busqueda-{started}-{str(run_id)[:8]}.html"
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        (self.reports_dir / filename).write_text(html, encoding="utf-8")
        return ReportSavedOut(filename=filename, path=f"data/private/reports/{filename}")

    def _with_status(self, rows) -> list[Row]:
        statuses = TrackerService(self.session).statuses_for([p.id for p, _ in rows])
        return [(p, ev, statuses[p.id]) for p, ev in rows]
