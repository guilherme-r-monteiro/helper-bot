'use strict';

const { mulberry32 } = require('../../../src/bridge/_seeded-random.js');

function pickRandom(legalActions, rng) {
    if (!Array.isArray(legalActions) || legalActions.length === 0) {
        throw new Error('pickRandom requires a non-empty legalActions array');
    }
    const index = Math.floor(rng() * legalActions.length);
    return legalActions[Math.min(index, legalActions.length - 1)];
}

module.exports = {
    pickRandom,
    mulberry32
};
