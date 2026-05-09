'use strict';

/**
 * RED tests for 6-002b — true blob snapshot.
 *
 * These tests pin the contract of the new `blob-snapshot.js` module before
 * the implementation lands. They exercise:
 *
 *   1. buildBlobSnapshot(game) -> blob with self-identifying mode field
 *   2. restoreFromBlob(blob, ctx) -> game with byte-equivalent state
 *   3. Round-trip equivalence at action depths {0, 1, 25, 100, 250, 500}
 *   4. Cross-path equivalence: a game restored via blob and a game restored
 *      via action-replay produce identical state hashes after the SAME N
 *      subsequent actions
 *   5. Restore wall-time micro-benchmark at depth 500 (p99 < 50 ms)
 *
 * Implementation status: blob-snapshot.js does not yet exist. All `it`
 * blocks here are expected to fail (red) until 6-002b implementation lands.
 *
 * Equivalence is asserted via crypto-stable JSON of `engine._summarizeState`
 * (same summarizer the live game returns from applyAction). This is the
 * SAME observation the trainer/policy sees, so a serializer that misses an
 * instance field will diverge here long before it diverges in production.
 */

const crypto = require('crypto');

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const SEED = 4242;
const DEPTHS = [0, 1, 25, 100, 250, 500];
const PARITY_FOLLOWUP_ACTIONS = 50;
const LATENCY_TRIALS = 100;
const LATENCY_DEPTH = 500;
const LATENCY_P99_BUDGET_MS = 50;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'blob-snapshot-deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'blob-snapshot-deck-b' });
});

function loadBlobModule() {
    return require('../../../src/bridge/blob-snapshot.js');
}

function stateHash(engine, gameId) {
    const game = engine._games.get(gameId).game;
    const summary = engine._summarizeState(game);
    const json = JSON.stringify(summary);
    return crypto.createHash('sha256').update(json).digest('hex');
}

function driveActions(engine, gameId, n, rng) {
    let actionsApplied = 0;
    let lastResponse = null;
    while (actionsApplied < n) {
        const summary = engine._games.has(gameId)
            ? { legalActions: engine._enumerateLegalActions(engine._games.get(gameId).game) }
            : null;
        if (!summary || summary.legalActions.length === 0) {
            return { actionsApplied, terminal: true };
        }
        const action = summary.legalActions[rng() % summary.legalActions.length];
        lastResponse = engine.applyAction(gameId, action);
        actionsApplied += 1;
        if (lastResponse.terminal) {
            return { actionsApplied, terminal: true };
        }
    }
    return { actionsApplied, terminal: false, lastResponse };
}

function makeRng(seed) {
    let state = seed >>> 0;
    return function next() {
        state = (state * 1664525 + 1013904223) >>> 0;
        return state;
    };
}

function setupGameAtDepth(engine, depth, gameId, rng) {
    engine.startGame({ deckA, deckB, seed: SEED, gameId });
    if (depth > 0) {
        driveActions(engine, gameId, depth, rng);
    }
}

describe('blob-snapshot module shape', () => {
    it('exports buildBlobSnapshot and restoreFromBlob functions', () => {
        const mod = loadBlobModule();
        expect(typeof mod.buildBlobSnapshot).toBe('function');
        expect(typeof mod.restoreFromBlob).toBe('function');
    });

    it('exports SCHEMA_VERSION integer >= 1', () => {
        const mod = loadBlobModule();
        expect(Number.isInteger(mod.SCHEMA_VERSION)).toBe(true);
        expect(mod.SCHEMA_VERSION).toBeGreaterThanOrEqual(1);
    });

    it('produces a self-identifying blob with mode === "blob"', () => {
        const engine = new InProcessEngine(cardData);
        engine.startGame({ deckA, deckB, seed: SEED, gameId: 'mode-tag-test' });
        const { buildBlobSnapshot } = loadBlobModule();
        const blob = buildBlobSnapshot(engine._games.get('mode-tag-test').game);
        expect(blob.mode).toBe('blob');
        expect(blob.schema).toBeGreaterThanOrEqual(1);
        engine.closeGame('mode-tag-test');
    });
});

describe('blob-snapshot round-trip equivalence', () => {
    for (const depth of DEPTHS) {
        it(`state_hash matches after restore at action depth ${depth}`, () => {
            const engine = new InProcessEngine(cardData);
            const rng = makeRng(SEED + depth);
            const sourceId = `roundtrip-${depth}-source`;
            const restoredId = `roundtrip-${depth}-restored`;

            setupGameAtDepth(engine, depth, sourceId, rng);
            const sourceHash = stateHash(engine, sourceId);

            const { buildBlobSnapshot, restoreFromBlob } = loadBlobModule();
            const blob = buildBlobSnapshot(engine._games.get(sourceId).game);

            const restoredGame = restoreFromBlob(blob, { cardData, gameId: restoredId });
            engine._games.set(restoredId, {
                game: restoredGame,
                seed: SEED,
                deckA: [],
                deckB: [],
                actions: []
            });

            const restoredHash = stateHash(engine, restoredId);
            expect(restoredHash).toBe(sourceHash);

            engine.closeGame(sourceId);
            engine.closeGame(restoredId);
        });
    }
});

describe('blob-snapshot cross-path parity (blob mode vs replay mode)', () => {
    for (const depth of [25, 100, 250]) {
        it(`blob-restored game produces identical state to replay-restored game at depth ${depth}`, () => {
            const engineSrc = new InProcessEngine(cardData);
            const rngSetup = makeRng(SEED * 7 + depth);
            const sourceId = `parity-${depth}-source`;
            setupGameAtDepth(engineSrc, depth, sourceId, rngSetup);

            // Replay-mode restore (existing path).
            const replayBlob = engineSrc.snapshot(sourceId);
            const engineReplay = new InProcessEngine(cardData);
            engineReplay.restore(replayBlob, `parity-${depth}-replay`);
            const replayHash = stateHash(engineReplay, `parity-${depth}-replay`);

            // Blob-mode restore (new path).
            const { buildBlobSnapshot, restoreFromBlob } = loadBlobModule();
            const sourceGame = engineSrc._games.get(sourceId).game;
            const blob = buildBlobSnapshot(sourceGame);
            const restoredGame = restoreFromBlob(blob, {
                cardData,
                gameId: `parity-${depth}-blob`
            });
            const engineBlob = new InProcessEngine(cardData);
            engineBlob._games.set(`parity-${depth}-blob`, {
                game: restoredGame,
                seed: SEED,
                deckA: [],
                deckB: [],
                actions: []
            });
            const blobHash = stateHash(engineBlob, `parity-${depth}-blob`);

            // Sanity: both restored hashes match the source hash
            const sourceHash = stateHash(engineSrc, sourceId);
            expect(replayHash).toBe(sourceHash);
            expect(blobHash).toBe(sourceHash);

            // The load-bearing assertion: blob and replay agree on the restored state
            expect(blobHash).toBe(replayHash);

            engineSrc.closeGame(sourceId);
            engineReplay.closeGame(`parity-${depth}-replay`);
            engineBlob.closeGame(`parity-${depth}-blob`);
        });

        it(`after ${PARITY_FOLLOWUP_ACTIONS} subsequent actions, blob and replay still match at depth ${depth}`, () => {
            const engineSrc = new InProcessEngine(cardData);
            const rngSetup = makeRng(SEED * 11 + depth);
            const sourceId = `parity-followup-${depth}-source`;
            setupGameAtDepth(engineSrc, depth, sourceId, rngSetup);

            // Snapshot via both modes
            const replayBlob = engineSrc.snapshot(sourceId);
            const { buildBlobSnapshot, restoreFromBlob } = loadBlobModule();
            const sourceGame = engineSrc._games.get(sourceId).game;
            const blob = buildBlobSnapshot(sourceGame);

            // Restore both
            const engineReplay = new InProcessEngine(cardData);
            const replayRestoreId = `followup-${depth}-replay`;
            engineReplay.restore(replayBlob, replayRestoreId);

            const engineBlob = new InProcessEngine(cardData);
            const blobRestoreId = `followup-${depth}-blob`;
            const restoredGame = restoreFromBlob(blob, { cardData, gameId: blobRestoreId });
            engineBlob._games.set(blobRestoreId, {
                game: restoredGame,
                seed: SEED,
                deckA: [],
                deckB: [],
                actions: []
            });

            // Drive identical action sequences on both, comparing state hash after each step.
            // The action sequence is determined by replay's legal_actions ordering on each step;
            // blob must produce the SAME ordering for the test to be deterministic.
            const rngFollow = makeRng(SEED * 13 + depth);
            for (let step = 0; step < PARITY_FOLLOWUP_ACTIONS; step += 1) {
                const replayLegal = engineReplay._enumerateLegalActions(
                    engineReplay._games.get(replayRestoreId).game
                );
                const blobLegal = engineBlob._enumerateLegalActions(
                    engineBlob._games.get(blobRestoreId).game
                );
                if (replayLegal.length === 0 && blobLegal.length === 0) {
                    break;
                }
                expect(blobLegal.length).toBe(replayLegal.length);
                const idx = rngFollow() % replayLegal.length;
                const action = replayLegal[idx];

                engineReplay.applyAction(replayRestoreId, action);
                engineBlob.applyAction(blobRestoreId, action);

                const replayStepHash = stateHash(engineReplay, replayRestoreId);
                const blobStepHash = stateHash(engineBlob, blobRestoreId);
                expect(blobStepHash).toBe(replayStepHash);
            }

            engineSrc.closeGame(sourceId);
            engineReplay.closeGame(replayRestoreId);
            engineBlob.closeGame(blobRestoreId);
        });
    }
});

describe('blob-snapshot restore wall-time micro-benchmark', () => {
    it(`p99 restore wall time at depth ${LATENCY_DEPTH} is < ${LATENCY_P99_BUDGET_MS} ms`, () => {
        const engineSrc = new InProcessEngine(cardData);
        const rng = makeRng(SEED * 17 + LATENCY_DEPTH);
        const sourceId = `latency-${LATENCY_DEPTH}-source`;
        setupGameAtDepth(engineSrc, LATENCY_DEPTH, sourceId, rng);

        const { buildBlobSnapshot, restoreFromBlob } = loadBlobModule();
        const blob = buildBlobSnapshot(engineSrc._games.get(sourceId).game);

        const samples = [];
        for (let i = 0; i < LATENCY_TRIALS; i += 1) {
            const t0 = process.hrtime.bigint();
            const restored = restoreFromBlob(blob, { cardData, gameId: `latency-${i}` });
            const t1 = process.hrtime.bigint();
            samples.push(Number(t1 - t0) / 1e6);
            // Drop the restored game to release resources between trials
            void restored;
        }
        samples.sort((a, b) => a - b);
        const p99 = samples[Math.min(samples.length - 1, Math.floor(samples.length * 0.99))];

        expect(p99).toBeLessThan(LATENCY_P99_BUDGET_MS);

        engineSrc.closeGame(sourceId);
    }, 60000);
});
