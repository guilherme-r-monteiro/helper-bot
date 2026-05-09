'use strict';

const SCHEMA_VERSION = 1;
const MODE_REPLAY = 'replay';
const MODE_BLOB = 'blob';

class SnapshotError extends Error {
    constructor(reason) {
        super(reason);
        this.name = 'SnapshotError';
    }
}

function buildSnapshot(record) {
    if (!record || typeof record !== 'object') {
        throw new SnapshotError('record is required');
    }
    const { seed, gameId, deckA, deckB, actions } = record;
    if (!Number.isInteger(seed)) {
        throw new SnapshotError('record.seed must be an integer');
    }
    if (typeof gameId !== 'string' || gameId.length === 0) {
        throw new SnapshotError('record.gameId must be a non-empty string');
    }
    if (!Array.isArray(deckA) || !Array.isArray(deckB)) {
        throw new SnapshotError('record.deckA and record.deckB must be arrays');
    }
    if (!Array.isArray(actions)) {
        throw new SnapshotError('record.actions must be an array');
    }
    return {
        mode: MODE_REPLAY,
        schema: SCHEMA_VERSION,
        seed,
        sourceGameId: gameId,
        deckA: deckA.slice(),
        deckB: deckB.slice(),
        actions: actions.map(_freezeAction)
    };
}

function parseSnapshot(blob) {
    if (!blob || typeof blob !== 'object') {
        throw new SnapshotError('snapshot blob must be an object');
    }
    if (blob.schema !== SCHEMA_VERSION) {
        throw new SnapshotError(
            `snapshot schema mismatch (expected ${SCHEMA_VERSION}, got ${blob.schema})`
        );
    }
    if (!Number.isInteger(blob.seed)) {
        throw new SnapshotError('snapshot.seed must be an integer');
    }
    if (!Array.isArray(blob.deckA) || !Array.isArray(blob.deckB)) {
        throw new SnapshotError('snapshot.deckA / snapshot.deckB must be arrays');
    }
    if (!Array.isArray(blob.actions)) {
        throw new SnapshotError('snapshot.actions must be an array');
    }
    return {
        mode: blob.mode === MODE_BLOB ? MODE_BLOB : MODE_REPLAY,
        seed: blob.seed,
        sourceGameId: typeof blob.sourceGameId === 'string' ? blob.sourceGameId : null,
        deckA: blob.deckA.slice(),
        deckB: blob.deckB.slice(),
        actions: blob.actions.map(_freezeAction)
    };
}

function detectMode(blob) {
    if (!blob || typeof blob !== 'object') {
        return MODE_REPLAY;
    }
    return blob.mode === MODE_BLOB ? MODE_BLOB : MODE_REPLAY;
}

function _freezeAction(action) {
    if (!action || typeof action !== 'object') {
        throw new SnapshotError('action entries must be objects');
    }
    return JSON.parse(JSON.stringify(action));
}

module.exports = {
    SCHEMA_VERSION,
    MODE_REPLAY,
    MODE_BLOB,
    SnapshotError,
    buildSnapshot,
    parseSnapshot,
    detectMode
};
