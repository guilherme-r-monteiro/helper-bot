'use strict';

const crypto = require('crypto');

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');
const { restoreFromBlob } = require('../../../src/bridge/blob-snapshot.js');
const {
    DeterminizationScrubError,
    extractObservedFacts,
    scrubBlob
} = require('../../../src/bridge/blob-determinization.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const SEED = 90121;
const LATENCY_TRIALS = 100;
const LATENCY_P99_BUDGET_MS = 30;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'scrub-deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'scrub-deck-b' });
});

function makeRng(seed) {
    let state = seed >>> 0;
    return function next() {
        state = (state * 1664525 + 1013904223) >>> 0;
        return state;
    };
}

function driveActions(engine, gameId, n, rng) {
    let actionsApplied = 0;
    while (actionsApplied < n) {
        const game = engine._games.has(gameId) ? engine._games.get(gameId).game : null;
        if (!game) {
            return { actionsApplied, terminal: true };
        }
        const legal = engine._enumerateLegalActions(game);
        if (legal.length === 0) {
            return { actionsApplied, terminal: true };
        }
        const action = legal[rng() % legal.length];
        const response = engine.applyAction(gameId, action);
        actionsApplied += 1;
        if (response.terminal) {
            return { actionsApplied, terminal: true };
        }
    }
    return { actionsApplied, terminal: false };
}

function snapshotAt(engine, gameId, depth, rng) {
    engine.startGame({ deckA, deckB, seed: SEED, gameId });
    if (depth > 0) {
        driveActions(engine, gameId, depth, rng);
    }
    return engine.snapshot(gameId, { mode: 'blob' });
}

function visibleStateHash(state) {
    const projected = {
        currentPhase: state.currentPhase,
        activePlayer: state.activePlayer,
        round: state.round,
        finished: state.finished,
        winner: state.winner,
        players: state.players.map((p) => ({
            name: p.name,
            amber: p.amber,
            chains: p.chains,
            keys: p.keys,
            handSize: p.handSize,
            deckSize: p.deckSize,
            discardSize: p.discardSize,
            archivesSize: p.archivesSize,
            inPlayCount: p.inPlayCount,
            inPlay: p.inPlay,
            houses: p.houses,
            activeHouse: p.activeHouse
        }))
    };
    return crypto.createHash('sha256').update(JSON.stringify(projected)).digest('hex');
}

describe('blob-determinization module shape', () => {
    it('exports extractObservedFacts and scrubBlob', () => {
        expect(typeof extractObservedFacts).toBe('function');
        expect(typeof scrubBlob).toBe('function');
    });
});

describe('extractObservedFacts', () => {
    it('returns one entry per player with zone sizes matching the blob', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED);
        const blob = snapshotAt(engine, 'observed-shape', 50, rng);
        const facts = extractObservedFacts(blob);

        expect(facts.players.length).toBe(2);
        for (const player of facts.players) {
            expect(typeof player.playerName).toBe('string');
            expect(Array.isArray(player.deckCardIds)).toBe(true);
            expect(player.deckCardIds.length).toBeGreaterThan(0);
            for (const zone of ['hand', 'deck', 'discard', 'archives', 'purged', 'inPlay']) {
                expect(typeof player[zone].size).toBe('number');
                expect(Array.isArray(player[zone].cardIds)).toBe(true);
                expect(player[zone].cardIds.length).toBe(player[zone].size);
                for (const id of player[zone].cardIds) {
                    expect(typeof id).toBe('string');
                }
            }
        }

        engine.closeGame('observed-shape');
    });

    it('hand+deck+discard+archives+inPlay+purged sizes equal deck total', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 7);
        const blob = snapshotAt(engine, 'totals', 80, rng);
        const facts = extractObservedFacts(blob);

        for (const player of facts.players) {
            const visibleSum =
                player.hand.size +
                player.deck.size +
                player.discard.size +
                player.archives.size +
                player.purged.size +
                player.inPlay.size;
            expect(visibleSum).toBe(player.deckCardIds.length);
        }
        engine.closeGame('totals');
    });
});

describe('scrubBlob — identity (no-op) determinization', () => {
    it('returns a state-equivalent blob when the determinization equals the current zones', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 13);
        const sourceId = 'identity-source';
        const blob = snapshotAt(engine, sourceId, 35, rng);
        const facts = extractObservedFacts(blob);

        const det = {
            players: facts.players.map((p) => ({
                hand: p.hand.cardIds.slice(),
                deck: p.deck.cardIds.slice()
            }))
        };
        const scrubbed = scrubBlob(blob, det);

        const restoredGame = restoreFromBlob(scrubbed, { cardData, gameId: 'identity-restored' });
        const summarized = engine._summarizeState(restoredGame);
        const restoredHash = visibleStateHash(summarized);

        const sourceGame = restoreFromBlob(blob, { cardData, gameId: 'identity-source-restored' });
        const sourceHash = visibleStateHash(engine._summarizeState(sourceGame));

        expect(restoredHash).toBe(sourceHash);
        engine.closeGame(sourceId);
    });
});

describe('scrubBlob — installs a permuted hand', () => {
    it('places opponent-prescribed cardIds at the prescribed hand positions', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 27);
        const sourceId = 'permute-source';
        const blob = snapshotAt(engine, sourceId, 60, rng);
        const facts = extractObservedFacts(blob);

        const handLen = facts.players[1].hand.cardIds.length;
        const deckLen = facts.players[1].deck.cardIds.length;
        if (handLen === 0 || deckLen === 0) {
            engine.closeGame(sourceId);
            return;
        }

        const pool = facts.players[1].hand.cardIds.concat(facts.players[1].deck.cardIds);
        pool.reverse();
        const newHand = pool.slice(0, handLen);
        const newDeck = pool.slice(handLen, handLen + deckLen);

        const det = {
            players: [
                {
                    hand: facts.players[0].hand.cardIds.slice(),
                    deck: facts.players[0].deck.cardIds.slice()
                },
                { hand: newHand, deck: newDeck }
            ]
        };
        const scrubbed = scrubBlob(blob, det);

        const facts2 = extractObservedFacts(scrubbed);
        expect(facts2.players[1].hand.cardIds).toEqual(newHand);
        expect(facts2.players[1].deck.cardIds).toEqual(newDeck);
        expect(facts2.players[0].hand.cardIds).toEqual(facts.players[0].hand.cardIds);
        expect(facts2.players[0].deck.cardIds).toEqual(facts.players[0].deck.cardIds);

        engine.closeGame(sourceId);
    });
});

describe('scrubBlob — rejects inconsistent samples', () => {
    it('throws DeterminizationScrubError when desired hand+deck multiset does not match pool', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 41);
        const blob = snapshotAt(engine, 'reject-source', 30, rng);
        const facts = extractObservedFacts(blob);

        const handLen = facts.players[0].hand.cardIds.length;
        const deckLen = facts.players[0].deck.cardIds.length;
        if (handLen + deckLen === 0) {
            engine.closeGame('reject-source');
            return;
        }
        const bogus = new Array(handLen + deckLen).fill('not-a-real-card-id-zzz');
        const det = {
            players: [
                { hand: bogus.slice(0, handLen), deck: bogus.slice(handLen) },
                {
                    hand: facts.players[1].hand.cardIds.slice(),
                    deck: facts.players[1].deck.cardIds.slice()
                }
            ]
        };

        expect(() => scrubBlob(blob, det)).toThrow(DeterminizationScrubError);
        engine.closeGame('reject-source');
    });

    it('throws DeterminizationScrubError when sizes mismatch', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 55);
        const blob = snapshotAt(engine, 'size-mismatch', 30, rng);
        const facts = extractObservedFacts(blob);

        const det = {
            players: [
                {
                    hand: facts.players[0].hand.cardIds.slice(
                        0,
                        Math.max(0, facts.players[0].hand.cardIds.length - 1)
                    ),
                    deck: facts.players[0].deck.cardIds.slice()
                },
                {
                    hand: facts.players[1].hand.cardIds.slice(),
                    deck: facts.players[1].deck.cardIds.slice()
                }
            ]
        };

        expect(() => scrubBlob(blob, det)).toThrow(DeterminizationScrubError);
        engine.closeGame('size-mismatch');
    });
});

describe('scrubBlob — input blob is not mutated', () => {
    it('does not mutate the original blob.nodes', () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 71);
        const blob = snapshotAt(engine, 'no-mutate', 25, rng);
        const before = JSON.stringify(blob);
        const facts = extractObservedFacts(blob);
        const det = {
            players: facts.players.map((p) => ({
                hand: p.hand.cardIds.slice().reverse(),
                deck: p.deck.cardIds.slice()
            }))
        };
        scrubBlob(blob, det);
        expect(JSON.stringify(blob)).toBe(before);
        engine.closeGame('no-mutate');
    });
});

describe('scrubBlob — restored game survives 25 random follow-up actions', () => {
    it('does not throw within 25 actions after a permuted scrub', () => {
        const engine = new InProcessEngine(cardData);
        const setupRng = makeRng(SEED + 89);
        const sourceId = 'survive-source';
        const blob = snapshotAt(engine, sourceId, 40, setupRng);
        const facts = extractObservedFacts(blob);

        const det = {
            players: facts.players.map((p) => ({
                hand: p.hand.cardIds.slice().reverse(),
                deck: p.deck.cardIds.slice().reverse()
            }))
        };
        const scrubbed = scrubBlob(blob, det);

        const targetEngine = new InProcessEngine(cardData);
        const result = targetEngine.restore(scrubbed, 'survive-restored');
        expect(result.gameId).toBe('survive-restored');

        const followRng = makeRng(SEED + 89 + 1234);
        const driveResult = driveActions(targetEngine, 'survive-restored', 25, followRng);
        expect(driveResult.actionsApplied).toBeGreaterThan(0);

        engine.closeGame(sourceId);
        if (targetEngine.hasGame('survive-restored')) {
            targetEngine.closeGame('survive-restored');
        }
    });
});

describe('scrubBlob — latency budget', () => {
    it(`p99 < ${LATENCY_P99_BUDGET_MS}ms over ${LATENCY_TRIALS} identity-scrub calls`, () => {
        const engine = new InProcessEngine(cardData);
        const rng = makeRng(SEED + 101);
        const blob = snapshotAt(engine, 'latency-source', 60, rng);
        const facts = extractObservedFacts(blob);
        const det = {
            players: facts.players.map((p) => ({
                hand: p.hand.cardIds.slice(),
                deck: p.deck.cardIds.slice()
            }))
        };

        const samples = [];
        for (let i = 0; i < LATENCY_TRIALS; i += 1) {
            const t0 = process.hrtime.bigint();
            scrubBlob(blob, det);
            const t1 = process.hrtime.bigint();
            samples.push(Number(t1 - t0) / 1e6);
        }
        samples.sort((a, b) => a - b);
        const p99 = samples[Math.floor(samples.length * 0.99)];
        expect(p99).toBeLessThan(LATENCY_P99_BUDGET_MS);

        engine.closeGame('latency-source');
    });
});
