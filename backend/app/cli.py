"""Command line interface (`jsi`)."""

from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import ValidationError

from app import __version__
from app.db import get_sessionmaker
from app.modules.discovery.schemas import ManualBatchIn, ManualImportIn
from app.modules.discovery.service import DiscoveryService
from app.modules.profile.schemas import ProfileImportFile
from app.modules.profile.service import ProfileService

app = typer.Typer(help="Job Search Intelligence System CLI", no_args_is_help=True)
profile_app = typer.Typer(help="Manage the professional profile.", no_args_is_help=True)
app.add_typer(profile_app, name="profile")
postings_app = typer.Typer(help="Import and inspect job postings.", no_args_is_help=True)
app.add_typer(postings_app, name="postings")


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


if __name__ == "__main__":
    app()
