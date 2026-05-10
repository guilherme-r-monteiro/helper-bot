'use strict';

const COMMANDS = Object.freeze({
    START_GAME: 'start_game',
    APPLY_ACTION: 'apply_action',
    CLOSE_GAME: 'close_game',
    SNAPSHOT: 'snapshot',
    RESTORE: 'restore',
    SCRUB_SNAPSHOT: 'scrub_snapshot',
    RELEASE_SNAPSHOT: 'release_snapshot'
});

const EVENTS = Object.freeze({
    GAME_STARTED: 'game_started',
    STATE: 'state',
    SNAPSHOT_TAKEN: 'snapshot_taken',
    GAME_RESTORED: 'game_restored',
    SNAPSHOT_SCRUBBED: 'snapshot_scrubbed',
    SNAPSHOT_RELEASED: 'snapshot_released',
    ERROR: 'error'
});

function isStartGameCommand(frame) {
    return (
        frame &&
        frame.command === COMMANDS.START_GAME &&
        typeof frame.game_id === 'string' &&
        Array.isArray(frame.deck_a) &&
        Array.isArray(frame.deck_b) &&
        Number.isInteger(frame.seed)
    );
}

function isApplyActionCommand(frame) {
    return (
        frame &&
        frame.command === COMMANDS.APPLY_ACTION &&
        typeof frame.game_id === 'string' &&
        frame.action !== null &&
        typeof frame.action === 'object'
    );
}

function isCloseGameCommand(frame) {
    return frame && frame.command === COMMANDS.CLOSE_GAME && typeof frame.game_id === 'string';
}

function isSnapshotCommand(frame) {
    return frame && frame.command === COMMANDS.SNAPSHOT && typeof frame.game_id === 'string';
}

function isRestoreCommand(frame) {
    return (
        frame &&
        frame.command === COMMANDS.RESTORE &&
        frame.blob !== null &&
        typeof frame.blob === 'object'
    );
}

function isScrubSnapshotCommand(frame) {
    return (
        frame &&
        frame.command === COMMANDS.SCRUB_SNAPSHOT &&
        frame.blob !== null &&
        typeof frame.blob === 'object' &&
        frame.determinization !== null &&
        typeof frame.determinization === 'object' &&
        Array.isArray(frame.determinization.players)
    );
}

function isReleaseSnapshotCommand(frame) {
    return (
        frame && frame.command === COMMANDS.RELEASE_SNAPSHOT && typeof frame.handle_id === 'string'
    );
}

function isGameStartedEvent(frame) {
    return frame && frame.event === EVENTS.GAME_STARTED && typeof frame.game_id === 'string';
}

function isStateEvent(frame) {
    return (
        frame &&
        frame.event === EVENTS.STATE &&
        typeof frame.game_id === 'string' &&
        frame.state !== null &&
        typeof frame.state === 'object' &&
        Array.isArray(frame.legal_actions)
    );
}

function isErrorEvent(frame) {
    return (
        frame &&
        frame.event === EVENTS.ERROR &&
        typeof frame.code === 'string' &&
        typeof frame.message === 'string'
    );
}

module.exports = {
    COMMANDS,
    EVENTS,
    isStartGameCommand,
    isApplyActionCommand,
    isCloseGameCommand,
    isSnapshotCommand,
    isRestoreCommand,
    isScrubSnapshotCommand,
    isReleaseSnapshotCommand,
    isGameStartedEvent,
    isStateEvent,
    isErrorEvent
};
