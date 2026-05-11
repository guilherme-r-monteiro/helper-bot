from __future__ import annotations

import argparse
import functools
import json
import secrets
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.checkpoint_store import CheckpointId
from helperbot.application.ports.run_recorder import RunId
from helperbot.application.usecases.train_policy import (
    TrainConfig,
    TrainPolicy,
)
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.adapters.disk_checkpoint_store import DiskCheckpointStore
from helperbot.infrastructure.adapters.disk_run_recorder import DiskRunRecorder
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.adapters.jsonl_metrics_sink import JsonlMetricsSink
from helperbot.infrastructure.cli._policy_registry import available_policy_ids, build_policy
from helperbot.infrastructure.policies._network import NetworkConfig

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.application.usecases.train_policy import DataCollectorFactory
    from helperbot.domain.policy import Policy
    from helperbot.infrastructure.policies._network import PolicyValueNet


_USAGE = "helperbot train --config <path> --seed <int> [--node <bin>] [--bridge-script <path>]"


def _default_bridge_script_path() -> Path:
    relative = Path("node") / "src" / "bridge" / "engine-bridge.js"
    here = Path(__file__).resolve()
    for ancestor in here.parents:
        candidate = ancestor / relative
        if candidate.exists():
            return candidate
    return Path.cwd() / relative


def run(argv: Sequence[str]) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        result = _execute(args)
    except FileNotFoundError as exc:
        sys.stderr.write(f"helperbot train: {exc}\n")
        return 2
    except ValueError as exc:
        sys.stderr.write(f"helperbot train: {exc}\n")
        return 2
    sys.stdout.write(
        f"run_id={result.run_id} checkpoint_id={result.checkpoint_id} "
        f"final_loss={result.final_loss:.6f}\n"
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="helperbot train", usage=_USAGE)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--node", default="node")
    parser.add_argument(
        "--bridge-script",
        type=Path,
        default=_default_bridge_script_path(),
    )
    parser.add_argument("--data-collector", default=None)
    parser.add_argument("--checkpoint-dir", type=Path, default=None)
    parser.add_argument("--runs-dir", type=Path, default=None)
    parser.add_argument("--metrics-path", type=Path, default=None)
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="0=sequential (legacy), -1=auto (cpu/2-1), >=1=explicit count",
    )
    parser.add_argument(
        "--max-wall-time-seconds",
        type=float,
        default=None,
        help="continuous-mode wall-time cap (0 = unlimited)",
    )
    parser.add_argument(
        "--max-total-train-steps",
        type=int,
        default=None,
        help="continuous-mode train-step cap (0 = unlimited)",
    )
    parser.add_argument(
        "--checkpoint-interval-steps",
        type=int,
        default=None,
        help="periodic checkpoint cadence in train steps (0 = disabled)",
    )
    parser.add_argument(
        "--resume-from",
        type=str,
        default=None,
        help="checkpoint id under --checkpoint-dir to resume from",
    )
    return parser


def _execute(args: argparse.Namespace) -> Any:
    config_path = Path(args.config).resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"config not found: {config_path}")
    config_payload = _load_config(config_path)

    train_config = _build_train_config(config_payload)
    if args.workers is not None:
        train_config = _replace_train_config(train_config, workers=args.workers)
    if args.max_wall_time_seconds is not None:
        train_config = _replace_train_config(
            train_config, max_wall_time_seconds=args.max_wall_time_seconds
        )
    if args.max_total_train_steps is not None:
        train_config = _replace_train_config(
            train_config, max_total_train_steps=args.max_total_train_steps
        )
    if args.checkpoint_interval_steps is not None:
        train_config = _replace_train_config(
            train_config, checkpoint_interval_steps=args.checkpoint_interval_steps
        )
    if args.resume_from is not None:
        train_config = _replace_train_config(
            train_config, resume_from=CheckpointId(args.resume_from)
        )
    deck_pool = _resolve_deck_pool(config_payload, config_dir=config_path.parent)
    schema = _resolve_schema(config_payload, deck_pool=deck_pool)

    collector_name = args.data_collector or str(config_payload.get("data_collector", "heuristic"))

    runs_dir = Path(args.runs_dir or config_payload.get("runs_dir") or "runs")
    run_id = RunId(args.run_id) if args.run_id else _generate_run_id()
    run_dir = runs_dir / run_id
    checkpoint_dir = Path(
        args.checkpoint_dir or config_payload.get("checkpoint_dir") or run_dir / "checkpoints"
    )
    metrics_path = Path(
        args.metrics_path or config_payload.get("metrics_path") or run_dir / "metrics.jsonl"
    )

    engine = HeadlessEngineAdapter(
        node_executable_path=args.node,
        bridge_script_path=str(args.bridge_script),
    )
    engine_factory = build_headless_engine_factory(
        node_executable_path=args.node,
        bridge_script_path=str(args.bridge_script),
    )
    checkpoint_store = DiskCheckpointStore(checkpoint_dir)
    run_recorder = DiskRunRecorder(runs_dir)
    metrics_sink = JsonlMetricsSink(metrics_path)

    factory = _resolve_data_collector_factory(collector_name, config_payload, engine=engine)
    eval_factory, eval_opponent = _resolve_eval_setup(config_payload, seed=args.seed)
    opponent_factory = _resolve_self_play_opponent_factory(train_config, seed=args.seed)
    if factory is not None:
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            checkpoint_store=checkpoint_store,
            run_recorder=run_recorder,
            metrics_sink=metrics_sink,
            data_collector_factory=factory,
            eval_player_factory=eval_factory,
            eval_opponent=eval_opponent,
            engine_factory=engine_factory,
            opponent_policy_factory=opponent_factory,
        )
    else:
        data_collector = _resolve_data_collector(collector_name, seed=args.seed)
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            checkpoint_store=checkpoint_store,
            run_recorder=run_recorder,
            metrics_sink=metrics_sink,
            data_collector=data_collector,
            eval_player_factory=eval_factory,
            eval_opponent=eval_opponent,
            engine_factory=engine_factory,
            opponent_policy_factory=opponent_factory,
        )
    return use_case.execute(
        config=train_config,
        seed=args.seed,
        deck_pool=deck_pool,
        run_id=run_id,
        config_overrides={
            "config_source": str(config_path),
            "encoding_cards": list(schema.card_vocabulary),
            "decks": [list(deck) for deck in deck_pool],
        },
    )


def build_headless_engine_factory(
    *,
    node_executable_path: str,
    bridge_script_path: str,
    snapshot_mode: str = "handle",
) -> Any:
    return functools.partial(
        HeadlessEngineAdapter,
        node_executable_path=node_executable_path,
        bridge_script_path=bridge_script_path,
        snapshot_mode=snapshot_mode,
    )


def _replace_train_config(config: TrainConfig, **kwargs: Any) -> TrainConfig:
    from dataclasses import replace  # noqa: PLC0415

    return replace(config, **kwargs)


def _generate_run_id() -> RunId:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    suffix = secrets.token_hex(4)
    return RunId(f"{timestamp}-{suffix}")


def _load_config(path: Path) -> Mapping[str, Any]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix in {".yml", ".yaml"}:
        return _parse_minimal_yaml(raw)
    parsed = json.loads(raw)
    if not isinstance(parsed, Mapping):
        raise ValueError(f"config must be a JSON object, got {type(parsed).__name__}")
    return parsed


def _parse_minimal_yaml(raw: str) -> Mapping[str, Any]:
    payload: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(0, payload)]
    pending_key: tuple[int, dict[str, Any], str] | None = None

    for line_no, raw_line in enumerate(raw.splitlines(), start=1):
        line = raw_line.split("#", 1)[0]
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        content = line.strip()

        pending_key = _resolve_pending_key(pending_key, indent, content, stack)

        while len(stack) > 1 and indent < stack[-1][0]:
            stack.pop()
        current = stack[-1][1]

        if content.startswith("- "):
            _append_list_item(current, content, line_no, raw_line)
            continue

        pending_key = _consume_mapping_line(
            content,
            current,
            indent,
            line_no,
            raw_line,
        )

    if pending_key is not None:
        _, pk_parent, pk_key = pending_key
        pk_parent[pk_key] = None

    return payload


def _resolve_pending_key(
    pending_key: tuple[int, dict[str, Any], str] | None,
    indent: int,
    content: str,
    stack: list[tuple[int, Any]],
) -> tuple[int, dict[str, Any], str] | None:
    if pending_key is None:
        return None
    pk_indent, pk_parent, pk_key = pending_key
    if indent > pk_indent:
        container: Any = [] if content.startswith("- ") else {}
        pk_parent[pk_key] = container
        stack.append((indent, container))
        return None
    pk_parent[pk_key] = None
    return None


def _append_list_item(current: Any, content: str, line_no: int, raw_line: str) -> None:
    if not isinstance(current, list):
        raise ValueError(f"config line {line_no}: list item with no list parent — got {raw_line!r}")
    current.append(_parse_scalar(content[2:].strip()))


def _consume_mapping_line(
    content: str,
    current: Any,
    indent: int,
    line_no: int,
    raw_line: str,
) -> tuple[int, dict[str, Any], str] | None:
    if ":" not in content:
        raise ValueError(f"config line {line_no} missing ':' — got {raw_line!r}")
    key_part, value_part = content.split(":", 1)
    key = key_part.strip()
    value = value_part.strip()
    if not isinstance(current, dict):
        raise ValueError(f"config line {line_no}: mapping key inside a list — got {raw_line!r}")
    if value:
        current[key] = _parse_scalar(value)
        return None
    return (indent, current, key)


def _parse_scalar(value: str) -> Any:
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered == "null":
        return None
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item.strip()) for item in inner.split(",")]
    return _parse_numeric_scalar(value)


def _parse_numeric_scalar(value: str) -> Any:
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _build_train_config(payload: Mapping[str, Any]) -> TrainConfig:
    network_payload = payload.get("network", {})
    if not isinstance(network_payload, Mapping):
        raise ValueError("config 'network' must be a mapping")
    network = NetworkConfig(
        card_dim=int(network_payload.get("card_dim", 64)),
        hidden_dim=int(network_payload.get("hidden_dim", 128)),
        trunk_hidden=int(network_payload.get("trunk_hidden", 256)),
        trunk_layers=int(network_payload.get("trunk_layers", 2)),
        max_zone_size=int(network_payload.get("max_zone_size", 16)),
        action_encoder_hidden=int(network_payload.get("action_encoder_hidden", 128)),
    )
    eval_payload = payload.get("eval", {})
    if not isinstance(eval_payload, Mapping):
        raise ValueError("config 'eval' must be a mapping when set")
    mcts_payload = payload.get("mcts", {})
    if not isinstance(mcts_payload, Mapping):
        raise ValueError("config 'mcts' must be a mapping when set")
    workers_payload = payload.get("workers", {})
    if isinstance(workers_payload, Mapping):
        workers_count = int(workers_payload.get("count", 0))
    else:
        workers_count = int(workers_payload)
    return TrainConfig(
        n_self_play_games=int(payload.get("n_self_play_games", 100)),
        train_steps=int(payload.get("train_steps", 200)),
        batch_size=int(payload.get("batch_size", 64)),
        learning_rate=float(payload.get("learning_rate", 1e-3)),
        policy_loss_weight=float(payload.get("policy_loss_weight", 1.0)),
        value_loss_weight=float(payload.get("value_loss_weight", 1.0)),
        l2_loss_weight=float(payload.get("l2_loss_weight", 1e-4)),
        eval_games=int(eval_payload.get("games", 0)),
        eval_threshold=float(eval_payload.get("threshold", 0.55)),
        eval_min_games=int(eval_payload.get("min_games", 20)),
        eval_interval_steps=int(eval_payload.get("interval_steps", 500)),
        device=str(payload.get("device", "auto")),
        network=network,
        workers=workers_count,
        replay_capacity=int(payload.get("replay_capacity", 50_000)),
        shutdown_timeout_seconds=float(payload.get("shutdown_timeout_seconds", 30.0)),
        max_wall_time_seconds=float(payload.get("max_wall_time_seconds", 0.0)),
        max_total_train_steps=int(payload.get("max_total_train_steps", 0)),
        simulations=int(mcts_payload.get("simulations", 200)),
        c_puct=float(mcts_payload.get("c_puct", 1.5)),
        mcts_batch_size=int(mcts_payload.get("batch_size", 1)),
        worker_max_games=int(payload.get("worker_max_games", 0)),
        queue_max_size=int(payload.get("queue_max_size", 1024)),
        worker_device=str(payload.get("worker_device", "cpu")),
        checkpoint_interval_steps=int(payload.get("checkpoint_interval_steps", 0)),
        self_play_opponent=str(payload.get("self_play_opponent", "self")),
    )


def _resolve_deck_pool(
    payload: Mapping[str, Any], *, config_dir: Path | None = None
) -> Sequence[Sequence[str]]:
    decks = payload.get("decks")
    if not isinstance(decks, list) or not decks:
        raise ValueError(
            "config 'decks' must be a non-empty list of card-ID arrays or deck-file paths"
        )
    pool: list[tuple[str, ...]] = []
    for entry in decks:
        if isinstance(entry, list):
            pool.append(tuple(str(card) for card in entry))
        elif isinstance(entry, str):
            pool.append(tuple(_load_deck_file(entry, config_dir=config_dir)))
        else:
            raise ValueError(
                "config 'decks' entry must be a JSON array or string path, "
                f"got {type(entry).__name__}"
            )
    return tuple(pool)


def _load_deck_file(path_str: str, *, config_dir: Path | None) -> list[str]:
    candidates: list[Path] = []
    raw = Path(path_str)
    if raw.is_absolute():
        candidates.append(raw)
    else:
        if config_dir is not None:
            candidates.append((config_dir / raw).resolve())
        candidates.append((Path.cwd() / raw).resolve())
        repo_root = _find_repo_root()
        if repo_root is not None:
            candidates.append((repo_root / raw).resolve())
    for candidate in candidates:
        if candidate.exists():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise ValueError(f"deck file {candidate} must be a JSON array")
            return [str(card) for card in data]
    searched = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(f"deck file not found: {path_str!r} (searched: {searched})")


def _find_repo_root() -> Path | None:
    here = Path(__file__).resolve()
    for ancestor in here.parents:
        if (ancestor / "node" / "src" / "bridge" / "engine-bridge.js").exists():
            return ancestor
    return None


def _resolve_schema(
    payload: Mapping[str, Any], *, deck_pool: Sequence[Sequence[str]] | None = None
) -> EncodingSchema:
    schema_payload = payload.get("encoding")
    if isinstance(schema_payload, Mapping):
        path = schema_payload.get("schema_path")
        if isinstance(path, str) and path:
            return EncodingSchema.from_json_string(Path(path).read_text(encoding="utf-8"))
    cards = payload.get("encoding_cards")
    card_dim = (
        int(payload.get("network", {}).get("card_dim", 64))
        if isinstance(payload.get("network"), Mapping)
        else 64
    )
    if isinstance(cards, list) and cards:
        return EncodingSchema(
            card_vocabulary=tuple(CardId(str(c)) for c in cards),
            card_dim=card_dim,
            feature_layout=FeatureLayout(keys=()),
        )
    if deck_pool:
        derived = sorted({card for deck in deck_pool for card in deck})
        if derived:
            return EncodingSchema(
                card_vocabulary=tuple(CardId(c) for c in derived),
                card_dim=card_dim,
                feature_layout=FeatureLayout(keys=()),
            )
    raise ValueError(
        "config must specify either 'encoding.schema_path', 'encoding_cards', or non-empty 'decks' "
        "(so the encoding vocabulary can be derived from the deck-pool union)"
    )


def _resolve_data_collector(name: str, *, seed: int) -> Policy:
    if name not in available_policy_ids():
        raise ValueError(f"unknown data-collector policy {name!r}")
    return build_policy(name, seed=seed)


def _resolve_self_play_opponent_factory(
    train_config: TrainConfig, *, seed: int
) -> Callable[[], Policy] | None:
    del seed  # heuristic factory is seedless; closure cannot survive mp.spawn pickling
    if train_config.self_play_opponent == "self":
        return None
    if train_config.self_play_opponent != "heuristic":
        raise ValueError(
            f"unsupported self_play_opponent={train_config.self_play_opponent!r}",
        )
    from helperbot.infrastructure.policies.heuristic_policy import (  # noqa: PLC0415
        HeuristicPolicy,
    )

    return HeuristicPolicy


def _resolve_eval_setup(
    payload: Mapping[str, Any], *, seed: int
) -> tuple[DataCollectorFactory | None, Policy | None]:
    eval_payload = payload.get("eval", {})
    if not isinstance(eval_payload, Mapping):
        return None, None
    if int(eval_payload.get("games", 0)) <= 0:
        return None, None
    opponent_name = str(eval_payload.get("opponent", "heuristic"))
    opponent = _resolve_data_collector(opponent_name, seed=seed)

    def factory(net: PolicyValueNet) -> Policy:
        from helperbot.infrastructure.policies.neural_policy import NeuralPolicy  # noqa: PLC0415

        net_device = next(net.parameters()).device
        return NeuralPolicy(net, device=net_device)

    return factory, opponent


def _resolve_data_collector_factory(
    name: str,
    payload: Mapping[str, Any],
    *,
    engine: HeadlessEngineAdapter,
) -> DataCollectorFactory | None:
    if name != "mcts":
        return None
    mcts_payload = payload.get("mcts", {})
    if not isinstance(mcts_payload, Mapping):
        raise ValueError(
            "config 'mcts' must be a mapping (e.g. simulations / c_puct / batch_size) "
            "when data_collector=mcts",
        )
    simulations = int(mcts_payload.get("simulations", 200))
    c_puct = float(mcts_payload.get("c_puct", 1.5))
    batch_size = int(mcts_payload.get("batch_size", 1))

    def factory(net: PolicyValueNet) -> Policy:
        from helperbot.infrastructure.policies.mcts_policy import MctsPolicy  # noqa: PLC0415

        net_device = next(net.parameters()).device
        return MctsPolicy(
            net,
            engine=engine,
            simulations=simulations,
            c_puct=c_puct,
            batch_size=batch_size,
            device=net_device,
        )

    return factory


__all__ = ["run"]
