"""CI local: las mismas revisiones que .github/workflows/ci.yml, sin GitHub Actions.

Uso (desde la raíz del repo, con uv instalado):

    uv run --no-project python scripts/ci_local.py            # revisa y muestra el resultado
    uv run --no-project python scripts/ci_local.py --publicar # además marca el commit en GitHub
    uv run --no-project python scripts/ci_local.py --instalar-hook  # correrlo antes de cada push

Para cada versión de Python (3.11 y 3.12) crea un entorno aparte en .ci-local/ y corre
ruff check, ruff format --check, pytest, compileall y uv build. No cuesta minutos de
GitHub: corre en el PC o en el entorno de CI.

--publicar deja un estado "ci-local" (verde o rojo) en el commit con la API de estados de
GitHub (gh api .../statuses/<sha>), así el PR muestra el resultado igual que con Actions.
Solo publica si el árbol está limpio y el commit ya está en GitHub, para que el estado
corresponda exactamente a lo que se revisó. El puente de macOS (job macos-bridge) no se
puede revisar en Windows ni Linux; queda fuera.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHONS = ("3.11", "3.12")
CONTEXT = "ci-local"
HOOK = """#!/bin/sh
# Instalado por scripts/ci_local.py --instalar-hook: CI local antes de cada push.
exec uv run --no-project python scripts/ci_local.py
"""


def steps(python: str) -> list[tuple[str, list[str]]]:
    run = ["uv", "run", "--frozen", "--no-sync", "--python", python]
    return [
        (
            "sync",
            ["uv", "sync", "--frozen", "--extra", "dev", "--extra", "levels", "--python", python],
        ),
        ("ruff check", [*run, "ruff", "check", "."]),
        ("ruff format", [*run, "ruff", "format", "--check", "."]),
        ("pytest", [*run, "pytest"]),
        ("compileall", [*run, "python", "-m", "compileall", "-q", "src"]),
    ]


def run_step(name: str, cmd: list[str], env: dict[str, str]) -> bool:
    began = time.monotonic()
    done = subprocess.run(
        cmd,
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    took = time.monotonic() - began
    ok = done.returncode == 0
    print(f"  {'OK ' if ok else 'MAL'} {name} ({took:.0f} s)")
    if not ok:
        tail = (done.stdout + done.stderr).strip().splitlines()[-40:]
        print("\n".join(f"      {line}" for line in tail))
    return ok


def check_all(pythons: tuple[str, ...]) -> list[str]:
    failed = []
    for python in pythons:
        print(f"Python {python}")
        env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(ROOT / ".ci-local" / f"py{python}")}
        for name, cmd in steps(python):
            if not run_step(name, cmd, env):
                failed.append(f"{python} {name}")
                break  # the next steps would only repeat the failure
    print("build")
    out = ROOT / ".ci-local" / "dist"
    if not run_step("uv build", ["uv", "build", "--out-dir", str(out)], dict(os.environ)):
        failed.append("uv build")
    return failed


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def publish(ok: bool, summary: str) -> None:
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("No publico: hay cambios sin commit; el estado no sería de este commit.")
    sha = git("rev-parse", "HEAD")
    if not git("branch", "-r", "--contains", sha):
        raise SystemExit(f"No publico: {sha[:7]} no está en GitHub todavía (haz push primero).")
    url = git("remote", "get-url", "origin")
    repo = url.removesuffix(".git").replace(":", "/").split("/")[-2:]
    state = "success" if ok else "failure"
    done = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{repo[0]}/{repo[1]}/statuses/{sha}",
            "-f",
            f"state={state}",
            "-f",
            f"context={CONTEXT}",
            "-f",
            f"description={summary[:140]}",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["sin detalle"]
        raise SystemExit(
            f"No pude publicar el estado en GitHub ({detail[0]}). Revisa `gh auth status`; "
            "el resultado de arriba sigue valiendo."
        )
    print(f"Estado {CONTEXT} publicado en {sha[:7]}: {'verde' if ok else 'rojo'}.")


def install_hook() -> None:
    hooks = Path(git("rev-parse", "--git-path", "hooks"))
    hooks = hooks if hooks.is_absolute() else ROOT / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    path = hooks / "pre-push"
    if path.exists() and "ci_local.py" not in path.read_text(encoding="utf-8", errors="replace"):
        raise SystemExit(f"Ya hay otro hook en {path}; no lo piso.")
    path.write_text(HOOK, encoding="utf-8", newline="\n")
    path.chmod(0o755)
    print(f"Hook instalado: {path}. Saltarlo una vez: git push --no-verify")


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("--publicar", action="store_true", help="marcar el commit en GitHub")
    cli.add_argument("--python", action="append", help="solo estas versiones (repetible)")
    cli.add_argument("--instalar-hook", action="store_true", help="correr antes de cada push")
    args = cli.parse_args(argv)
    if args.instalar_hook:
        install_hook()
        return 0
    began = time.monotonic()
    pythons = tuple(args.python or PYTHONS)
    failed = check_all(pythons)
    took = time.monotonic() - began
    ok = not failed
    summary = (
        f"Python {', '.join(pythons)}: todo OK en {took:.0f} s"
        if ok
        else f"falló: {', '.join(failed)}"
    )
    print(("VERDE " if ok else "ROJO ") + summary)
    if args.publicar:
        publish(ok, summary)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
