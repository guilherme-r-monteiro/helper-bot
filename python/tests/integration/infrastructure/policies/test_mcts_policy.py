from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.usecases.evaluate_bot import state_hash_of
from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.policy import MctsVisits
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy
from helperbot.infrastructure.policies.neural_policy import NeuralPolicy

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from helperbot.application.ports.game_engine import StateView
    from helperbot.domain.action import Action
    from helperbot.domain.policy import Policy


REPO_ROOT = Path(__file__).resolve().parents[5]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"
ARTIFACTS_DIR = REPO_ROOT / "python" / "tests" / "integration" / "_artifacts"

_WIRING_GAMES = 4
_WIRING_SIMS = 16
_WIRING_C_PUCT = 1.5
_LATENCY_SIM_COUNTS: tuple[int, ...] = (100, 400, 800)
_MAX_ACTIONS_PER_GAME = 1500


def _load_deck(name: str) -> list[str]:
    raw = json.loads((DECK_FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


@pytest.fixture(scope="module")
def bridge_script_path() -> Path:
    if not BRIDGE_SCRIPT.exists():
        pytest.skip(f"engine-bridge.js not found at {BRIDGE_SCRIPT}")
    return BRIDGE_SCRIPT


@pytest.fixture(scope="module")
def node_executable() -> str:
    node_path = shutil.which("node")
    if node_path is None:
        pytest.skip("node executable not found in PATH")
    return node_path


@pytest.fixture(scope="module")
def deck_a() -> list[str]:
    return _load_deck("deck-a.json")


@pytest.fixture(scope="module")
def deck_b() -> list[str]:
    return _load_deck("deck-b.json")


@pytest.fixture(scope="module")
def schema(deck_a: list[str], deck_b: list[str]) -> EncodingSchema:
    vocab = sorted({*deck_a, *deck_b})
    return EncodingSchema(
        card_vocabulary=tuple(CardId(c) for c in vocab),
        card_dim=64,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture(scope="module")
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(42)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


@pytest.fixture
def adapter(node_executable: str, bridge_script_path: Path) -> Iterator[HeadlessEngineAdapter]:
    engine = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        recycle_after_games=_WIRING_GAMES + 4,
    )
    try:
        with engine:
            yield engine
    finally:
        engine.shutdown()


def _resolve_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _to_domain(legal_actions: Sequence[Mapping[str, Any]]) -> tuple[Action, ...]:
    return tuple(action_from_wire(dict(la)) for la in legal_actions)


def _action_key(wire: Mapping[str, Any]) -> str:
    parts = (
        str(wire.get("kind", "")),
        str(wire.get("player", "")),
        str(wire.get("cardId") or wire.get("uuid") or ""),
        str(wire.get("text", "")),
        str(wire.get("arg", "")),
    )
    return "|".join(parts)


def _winner_from_view(view: StateView) -> str | None:
    if view.terminal is None:
        return None
    return view.terminal.winner


def _play_one_game(
    engine: HeadlessEngineAdapter,
    *,
    deck_first: list[str],
    deck_second: list[str],
    seed: int,
    game_id: str,
    policy_first: Policy,
    policy_second: Policy,
    first_player_name: str,
    second_player_name: str,
) -> tuple[str | None, int]:
    view = engine.start_game(deck_first, deck_second, seed=seed, game_id=game_id)
    actions_applied = 0
    last_state_hash = ""
    blacklisted: set[str] = set()

    if isinstance(policy_first, MctsPolicy):
        policy_first.set_active_handle(view.game_id)
    if isinstance(policy_second, MctsPolicy):
        policy_second.set_active_handle(view.game_id)

    try:
        while view.terminal is None and actions_applied < _MAX_ACTIONS_PER_GAME:
            if not view.legal_actions:
                break
            active_name = view.state.get("activePlayer")
            if not isinstance(active_name, str):
                break
            if active_name == first_player_name:
                policy = policy_first
            elif active_name == second_player_name:
                policy = policy_second
            else:
                break

            candidates_wire = tuple(
                la for la in view.legal_actions if _action_key(la) not in blacklisted
            )
            if not candidates_wire:
                break
            domain_actions = _to_domain(candidates_wire)

            state = GameState(engine_view=dict(view.state))
            chosen, _ = policy.select_action(state, domain_actions)
            wire = action_to_wire(chosen)
            view = engine.apply_action(view.game_id, wire)
            actions_applied += 1
            new_hash = state_hash_of(view.state)
            if new_hash == last_state_hash:
                blacklisted.add(_action_key(wire))
            else:
                blacklisted.clear()
            last_state_hash = new_hash
    finally:
        engine.close(view.game_id)

    return _winner_from_view(view), actions_applied


@pytest.mark.slow
@pytest.mark.integration
def test_mcts_policy_select_action_returns_action_and_visits(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
) -> None:
    started = adapter.start_game(deck_a, deck_b, seed=7, game_id="mcts-smoke")
    try:
        policy = MctsPolicy(
            network,
            engine=adapter,
            simulations=8,
            c_puct=1.0,
            device=_resolve_device(),
        )
        policy.set_active_handle(started.game_id)
        state = GameState(engine_view=dict(started.state))
        domain_actions = _to_domain(started.legal_actions)

        chosen, visits = policy.select_action(state, domain_actions)

        assert chosen in domain_actions
        assert isinstance(visits, MctsVisits)
        assert sum(visits.counts.values()) == 8
        assert set(visits.counts.keys()) <= set(range(len(domain_actions)))
    finally:
        adapter.close(started.game_id)


@pytest.mark.slow
@pytest.mark.integration
def test_mcts_policy_wiring_smoke_full_games(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
) -> None:
    device = _resolve_device()
    mcts_policy = MctsPolicy(
        network,
        engine=adapter,
        simulations=_WIRING_SIMS,
        c_puct=_WIRING_C_PUCT,
        device=device,
    )
    raw_policy = NeuralPolicy(network, device=device)

    games_completed = 0
    games_terminated = 0
    games_max_action_capped = 0
    per_game: list[dict[str, Any]] = []

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    progress_path = ARTIFACTS_DIR / "mcts-wiring-progress.json"

    for game_index in range(_WIRING_GAMES):
        game_started_at = time.perf_counter()
        seed = 2009 + game_index
        mcts_first = (game_index % 2) == 0
        if mcts_first:
            policy_first: Policy = mcts_policy
            policy_second: Policy = raw_policy
        else:
            policy_first = raw_policy
            policy_second = mcts_policy

        winner, steps = _play_one_game(
            adapter,
            deck_first=deck_a,
            deck_second=deck_b,
            seed=seed,
            game_id=f"mcts-wiring-{game_index}",
            policy_first=policy_first,
            policy_second=policy_second,
            first_player_name="player1",
            second_player_name="player2",
        )
        games_completed += 1
        if winner is None and steps >= _MAX_ACTIONS_PER_GAME:
            games_max_action_capped += 1
        else:
            games_terminated += 1
        per_game.append(
            {
                "game": game_index,
                "seed": seed,
                "mcts_first": mcts_first,
                "winner": winner,
                "steps": steps,
                "elapsed_sec": round(time.perf_counter() - game_started_at, 2),
            },
        )
        progress_path.write_text(
            json.dumps(
                {
                    "games_completed": games_completed,
                    "games_terminated": games_terminated,
                    "games_max_action_capped": games_max_action_capped,
                    "simulations": _WIRING_SIMS,
                    "c_puct": _WIRING_C_PUCT,
                    "per_game": per_game,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    summary_path = ARTIFACTS_DIR / "mcts-wiring-summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "games": games_completed,
                "games_terminated": games_terminated,
                "games_max_action_capped": games_max_action_capped,
                "simulations": _WIRING_SIMS,
                "c_puct": _WIRING_C_PUCT,
                "device": str(device),
                "per_game": per_game,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    assert games_completed == _WIRING_GAMES
    assert all(g["steps"] > 0 for g in per_game), (
        "every game must produce at least one applied action"
    )


@pytest.mark.slow
@pytest.mark.integration
def test_mcts_policy_latency_at_simulation_counts(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
) -> None:
    device = _resolve_device()
    started = adapter.start_game(deck_a, deck_b, seed=2026, game_id="mcts-latency")

    measurements: list[dict[str, Any]] = []
    try:
        state = GameState(engine_view=dict(started.state))
        domain_actions = _to_domain(started.legal_actions)
        if not domain_actions:
            pytest.skip("no legal actions on game start; latency test cannot run")

        for sims in _LATENCY_SIM_COUNTS:
            policy = MctsPolicy(
                network,
                engine=adapter,
                simulations=sims,
                c_puct=1.0,
                device=device,
            )
            policy.set_active_handle(started.game_id)

            t0 = time.perf_counter()
            _, visits = policy.select_action(state, domain_actions)
            elapsed = time.perf_counter() - t0

            measurements.append(
                {
                    "simulations": sims,
                    "elapsed_seconds": elapsed,
                    "visit_total": (sum(visits.counts.values()) if visits else 0),
                    "device": str(device),
                },
            )
    finally:
        adapter.close(started.game_id)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    artifact_path = ARTIFACTS_DIR / "mcts-latency.json"
    artifact_path.write_text(json.dumps(measurements, indent=2), encoding="utf-8")

    sim_counts = [m["simulations"] for m in measurements]
    visit_totals = [m["visit_total"] for m in measurements]
    assert sim_counts == list(_LATENCY_SIM_COUNTS)
    assert visit_totals == list(_LATENCY_SIM_COUNTS)
    assert all(m["elapsed_seconds"] > 0 for m in measurements)
