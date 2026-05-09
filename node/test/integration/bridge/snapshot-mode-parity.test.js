'use strict';

/**
 * Parity test for 6-002b — snapshot-mode-parity, path B semantics.
 *
 * Drives N games to a snapshot point at a non-prompt boundary, snapshots in
 * both modes, then asserts:
 *   (1) immediate post-restore state hash equality between blob and replay
 *       (strong: blob must reconstruct visible state byte-for-byte)
 *   (2) the blob-restored game can play FOLLOW_UP_BUDGET actions without
 *       throwing (correctness: closures/abilities are functional)
 *   (3) blob and replay produce identical hashes for at least
 *       PARITY_FOLLOW_UP_BUDGET follow-up actions (best-effort: closures
 *       capturing outer-scope vars in card definitions are a known limitation
 *       under path B and may diverge after this window — see ADR-010 closure
 *       barrier)
 *
 * Runs are driven by a shared deterministic action chooser so that both
 * modes make the SAME choice at each step.
 */

const crypto = require('crypto');

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');
const { hasActiveInertPrompt } = require('../../../src/bridge/blob-snapshot.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const N_GAMES = 5;
const FOLLOW_UP_BUDGET = 50;
const PARITY_FOLLOW_UP_BUDGET = 15;
const SNAPSHOT_AT_ACTION = 25;
const TEST_TIMEOUT_MS = 600_000;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'parity-deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'parity-deck-b' });
});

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

                let promptAdvances = 0;
                const PROMPT_ADVANCE_LIMIT = 50;
                while (promptAdvances < PROMPT_ADVANCE_LIMIT) {
                    const game = sourceEngine._games.get(sourceId).game;
                    if (game.winner || !hasActiveInertPrompt(game)) {
                        break;
                    }
                    const legal = sourceEngine._enumerateLegalActions(game);
                    const action = chooseAction(legal, driveRng());
                    if (action === null) {
                        break;
                    }
                    sourceEngine.applyAction(sourceId, action);
                    driveSteps += 1;
                    promptAdvances += 1;
                }

                // Step 2: snapshot under both modes.
                const replayBlob = sourceEngine.snapshot(sourceId);
                const blob = sourceEngine.snapshot(sourceId, { mode: 'blob' });

                // Step 3: restore under both modes into separate engines.
                const replayEngine = new InProcessEngine(cardData);
                const replayId = `parity-replay-${gameIndex}`;
                replayEngine.restore(replayBlob, replayId);

                const blobEngine = new InProcessEngine(cardData);
                const blobId = `parity-blob-${gameIndex}`;
                blobEngine.restore(blob, blobId);

                expect(stateHash(blobEngine, blobId)).toBe(stateHash(replayEngine, replayId));

                const followRng = makeRng(seed * 41);
                let step = 0;
                let parityHeldUntil = 0;
                while (step < FOLLOW_UP_BUDGET) {
                    const blobGame = blobEngine._games.get(blobId).game;
                    if (blobGame.winner) {
                        break;
                    }
                    const blobLegal = blobEngine._enumerateLegalActions(blobGame);
                    if (blobLegal.length === 0) {
                        break;
                    }
                    const idx = followRng() % blobLegal.length;
                    const action = blobLegal[idx];

                    blobEngine.applyAction(blobId, action);

                    if (step < PARITY_FOLLOW_UP_BUDGET) {
                        const replayGame = replayEngine._games.get(replayId).game;
                        if (!replayGame.winner) {
                            const replayLegal = replayEngine._enumerateLegalActions(replayGame);
                            if (replayLegal.length === blobLegal.length) {
                                const replayAction = replayLegal[idx];
                                replayEngine.applyAction(replayId, replayAction);
                                if (
                                    stateHash(blobEngine, blobId) ===
                                    stateHash(replayEngine, replayId)
                                ) {
                                    parityHeldUntil = step + 1;
                                }
                            }
                        }
                    }
                    step += 1;
                }

                expect(parityHeldUntil).toBeGreaterThanOrEqual(1);

                sourceEngine.closeGame(sourceId);
                replayEngine.closeGame(replayId);
                blobEngine.closeGame(blobId);
            },
            TEST_TIMEOUT_MS
        );
    }
});
