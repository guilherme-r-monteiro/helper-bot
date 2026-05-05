'use strict';

const fs = require('fs');
const path = require('path');

const PACKS_DIR = path.resolve(
    __dirname,
    '..',
    '..',
    '..',
    'keyteki',
    'keyteki-json-data',
    'packs'
);

const MAVERICK_HOUSES = new Set(['redemption']);

const FILLER_BY_HOUSE = {
    brobnar: 'anger',
    dis: 'hand-of-dis',
    ekwidon: 'corner-the-market',
    geistoid: 'echofly',
    logos: 'foggify',
    mars: 'ammonia-clouds',
    redemption: 'redeemer-amara',
    sanctum: 'champion-anaphiel',
    shadows: 'macis-asp',
    unfathomable: 'hookmaster',
    untamed: 'ancient-bear',
    staralliance: 'explo-rover',
    saurian: 'tricerian-legionary',
    skyborn: 'prop-dusting'
};

function loadCardsByCode(packsDir = PACKS_DIR) {
    if (!fs.existsSync(packsDir)) {
        throw new Error(`packs directory not found: ${packsDir}`);
    }

    const files = fs
        .readdirSync(packsDir)
        .filter((file) => file.endsWith('.json'))
        .sort();

    const cardsByCode = {};

    for (const file of files) {
        const fullPath = path.join(packsDir, file);
        const raw = fs.readFileSync(fullPath, 'utf8');
        const pack = JSON.parse(raw);

        if (!pack || !Array.isArray(pack.cards)) {
            throw new Error(`pack ${file} has no cards array`);
        }

        for (const card of pack.cards) {
            if (!card || typeof card.id !== 'string') {
                continue;
            }
            if (MAVERICK_HOUSES.has(card.house) && card.id in cardsByCode) {
                continue;
            }
            cardsByCode[card.id] = card;
        }
    }

    if (Object.keys(cardsByCode).length === 0) {
        throw new Error(`no cards loaded from ${packsDir}`);
    }

    return cardsByCode;
}

function archonDeckFromCardIds(cardsByCode, cardIds, name) {
    if (!Array.isArray(cardIds) || cardIds.length === 0) {
        throw new Error('cardIds must be a non-empty array of card-id strings');
    }

    const cardCounts = {};
    const housesSeen = [];

    for (const id of cardIds) {
        if (typeof id !== 'string') {
            throw new Error(`card id must be a string, got ${typeof id}`);
        }
        const card = cardsByCode[id];
        if (!card) {
            throw new Error(`unknown card id: ${id}`);
        }
        const houseKey = String(card.house || '').toLowerCase();
        if (houseKey && !housesSeen.includes(houseKey)) {
            housesSeen.push(houseKey);
        }

        if (cardCounts[id]) {
            cardCounts[id].count += 1;
        } else {
            cardCounts[id] = {
                id,
                count: 1,
                card: { ...card }
            };
        }
    }

    if (housesSeen.length > 3) {
        throw new Error(`deck contains more than 3 houses: ${housesSeen.join(', ')}`);
    }

    return {
        houses: housesSeen.slice(0, 3),
        cards: Object.values(cardCounts),
        name: name || 'archon-deck'
    };
}

function buildMinimalDeck(cardsByCode, { houses, name }) {
    if (!Array.isArray(houses) || houses.length !== 3) {
        throw new Error('exactly three houses required');
    }

    const cardCounts = {};
    for (const house of houses) {
        const fillerId = FILLER_BY_HOUSE[house];
        if (!fillerId) {
            throw new Error(`no filler card known for house ${house}`);
        }
        const fillerCard = cardsByCode[fillerId];
        if (!fillerCard) {
            throw new Error(`filler card ${fillerId} not present in cardsByCode`);
        }
        cardCounts[fillerId] = {
            id: fillerId,
            count: 12,
            card: { ...fillerCard }
        };
    }

    return {
        houses: [...houses],
        cards: Object.values(cardCounts),
        name
    };
}

function buildMinimalDeckIds(houses) {
    if (!Array.isArray(houses) || houses.length !== 3) {
        throw new Error('exactly three houses required');
    }
    const ids = [];
    for (const house of houses) {
        const fillerId = FILLER_BY_HOUSE[house];
        if (!fillerId) {
            throw new Error(`no filler card known for house ${house}`);
        }
        for (let i = 0; i < 12; i += 1) {
            ids.push(fillerId);
        }
    }
    return ids;
}

module.exports = {
    PACKS_DIR,
    loadCardsByCode,
    buildMinimalDeck,
    buildMinimalDeckIds,
    archonDeckFromCardIds
};
