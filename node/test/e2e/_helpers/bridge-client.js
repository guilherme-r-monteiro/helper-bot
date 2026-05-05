'use strict';

const path = require('path');
const { spawn } = require('child_process');

const { PROTOCOL_VERSION } = require('../../../src/bridge/protocol.js');

const BRIDGE_PATH = path.resolve(__dirname, '..', '..', '..', 'src', 'bridge', 'engine-bridge.js');

class BridgeProcess {
    constructor() {
        this.proc = spawn(process.execPath, [BRIDGE_PATH], {
            stdio: ['pipe', 'pipe', 'pipe']
        });
        this._stdoutBuffer = '';
        this._stderrBuffer = '';
        this._frames = [];
        this._cursor = 0;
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
                    const frameIndex = this._frames.length;
                    this._frames.push(parsed);
                    if (
                        this._pendingResolvers.length > 0 &&
                        frameIndex >= this._cursor &&
                        this._pendingResolvers[0].predicate(parsed)
                    ) {
                        const resolver = this._pendingResolvers.shift();
                        this._cursor = frameIndex + 1;
                        resolver.resolve(parsed);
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
        for (let i = this._cursor; i < this._frames.length; i++) {
            if (predicate(this._frames[i])) {
                this._cursor = i + 1;
                return Promise.resolve(this._frames[i]);
            }
        }
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
                const idx = this._pendingResolvers.findIndex((p) => p.resolve === wrappedResolve);
                if (idx !== -1) {
                    this._pendingResolvers.splice(idx, 1);
                }
                reject(new Error(`timed out after ${timeoutMs}ms waiting for frame`));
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

module.exports = { BridgeProcess, BRIDGE_PATH };
