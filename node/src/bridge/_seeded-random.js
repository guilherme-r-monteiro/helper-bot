'use strict';

const crypto = require('node:crypto');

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

function _hex(byte) {
    return byte.toString(16).padStart(2, '0');
}

function _seededRandomUUID() {
    const bytes = new Uint8Array(16);
    for (let i = 0; i < 16; i += 1) {
        bytes[i] = Math.floor(Math.random() * 256) & 0xff;
    }
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const h = Array.from(bytes, _hex);
    return `${h.slice(0, 4).join('')}-${h.slice(4, 6).join('')}-${h.slice(6, 8).join('')}-${h
        .slice(8, 10)
        .join('')}-${h.slice(10, 16).join('')}`;
}

let _uuidPatched = false;

function patchRandomUUID() {
    if (_uuidPatched) {
        return;
    }
    crypto.randomUUID = _seededRandomUUID;
    if (typeof globalThis.crypto === 'object' && globalThis.crypto !== null) {
        globalThis.crypto.randomUUID = _seededRandomUUID;
    }
    _uuidPatched = true;
}

patchRandomUUID();

module.exports = {
    mulberry32,
    patchGlobalMathRandom,
    patchRandomUUID
};
