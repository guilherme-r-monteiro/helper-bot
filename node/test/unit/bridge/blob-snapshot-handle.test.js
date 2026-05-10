'use strict';

const crypto = require('crypto');

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const SEED = 909090;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'handle-deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'handle-deck-b' });
});

function startSourceGame(engine, id) {
    engine.startGame({ deckA, deckB, seed: SEED, gameId: id });
}

function summarizeHash(engine, gameId) {
    const game = engine._games.get(gameId).game;
    const summary = engine._summarizeState(game);
    return crypto.createHash('sha256').update(JSON.stringify(summary)).digest('hex');
}

describe('InProcessEngine snapshot handle/ref mode', () => {
    it('snapshot(mode=handle) returns a thin ref and restore resolves it', () => {
        const engine = new InProcessEngine(cardData);
        startSourceGame(engine, 'src');

        const ref = engine.snapshot('src', { mode: 'handle' });

        expect(ref).toBeTruthy();
        expect(ref.mode).toBe('ref');
        expect(typeof ref.handle_id).toBe('string');
        expect(ref.handle_id.startsWith('snap-')).toBe(true);
        expect(engine.snapshotCacheSize()).toBe(1);

        const sourceHash = summarizeHash(engine, 'src');
        const result = engine.restore(ref, 'restored');
        expect(result.gameId).toBe('restored');
        const restoredHash = summarizeHash(engine, 'restored');
        expect(restoredHash).toBe(sourceHash);
    });

    it('ref blob can be restored multiple times until released', () => {
        const engine = new InProcessEngine(cardData);
        startSourceGame(engine, 'src');

        const ref = engine.snapshot('src', { mode: 'handle' });
        const r1 = engine.restore(ref, 'r1');
        const r2 = engine.restore(ref, 'r2');
        expect(r1.gameId).toBe('r1');
        expect(r2.gameId).toBe('r2');
        expect(summarizeHash(engine, 'r1')).toBe(summarizeHash(engine, 'r2'));

        const released = engine.releaseSnapshot(ref.handle_id);
        expect(released).toBe(true);
        expect(engine.snapshotCacheSize()).toBe(0);

        expect(() => engine.restore(ref, 'r3')).toThrow();
    });

    it('releaseSnapshot returns false for unknown handles and tolerates non-string input', () => {
        const engine = new InProcessEngine(cardData);
        expect(engine.releaseSnapshot('snap-9999')).toBe(false);
        expect(engine.releaseSnapshot(null)).toBe(false);
        expect(engine.releaseSnapshot(undefined)).toBe(false);
        expect(engine.releaseSnapshot(42)).toBe(false);
    });

    it('blob-mode snapshot does not allocate a cache entry', () => {
        const engine = new InProcessEngine(cardData);
        startSourceGame(engine, 'src');
        const blob = engine.snapshot('src');
        expect(blob.mode).toBe('blob');
        expect(engine.snapshotCacheSize()).toBe(0);
    });

    it('apply_action on a restored game does not mutate the cached parent blob', () => {
        const engine = new InProcessEngine(cardData);
        startSourceGame(engine, 'src');
        const ref = engine.snapshot('src', { mode: 'handle' });
        const sourceHash = summarizeHash(engine, 'src');

        engine.restore(ref, 'r1');
        const r1Legal = engine._enumerateLegalActions(engine._games.get('r1').game);
        if (r1Legal.length > 0) {
            engine.applyAction('r1', r1Legal[0]);
        }
        // Restoring again from the same ref should produce the original (pre-action) state.
        engine.restore(ref, 'r2');
        expect(summarizeHash(engine, 'r2')).toBe(sourceHash);
    });
});
