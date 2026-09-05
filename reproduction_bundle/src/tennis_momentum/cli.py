"""Command-line interface for the gated Tennis Momentum V2.0 programme."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from tennis_momentum.orchestration.phase0 import run_phase0


app = typer.Typer(no_args_is_help=True, add_completion=False)
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "study_v2.yaml"


def _latest_run() -> Path | None:
    runs = ROOT / "runs"
    candidates = sorted((path for path in runs.glob("*") if path.is_dir()), key=lambda path: path.stat().st_mtime)
    return candidates[-1] if candidates else None


def _load_gate(run_id: str) -> dict:
    path = ROOT / "runs" / run_id / "manifests" / "phase0_gate.json"
    if not path.exists():
        raise typer.BadParameter(f"Phase-0 gate not found for run {run_id}: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


@app.command("audit-data")
def audit_data(
    mode: Annotated[str, typer.Option(help="Logging mode: dev, test, or prod")] = "dev",
    config: Annotated[Path, typer.Option(help="Study configuration path")] = DEFAULT_CONFIG,
    run_id: Annotated[str | None, typer.Option(help="Optional deterministic run identifier")] = None,
) -> None:
    """Execute Phase 0 and enforce its hard stop."""

    if mode not in {"dev", "test", "prod"}:
        raise typer.BadParameter("mode must be dev, test, or prod")
    result = run_phase0(ROOT, config, mode=mode, run_id=run_id)
    typer.echo(f"run_id={result.run_id}")
    typer.echo(f"gate={result.status}")
    typer.echo(f"report={result.report_path}")
    if result.status == "blocked":
        raise typer.Exit(code=2)


@app.command()
def status(
    run_id: Annotated[str | None, typer.Option(help="Run identifier")] = None,
    latest: Annotated[bool, typer.Option(help="Use the most recent run")] = False,
) -> None:
    """Show run status, gate result, warnings, and artifact locations."""

    if latest or run_id is None:
        run_path = _latest_run()
        if run_path is None:
            typer.echo("No runs found.")
            raise typer.Exit(code=1)
        run_id = run_path.name
    manifest_path = ROOT / "runs" / run_id / "manifests" / "run_manifest.json"
    gate_path = ROOT / "runs" / run_id / "manifests" / "phase0_gate.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    gate = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.exists() else {}
    typer.echo(json.dumps({"manifest": manifest, "phase0_gate": gate}, indent=2, sort_keys=True))


@app.command("run")
def run_command(
    to_phase: Annotated[int, typer.Option(min=0, max=7)] = 0,
    mode: Annotated[str, typer.Option()] = "dev",
    run_id: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Run only phases authorised by a passed Phase-0 gate."""

    if to_phase == 0:
        result = run_phase0(ROOT, DEFAULT_CONFIG, mode=mode, run_id=run_id)
        if result.status == "blocked":
            raise typer.Exit(code=2)
        return
    if run_id is None:
        latest = _latest_run()
        if latest is None:
            raise typer.BadParameter("No Phase-0 run exists. Run audit-data first.")
        run_id = latest.name
    gate = _load_gate(run_id)
    if gate.get("status") != "pass":
        typer.echo(
            f"REFUSED: Phase-0 gate for {run_id} is {gate.get('status', 'unknown')}; "
            f"Phases 1-{to_phase} are not authorised."
        )
        raise typer.Exit(code=2)
    raise typer.BadParameter("Downstream execution is unavailable until a validated Phase-0 pass exists.")


@app.command()
def freeze(run_id: Annotated[str, typer.Option()]) -> None:
    """Freeze only a run with a passed Phase-0 gate."""

    gate = _load_gate(run_id)
    if gate.get("status") != "pass":
        typer.echo(f"REFUSED: cannot freeze a run with Phase-0 status {gate.get('status')}.")
        raise typer.Exit(code=2)
    raise typer.BadParameter("No Phase 0-6 completed run is available to freeze.")


@app.command()
def confirm(
    freeze_id: Annotated[str, typer.Option()],
    mode: Annotated[str, typer.Option()] = "prod",
) -> None:
    """Refuse locked confirmation unless a valid freeze bundle exists."""

    del mode
    path = ROOT / "data" / "locks" / f"{freeze_id}.json"
    if not path.exists():
        typer.echo(f"REFUSED: freeze bundle does not exist: {path}")
        raise typer.Exit(code=2)
    raise typer.BadParameter("Locked confirmation is not available before Phases 0-6 pass.")


@app.command()
def reproduce(manifest: Annotated[Path, typer.Option(exists=True, dir_okay=False)]) -> None:
    """Validate that a manifest belongs to a reproducible completed run."""

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    if payload.get("status") != "complete":
        typer.echo(f"REFUSED: manifest status is {payload.get('status')}; no completed analysis exists.")
        raise typer.Exit(code=2)
    raise typer.BadParameter("No completed Phases 0-7 run is currently available to reproduce.")


@app.command("unsafe-demo")
def unsafe_demo(
    allow_known_leakage: Annotated[bool, typer.Option(help="Acknowledge invalid scientific inference")] = False,
    mode: Annotated[str, typer.Option(help="dev, test, or prod logging; always unsafe")] = "dev",
    run_id: Annotated[str | None, typer.Option()] = None,
) -> None:
    """UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE."""
    if not allow_known_leakage:
        raise typer.BadParameter("UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE: requires --allow-known-leakage")
    from tennis_momentum.orchestration.demo import WARNING, run_unsafe_demo

    try:
        run_dir = run_unsafe_demo(ROOT, allow_known_leakage=True, mode=mode, run_id=run_id)
    except ValueError as exc:
        raise typer.BadParameter(f"{WARNING}: {exc}") from exc
    typer.echo(f"{WARNING}\nrun={run_dir}\nreport={run_dir / 'unsafe_demo_report.md'}")


if __name__ == "__main__":
    app()
