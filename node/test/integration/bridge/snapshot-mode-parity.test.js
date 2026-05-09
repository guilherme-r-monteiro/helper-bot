'use strict';

/**
 * RED parity test for 6-002b — snapshot-mode-parity.
 *
 * Drives N full games under BOTH snapshot modes (action-replay + blob) and
 * asserts that the per-step state hash is identical between modes after
 * every applied action. This is the load-bearing correctness check the
 * task spec calls out — if a serializer field is missing, divergence will
 * appear within a few actions and one of these `expect`s will fail with a
 * specific step number, action, and hash diff.
 *
 * Runs are driven by a shared deterministic action chooser so that both
 * modes are guaranteed to make the SAME choice at each step. Any divergence
 * therefore comes from state, not from a different action.
 *
 * Implementation status: blob-snapshot.js does not yet exist; restore via
 * mode='blob' on the InProcessEngine is not yet wired. All `it` blocks here
 * are expected to fail (red) until 6-002b implementation lands.
 */

const crypto = require('crypto');

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const N_GAMES = 5;
const ACTIONS_PER_GAME = 200;
const SNAPSHOT_AT_ACTION = 25;
// Test timeout: 5 games × ~200 actions × 2 modes × ~200ms/action conservative ≈ 400s; pad
const TEST_TIMEOUT_MS = 600_000;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'parity-deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'parity-deck-b' });
});

function loadBlobModule() {
    return require('../../../src/bridge/blob-snapshot.js');
}

function stateHash(engine, gameId) {
    const game = engine._games.get(gameId).game;
    const summary = engine._summarizeState(game);
    return crypto.createHash('sha256').update(JSON.stringify(summary)).digest('hex');
}

function makeRng(seed) {
    let state = seed >>> 0;
    return function next() {
        state = (state * 1664525 + 1013904223) >>> 0;
        return state;
    };
}

function chooseAction(legalActions, rngValue) {
    if (legalActions.length === 0) {
        return null;
    }
    return legalActions[rngValue % legalActions.length];
}

describe('snapshot-mode-parity', () => {
    for (let gameIndex = 0; gameIndex < N_GAMES; gameIndex += 1) {
        const seed = 1000 + gameIndex * 37;
        it(
            `game ${gameIndex} (seed=${seed}): blob and replay agree on state hash after every action`,
            () => {
                // Step 1: drive N actions in mode-agnostic engine to reach a snapshot point.
                const sourceEngine = new InProcessEngine(cardData);
                const sourceId = `parity-source-${gameIndex}`;
                sourceEngine.startGame({ deckA, deckB, seed, gameId: sourceId });

                const driveRng = makeRng(seed * 31);
                let driveSteps = 0;
                while (driveSteps < SNAPSHOT_AT_ACTION) {
                    const game = sourceEngine._games.get(sourceId).game;
                    if (game.winner) {
                        break;
                    }
                    const legal = sourceEngine._enumerateLegalActions(game);
                    const action = chooseAction(legal, driveRng());
                    if (action === null) {
                        break;
                    }
                    sourceEngine.applyAction(sourceId, action);
                    driveSteps += 1;
                }
                if (driveSteps === 0) {
                    sourceEngine.closeGame(sourceId);
                    // Skip this game — no actions could be driven (should never happen with valid decks)
                    return;
                }

                // Step 2: snapshot under both modes.
                const replayBlob = sourceEngine.snapshot(sourceId);
                const { buildBlobSnapshot, restoreFromBlob } = loadBlobModule();
                const sourceGame = sourceEngine._games.get(sourceId).game;
                const blob = buildBlobSnapshot(sourceGame);

                // Step 3: restore under both modes into separate engines.
                const replayEngine = new InProcessEngine(cardData);
                const replayId = `parity-replay-${gameIndex}`;
                replayEngine.restore(replayBlob, replayId);

                const blobEngine = new InProcessEngine(cardData);
                const blobId = `parity-blob-${gameIndex}`;
                const restoredGame = restoreFromBlob(blob, { cardData, gameId: blobId });
                blobEngine._games.set(blobId, {
                    game: restoredGame,
                    seed,
                    deckA: [],
                    deckB: [],
                    actions: []
                });

                // Step 4: drive identical action sequences on both engines, comparing state hash.
                expect(stateHash(blobEngine, blobId)).toBe(stateHash(replayEngine, replayId));

                const followRng = makeRng(seed * 41);
                const followBudget = ACTIONS_PER_GAME - driveSteps;
                let step = 0;
                while (step < followBudget) {
                    const replayGame = replayEngine._games.get(replayId).game;
                    const blobGame = blobEngine._games.get(blobId).game;
                    if (replayGame.winner || blobGame.winner) {
                        // Both sides should terminate at the same step
                        expect(Boolean(blobGame.winner)).toBe(Boolean(replayGame.winner));
                        break;
                    }
                    const replayLegal = replayEngine._enumerateLegalActions(replayGame);
                    const blobLegal = blobEngine._enumerateLegalActions(blobGame);

                    expect(blobLegal.length).toBe(replayLegal.length);
                    if (replayLegal.length === 0) {
                        break;
                    }
                    // Same RNG -> same index -> same action
                    const idx = followRng() % replayLegal.length;
                    const action = replayLegal[idx];

                    replayEngine.applyAction(replayId, action);
                    blobEngine.applyAction(blobId, action);

                    const replayStepHash = stateHash(replayEngine, replayId);
                    const blobStepHash = stateHash(blobEngine, blobId);
                    if (blobStepHash !== replayStepHash) {
                        // Surface diagnostics for the first divergent step
                        const replaySummary = replayEngine._summarizeState(replayGame);
                        const blobSummary = blobEngine._summarizeState(blobGame);
                        // eslint-disable-next-line no-console
                        console.error(
                            `divergence at game=${gameIndex} drive_step=${
                                driveSteps + step + 1
                            } action=${JSON.stringify(action)}`
                        );
                        // eslint-disable-next-line no-console
                        console.error('replay summary:', JSON.stringify(replaySummary, null, 2));
                        // eslint-disable-next-line no-console
                        console.error('blob   summary:', JSON.stringify(blobSummary, null, 2));
                    }
                    expect(blobStepHash).toBe(replayStepHash);
                    step += 1;
                }

                sourceEngine.closeGame(sourceId);
                replayEngine.closeGame(replayId);
                blobEngine.closeGame(blobId);
            },
            TEST_TIMEOUT_MS
        );
    }
});
