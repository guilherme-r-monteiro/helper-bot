# ADR 003: Card-identity encoding via embedding table with deterministic vocabulary

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme, AI pair-programming partner

## Context

KeyForge has thousands of unique card identities across all sets keyteki supports, including variants the engine treats as distinct (Anomalies, Evil Twin, House-shifted, Mavericks). The bot's policy/value network must somehow consume "this is card X" as input. The encoding choice profoundly affects sample efficiency, generalization, and the cold-start period during self-play. REQ-007 mandates that every card has a defined embedding (no unknown-card silent fallthrough).

## Decision

Each card identity (`CardId`) maps to a learnable embedding vector of fixed dimension (initial D=64; revisitable). The vocabulary is built deterministically from the JSON files in `keyteki/keyteki-json-data/packs/` at training-run start and frozen for the lifetime of that run. The vocabulary, dimension, and feature layout are serialized to `state-encoder.json`, which is committed alongside every release-candidate ONNX bundle so the Node side can reproduce the encoding exactly. Out-of-vocabulary cards (e.g. a card added to keyteki after the run started) raise `EncoderUnknownCardError` — never silently substituted.

## Rationale

- Embedding tables are the proven approach for large discrete vocabularies in deep RL (recommendation systems, NLP, MTG/Hearthstone bots).
- Deterministic vocabulary build = full reproducibility (REQ-008) — same vocab JSON for the same git revision + same card-data snapshot.
- Hard error on OOV = real bug surfacing instead of silently degraded play.
- The schema-as-JSON artifact is the single source of truth that both Python (training) and Node (inference) consume — no hidden coupling.

## Consequences

### Positive
- Scales to any number of cards without architecture changes.
- Embeddings learn card similarity from co-occurrence in winning vs losing positions — emergent feature engineering.
- Hard OOV error catches "you trained on set X, deployed on set Y" mistakes immediately.

### Negative
- **Cold-start**: random-init embeddings need many self-play games before they're meaningful. Recently-released cards (low play frequency in self-play) may have weaker embeddings. Acceptable for v1; mitigations exist (see Phase-2 enhancement).
- Vocabulary is per-training-run; a model trained on snapshot N cannot directly use a card added in snapshot N+1 without re-training. Documented in Section 8 of the PRD as a Known Limitation.
- Storage: embedding table dominates parameter count for small models. With ~2000 cards × 64 dims × 4 bytes = ~500 KB; trivial.

### Neutral
- Future enhancement (Phase 2+, NOT v1): initialize embeddings from a card-text language-model encoding to bootstrap meaningful similarity before self-play begins. Documented as deferred.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Hand-crafted feature vector per card (power, armor, type, traits, keywords...) | Interpretable; no cold-start | Doesn't capture card-text effects; explodes when cards have unique abilities; doesn't scale to new sets | Loses the most important information (card text) |
| Hash-based bag-of-features (no per-card embedding, just feature flags) | Generalizes to OOV cards | Loses card-identity entirely — two different cards with the same features are indistinguishable | Wrong abstraction; fights the engine's per-card semantics |
| LLM-derived embeddings from card text (frozen at run start) | Bootstrapped semantic similarity from text alone | Adds a dependency (some embedding model); commits to a card-text→vector mapping that may not match game-relevant similarity | Promising; deferred to Phase 2 enhancement |
| Hybrid: hand features + learnable embedding | Best of both | Complex; two failure modes to debug; harder to evaluate ablations | Not justified for v1 |

## Implementation

- [ ] `python/src/helperbot/domain/encoding/schema.py` defines `EncodingSchema` dataclass: `card_vocabulary: list[CardId]`, `card_dim: int`, feature layout fields
- [ ] Schema build script reads `keyteki/keyteki-json-data/packs/*.json`, sorts CardIds deterministically, emits `state-encoder.json`
- [ ] `python/src/helperbot/domain/encoding/encoder.py` consumes schema; raises `EncoderUnknownCardError` on OOV
- [ ] `node/src/inference/encoder.js` mirrors the Python encoder, consuming the same `state-encoder.json`
- [ ] Parity test: a fixed game state encoded by Python and by Node produces byte-identical input tensors

## Success Metrics

- Coverage check (REQ-007 acceptance): `python -m helperbot.coverage_check` enumerates all cards in enabled packs and confirms schema covers every one.
- Encoder parity: Python ↔ Node encoder outputs match exactly on a fixed test state (CI-gated).

## Review Date

Revisit when (a) we begin Phase-2 LLM-bootstrap experimentation, OR (b) a new keyteki set is released and we want a strategy for incremental vocabulary expansion that doesn't invalidate prior training.
