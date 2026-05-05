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

module.exports = {
    PACKS_DIR,
    loadCardsByCode,
    buildMinimalDeck
};
