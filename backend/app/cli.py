"""Command line interface (`jsi`)."""

from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import ValidationError

from app import __version__
from app.composition import register_hooks
from app.core.errors import DomainError
from app.db import get_sessionmaker
from app.modules.discovery.runner import execute_run
from app.modules.discovery.schemas import (
    ManualBatchIn,
    ManualImportIn,
    SearchRunIn,
    SearchRunOut,
    SourceCreateIn,
)
from app.modules.discovery.search import SearchService
from app.modules.discovery.service import DiscoveryService
from app.modules.discovery.sources import SourceService
from app.modules.discovery.watchlist import SUPPORTED_ATS, specs_from_registry
from app.modules.matching.assisted import AssistedService
from app.modules.matching.schemas import AssistedExportIn, AssistedImportIn
from app.modules.matching.service import MatchingService
from app.modules.profile.schemas import ProfileImportFile
from app.modules.profile.service import ProfileService

app = typer.Typer(help="Job Search Intelligence System CLI", no_args_is_help=True)
profile_app = typer.Typer(help="Manage the professional profile.", no_args_is_help=True)
app.add_typer(profile_app, name="profile")
postings_app = typer.Typer(help="Import and inspect job postings.", no_args_is_help=True)
app.add_typer(postings_app, name="postings")
search_app = typer.Typer(help="On-demand incremental search.", no_args_is_help=True)
app.add_typer(search_app, name="search")
sources_app = typer.Typer(help="Manage the watchlist of sources.", no_args_is_help=True)
app.add_typer(sources_app, name="sources")
matching_app = typer.Typer(help="Evaluate postings against the profile.", no_args_is_help=True)
app.add_typer(matching_app, name="matching")
register_hooks()  # a CLI search also evaluates what it found


def _fail(exc: Exception) -> typer.Exit:
    typer.secho(str(exc), fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the application version."""
    typer.echo(__version__)


@profile_app.command("import")
def profile_import(
    path: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, help="profile.yaml to import")
    ],
    note: Annotated[str, typer.Option(help="Change note stored with the new version.")] = "import",
) -> None:
    """Validate a profile YAML and import it (creates a new version only if it changed)."""
    try:
        data = ProfileImportFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except ValidationError as exc:
        typer.secho(f"Invalid profile file:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    with get_sessionmaker()() as session:
        result = ProfileService(session).import_file(data, change_note=note)
    if result.created_new_version:
        typer.secho(f"Profile imported: version {result.version}", fg=typer.colors.GREEN)
    else:
        typer.echo(f"No changes: profile stays at version {result.version}")


@profile_app.command("export")
def profile_export(path: Annotated[Path, typer.Argument(dir_okay=False)]) -> None:
    """Export the current profile (with sources and base CVs) to YAML."""
    with get_sessionmaker()() as session:
        data = ProfileService(session).export_file()
    path.write_text(
        yaml.safe_dump(data.model_dump(mode="json"), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    typer.echo(f"Profile exported to {path}")


_OUTCOME_LABELS = {
    "new": "nueva",
    "updated": "actualizada",
    "unchanged": "ya existía",
    "reposted": "republicada",
    "discarded": "descartada",
}


@postings_app.command("import")
def postings_import(
    path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            help=".json/.yaml (list of postings or {items: [...]}), .html (saved page) or .txt/.md",
        ),
    ],
    url: Annotated[str | None, typer.Option(help="Posting link (single-posting files).")] = None,
    origin: Annotated[str | None, typer.Option(help='Where it was found, e.g. "LinkedIn".')] = None,
) -> None:
    """Import postings from a local file (nothing is fetched from the internet)."""
    content = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    try:
        if suffix in (".json", ".yaml", ".yml"):
            data = yaml.safe_load(content)  # YAML is a superset of JSON
            items = ManualBatchIn.model_validate(
                data if isinstance(data, dict) else {"items": data}
            ).items
        else:
            field = "html" if suffix in (".html", ".htm") else "text"
            items = [ManualImportIn.model_validate({field: content, "url": url, "origin": origin})]
    except ValidationError as exc:
        typer.secho(f"Invalid postings file:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    with get_sessionmaker()() as session:
        results = DiscoveryService(session).import_batch(items)
    for result in results:
        reason = f" ({result.discard_reason})" if result.discard_reason else ""
        typer.echo(f"- {_OUTCOME_LABELS[result.outcome]}{reason}: {result.title}")


# --- search ---------------------------------------------------------------------------------


@search_app.command("run")
def search_run(
    source: Annotated[
        list[str] | None, typer.Option("--source", "-s", help="Source key (repeatable).")
    ] = None,
    date_from: Annotated[
        str | None, typer.Option("--from", help="Custom period start, YYYY-MM-DD.")
    ] = None,
    date_to: Annotated[
        str | None, typer.Option("--to", help="Custom period end, YYYY-MM-DD.")
    ] = None,
) -> None:
    """Search for new postings now (incremental, or a custom period with --from/--to)."""
    custom = bool(date_from or date_to)
    try:
        body = SearchRunIn.model_validate(
            {
                "mode": "custom" if custom else "incremental",
                "sources": source or None,
                "date_from": date_from,
                "date_to": date_to,
            }
        )
    except ValidationError as exc:
        raise _fail(exc) from exc
    with get_sessionmaker()() as session:
        try:
            run = SearchService(session).start(body)
        except DomainError as exc:
            raise _fail(exc) from exc
    typer.echo(f"Searching {len(run.sources)} source(s)...")
    execute_run(run.id)
    with get_sessionmaker()() as session:
        _print_run(SearchService(session).get(run.id))


def _print_run(run: SearchRunOut) -> None:
    for s in run.sources:
        if s.status == "succeeded":
            detail = (
                f"{s.new_postings} nuevas, {s.updated} actualizadas, {s.reposted} republicadas, "
                f"{s.duplicates} ya conocidas, {s.discarded} descartadas, {s.closed} cerradas, "
                f"{s.out_of_window} fuera de ventana, {s.api_calls} llamadas"
            )
        else:
            detail = s.error or ""
        typer.echo(f"- {s.label} [{s.status}]: {detail}")
    color = {"succeeded": typer.colors.GREEN, "partial": typer.colors.YELLOW}.get(
        run.status, typer.colors.RED
    )
    typer.secho(f"Search {run.status}: {run.totals}", fg=color)


# --- sources --------------------------------------------------------------------------------


@sources_app.command("list")
def sources_list() -> None:
    """List the configured sources and their cursors."""
    with get_sessionmaker()() as session:
        for s in SourceService(session).list():
            flag = "on " if s.enabled else "off"
            cursor = s.last_success_window_end.isoformat() if s.last_success_window_end else "-"
            typer.echo(f"[{flag}] {s.key:<32} {s.kind:<8} cursor={cursor} {s.last_error or ''}")


@sources_app.command("add")
def sources_add(
    careers_url: Annotated[str, typer.Argument(help="Greenhouse/Lever/Ashby careers page URL.")],
    label: Annotated[str | None, typer.Option(help="Display name (company).")] = None,
) -> None:
    """Add an ATS board from its public careers page URL."""
    try:
        data = SourceCreateIn.model_validate({"careers_url": careers_url, "label": label})
        with get_sessionmaker()() as session:
            created = SourceService(session).add(data)
    except (ValidationError, DomainError) as exc:
        raise _fail(exc) from exc
    typer.secho(f"Source added: {created.key}", fg=typer.colors.GREEN)


@sources_app.command("seed-examples")
def sources_seed_examples() -> None:
    """Add the verified example boards and searches (existing ones are left untouched)."""
    with get_sessionmaker()() as session:
        result = SourceService(session).seed_examples()
    typer.echo(f"Added {len(result.created)}, already present {len(result.existing)}.")


@sources_app.command("import-registry")
def sources_import_registry(
    path: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, help="career-ops boards .ndjson file")
    ],
    ats: Annotated[list[str] | None, typer.Option(help="ATS to include (repeatable).")] = None,
    board: Annotated[list[str] | None, typer.Option(help="Board token (repeatable).")] = None,
    name: Annotated[str | None, typer.Option(help="Company name fragment.")] = None,
    country: Annotated[str | None, typer.Option(help="ISO country code, e.g. AR.")] = None,
) -> None:
    """Import boards from a local career-ops registry file (CC BY 4.0, attribution kept)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    specs = specs_from_registry(lines, ats or SUPPORTED_ATS, board or (), name, country)
    if not specs:
        raise _fail(ValueError("no rows matched the filters"))
    if not (board or name or country) and len(specs) > 50:
        raise _fail(
            ValueError(f"{len(specs)} boards matched: narrow it with --board, --name or --country")
        )
    with get_sessionmaker()() as session:
        result = SourceService(session).add_specs(specs)
    typer.echo(f"Added {len(result.created)}, already present {len(result.existing)}.")


# --- matching -------------------------------------------------------------------------------

_PRIORITY_LABELS = {"high": "alta", "medium": "media", "low": "baja", "excluded": "excluida"}


@matching_app.command("evaluate")
def matching_evaluate(
    force: Annotated[bool, typer.Option(help="Re-evaluate even current evaluations.")] = False,
) -> None:
    """Evaluate pending postings with the deterministic rule engine."""
    with get_sessionmaker()() as session:
        try:
            s = MatchingService(session).evaluate_pending(force=force)
        except DomainError as exc:
            raise _fail(exc) from exc
    typer.secho(
        f"Evaluadas {s.evaluated} de {s.candidates} ({s.current} ya al día); excluidas "
        f"{s.excluded}, descartadas {s.discarded}, restauradas {s.restored}, "
        f"mantenidas por vos {s.kept_by_user}. Perfil v{s.profile_version}.",
        fg=typer.colors.GREEN,
    )


@matching_app.command("ranking")
def matching_ranking(limit: Annotated[int, typer.Option(min=1, max=200)] = 20) -> None:
    """Show open postings ordered by estimated compatibility."""
    with get_sessionmaker()() as session:
        ranking = MatchingService(session).ranking(limit=limit)
    for item in ranking.items:
        e, p = item.evaluation, item.posting
        score = f"{e.score:5.1f}" if e.score is not None else "  -  "
        typer.echo(f"{score} [{_PRIORITY_LABELS[e.priority]:<8}] {p.title} — {p.company or '?'}")


@matching_app.command("export-pending")
def matching_export(
    path: Annotated[Path, typer.Argument(dir_okay=False, help="Where to write the package.")],
    limit: Annotated[int, typer.Option(min=1, max=20)] = 5,
) -> None:
    """Write an evaluation package to paste into Claude, ChatGPT or Gemini (ADR-0017)."""
    with get_sessionmaker()() as session:
        try:
            package = AssistedService(MatchingService(session)).export(
                AssistedExportIn(limit=limit)
            )
        except DomainError as exc:
            raise _fail(exc) from exc
    path.write_text(package.prompt, encoding="utf-8")
    typer.echo(f"Package with {len(package.posting_ids)} posting(s) written to {path}")


@matching_app.command("import")
def matching_import(
    path: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="Assistant's JSON.")],
    tool: Annotated[str, typer.Option(help="claude | chatgpt | gemini | other")] = "claude",
) -> None:
    """Import the JSON answer of an assistant for an exported package."""
    try:
        data = AssistedImportIn(tool=tool, response=path.read_text(encoding="utf-8"))  # type: ignore[arg-type]
    except ValidationError as exc:
        raise _fail(exc) from exc
    with get_sessionmaker()() as session:
        try:
            result = AssistedService(MatchingService(session)).import_response(data)
        except DomainError as exc:
            raise _fail(exc) from exc
    typer.secho(
        f"Importadas {len(result.imported)}; requisitos degradados {result.degraded}; "
        f"rechazadas {len(result.rejected)}.",
        fg=typer.colors.GREEN,
    )
    for r in result.rejected:
        typer.echo(f"- {r.posting_id}: {r.error}")


if __name__ == "__main__":
    app()
