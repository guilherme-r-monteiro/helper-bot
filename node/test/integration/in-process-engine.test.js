'use strict';

const { InProcessEngine } = require('../../src/bridge/in-process-engine.js');
const { loadCardsByCode, buildMinimalDeck } = require('../../src/bridge/_card-data.js');

const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const SEED = 1234;

let cardData;
let deckA;
let deckB;

beforeAll(() => {
    cardData = loadCardsByCode();
    deckA = buildMinimalDeck(cardData, { houses: HOUSES_A, name: 'deck-a' });
    deckB = buildMinimalDeck(cardData, { houses: HOUSES_B, name: 'deck-b' });
});

describe('InProcessEngine.startGame', () => {
    it('returns gameId, initialState and non-empty legalActions', () => {
        const engine = new InProcessEngine(cardData);
        const result = engine.startGame({ deckA, deckB, seed: SEED });

        expect(typeof result.gameId).toBe('string');
        expect(result.gameId.length).toBeGreaterThan(0);

        expect(result.initialState).toBeDefined();
        expect(result.initialState.players).toHaveLength(2);
        expect(result.initialState.players[0].name).toBe('player1');
        expect(result.initialState.players[1].name).toBe('player2');
        expect(result.initialState.players[0].deckSize).toBeGreaterThan(0);

        expect(Array.isArray(result.legalActions)).toBe(true);
        expect(result.legalActions.length).toBeGreaterThan(0);

        engine.closeGame(result.gameId);
    });

    it('exposes "Start the Game" buttons as the first legal actions', () => {
        const engine = new InProcessEngine(cardData);
        const { legalActions, gameId } = engine.startGame({ deckA, deckB, seed: SEED });

        const startButtons = legalActions.filter(
            (action) => action.kind === 'menu_button' && action.text === 'Start the Game'
        );
        expect(startButtons.length).toBe(2);
        expect(startButtons.map((b) => b.player).sort()).toEqual(['player1', 'player2']);

        engine.closeGame(gameId);
    });
});

describe('InProcessEngine.applyAction', () => {
    it('mutates state when both players click "Start the Game"', () => {
        const engine = new InProcessEngine(cardData);
        const start = engine.startGame({ deckA, deckB, seed: SEED });
        const initialHand = start.initialState.players[0].handSize;

        const startButtons = start.legalActions.filter(
            (action) => action.kind === 'menu_button' && action.text === 'Start the Game'
        );

        let response = engine.applyAction(start.gameId, startButtons[0]);
        response = engine.applyAction(start.gameId, startButtons[1]);

        expect(response.terminal).toBeNull();
        expect(response.state.currentPhase).toBe('setup');
        expect(response.state.players[0].handSize).toBeGreaterThan(initialHand);
        expect(response.legalActions.length).toBeGreaterThan(0);

        const keepHandButtons = response.legalActions.filter(
            (action) => action.kind === 'menu_button' && action.text === 'Keep Hand'
        );
        expect(keepHandButtons.length).toBe(2);

        engine.closeGame(start.gameId);
    });

    it('drives through one full setup turn end to end', () => {
        const engine = new InProcessEngine(cardData);
        const { gameId, legalActions } = engine.startGame({ deckA, deckB, seed: SEED });

        let response = applyByText(engine, gameId, legalActions, 'Start the Game', 'player1');
        response = applyByText(engine, gameId, response.legalActions, 'Start the Game', 'player2');

        response = applyByText(engine, gameId, response.legalActions, 'Keep Hand', 'player1');
        response = applyByText(engine, gameId, response.legalActions, 'Keep Hand', 'player2');

        const houseButtons = response.legalActions.filter(
            (action) =>
                action.kind === 'menu_button' &&
                action.player === 'player1' &&
                HOUSES_A.includes(String(action.text).toLowerCase())
        );
        expect(houseButtons.length).toBeGreaterThan(0);

        response = engine.applyAction(gameId, houseButtons[0]);

        const endTurn = response.legalActions.find(
            (action) =>
                action.kind === 'menu_button' &&
                action.player === 'player1' &&
                action.text === 'End Turn'
        );
        expect(endTurn).toBeDefined();

        response = engine.applyAction(gameId, endTurn);

        const confirmYes = response.legalActions.find(
            (action) =>
                action.kind === 'menu_button' &&
                action.player === 'player1' &&
                action.text === 'Yes'
        );
        if (confirmYes) {
            response = engine.applyAction(gameId, confirmYes);
        }

        expect(response.terminal).toBeNull();
        expect(response.state.activePlayer).toBe('player2');

        engine.closeGame(gameId);
    });
});

describe('InProcessEngine.closeGame', () => {
    it('returns true on first close and false on subsequent close', () => {
        const engine = new InProcessEngine(cardData);
        const { gameId } = engine.startGame({ deckA, deckB, seed: SEED });

        expect(engine.hasGame(gameId)).toBe(true);
        expect(engine.closeGame(gameId)).toBe(true);
        expect(engine.hasGame(gameId)).toBe(false);
        expect(engine.closeGame(gameId)).toBe(false);
    });

    it('drops the strong reference to the Game instance', () => {
        const engine = new InProcessEngine(cardData);
        const { gameId } = engine.startGame({ deckA, deckB, seed: SEED });

        const internalEntry = engine._games.get(gameId);
        const weakRef = new WeakRef(internalEntry.game);
        expect(weakRef.deref()).toBe(internalEntry.game);

        engine.closeGame(gameId);

        expect(engine._games.has(gameId)).toBe(false);
        expect(engine.hasGame(gameId)).toBe(false);
    });
});

describe('InProcessEngine input validation', () => {
    it('throws on missing decks', () => {
        const engine = new InProcessEngine(cardData);
        expect(() => engine.startGame({ seed: SEED })).toThrow();
    });

    it('throws on non-integer seed', () => {
        const engine = new InProcessEngine(cardData);
        expect(() => engine.startGame({ deckA, deckB, seed: 'nope' })).toThrow();
    });

    it('throws on unknown gameId for applyAction', () => {
        const engine = new InProcessEngine(cardData);
        expect(() =>
            engine.applyAction('does-not-exist', { kind: 'menu_button', player: 'player1' })
        ).toThrow(/unknown gameId/);
    });

    it('throws on unknown action kind', () => {
        const engine = new InProcessEngine(cardData);
        const { gameId } = engine.startGame({ deckA, deckB, seed: SEED });
        expect(() => engine.applyAction(gameId, { kind: 'fly', player: 'player1' })).toThrow(
            /unknown action kind/
        );
        engine.closeGame(gameId);
    });
});

function applyByText(engine, gameId, legalActions, text, player) {
    const action = legalActions.find(
        (a) => a.kind === 'menu_button' && a.player === player && a.text === text
    );
    if (!action) {
        const summary = legalActions
            .map((a) => `${a.kind}/${a.player}/${a.text || a.cardName || a.cardId}`)
            .join(', ');
        throw new Error(
            `no legal action matches text="${text}" for ${player}; available: ${summary}`
        );
    }
    return engine.applyAction(gameId, action);
}
