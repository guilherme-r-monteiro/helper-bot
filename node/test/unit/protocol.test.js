'use strict';

const {
    PROTOCOL_VERSION,
    MAX_FRAME_BYTES,
    BadFrameError,
    parseFrame,
    emitFrame
} = require('../../src/bridge/protocol.js');
const {
    COMMANDS,
    EVENTS,
    isStartGameCommand,
    isGameStartedEvent,
    isStateEvent,
    isErrorEvent,
    isApplyActionCommand,
    isCloseGameCommand
} = require('../../src/bridge/messages.js');

describe('protocol constants', () => {
    it('declares PROTOCOL_VERSION = 1 as the canonical version', () => {
        expect(PROTOCOL_VERSION).toBe(1);
    });

    it('declares a 10 MB sanity bound on frame size', () => {
        expect(MAX_FRAME_BYTES).toBe(10 * 1024 * 1024);
    });
});

describe('emitFrame', () => {
    it('returns a single newline-terminated JSON line with protocol_version stamped in', () => {
        const out = emitFrame({ command: COMMANDS.START_GAME, game_id: 'g1', seed: 7 });
        expect(out.endsWith('\n')).toBe(true);
        const parsed = JSON.parse(out);
        expect(parsed.protocol_version).toBe(PROTOCOL_VERSION);
        expect(parsed.command).toBe('start_game');
        expect(parsed.game_id).toBe('g1');
        expect(parsed.seed).toBe(7);
    });

    it('rejects non-object payloads', () => {
        expect(() => emitFrame(null)).toThrow(BadFrameError);
        expect(() => emitFrame(42)).toThrow(BadFrameError);
        expect(() => emitFrame([1, 2])).toThrow(BadFrameError);
    });

    it('rejects payloads that override protocol_version with the wrong number', () => {
        expect(() => emitFrame({ protocol_version: 999, command: 'x' })).toThrow(BadFrameError);
    });

    it('rejects frames larger than MAX_FRAME_BYTES', () => {
        const huge = 'a'.repeat(MAX_FRAME_BYTES + 1);
        expect(() => emitFrame({ blob: huge })).toThrow(BadFrameError);
    });
});

describe('parseFrame', () => {
    it('parses a well-formed frame back to its object', () => {
        const obj = { command: COMMANDS.APPLY_ACTION, game_id: 'g2', action: { kind: 'pass' } };
        const round = parseFrame(emitFrame(obj));
        expect(round).toEqual({ ...obj, protocol_version: PROTOCOL_VERSION });
    });

    it('throws BadFrameError on non-JSON input', () => {
        expect(() => parseFrame('not json {')).toThrow(BadFrameError);
    });

    it('throws BadFrameError when protocol_version is missing', () => {
        expect(() => parseFrame(JSON.stringify({ command: 'x' }))).toThrow(BadFrameError);
    });

    it('throws BadFrameError when protocol_version mismatches', () => {
        expect(() => parseFrame(JSON.stringify({ protocol_version: 999, command: 'x' }))).toThrow(
            BadFrameError
        );
    });

    it('throws BadFrameError when the line is not a JSON object', () => {
        expect(() => parseFrame(JSON.stringify([1, 2, 3]))).toThrow(BadFrameError);
        expect(() => parseFrame(JSON.stringify(42))).toThrow(BadFrameError);
        expect(() => parseFrame(JSON.stringify(null))).toThrow(BadFrameError);
    });

    it('truncates the offending line to 200 characters in the error message', () => {
        const huge = 'x'.repeat(500);
        try {
            parseFrame(huge);
            throw new Error('should have thrown');
        } catch (err) {
            expect(err).toBeInstanceOf(BadFrameError);
            expect(err.message.length).toBeLessThan(huge.length);
            expect(err.line.length).toBeLessThanOrEqual(201);
        }
    });

    it('rejects non-string inputs', () => {
        expect(() => parseFrame(42)).toThrow(BadFrameError);
        expect(() => parseFrame(null)).toThrow(BadFrameError);
    });
});

describe('round-trip property for every declared message shape', () => {
    const cases = [
        {
            name: 'start_game',
            shape: {
                command: COMMANDS.START_GAME,
                game_id: 'g-1',
                deck_a: ['card-a-1', 'card-a-2'],
                deck_b: ['card-b-1'],
                seed: 42
            },
            predicate: isStartGameCommand
        },
        {
            name: 'apply_action',
            shape: {
                command: COMMANDS.APPLY_ACTION,
                game_id: 'g-1',
                action: { kind: 'cardClicked', payload: { uuid: 'abc' } }
            },
            predicate: isApplyActionCommand
        },
        {
            name: 'close_game',
            shape: { command: COMMANDS.CLOSE_GAME, game_id: 'g-1' },
            predicate: isCloseGameCommand
        },
        {
            name: 'game_started',
            shape: { event: EVENTS.GAME_STARTED, game_id: 'g-1' },
            predicate: isGameStartedEvent
        },
        {
            name: 'state',
            shape: {
                event: EVENTS.STATE,
                game_id: 'g-1',
                state: { phase: 'main', turn: 3 },
                legal_actions: [{ kind: 'pass' }]
            },
            predicate: isStateEvent
        },
        {
            name: 'error',
            shape: { event: EVENTS.ERROR, code: 'illegal_action', message: 'no such card' },
            predicate: isErrorEvent
        }
    ];

    it.each(cases)('round-trips $name with protocol_version stamped', ({ shape, predicate }) => {
        const round = parseFrame(emitFrame(shape));
        expect(round).toEqual({ ...shape, protocol_version: PROTOCOL_VERSION });
        expect(predicate(round)).toBe(true);
    });
});
