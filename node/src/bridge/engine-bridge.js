#!/usr/bin/env node
'use strict';

const readline = require('readline');

const { parseFrame, emitFrame, BadFrameError } = require('./protocol.js');
const {
    COMMANDS,
    EVENTS,
    isStartGameCommand,
    isApplyActionCommand,
    isCloseGameCommand,
    isSnapshotCommand,
    isRestoreCommand,
    isScrubSnapshotCommand,
    isReleaseSnapshotCommand
} = require('./messages.js');
const { InProcessEngine } = require('./in-process-engine.js');
const { loadCardsByCode, archonDeckFromCardIds } = require('./_card-data.js');
const { scrubBlob, DeterminizationScrubError } = require('./blob-determinization.js');

const ERROR_CODES = Object.freeze({
    BAD_FRAME: 'bad-frame',
    UNKNOWN_COMMAND: 'unknown-command',
    UNKNOWN_GAME: 'unknown-game',
    ILLEGAL_ACTION: 'illegal-action',
    START_FAILED: 'start-failed',
    INTERNAL: 'internal-error'
});

function writeFrame(frame) {
    process.stdout.write(emitFrame(frame));
}

function emitError(code, message, extra = {}) {
    writeFrame({ event: EVENTS.ERROR, code, message, ...extra });
}

function logToStderr(message) {
    process.stderr.write(`${message}\n`);
}

function handleStartGame(engine, cardData, frame) {
    if (!isStartGameCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid start_game frame', { game_id: frame.game_id });
        return;
    }
    try {
        const deckA = archonDeckFromCardIds(cardData, frame.deck_a, `${frame.game_id}-deck-a`);
        const deckB = archonDeckFromCardIds(cardData, frame.deck_b, `${frame.game_id}-deck-b`);
        const result = engine.startGame({
            deckA,
            deckB,
            seed: frame.seed,
            gameId: frame.game_id,
            deckACardIds: frame.deck_a,
            deckBCardIds: frame.deck_b
        });
        writeFrame({
            event: EVENTS.GAME_STARTED,
            game_id: result.gameId,
            state: result.initialState,
            legal_actions: result.legalActions
        });
    } catch (err) {
        emitError(ERROR_CODES.START_FAILED, err.message || String(err), {
            game_id: frame.game_id
        });
    }
}

function handleSnapshot(engine, frame) {
    if (!isSnapshotCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid snapshot frame', { game_id: frame.game_id });
        return;
    }
    if (!engine.hasGame(frame.game_id)) {
        emitError(ERROR_CODES.UNKNOWN_GAME, `unknown game_id: ${frame.game_id}`, {
            game_id: frame.game_id
        });
        return;
    }
    try {
        const mode = typeof frame.mode === 'string' ? frame.mode : undefined;
        const blob = engine.snapshot(frame.game_id, mode ? { mode } : undefined);
        writeFrame({
            event: EVENTS.SNAPSHOT_TAKEN,
            game_id: frame.game_id,
            blob
        });
    } catch (err) {
        emitError(ERROR_CODES.INTERNAL, err.message || String(err), { game_id: frame.game_id });
    }
}

function handleReleaseSnapshot(engine, frame) {
    if (!isReleaseSnapshotCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid release_snapshot frame', {
            game_id: frame.game_id
        });
        return;
    }
    const released = engine.releaseSnapshot(frame.handle_id);
    writeFrame({
        event: EVENTS.SNAPSHOT_RELEASED,
        handle_id: frame.handle_id,
        released
    });
}

function handleRestore(engine, frame) {
    if (!isRestoreCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid restore frame', { game_id: frame.game_id });
        return;
    }
    try {
        const result = engine.restore(frame.blob, frame.game_id);
        writeFrame({
            event: EVENTS.GAME_RESTORED,
            game_id: result.gameId,
            state: result.initialState,
            legal_actions: result.legalActions,
            terminal: result.terminal,
            replayed_actions: result.replayedActions
        });
    } catch (err) {
        emitError(ERROR_CODES.START_FAILED, err.message || String(err), {
            game_id: frame.game_id
        });
    }
}

function handleApplyAction(engine, frame) {
    if (!isApplyActionCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid apply_action frame', {
            game_id: frame.game_id
        });
        return;
    }
    if (!engine.hasGame(frame.game_id)) {
        emitError(ERROR_CODES.UNKNOWN_GAME, `unknown game_id: ${frame.game_id}`, {
            game_id: frame.game_id
        });
        return;
    }
    try {
        const result = engine.applyAction(frame.game_id, frame.action);
        writeFrame({
            event: EVENTS.STATE,
            game_id: frame.game_id,
            state: result.state,
            legal_actions: result.legalActions,
            terminal: result.terminal
        });
    } catch (err) {
        emitError(ERROR_CODES.ILLEGAL_ACTION, err.message || String(err), {
            game_id: frame.game_id
        });
    }
}

function handleScrubSnapshot(engine, frame) {
    if (!isScrubSnapshotCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid scrub_snapshot frame', {
            game_id: frame.game_id
        });
        return;
    }
    try {
        const incomingIsRef = frame.blob && frame.blob.mode === 'ref';
        let sourceBlob = frame.blob;
        if (incomingIsRef) {
            const resolved = engine.resolveSnapshotRef(frame.blob);
            if (resolved === null) {
                emitError(
                    ERROR_CODES.BAD_FRAME,
                    `unknown snapshot handle_id: ${frame.blob.handle_id}`,
                    { game_id: frame.game_id || null }
                );
                return;
            }
            sourceBlob = resolved;
        }
        const scrubbed = scrubBlob(sourceBlob, frame.determinization);
        const outgoing = incomingIsRef ? engine.cacheBlobAsRef(scrubbed) : scrubbed;
        writeFrame({
            event: EVENTS.SNAPSHOT_SCRUBBED,
            game_id: frame.game_id || null,
            blob: outgoing
        });
    } catch (err) {
        const code =
            err instanceof DeterminizationScrubError ? ERROR_CODES.BAD_FRAME : ERROR_CODES.INTERNAL;
        emitError(code, err.message || String(err), { game_id: frame.game_id || null });
    }
}

function handleCloseGame(engine, frame) {
    if (!isCloseGameCommand(frame)) {
        emitError(ERROR_CODES.BAD_FRAME, 'invalid close_game frame', { game_id: frame.game_id });
        return;
    }
    const closed = engine.closeGame(frame.game_id);
    logToStderr(`closed game_id=${frame.game_id} (had_game=${closed})`);
}

function dispatch(engine, cardData, line) {
    if (line.length === 0) {
        return;
    }
    let frame;
    try {
        frame = parseFrame(line);
    } catch (err) {
        if (err instanceof BadFrameError) {
            emitError(ERROR_CODES.BAD_FRAME, err.message);
            return;
        }
        throw err;
    }

    switch (frame.command) {
        case COMMANDS.START_GAME:
            handleStartGame(engine, cardData, frame);
            break;
        case COMMANDS.APPLY_ACTION:
            handleApplyAction(engine, frame);
            break;
        case COMMANDS.CLOSE_GAME:
            handleCloseGame(engine, frame);
            break;
        case COMMANDS.SNAPSHOT:
            handleSnapshot(engine, frame);
            break;
        case COMMANDS.RESTORE:
            handleRestore(engine, frame);
            break;
        case COMMANDS.SCRUB_SNAPSHOT:
            handleScrubSnapshot(engine, frame);
            break;
        case COMMANDS.RELEASE_SNAPSHOT:
            handleReleaseSnapshot(engine, frame);
            break;
        default:
            emitError(ERROR_CODES.UNKNOWN_COMMAND, `unknown command: ${String(frame.command)}`, {
                game_id: frame.game_id
            });
    }
}

function main() {
    let cardData;
    try {
        cardData = loadCardsByCode();
    } catch (err) {
        emitError(ERROR_CODES.INTERNAL, `failed to load card data: ${err.message}`);
        process.exit(2);
    }

    const engine = new InProcessEngine(cardData);

    process.on('uncaughtException', (err) => {
        emitError(ERROR_CODES.INTERNAL, `uncaught exception: ${err.message}`);
        logToStderr(err.stack || String(err));
        process.exit(2);
    });

    process.on('unhandledRejection', (reason) => {
        const message = reason instanceof Error ? reason.message : String(reason);
        emitError(ERROR_CODES.INTERNAL, `unhandled rejection: ${message}`);
        if (reason instanceof Error && reason.stack) {
            logToStderr(reason.stack);
        }
        process.exit(2);
    });

    const rl = readline.createInterface({
        input: process.stdin,
        crlfDelay: Infinity
    });

    rl.on('line', (line) => {
        try {
            dispatch(engine, cardData, line);
        } catch (err) {
            emitError(ERROR_CODES.INTERNAL, err.message || String(err));
            logToStderr(err.stack || String(err));
            process.exit(2);
        }
    });

    rl.on('close', () => {
        process.exit(0);
    });
}

if (require.main === module) {
    main();
}

module.exports = {
    ERROR_CODES,
    dispatch,
    main
};
