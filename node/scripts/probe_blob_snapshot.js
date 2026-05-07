'use strict';

const path = require('path');
const v8 = require('v8');
const fs = require('fs');

const REPO = path.resolve(__dirname, '..', '..');
const FIXTURES = path.join(REPO, 'node', 'test', 'e2e', '_fixtures');

const { InProcessEngine } = require(
    path.join(REPO, 'node', 'src', 'bridge', 'in-process-engine.js')
);
const { loadCardsByCode } = require(path.join(REPO, 'node', 'src', 'bridge', '_card-data.js'));

function loadDeckIds(name) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, name), 'utf-8'));
}

function probeStrategies(game, label) {
    console.log(`\n=== ${label} ===`);
    const seen = new Map();
    let nClasses = 0;
    let nFunctionsOnInstance = 0;
    let nDeepest = 0;

    const visit = (obj, depth) => {
        if (depth > 30) return;
        if (obj === null || typeof obj !== 'object') return;
        if (seen.has(obj)) return;
        seen.set(obj, true);
        nDeepest = Math.max(nDeepest, depth);
        const ctor = obj.constructor && obj.constructor.name;
        if (ctor && ctor !== 'Object' && ctor !== 'Array' && ctor !== 'Map' && ctor !== 'Set') {
            nClasses += 1;
        }
        for (const k of Object.keys(obj)) {
            try {
                const v = obj[k];
                if (typeof v === 'function') {
                    nFunctionsOnInstance += 1;
                } else if (v && typeof v === 'object') {
                    visit(v, depth + 1);
                }
            } catch (_e) {
                // skip getters that throw
            }
        }
    };
    visit(game, 0);
    console.log(`  reachable objects:           ${seen.size}`);
    console.log(`  class instances (non-plain): ${nClasses}`);
    console.log(`  function-valued own fields:  ${nFunctionsOnInstance}`);
    console.log(`  deepest depth visited:       ${nDeepest}`);

    const classCounts = new Map();
    for (const obj of seen.keys()) {
        const ctor = obj.constructor && obj.constructor.name;
        if (!ctor) continue;
        classCounts.set(ctor, (classCounts.get(ctor) || 0) + 1);
    }
    const top = [...classCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 25);
    console.log('  top classes by instance count:');
    for (const [name, count] of top) {
        console.log(`    ${count.toString().padStart(5)}  ${name}`);
    }

    const t0 = process.hrtime.bigint();
    let v8Bytes = null;
    let v8Error = null;
    try {
        v8Bytes = v8.serialize(game).length;
    } catch (e) {
        v8Error = e.message;
    }
    const v8Ms = Number(process.hrtime.bigint() - t0) / 1e6;
    console.log(
        `  v8.serialize:                ${
            v8Bytes !== null
                ? v8Bytes + ' bytes in ' + v8Ms.toFixed(2) + ' ms'
                : 'FAILED: ' + v8Error
        }`
    );

    let jsonBytes = null;
    let jsonError = null;
    const seenForJson = new WeakSet();
    const replacer = (key, value) => {
        if (typeof value === 'function') {
            return { __fn__: value.name || '<anon>' };
        }
        if (value && typeof value === 'object') {
            if (seenForJson.has(value)) {
                return { __cycle__: true };
            }
            seenForJson.add(value);
            const ctor = value.constructor && value.constructor.name;
            if (ctor && ctor !== 'Object' && ctor !== 'Array') {
                return Object.assign(
                    { __type__: ctor },
                    ...Object.keys(value).map((k) => ({ [k]: value[k] }))
                );
            }
        }
        return value;
    };
    try {
        const t1 = process.hrtime.bigint();
        const s = JSON.stringify(game, replacer);
        jsonBytes = s.length;
        const jsonMs = Number(process.hrtime.bigint() - t1) / 1e6;
        console.log(`  JSON.stringify(replacer):    ${jsonBytes} chars in ${jsonMs.toFixed(2)} ms`);
    } catch (e) {
        jsonError = e.message;
        console.log(`  JSON.stringify(replacer):    FAILED: ${jsonError}`);
    }

    const sample = top.slice(0, 5);
    console.log('  sample instance shape (first 8 own keys per top class):');
    for (const [name] of sample) {
        const inst = [...seen.keys()].find((o) => o.constructor && o.constructor.name === name);
        if (!inst) continue;
        const keys = Object.keys(inst).slice(0, 8);
        console.log(`    ${name}: ${keys.join(', ')}`);
    }
}

function main() {
    const cardData = loadCardsByCode();
    const engine = new InProcessEngine(cardData);
    const deckACardIds = loadDeckIds('deck-a.json');
    const deckBCardIds = loadDeckIds('deck-b.json');

    const started = engine.startGameFromInputs(deckACardIds, deckBCardIds, 7777, 'probe-game');
    const entry = engine._games.get(started.gameId);
    probeStrategies(entry.game, 'fresh game (0 actions applied)');

    const initialActions = started.legalActions;
    let n = 0;
    for (const a of initialActions.slice(0, 10)) {
        engine.applyAction(started.gameId, a);
        n += 1;
        if (entry.game.winner) break;
    }
    probeStrategies(entry.game, `after ${n} actions`);
}

main();
