"""Command line interface (`jsi`). Entry point for cron-triggered jobs."""

import typer

from app import __version__

app = typer.Typer(help="Job Search Intelligence System CLI", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the application version."""
    typer.echo(__version__)


@app.command("run-daily")
def run_daily() -> None:
    """Run the daily discovery + evaluation pipeline (implemented in Iteration 3)."""
    typer.echo("run-daily is not implemented yet (planned for Iteration 3).")
    raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
