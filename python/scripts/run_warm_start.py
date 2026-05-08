from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_DIR = REPO_ROOT / "python"
WARM_START_ROOT = PYTHON_DIR / "runs" / "warm-start"
DEFAULT_CONFIG = "configs/train.warm-start.yaml"
DEFAULT_RUN_ID = "v1"
EVAL_DECK = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures" / "deck-a.json"
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
EVAL_GAMES = 50


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Phase 5 warm-start training and persist manifest"
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument(
        "--skip-train", action="store_true", help="re-use existing run; only write manifest"
    )
    parser.add_argument("--skip-eval", action="store_true", help="skip evaluate-vs-random gate")
    parser.add_argument(
        "--force",
        action="store_true",
        help="remove an existing run_dir before training (cleans up partial runs)",
    )
    args = parser.parse_args(argv)

    run_dir = WARM_START_ROOT / args.run_id
    if not args.skip_train:
        if run_dir.exists():
            summary_path = run_dir / "summary.json"
            if summary_path.exists() and not args.force:
                print(
                    f"warm-start: completed run already exists at {run_dir} — "
                    "pass --skip-train to reuse or --force to overwrite",
                    file=sys.stderr,
                )
                return 2
            print(f"warm-start: removing existing run dir {run_dir}")
            shutil.rmtree(run_dir)
        _train(args.config, args.seed, args.run_id)

    if not run_dir.exists():
        print(f"warm-start: expected run dir not found at {run_dir}", file=sys.stderr)
        return 2

    checkpoint_pt = _locate_checkpoint(run_dir, args.run_id)
    canonical_checkpoint = WARM_START_ROOT / "checkpoint.pt"
    _link_or_copy(checkpoint_pt, canonical_checkpoint)

    eval_result = None
    if not args.skip_eval:
        eval_result = _evaluate_vs_random(args.run_id, args.seed)

    manifest = _build_manifest(
        run_id=args.run_id,
        run_dir=run_dir,
        checkpoint_path=canonical_checkpoint,
        seed=args.seed,
        config_path=args.config,
        eval_result=eval_result,
    )
    manifest_path = WARM_START_ROOT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"warm-start: wrote {manifest_path}")
    return 0


def _train(config: str, seed: int, run_id: str) -> None:
    cmd = [
        "uv",
        "run",
        "helperbot",
        "train",
        "--config",
        config,
        "--seed",
        str(seed),
        "--run-id",
        run_id,
    ]
    print(f"warm-start: training -> {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(PYTHON_DIR), check=False)
    if result.returncode != 0:
        raise SystemExit(f"warm-start: train failed (exit {result.returncode})")


def _locate_checkpoint(run_dir: Path, run_id: str) -> Path:
    candidates = sorted((run_dir / "checkpoints").glob(f"{run_id}-final*.pt"))
    if not candidates:
        candidates = sorted((run_dir / "checkpoints").glob("*-final*.pt"))
    if not candidates:
        candidates = sorted((run_dir / "checkpoints").glob("*.pt"))
    if not candidates:
        raise SystemExit(f"warm-start: no checkpoint .pt under {run_dir / 'checkpoints'}")
    return candidates[-1]


def _link_or_copy(source: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        target.unlink()
    try:
        rel = source.resolve().relative_to(target.parent.resolve())
    except ValueError:
        rel = source.resolve()
    target.symlink_to(rel)
    print(f"warm-start: linked {target} -> {rel}")


def _evaluate_vs_random(run_id: str, seed: int) -> dict[str, int | float | str]:
    cmd = [
        "uv",
        "run",
        "helperbot",
        "evaluate",
        "--player-a",
        f"checkpoint:runs/warm-start/{run_id}/checkpoints",
        "--player-b",
        "random",
        "--games",
        str(EVAL_GAMES),
        "--seed",
        str(seed + 42),
        "--deck-pool",
        str(EVAL_DECK),
        "--bridge-script",
        str(BRIDGE_SCRIPT),
    ]
    print(f"warm-start: evaluating -> {' '.join(cmd)}")
    result = subprocess.run(
        cmd,
        cwd=str(PYTHON_DIR),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(f"warm-start: evaluate failed (exit {result.returncode})")
    print(result.stdout)

    wins_a, wins_b, draws = _parse_eval_output(result.stdout)
    return {
        "games": EVAL_GAMES,
        "wins_a": wins_a,
        "wins_b": wins_b,
        "draws": draws,
        "win_rate_a": round(wins_a / EVAL_GAMES, 4) if EVAL_GAMES else 0.0,
    }


def _parse_eval_output(stdout: str) -> tuple[int, int, int]:
    wins_a = 0
    wins_b = 0
    draws = 0
    for line in stdout.splitlines():
        m = re.match(r"\s*wins_a:\s*(\d+)", line)
        if m:
            wins_a = int(m.group(1))
            continue
        m = re.match(r"\s*wins_b:\s*(\d+)", line)
        if m:
            wins_b = int(m.group(1))
            continue
        m = re.match(r"\s*draws:\s*(\d+)", line)
        if m:
            draws = int(m.group(1))
    return wins_a, wins_b, draws


def _build_manifest(
    *,
    run_id: str,
    run_dir: Path,
    checkpoint_path: Path,
    seed: int,
    config_path: str,
    eval_result: dict[str, int | float | str] | None,
) -> dict[str, object]:
    git_commit = (
        (run_dir / "git-commit").read_text(encoding="utf-8").strip()
        if (run_dir / "git-commit").exists()
        else ""
    )
    config_payload = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    network_config = config_payload.get("network", {})
    config_text = (PYTHON_DIR / config_path).read_text(encoding="utf-8")
    config_hash = hashlib.sha256(config_text.encode("utf-8")).hexdigest()
    relative_checkpoint = checkpoint_path.resolve().relative_to(WARM_START_ROOT.resolve())

    manifest: dict[str, object] = {
        "run_id": run_id,
        "config_path": config_path,
        "config_hash": config_hash,
        "git_commit": git_commit,
        "seed": seed,
        "network_config": network_config,
        "checkpoint_relative_path": str(relative_checkpoint),
        "date_iso": datetime.now(UTC).isoformat(),
    }
    if eval_result is not None:
        manifest.update(eval_result)
    return manifest


if __name__ == "__main__":
    raise SystemExit(main())
