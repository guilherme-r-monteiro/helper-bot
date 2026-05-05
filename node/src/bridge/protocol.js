'use strict';

const PROTOCOL_VERSION = 1;
const MAX_FRAME_BYTES = 10 * 1024 * 1024;
const TRUNCATE_AT = 200;

class BadFrameError extends Error {
    constructor(reason, line) {
        const display = truncate(line);
        super(`${reason}: ${display}`);
        this.name = 'BadFrameError';
        this.reason = reason;
        this.line = display;
    }
}

function truncate(value) {
    const text = typeof value === 'string' ? value : String(value);
    return text.length <= TRUNCATE_AT ? text : `${text.slice(0, TRUNCATE_AT)}…`;
}

function parseFrame(line) {
    if (typeof line !== 'string') {
        throw new BadFrameError('frame is not a string', String(line));
    }
    if (Buffer.byteLength(line, 'utf8') > MAX_FRAME_BYTES) {
        throw new BadFrameError('frame exceeds maximum size', line);
    }
    let parsed;
    try {
        parsed = JSON.parse(line);
    } catch (err) {
        throw new BadFrameError(`invalid JSON (${err.message})`, line);
    }
    if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new BadFrameError('frame is not a JSON object', line);
    }
    if (!Object.prototype.hasOwnProperty.call(parsed, 'protocol_version')) {
        throw new BadFrameError('frame missing protocol_version', line);
    }
    if (parsed.protocol_version !== PROTOCOL_VERSION) {
        throw new BadFrameError(
            `protocol_version mismatch (expected ${PROTOCOL_VERSION}, got ${parsed.protocol_version})`,
            line
        );
    }
    return parsed;
}

function emitFrame(obj) {
    if (obj === null || typeof obj !== 'object' || Array.isArray(obj)) {
        throw new BadFrameError('frame is not a JSON object', JSON.stringify(obj));
    }
    const enriched = { protocol_version: PROTOCOL_VERSION, ...obj };
    if (enriched.protocol_version !== PROTOCOL_VERSION) {
        throw new BadFrameError(
            `protocol_version mismatch (expected ${PROTOCOL_VERSION}, got ${enriched.protocol_version})`,
            JSON.stringify(obj)
        );
    }
    const line = JSON.stringify(enriched);
    if (Buffer.byteLength(line, 'utf8') > MAX_FRAME_BYTES) {
        throw new BadFrameError('emitted frame exceeds maximum size', line);
    }
    return `${line}\n`;
}

module.exports = {
    PROTOCOL_VERSION,
    MAX_FRAME_BYTES,
    BadFrameError,
    parseFrame,
    emitFrame
};
