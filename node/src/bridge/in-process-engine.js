'use strict';

const path = require('path');

const KEYTEKI_ROOT = path.resolve(__dirname, '..', '..', '..', 'keyteki');
const Game = require(path.join(KEYTEKI_ROOT, 'server', 'game', 'game.js'));
const Settings = require(path.join(KEYTEKI_ROOT, 'server', 'settings.js'));

const PLAYER_ONE = 'player1';
const PLAYER_TWO = 'player2';
const WAITING_TITLE = 'waiting for opponent to take an action or pass';
const ACTION_WINDOW_TITLE = 'choose a card to play, discard or use';

class InProcessEngine {
    constructor(cardData) {
        if (!cardData || typeof cardData !== 'object') {
            throw new Error('cardData is required');
        }
        this._cardData = cardData;
        this._games = new Map();
    }

    startGame({ deckA, deckB, seed, gameId } = {}) {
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

        const game = new Game(details, { router, cardData: this._cardData });
        game.started = true;

        const player1 = game.getPlayerByName(PLAYER_ONE);
        const player2 = game.getPlayerByName(PLAYER_TWO);
        player1.noTimer = true;
        player2.noTimer = true;

        player1.selectDeck(deckA);
        player2.selectDeck(deckB);

        game.initialise();

        game.activePlayer = player1;
        game.firstPlayer = player1;

        this._games.set(id, { game, seed });

        return {
            gameId: id,
            initialState: this._summarizeState(game),
            legalActions: this._enumerateLegalActions(game)
        };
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

        if (game.winner) {
            return this._terminalResponse(game);
        }

        return {
            state: this._summarizeState(game),
            legalActions: this._enumerateLegalActions(game),
            terminal: null
        };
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
        const pushClick = (player, card) => {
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
                cardType: card.type || null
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
                pushClick(player, card);
            }

            if (
                menuTitle === ACTION_WINDOW_TITLE &&
                game.activePlayer &&
                game.activePlayer.name === player.name
            ) {
                for (const card of player.hand || []) {
                    pushClick(player, card);
                }
                for (const card of player.cardsInPlay || []) {
                    pushClick(player, card);
                }
            }
        }
        return actions;
    }

    _summarizeState(game) {
        const players = game.getPlayers().map((player) => ({
            name: player.name,
            amber: player.amber || 0,
            chains: player.chains || 0,
            keys: countKeys(player.keys),
            handSize: (player.hand || []).length,
            deckSize: (player.deck || []).length,
            discardSize: (player.discard || []).length,
            archivesSize: (player.archives || []).length,
            inPlayCount: (player.cardsInPlay || []).length,
            houses: player.houses || [],
            activeHouse: player.activeHouse || null,
            promptMenuTitle: textOf(player.promptState.menuTitle),
            promptTitle: textOf(player.promptState.promptTitle)
        }));

        return {
            currentPhase: game.currentPhase || '',
            activePlayer: game.activePlayer ? game.activePlayer.name : null,
            round: game.round || 0,
            players,
            winner: game.winner ? game.winner.name : null,
            finished: Boolean(game.finishedAt)
        };
    }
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
    PLAYER_TWO
};
