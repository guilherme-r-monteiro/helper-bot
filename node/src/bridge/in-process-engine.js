'use strict';

/*
 * Compact state observation produced by `_summarizeState`.
 *
 * Per-player slice fields (extends the v1 schema documented in 1-005):
 *   inPlay: array of {
 *       uuid: string,                      // card.uuid
 *       cardId: string,                    // card.id (card-pool identity)
 *       name: string,                      // card.name
 *       type: string,                      // card.type ('creature', 'artifact', ...)
 *       house: string|null,                // current house (effect-aware via card.getHouses())
 *       power: number,                     // creature power, 0 for non-creatures
 *       amber: number,                     // amber tokens currently on the card
 *       exhausted: boolean,                // card.exhausted
 *       ready: boolean                     // !card.exhausted (convenience for the heuristic)
 *   }
 *   opponentAmber: number                  // sum of `amber` across opponent in-play creatures
 *   houseCardCounts: object<string, int>   // {<house>: <count of cards in hand of that house>}
 *                                          //   used at house-pick time to rank menu_button
 *                                          //   options before hand cards are surfaced as
 *                                          //   click_card actions
 *
 * Per-action `click_card` field added by 4-006:
 *   playable: boolean                      // true iff the click is expected to advance the
 *                                          //   game state (selectable from a prompt, OR a
 *                                          //   hand card whose printed house matches the
 *                                          //   active house, OR an in-play card whose
 *                                          //   house matches the active house). When false
 *                                          //   the engine will silently no-op the click.
 */

const path = require('path');

const { makeSeededRng, withSwappedRandom } = require('./_seeded-random.js');

const KEYTEKI_ROOT = path.resolve(__dirname, '..', '..', '..', 'keyteki');
const Game = require(path.join(KEYTEKI_ROOT, 'server', 'game', 'game.js'));
const Settings = require(path.join(KEYTEKI_ROOT, 'server', 'settings.js'));
const {
    buildSnapshot,
    parseSnapshot,
    detectMode,
    MODE_BLOB,
    MODE_REPLAY
} = require('./snapshot.js');
const { buildBlobSnapshot, restoreFromBlob } = require('./blob-snapshot.js');

const PLAYER_ONE = 'player1';
const PLAYER_TWO = 'player2';

const _DEFAULT_ROUTER = {
    gameWon: () => {},
    playerLeft: () => {},
    handleError: (_game, error) => {
        throw error;
    }
};
const WAITING_TITLE = 'waiting for opponent to take an action or pass';
const ACTION_WINDOW_TITLE = 'choose a card to play, discard or use';

const SNAPSHOT_REF_MODE = 'ref';
const SNAPSHOT_HANDLE_MODE = 'handle';

class InProcessEngine {
    constructor(cardData) {
        if (!cardData || typeof cardData !== 'object') {
            throw new Error('cardData is required');
        }
        this._cardData = cardData;
        this._games = new Map();
        this._snapshotCache = new Map();
        this._nextSnapshotId = 1;
    }

    startGame({ deckA, deckB, seed, gameId, deckACardIds, deckBCardIds } = {}) {
        if (!deckA || !deckB) {
            throw new Error('deckA and deckB are required');
        }
        if (!Number.isInteger(seed)) {
            throw new Error('seed must be an integer');
        }

        const id = typeof gameId === 'string' && gameId ? gameId : `game-${seed}`;
        if (this._games.has(id)) {
            throw new Error(`gameId already in use: ${id}`);
        }

        const rng = makeSeededRng(seed);

        const router = {
            gameWon: () => {},
            playerLeft: () => {},
            handleError: (_game, error) => {
                throw error;
            }
        };

        const details = {
            name: 'helperbot-game',
            id,
            owner: { username: PLAYER_ONE },
            saveGameId: id,
            players: [
                {
                    id: 'player1-id',
                    user: Settings.getUserWithDefaultsSet({
                        username: PLAYER_ONE,
                        settings: { optionSettings: { orderForcedAbilities: true } }
                    })
                },
                {
                    id: 'player2-id',
                    user: Settings.getUserWithDefaultsSet({
                        username: PLAYER_TWO,
                        settings: { optionSettings: { orderForcedAbilities: true } }
                    })
                }
            ]
        };

        const game = withSwappedRandom(rng, () => {
            const g = new Game(details, { router, cardData: this._cardData });
            g.started = true;

            const player1 = g.getPlayerByName(PLAYER_ONE);
            const player2 = g.getPlayerByName(PLAYER_TWO);
            player1.noTimer = true;
            player2.noTimer = true;

            player1.selectDeck(deckA);
            player2.selectDeck(deckB);

            g.initialise();

            g.activePlayer = player1;
            g.firstPlayer = player1;
            return g;
        });

        this._games.set(id, {
            game,
            seed,
            rng,
            deckA: Array.isArray(deckACardIds) ? deckACardIds.slice() : _expandDeckCards(deckA),
            deckB: Array.isArray(deckBCardIds) ? deckBCardIds.slice() : _expandDeckCards(deckB),
            actions: []
        });

        return {
            gameId: id,
            initialState: this._summarizeState(game),
            legalActions: this._enumerateLegalActions(game)
        };
    }

    startGameFromInputs(deckACardIds, deckBCardIds, seed, gameId) {
        const { archonDeckFromCardIds } = require('./_card-data.js');
        const deckA = archonDeckFromCardIds(this._cardData, deckACardIds, `${gameId}-deck-a`);
        const deckB = archonDeckFromCardIds(this._cardData, deckBCardIds, `${gameId}-deck-b`);
        return this.startGame({
            deckA,
            deckB,
            seed,
            gameId,
            deckACardIds,
            deckBCardIds
        });
    }

    applyAction(gameId, action) {
        const entry = this._requireGame(gameId);
        const { game } = entry;

        if (game.winner) {
            return this._terminalResponse(game);
        }

        if (!action || typeof action !== 'object') {
            throw new Error('action must be an object');
        }

        if (!entry.rng) {
            entry.rng = makeSeededRng(Number.isInteger(entry.seed) ? entry.seed : 0);
        }

        return withSwappedRandom(entry.rng, () => {
            switch (action.kind) {
                case 'menu_button':
                    this._applyMenuButton(game, action);
                    break;
                case 'click_card':
                    this._applyClickCard(game, action);
                    break;
                default:
                    throw new Error(`unknown action kind: ${action.kind}`);
            }

            game.continue();

            entry.actions.push(JSON.parse(JSON.stringify(action)));

            if (game.winner) {
                return this._terminalResponse(game);
            }

            return {
                state: this._summarizeState(game),
                legalActions: this._enumerateLegalActions(game),
                terminal: null
            };
        });
    }

    snapshot(gameId, options = {}) {
        const entry = this._requireGame(gameId);
        const requestedMode =
            options && typeof options.mode === 'string' ? options.mode : MODE_BLOB;
        if (requestedMode === SNAPSHOT_HANDLE_MODE) {
            const blob = this._buildBlobFor(gameId, entry);
            return this._cacheAsRef(blob);
        }
        if (requestedMode === MODE_REPLAY) {
            return buildSnapshot({
                seed: entry.seed,
                gameId,
                deckA: entry.deckA,
                deckB: entry.deckB,
                actions: entry.actions
            });
        }
        return this._buildBlobFor(gameId, entry);
    }

    _buildBlobFor(gameId, entry) {
        const blob = buildBlobSnapshot(entry.game);
        blob.sourceGameId = gameId;
        blob.seed = entry.seed;
        if (entry.rng && typeof entry.rng.state === 'number') {
            blob.rngState = entry.rng.state >>> 0;
        }
        blob.deckA = entry.deckA.slice();
        blob.deckB = entry.deckB.slice();
        return blob;
    }

    _cacheAsRef(blob) {
        const handleId = `snap-${this._nextSnapshotId}`;
        this._nextSnapshotId += 1;
        this._snapshotCache.set(handleId, blob);
        return { mode: SNAPSHOT_REF_MODE, handle_id: handleId };
    }

    resolveSnapshotRef(blob) {
        if (!blob || typeof blob !== 'object' || blob.mode !== SNAPSHOT_REF_MODE) {
            return null;
        }
        const handleId = typeof blob.handle_id === 'string' ? blob.handle_id : null;
        if (!handleId) {
            return null;
        }
        return this._snapshotCache.get(handleId) || null;
    }

    cacheBlobAsRef(blob) {
        return this._cacheAsRef(blob);
    }

    releaseSnapshot(handleId) {
        if (typeof handleId !== 'string') {
            return false;
        }
        return this._snapshotCache.delete(handleId);
    }

    snapshotCacheSize() {
        return this._snapshotCache.size;
    }

    restore(blob, newGameId) {
        const resolved = this.resolveSnapshotRef(blob);
        if (resolved !== null) {
            return this._restoreFromBlob(resolved, newGameId);
        }
        const mode = detectMode(blob);
        if (mode === MODE_BLOB) {
            return this._restoreFromBlob(blob, newGameId);
        }
        return this._restoreViaReplay(blob, newGameId);
    }

    _restoreViaReplay(blob, newGameId) {
        const parsed = parseSnapshot(blob);
        const targetId =
            typeof newGameId === 'string' && newGameId.length > 0
                ? newGameId
                : `${parsed.sourceGameId || 'restored'}-r${this._restoreCounter()}`;
        if (this._games.has(targetId)) {
            throw new Error(`gameId already in use: ${targetId}`);
        }

        const started = this.startGameFromInputs(parsed.deckA, parsed.deckB, parsed.seed, targetId);

        let lastState = started.initialState;
        let lastLegal = started.legalActions;
        let terminal = null;

        for (const action of parsed.actions) {
            const result = this.applyAction(targetId, action);
            lastState = result.state;
            lastLegal = result.legalActions;
            terminal = result.terminal;
            if (terminal) {
                break;
            }
        }

        return {
            gameId: targetId,
            initialState: lastState,
            legalActions: lastLegal,
            terminal,
            replayedActions: parsed.actions.length
        };
    }

    _restoreFromBlob(blob, newGameId) {
        const sourceGameId = typeof blob.sourceGameId === 'string' ? blob.sourceGameId : 'restored';
        const targetId =
            typeof newGameId === 'string' && newGameId.length > 0
                ? newGameId
                : `${sourceGameId}-r${this._restoreCounter()}`;
        if (this._games.has(targetId)) {
            throw new Error(`gameId already in use: ${targetId}`);
        }

        const restoredGame = restoreFromBlob(blob, {
            cardData: this._cardData,
            router: _DEFAULT_ROUTER,
            gameId: targetId
        });

        const seed = Number.isInteger(blob.seed) ? blob.seed : 0;
        const rng = makeSeededRng(seed);
        if (Number.isInteger(blob.rngState)) {
            rng.state = blob.rngState >>> 0;
        }
        this._games.set(targetId, {
            game: restoredGame,
            seed,
            rng,
            deckA: Array.isArray(blob.deckA) ? blob.deckA.slice() : [],
            deckB: Array.isArray(blob.deckB) ? blob.deckB.slice() : [],
            actions: []
        });

        const lastState = this._summarizeState(restoredGame);
        const lastLegal = this._enumerateLegalActions(restoredGame);
        const terminal = restoredGame.winner
            ? {
                  winner: restoredGame.winner.name,
                  reason: restoredGame.winReason || null
              }
            : null;

        return {
            gameId: targetId,
            initialState: lastState,
            legalActions: lastLegal,
            terminal,
            replayedActions: 0
        };
    }

    _restoreCounter() {
        if (typeof this._restoreCount !== 'number') {
            this._restoreCount = 0;
        }
        this._restoreCount += 1;
        return this._restoreCount;
    }

    closeGame(gameId) {
        const entry = this._games.get(gameId);
        if (!entry) {
            return false;
        }
        entry.game.removeAllListeners();
        this._games.delete(gameId);
        return true;
    }

    hasGame(gameId) {
        return this._games.has(gameId);
    }

    _requireGame(gameId) {
        const entry = this._games.get(gameId);
        if (!entry) {
            throw new Error(`unknown gameId: ${gameId}`);
        }
        return entry;
    }

    _applyMenuButton(game, action) {
        const playerName = action.player;
        if (typeof playerName !== 'string') {
            throw new Error('menu_button action requires player');
        }
        game.menuButton(playerName, action.arg, action.uuid, action.method);
    }

    _applyClickCard(game, action) {
        const playerName = action.player;
        if (typeof playerName !== 'string' || typeof action.cardId !== 'string') {
            throw new Error('click_card action requires player and cardId');
        }
        game.cardClicked(playerName, action.cardId);
    }

    _terminalResponse(game) {
        return {
            state: this._summarizeState(game),
            legalActions: [],
            terminal: {
                winner: game.winner ? game.winner.name : null,
                reason: game.winReason || null
            }
        };
    }

    _enumerateLegalActions(game) {
        const actions = [];
        const seen = new Set();
        const pushClick = (player, card, source) => {
            const key = `click:${player.name}:${card.uuid}`;
            if (seen.has(key)) {
                return;
            }
            seen.add(key);
            actions.push({
                kind: 'click_card',
                player: player.name,
                cardId: card.uuid,
                cardName: card.name,
                location: card.location || null,
                house: _firstHouse(card),
                cardType: card.type || null,
                playable: _isPlayable(card, player, game, source)
            });
        };

        for (const player of game.getPlayers()) {
            const promptState = player.promptState;
            const menuTitle = textOf(promptState.menuTitle).toLowerCase();
            if (menuTitle === WAITING_TITLE) {
                continue;
            }

            for (const button of promptState.buttons || []) {
                actions.push({
                    kind: 'menu_button',
                    player: player.name,
                    arg: button.arg !== undefined ? button.arg : null,
                    uuid: button.uuid !== undefined ? button.uuid : null,
                    method: button.method !== undefined ? button.method : null,
                    text: textOf(button.text)
                });
            }

            for (const card of promptState.selectableCards || []) {
                pushClick(player, card, 'prompt');
            }

            if (
                menuTitle === ACTION_WINDOW_TITLE &&
                game.activePlayer &&
                game.activePlayer.name === player.name
            ) {
                for (const card of player.hand || []) {
                    pushClick(player, card, 'hand');
                }
                for (const card of player.cardsInPlay || []) {
                    pushClick(player, card, 'play');
                }
            }
        }
        return actions;
    }

    _summarizeState(game) {
        const playerSlices = game.getPlayers().map((player) => {
            const inPlay = _summarizeInPlay(player);
            return {
                name: player.name,
                amber: player.amber || 0,
                chains: player.chains || 0,
                keys: countKeys(player.keys),
                handSize: (player.hand || []).length,
                deckSize: (player.deck || []).length,
                discardSize: (player.discard || []).length,
                archivesSize: (player.archives || []).length,
                inPlayCount: (player.cardsInPlay || []).length,
                inPlay,
                houseCardCounts: _summarizeHandHouseCounts(player),
                houses: player.houses || [],
                activeHouse: player.activeHouse || null,
                promptMenuTitle: textOf(player.promptState.menuTitle),
                promptTitle: textOf(player.promptState.promptTitle)
            };
        });

        for (let i = 0; i < playerSlices.length; i += 1) {
            const opponent = playerSlices[(i + 1) % playerSlices.length];
            playerSlices[i].opponentAmber = (opponent ? opponent.inPlay : []).reduce(
                (sum, card) => sum + (card.amber || 0),
                0
            );
        }

        return {
            currentPhase: game.currentPhase || '',
            activePlayer: game.activePlayer ? game.activePlayer.name : null,
            round: game.round || 0,
            players: playerSlices,
            winner: game.winner ? game.winner.name : null,
            finished: Boolean(game.finishedAt)
        };
    }
}

function _expandDeckCards(deck) {
    if (!deck || !Array.isArray(deck.cards)) {
        return [];
    }
    const expanded = [];
    for (const entry of deck.cards) {
        if (!entry) {
            continue;
        }
        const id =
            typeof entry.id === 'string'
                ? entry.id
                : entry.card && typeof entry.card.id === 'string'
                  ? entry.card.id
                  : null;
        const count = Number.isInteger(entry.count) ? entry.count : 1;
        if (typeof id !== 'string') {
            continue;
        }
        for (let i = 0; i < count; i += 1) {
            expanded.push(id);
        }
    }
    return expanded;
}

function _firstHouse(card) {
    if (typeof card.getHouses === 'function') {
        try {
            const houses = card.getHouses();
            if (Array.isArray(houses) && houses.length > 0) {
                return houses[0];
            }
        } catch (_e) {
            // fall through
        }
    }
    return card.printedHouse || null;
}

function _cardHouses(card) {
    if (typeof card.getHouses === 'function') {
        try {
            const houses = card.getHouses();
            if (Array.isArray(houses)) {
                return houses;
            }
        } catch (_e) {
            // fall through
        }
    }
    return card.printedHouse ? [card.printedHouse] : [];
}

function _isPlayable(card, player, game, source) {
    if (source === 'prompt') {
        return true;
    }
    if (!game || !game.activePlayer || game.activePlayer.name !== player.name) {
        return false;
    }
    const activeHouse = player.activeHouse || null;
    if (activeHouse === null) {
        return false;
    }
    const houses = _cardHouses(card).map((h) => (typeof h === 'string' ? h.toLowerCase() : ''));
    return houses.includes(activeHouse.toLowerCase());
}

function _summarizeHandHouseCounts(player) {
    const counts = {};
    for (const card of player.hand || []) {
        const house = _firstHouse(card);
        if (!house) {
            continue;
        }
        const key = String(house).toLowerCase();
        counts[key] = (counts[key] || 0) + 1;
    }
    return counts;
}

function _summarizeInPlay(player) {
    const inPlay = [];
    for (const card of player.cardsInPlay || []) {
        const power = typeof card.getPower === 'function' ? _safeNumber(() => card.getPower()) : 0;
        inPlay.push({
            uuid: card.uuid,
            cardId: card.id || card.cardId || null,
            name: card.name || null,
            type: card.type || null,
            house: _firstHouse(card),
            power,
            amber: typeof card.amber === 'number' ? card.amber : 0,
            exhausted: Boolean(card.exhausted),
            ready: !card.exhausted
        });
    }
    return inPlay;
}

function _safeNumber(fn) {
    try {
        const value = fn();
        return typeof value === 'number' && Number.isFinite(value) ? value : 0;
    } catch (_e) {
        return 0;
    }
}

function textOf(value) {
    if (value === null || value === undefined) {
        return '';
    }
    if (typeof value === 'string') {
        return value;
    }
    if (typeof value === 'object' && typeof value.text === 'string') {
        return value.text;
    }
    return String(value);
}

function countKeys(keys) {
    if (!keys || typeof keys !== 'object') {
        return 0;
    }
    let count = 0;
    for (const value of Object.values(keys)) {
        if (value) {
            count += 1;
        }
    }
    return count;
}

module.exports = {
    InProcessEngine,
    PLAYER_ONE,
    PLAYER_TWO,
    SNAPSHOT_REF_MODE,
    SNAPSHOT_HANDLE_MODE
};
