'use strict';

const path = require('path');
const { spawn } = require('child_process');

const { buildMinimalDeckIds } = require('../../src/bridge/_card-data.js');
const { PROTOCOL_VERSION } = require('../../src/bridge/protocol.js');

const BRIDGE_PATH = path.resolve(__dirname, '..', '..', 'src', 'bridge', 'engine-bridge.js');
const HOUSES_A = ['brobnar', 'logos', 'untamed'];
const HOUSES_B = ['mars', 'sanctum', 'shadows'];
const SEED = 1234;

class BridgeProcess {
    constructor() {
        this.proc = spawn(process.execPath, [BRIDGE_PATH], {
            stdio: ['pipe', 'pipe', 'pipe']
        });
        this._stdoutBuffer = '';
        this._stderrBuffer = '';
        this._frames = [];
        this._pendingResolvers = [];
        this._exitInfo = null;
        this._exitWaiters = [];

        this.proc.stdout.setEncoding('utf8');
        this.proc.stderr.setEncoding('utf8');

        this.proc.stdout.on('data', (chunk) => {
            this._stdoutBuffer += chunk;
            let newlineIndex = this._stdoutBuffer.indexOf('\n');
            while (newlineIndex !== -1) {
                const line = this._stdoutBuffer.slice(0, newlineIndex);
                this._stdoutBuffer = this._stdoutBuffer.slice(newlineIndex + 1);
                if (line.length > 0) {
                    let parsed;
                    try {
                        parsed = JSON.parse(line);
                    } catch (err) {
                        parsed = { __unparsable: line, error: err.message };
                    }
                    this._frames.push(parsed);
                    while (this._pendingResolvers.length > 0) {
                        const next = this._pendingResolvers.shift();
                        if (next.predicate(parsed)) {
                            next.resolve(parsed);
                        } else {
                            this._pendingResolvers.unshift(next);
                            break;
                        }
                    }
                }
                newlineIndex = this._stdoutBuffer.indexOf('\n');
            }
        });

        this.proc.stderr.on('data', (chunk) => {
            this._stderrBuffer += chunk;
        });

        this.proc.on('exit', (code, signal) => {
            this._exitInfo = { code, signal };
            for (const waiter of this._exitWaiters) {
                waiter({ code, signal });
            }
            this._exitWaiters = [];
            for (const pending of this._pendingResolvers) {
                pending.reject(
                    new Error(`bridge exited (code=${code}, signal=${signal}) before frame matched`)
                );
            }
            this._pendingResolvers = [];
        });
    }

    send(frame) {
        const enriched = { protocol_version: PROTOCOL_VERSION, ...frame };
        this.proc.stdin.write(`${JSON.stringify(enriched)}\n`);
    }

    awaitFrame(predicate, { timeoutMs = 5000 } = {}) {
        for (let i = 0; i < this._frames.length; i++) {
            if (predicate(this._frames[i])) {
                return Promise.resolve(this._frames[i]);
            }
        }
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
                const idx = this._pendingResolvers.findIndex((p) => p.resolve === wrappedResolve);
                if (idx !== -1) {
                    this._pendingResolvers.splice(idx, 1);
                }
                reject(
                    new Error(
                        `timed out after ${timeoutMs}ms; frames so far: ${JSON.stringify(
                            this._frames
                        )}`
                    )
                );
            }, timeoutMs);

            const wrappedResolve = (frame) => {
                clearTimeout(timer);
                resolve(frame);
            };
            const wrappedReject = (err) => {
                clearTimeout(timer);
                reject(err);
            };
            this._pendingResolvers.push({
                predicate,
                resolve: wrappedResolve,
                reject: wrappedReject
            });
        });
    }

    awaitExit({ timeoutMs = 5000 } = {}) {
        if (this._exitInfo) {
            return Promise.resolve(this._exitInfo);
        }
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
                reject(new Error(`bridge did not exit within ${timeoutMs}ms`));
            }, timeoutMs);
            this._exitWaiters.push((info) => {
                clearTimeout(timer);
                resolve(info);
            });
        });
    }

    closeStdin() {
        this.proc.stdin.end();
    }

    kill() {
        if (this._exitInfo) {
            return;
        }
        this.proc.kill('SIGKILL');
    }

    get stderr() {
        return this._stderrBuffer;
    }

    get frames() {
        return this._frames.slice();
    }
}

let deckA;
let deckB;

beforeAll(() => {
    deckA = buildMinimalDeckIds(HOUSES_A);
    deckB = buildMinimalDeckIds(HOUSES_B);
});

describe('engine-bridge stdio loop', () => {
    let bridge;

    afterEach(async () => {
        if (bridge) {
            try {
                bridge.closeStdin();
                await bridge.awaitExit({ timeoutMs: 3000 });
            } catch (_e) {
                bridge.kill();
            }
            bridge = null;
        }
    });

    it('responds to start_game with a game_started event carrying state and legal_actions', async () => {
        bridge = new BridgeProcess();
        bridge.send({
            command: 'start_game',
            game_id: 'game-1',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });

        const event = await bridge.awaitFrame((f) => f.event === 'game_started');
        expect(event.game_id).toBe('game-1');
        expect(event.state).toBeDefined();
        expect(event.state.players).toHaveLength(2);
        expect(Array.isArray(event.legal_actions)).toBe(true);
        expect(event.legal_actions.length).toBeGreaterThan(0);
    });

    it('emits an error event with code "illegal-action" for an unknown action kind', async () => {
        bridge = new BridgeProcess();
        bridge.send({
            command: 'start_game',
            game_id: 'game-2',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });
        await bridge.awaitFrame((f) => f.event === 'game_started');

        bridge.send({
            command: 'apply_action',
            game_id: 'game-2',
            action: { kind: 'fly', player: 'player1' }
        });

        const error = await bridge.awaitFrame((f) => f.event === 'error');
        expect(error.code).toBe('illegal-action');
        expect(error.game_id).toBe('game-2');
    });

    it('emits "unknown-game" error when applying to a closed game', async () => {
        bridge = new BridgeProcess();
        bridge.send({
            command: 'apply_action',
            game_id: 'never-started',
            action: { kind: 'menu_button', player: 'player1' }
        });

        const error = await bridge.awaitFrame((f) => f.event === 'error');
        expect(error.code).toBe('unknown-game');
        expect(error.game_id).toBe('never-started');
    });

    it('emits "bad-frame" error and continues accepting commands after a malformed line', async () => {
        bridge = new BridgeProcess();
        bridge.proc.stdin.write('{not json\n');

        const error = await bridge.awaitFrame((f) => f.event === 'error');
        expect(error.code).toBe('bad-frame');

        bridge.send({
            command: 'start_game',
            game_id: 'after-bad',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });
        const started = await bridge.awaitFrame((f) => f.event === 'game_started');
        expect(started.game_id).toBe('after-bad');
    });

    it('drives apply_action through to a state event after game_started', async () => {
        bridge = new BridgeProcess();
        bridge.send({
            command: 'start_game',
            game_id: 'game-3',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });
        const started = await bridge.awaitFrame((f) => f.event === 'game_started');

        const startBtn = started.legal_actions.find(
            (a) => a.kind === 'menu_button' && a.text === 'Start the Game'
        );
        expect(startBtn).toBeDefined();

        bridge.send({
            command: 'apply_action',
            game_id: 'game-3',
            action: startBtn
        });

        const stateEvent = await bridge.awaitFrame(
            (f) => f.event === 'state' && f.game_id === 'game-3'
        );
        expect(stateEvent.state).toBeDefined();
        expect(stateEvent.terminal).toBeNull();
        expect(Array.isArray(stateEvent.legal_actions)).toBe(true);
    });

    it('logs to stderr and continues accepting commands after close_game', async () => {
        bridge = new BridgeProcess();
        bridge.send({
            command: 'start_game',
            game_id: 'game-4',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });
        await bridge.awaitFrame((f) => f.event === 'game_started');

        bridge.send({ command: 'close_game', game_id: 'game-4' });

        await new Promise((resolve) => setTimeout(resolve, 100));

        bridge.send({
            command: 'start_game',
            game_id: 'game-5',
            deck_a: deckA,
            deck_b: deckB,
            seed: SEED
        });
        const started = await bridge.awaitFrame(
            (f) => f.event === 'game_started' && f.game_id === 'game-5'
        );
        expect(started.game_id).toBe('game-5');
        expect(bridge.stderr).toMatch(/closed game_id=game-4/);
    });

    it('exits with code 0 on stdin EOF', async () => {
        bridge = new BridgeProcess();
        bridge.closeStdin();
        const exit = await bridge.awaitExit({ timeoutMs: 3000 });
        expect(exit.code).toBe(0);
        expect(exit.signal).toBeNull();
        bridge = null;
    });

    it('emits "bad-frame" error on protocol_version mismatch', async () => {
        bridge = new BridgeProcess();
        bridge.proc.stdin.write(
            `${JSON.stringify({
                protocol_version: 999,
                command: 'start_game',
                game_id: 'wrong-version',
                deck_a: deckA,
                deck_b: deckB,
                seed: SEED
            })}\n`
        );

        const error = await bridge.awaitFrame((f) => f.event === 'error');
        expect(error.code).toBe('bad-frame');
        expect(error.message).toMatch(/protocol_version/);
    });
});
