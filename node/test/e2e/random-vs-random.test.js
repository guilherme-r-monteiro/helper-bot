'use strict';

const fs = require('fs');
const path = require('path');

const { BridgeProcess } = require('./_helpers/bridge-client.js');
const { pickRandom, mulberry32 } = require('./_helpers/random-selector.js');

const FIXTURES_DIR = path.join(__dirname, '_fixtures');
const ARTIFACTS_DIR = path.join(__dirname, '_artifacts');

const DECK_A = JSON.parse(fs.readFileSync(path.join(FIXTURES_DIR, 'deck-a.json'), 'utf8'));
const DECK_B = JSON.parse(fs.readFileSync(path.join(FIXTURES_DIR, 'deck-b.json'), 'utf8'));

const SEEDS = [1, 7, 13, 42, 99];
const PER_SEED_TIMEOUT_MS = 50_000;
const MAX_ACTIONS = 5_000;
const FRAME_TIMEOUT_MS = 15_000;

async function runRandomVsRandomGame(seed) {
    const bridge = new BridgeProcess();
    const actionRng = mulberry32(seed * 31 + 7);
    const artifactLines = [];
    let actionsApplied = 0;
    let terminal = null;
    let lastError = null;

    try {
        const startCommand = {
            command: 'start_game',
            game_id: `random-vs-random-${seed}`,
            deck_a: DECK_A,
            deck_b: DECK_B,
            seed
        };
        bridge.send(startCommand);
        artifactLines.push(JSON.stringify({ direction: 'in', frame: startCommand }));

        const started = await bridge.awaitFrame(
            (f) => f.event === 'game_started' || f.event === 'error',
            {
                timeoutMs: FRAME_TIMEOUT_MS
            }
        );
        artifactLines.push(JSON.stringify({ direction: 'out', frame: started }));

        if (started.event === 'error') {
            lastError = started;
            return { terminal: null, actionsApplied, lastError, artifactLines };
        }

        let legalActions = started.legal_actions || [];

        while (terminal === null) {
            if (legalActions.length === 0) {
                lastError = { reason: 'no legal actions but game not terminal' };
                break;
            }
            if (actionsApplied >= MAX_ACTIONS) {
                lastError = { reason: `exceeded MAX_ACTIONS=${MAX_ACTIONS}` };
                break;
            }

            const action = pickRandom(legalActions, actionRng);
            const applyCommand = {
                command: 'apply_action',
                game_id: startCommand.game_id,
                action
            };
            bridge.send(applyCommand);
            artifactLines.push(JSON.stringify({ direction: 'in', frame: applyCommand }));
            actionsApplied += 1;

            const response = await bridge.awaitFrame(
                (f) =>
                    (f.event === 'state' && f.game_id === startCommand.game_id) ||
                    f.event === 'error',
                { timeoutMs: FRAME_TIMEOUT_MS }
            );
            artifactLines.push(JSON.stringify({ direction: 'out', frame: response }));

            if (response.event === 'error') {
                lastError = response;
                break;
            }

            legalActions = response.legal_actions || [];
            if (response.terminal) {
                terminal = response.terminal;
            }
        }

        return { terminal, actionsApplied, lastError, artifactLines };
    } finally {
        bridge.send({ command: 'close_game', game_id: `random-vs-random-${seed}` });
        bridge.closeStdin();
        try {
            await bridge.awaitExit({ timeoutMs: 3000 });
        } catch (_e) {
            bridge.kill();
        }
    }
}

function writeArtifact(seed, lines) {
    fs.mkdirSync(ARTIFACTS_DIR, { recursive: true });
    const filePath = path.join(ARTIFACTS_DIR, `random-vs-random-seed-${seed}.jsonl`);
    fs.writeFileSync(filePath, lines.join('\n') + '\n');
    return filePath;
}

describe('E2E: random-vs-random through engine-bridge', () => {
    it.each(SEEDS)(
        'completes a full game with seed=%i (no error events, terminal reason recognized)',
        async (seed) => {
            const result = await runRandomVsRandomGame(seed);
            const artifactPath = writeArtifact(seed, result.artifactLines);

            expect(
                result.lastError,
                `lastError for seed=${seed}: ${JSON.stringify(result.lastError)}`
            ).toBeNull();
            expect(
                result.terminal,
                `no terminal for seed=${seed} after ${result.actionsApplied} actions`
            ).not.toBeNull();
            expect([
                'keys',
                'concede',
                'amber after time',
                'keys after time',
                'creatures after time',
                'chains after time',
                'first player after time'
            ]).toContain(result.terminal.reason);
            expect(typeof result.terminal.winner).toBe('string');
            expect(result.terminal.winner.length).toBeGreaterThan(0);
            expect(fs.statSync(artifactPath).size).toBeGreaterThan(0);
        },
        PER_SEED_TIMEOUT_MS
    );
});
