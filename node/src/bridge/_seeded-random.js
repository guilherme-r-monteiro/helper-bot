'use strict';

function mulberry32(seed) {
    let state = seed >>> 0;
    return function rng() {
        state = (state + 0x6d2b79f5) >>> 0;
        let t = state;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

function patchGlobalMathRandom(seed) {
    const rng = mulberry32(seed);
    const previous = Math.random;
    Math.random = rng;
    return function restore() {
        Math.random = previous;
    };
}

module.exports = {
    mulberry32,
    patchGlobalMathRandom
};
