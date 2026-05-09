'use strict';

const HIDDEN_ZONES = Object.freeze(['hand', 'deck']);
const ALL_PLAYER_ZONES = Object.freeze(['hand', 'deck', 'discard', 'archives', 'purged']);
const IN_PLAY_FIELD = 'cardsInPlay';

class DeterminizationScrubError extends Error {
    constructor(message) {
        super(message);
        this.name = 'DeterminizationScrubError';
    }
}

function _resolveRoot(blob) {
    if (!blob || typeof blob !== 'object') {
        throw new DeterminizationScrubError('blob must be a non-null object');
    }
    if (blob.mode !== 'blob') {
        throw new DeterminizationScrubError(
            `expected blob with mode='blob', got ${String(blob.mode)}`
        );
    }
    if (!blob.nodes || typeof blob.nodes !== 'object') {
        throw new DeterminizationScrubError('blob.nodes is missing or invalid');
    }
    if (!blob.root || typeof blob.root.__r__ !== 'string') {
        throw new DeterminizationScrubError('blob.root is missing or not a ref');
    }
    const rootId = blob.root.__r__;
    const rootNode = blob.nodes[rootId];
    if (!rootNode || rootNode.__t__ !== 'Instance') {
        throw new DeterminizationScrubError(`blob.root does not resolve to an Instance node`);
    }
    return { rootId, rootNode };
}

function _instanceField(blob, instanceNode, field) {
    if (!instanceNode || !instanceNode.fields) {
        return undefined;
    }
    return instanceNode.fields[field];
}

function _resolveRefValue(blob, value) {
    if (!value || typeof value !== 'object' || typeof value.__r__ !== 'string') {
        return null;
    }
    const target = blob.nodes[value.__r__];
    return target || null;
}

function _resolveArrayItems(blob, ref) {
    const node = _resolveRefValue(blob, ref);
    if (!node || node.__t__ !== 'Array') {
        return null;
    }
    return node;
}

function _findGameNode(blob) {
    const { rootNode } = _resolveRoot(blob);
    if (rootNode.className === 'Game') {
        return rootNode;
    }
    for (const node of Object.values(blob.nodes)) {
        if (node && node.__t__ === 'Instance' && node.className === 'Game') {
            return node;
        }
    }
    throw new DeterminizationScrubError('no Game Instance node found in blob');
}

function _findPlayerNodes(blob) {
    const game = _findGameNode(blob);
    const playersField = _instanceField(blob, game, 'playersAndSpectators');
    let arrNode = playersField ? _resolveArrayItems(blob, playersField) : null;
    if (arrNode) {
        const result = [];
        for (const ref of arrNode.items) {
            const node = _resolveRefValue(blob, ref);
            if (node && node.__t__ === 'Instance' && node.className === 'Player') {
                result.push(node);
            }
        }
        if (result.length > 0) {
            return result;
        }
    }
    const playersById = _instanceField(blob, game, 'playersById');
    if (playersById && typeof playersById.__r__ === 'string') {
        const mapNode = blob.nodes[playersById.__r__];
        if (mapNode && mapNode.__t__ === 'Map') {
            const result = [];
            for (const [, value] of mapNode.entries) {
                const node = _resolveRefValue(blob, value);
                if (node && node.__t__ === 'Instance' && node.className === 'Player') {
                    result.push(node);
                }
            }
            if (result.length > 0) {
                return result;
            }
        }
    }
    const players = [];
    for (const node of Object.values(blob.nodes)) {
        if (node && node.__t__ === 'Instance' && node.className === 'Player') {
            players.push(node);
        }
    }
    if (players.length === 0) {
        throw new DeterminizationScrubError('no Player Instance nodes found in blob');
    }
    return players;
}

function _orderedPlayers(blob) {
    const players = _findPlayerNodes(blob);
    const ordered = players.slice();
    ordered.sort((a, b) => {
        const an = _stringField(blob, a, 'name') || '';
        const bn = _stringField(blob, b, 'name') || '';
        if (an === bn) {
            return 0;
        }
        return an < bn ? -1 : 1;
    });
    return ordered;
}

function _stringField(blob, node, field) {
    const v = _instanceField(blob, node, field);
    if (typeof v === 'string') {
        return v;
    }
    return null;
}

function _zoneArray(blob, playerNode, zone) {
    const field = zone === 'in_play' ? IN_PLAY_FIELD : zone;
    const ref = _instanceField(blob, playerNode, field);
    if (!ref || typeof ref !== 'object' || typeof ref.__r__ !== 'string') {
        return null;
    }
    const node = blob.nodes[ref.__r__];
    if (!node || node.__t__ !== 'Array') {
        return null;
    }
    return node;
}

function _cardIdOf(blob, ref) {
    const node = _resolveRefValue(blob, ref);
    if (!node || node.__t__ !== 'Instance') {
        return null;
    }
    if (typeof node.cardId === 'string') {
        return node.cardId;
    }
    const idField = _instanceField(blob, node, 'id');
    return typeof idField === 'string' ? idField : null;
}

function _zoneCardIds(blob, playerNode, zone) {
    const arr = _zoneArray(blob, playerNode, zone);
    if (!arr) {
        return [];
    }
    const ids = [];
    for (const item of arr.items) {
        const id = _cardIdOf(blob, item);
        if (id !== null) {
            ids.push(id);
        }
    }
    return ids;
}

function _deckCardIdsForIndex(blob, index) {
    const decks = [blob.deckA, blob.deckB];
    const candidate = decks[index];
    if (Array.isArray(candidate)) {
        return candidate.slice();
    }
    return [];
}

function extractObservedFacts(blob) {
    const players = _orderedPlayers(blob);
    const playerFacts = players.map((playerNode, index) => {
        const facts = {};
        for (const zone of ALL_PLAYER_ZONES) {
            const arr = _zoneArray(blob, playerNode, zone);
            const ids = arr
                ? arr.items
                      .map((item) => _cardIdOf(blob, item))
                      .filter((v) => typeof v === 'string')
                : [];
            facts[zone] = { size: arr ? arr.items.length : 0, cardIds: ids };
        }
        const inPlayIds = _zoneCardIds(blob, playerNode, 'in_play');
        const inPlayArr = _zoneArray(blob, playerNode, 'in_play');
        facts.inPlay = { size: inPlayArr ? inPlayArr.items.length : 0, cardIds: inPlayIds };
        facts.deckCardIds = _deckCardIdsForIndex(blob, index);
        facts.playerName = _stringField(blob, playerNode, 'name') || `player${index + 1}`;
        return facts;
    });
    return { players: playerFacts };
}

function _validateDeterminization(determinization) {
    if (!determinization || typeof determinization !== 'object') {
        throw new DeterminizationScrubError('determinization must be a non-null object');
    }
    const players = determinization.players;
    if (!Array.isArray(players)) {
        throw new DeterminizationScrubError('determinization.players must be an array');
    }
    for (let i = 0; i < players.length; i += 1) {
        const p = players[i];
        if (!p || typeof p !== 'object') {
            throw new DeterminizationScrubError(`determinization.players[${i}] must be an object`);
        }
        for (const zone of ALL_PLAYER_ZONES) {
            const v = p[zone];
            if (v !== undefined && !Array.isArray(v)) {
                throw new DeterminizationScrubError(
                    `determinization.players[${i}].${zone} must be an array of card-id strings`
                );
            }
        }
    }
}

function _deepCloneBlob(blob) {
    return JSON.parse(JSON.stringify(blob));
}

function _multisetEquals(a, b) {
    if (a.length !== b.length) {
        return false;
    }
    const counter = new Map();
    for (const id of a) {
        counter.set(id, (counter.get(id) || 0) + 1);
    }
    for (const id of b) {
        const c = counter.get(id);
        if (!c) {
            return false;
        }
        if (c === 1) {
            counter.delete(id);
        } else {
            counter.set(id, c - 1);
        }
    }
    return counter.size === 0;
}

function _setInstanceLocation(blob, ref, locationValue) {
    const node = _resolveRefValue(blob, ref);
    if (!node || node.__t__ !== 'Instance') {
        return;
    }
    if (!node.fields) {
        node.fields = {};
    }
    node.fields.location = locationValue;
}

function scrubBlob(blob, determinization) {
    _validateDeterminization(determinization);
    const out = _deepCloneBlob(blob);
    const players = _orderedPlayers(out);

    if (determinization.players.length !== players.length) {
        throw new DeterminizationScrubError(
            `determinization.players length ${determinization.players.length} does not match player count ${players.length}`
        );
    }

    for (let i = 0; i < players.length; i += 1) {
        const playerNode = players[i];
        const detPlayer = determinization.players[i];
        _scrubPlayerHidden(out, playerNode, detPlayer, i);
    }

    return out;
}

function _scrubPlayerHidden(blob, playerNode, detPlayer, playerIndex) {
    const handArr = _zoneArray(blob, playerNode, 'hand');
    const deckArr = _zoneArray(blob, playerNode, 'deck');
    if (!handArr || !deckArr) {
        throw new DeterminizationScrubError(
            `player[${playerIndex}] missing hand or deck zone in blob`
        );
    }

    const targetHand = Array.isArray(detPlayer.hand) ? detPlayer.hand.slice() : null;
    const targetDeck = Array.isArray(detPlayer.deck) ? detPlayer.deck.slice() : null;
    if (targetHand === null && targetDeck === null) {
        return;
    }

    const currentHandIds = handArr.items.map((ref) => _cardIdOf(blob, ref));
    const currentDeckIds = deckArr.items.map((ref) => _cardIdOf(blob, ref));
    if (currentHandIds.includes(null) || currentDeckIds.includes(null)) {
        throw new DeterminizationScrubError(
            `player[${playerIndex}] has a hand/deck card without a resolvable cardId`
        );
    }

    const desiredHand = targetHand !== null ? targetHand : currentHandIds.slice();
    const desiredDeck = targetDeck !== null ? targetDeck : currentDeckIds.slice();

    if (desiredHand.length !== handArr.items.length) {
        throw new DeterminizationScrubError(
            `player[${playerIndex}] hand size mismatch: want ${desiredHand.length}, blob has ${handArr.items.length}`
        );
    }
    if (desiredDeck.length !== deckArr.items.length) {
        throw new DeterminizationScrubError(
            `player[${playerIndex}] deck size mismatch: want ${desiredDeck.length}, blob has ${deckArr.items.length}`
        );
    }

    const poolIds = currentHandIds.concat(currentDeckIds);
    const wantIds = desiredHand.concat(desiredDeck);
    if (!_multisetEquals(poolIds, wantIds)) {
        throw new DeterminizationScrubError(
            `player[${playerIndex}] hidden-pool multiset mismatch: cannot install determinization sample without re-classing cards (not supported in v1)`
        );
    }

    const bag = new Map();
    for (const ref of handArr.items.concat(deckArr.items)) {
        const id = _cardIdOf(blob, ref);
        if (id === null) {
            continue;
        }
        if (!bag.has(id)) {
            bag.set(id, []);
        }
        bag.get(id).push(ref);
    }

    const newHand = [];
    for (const cardId of desiredHand) {
        const stack = bag.get(cardId);
        if (!stack || stack.length === 0) {
            throw new DeterminizationScrubError(
                `player[${playerIndex}] hand requires '${cardId}' but pool exhausted`
            );
        }
        const ref = stack.pop();
        newHand.push(ref);
        _setInstanceLocation(blob, ref, 'hand');
    }
    const newDeck = [];
    for (const cardId of desiredDeck) {
        const stack = bag.get(cardId);
        if (!stack || stack.length === 0) {
            throw new DeterminizationScrubError(
                `player[${playerIndex}] deck requires '${cardId}' but pool exhausted`
            );
        }
        const ref = stack.pop();
        newDeck.push(ref);
        _setInstanceLocation(blob, ref, 'deck');
    }

    handArr.items = newHand;
    deckArr.items = newDeck;
}

module.exports = {
    DeterminizationScrubError,
    HIDDEN_ZONES,
    ALL_PLAYER_ZONES,
    extractObservedFacts,
    scrubBlob
};
