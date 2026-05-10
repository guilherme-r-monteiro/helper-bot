'use strict';

const { InProcessEngine } = require('../../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../../src/bridge/_card-data.js');

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: ['brobnar', 'logos', 'untamed'] });
    deckB = buildMinimalDeck(cardData, { houses: ['mars', 'sanctum', 'shadows'] });
});

function freshEngineWithGame(seed = 100, gameId = 'src') {
    const engine = new InProcessEngine(cardData);
    engine.startGame({ deckA, deckB, seed, gameId });
    return engine;
}

describe('blob-snapshot pipeline-prune regression (6-002c)', () => {
    it('prunes SimpleStep with missing continueFunc — depth-1 second Start the Game succeeds', () => {
        const engine = freshEngineWithGame(100, 'src');
        engine.applyAction('src', engine._enumerateLegalActions(engine._games.get('src').game)[0]);
        const blob = engine.snapshot('src', { mode: 'blob' });
        const restored = engine.restore(blob, 'tgt');
        expect(restored.legalActions.length).toBeGreaterThan(0);
        const action = restored.legalActions[0];
        expect(action.text).toBe('Start the Game');
        expect(() => engine.applyAction('tgt', action)).not.toThrow();
    });

    it('prunes self-method-no-args SimpleStep when owner not found — depth-3 DFS clean', () => {
        const engine = freshEngineWithGame(100, 'src');
        let view = { legalActions: engine._enumerateLegalActions(engine._games.get('src').game) };
        for (let i = 0; i < 5; i++) view = engine.applyAction('src', view.legalActions[0]);
        const blob = engine.snapshot('src', { mode: 'blob' });
        let counter = 0;
        let failures = 0;
        function explore(blob, depth, maxDepth) {
            if (depth >= maxDepth) return;
            const h = `e-${counter++}`;
            const r = engine.restore(blob, h);
            if (!r.legalActions || r.legalActions.length === 0) {
                engine.closeGame(h);
                return;
            }
            for (let i = 0; i < r.legalActions.length; i++) {
                const ch = `e-${counter++}`;
                engine.restore(blob, ch);
                try {
                    engine.applyAction(ch, r.legalActions[i]);
                    const cb = engine.snapshot(ch, { mode: 'blob' });
                    engine.closeGame(ch);
                    explore(cb, depth + 1, maxDepth);
                } catch (e) {
                    failures += 1;
                    engine.closeGame(ch);
                }
            }
            engine.closeGame(h);
        }
        explore(blob, 0, 3);
        expect(failures).toBe(0);
    });

    it('prunes HandlerMenuPrompt with stripped properties — house pick after restore succeeds', () => {
        const engine = freshEngineWithGame(100, 'src');
        let view = { legalActions: engine._enumerateLegalActions(engine._games.get('src').game) };
        for (let i = 0; i < 4; i++) {
            view = engine.applyAction('src', view.legalActions[0]);
        }
        const blob = engine.snapshot('src', { mode: 'blob' });
        const restored = engine.restore(blob, 'tgt');
        const houseAction = restored.legalActions.find((a) =>
            ['brobnar', 'logos', 'untamed', 'mars', 'sanctum', 'shadows'].includes(a.text)
        );
        expect(houseAction).toBeDefined();
        expect(() => engine.applyAction('tgt', houseAction)).not.toThrow();
    });
});
