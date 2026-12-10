"""Command-line interface.

Milestone 1: init-db, seed-demo, list, show-config, engines.
`discover` (milestone 2) and `detect` (milestone 3) are stubs for now.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional

import typer

from . import db, demo
from .config import load_config, load_secrets

app = typer.Typer(add_completion=False, help="Find independent inns the big booking sites miss.")

DbOpt = typer.Option(db.DEFAULT_DB_PATH, "--db", help="SQLite database path (git-ignored).")
ConfigOpt = typer.Option(Path("config.yaml"), "--config", "-c", help="Search config YAML.")


@app.command("init-db")
def init_db(db_path: Path = DbOpt) -> None:
    """Create the database and tables (safe to re-run)."""
    db.connect(db_path).close()
    typer.echo(f"Database ready: {db_path}")


@app.command("seed-demo")
def seed_demo(db_path: Path = DbOpt) -> None:
    """Load the fictional Harbor Point demo inns (no API key needed)."""
    conn = db.connect(db_path)
    n = demo.seed(conn)
    conn.close()
    typer.echo(f"Loaded {n} fictional demo properties into {db_path}")


@app.command("list")
def list_properties(db_path: Path = DbOpt) -> None:
    """Print the property table."""
    conn = db.connect(db_path)
    db.purge_expired_details(conn)
    conn.commit()
    places = db.list_places(conn)
    conn.close()
    if not places:
        typer.echo("No properties yet. Run `discover`, or `seed-demo` for sample data.")
        return
    typer.echo(f"{'Name':<34} {'Rating':>6} {'Reviews':>7}  {'Phone':<15} Website")
    for p in places:
        rating = f"{p.rating:.1f}" if p.rating is not None else "-"
        typer.echo(
            f"{p.name[:34]:<34} {rating:>6} {p.review_count or 0:>7}  "
            f"{(p.phone or '-'):<15} {p.website or '(none: call)'}"
        )
    typer.echo(f"\n{len(places)} properties")


@app.command("show-config")
def show_config(
    config: Path = ConfigOpt,
    destination: Optional[str] = typer.Option(None, help="Override destination."),
    check_in: Optional[str] = typer.Option(None, help="Override check-in (YYYY-MM-DD)."),
    check_out: Optional[str] = typer.Option(None, help="Override check-out (YYYY-MM-DD)."),
    max_price: Optional[float] = typer.Option(None, help="Override max price per night."),
) -> None:
    """Validate and print the effective search config, and which keys are set."""
    cfg = load_config(
        config if config.exists() else None,
        {"destination": destination, "check_in": check_in, "check_out": check_out,
         "max_price_per_night": max_price},
    )
    typer.echo(cfg.model_dump_json(indent=2))
    typer.echo(f"Nights: {cfg.nights}")
    s = load_secrets()
    typer.echo(f"GOOGLE_PLACES_API_KEY: {'set' if s.google_places_api_key else 'MISSING'}")
    typer.echo(f"ANTHROPIC_API_KEY:     {'set' if s.anthropic_api_key else 'not set (needed from milestone 5)'}")


@app.command()
def engines(db_path: Path = DbOpt) -> None:
    """Print the booking-engine distribution from the last detection run."""
    conn = db.connect(db_path)
    dist = db.engine_distribution(conn)
    conn.close()
    if not dist:
        typer.echo("No detections yet. Run `detect` first.")
        return
    total = sum(n for _, n in dist)
    for engine, n in dist:
        typer.echo(f"{engine:<20} {n:>4}  {n / total:6.1%}")
    typer.echo(f"{'total':<20} {total:>4}")


@app.command()
def discover(config: Path = ConfigOpt, dry_run: bool = typer.Option(
        False, "--dry-run", help="Show planned API calls and estimated cost; spend nothing.")) -> None:
    """[Milestone 2] Find independent lodging via Google Places."""
    typer.echo("Not built yet (milestone 2).")
    raise typer.Exit(1)


@app.command()
def detect(db_path: Path = DbOpt) -> None:
    """[Milestone 3] Detect each property's booking engine."""
    typer.echo("Not built yet (milestone 3).")
    raise typer.Exit(1)


if __name__ == "__main__":
    app()
