'use strict';

const path = require('path');
const fs = require('fs');

const KEYTEKI_GAME_DIR = path.resolve(__dirname, '..', '..', '..', 'keyteki', 'server', 'game');

const SCHEMA_VERSION = 1;

const classRegistry = new Map();

function registerClass(name, ctor) {
    if (typeof name !== 'string' || name.length === 0) {
        return;
    }
    if (typeof ctor !== 'function') {
        return;
    }
    if (!classRegistry.has(name)) {
        classRegistry.set(name, ctor);
        _invalidateReevalScopeCache();
    }
}

function getRegisteredClass(name) {
    return classRegistry.get(name);
}

function _isPlainObject(value) {
    if (value === null || typeof value !== 'object') {
        return false;
    }
    const proto = Object.getPrototypeOf(value);
    return proto === Object.prototype || proto === null;
}

function _classNameOf(value) {
    const ctor = value.constructor;
    if (typeof ctor === 'function' && typeof ctor.name === 'string' && ctor.name.length > 0) {
        return ctor.name;
    }
    return 'Object';
}

function _isCardLike(value) {
    let proto = Object.getPrototypeOf(value);
    while (proto && proto !== Object.prototype) {
        const ctor = proto.constructor;
        if (ctor && ctor.name === 'Card') {
            return true;
        }
        proto = Object.getPrototypeOf(proto);
    }
    return false;
}

function _enumerateInstanceKeys(value) {
    return Object.getOwnPropertyNames(value).filter((key) => {
        const desc = Object.getOwnPropertyDescriptor(value, key);
        return desc && desc.enumerable !== false;
    });
}

function buildBlobSnapshot(game) {
    if (!game || typeof game !== 'object') {
        throw new Error('buildBlobSnapshot: game must be a non-null object');
    }

    const seen = new WeakMap();
    const nodes = {};
    let nextId = 1;

    function walk(value) {
        if (value === null || value === undefined) {
            return value;
        }
        const t = typeof value;
        if (t === 'string' || t === 'boolean') {
            return value;
        }
        if (t === 'number') {
            if (Number.isFinite(value)) {
                return value;
            }
            return { __t__: 'Number', value: String(value) };
        }
        if (t === 'bigint') {
            return { __t__: 'BigInt', value: value.toString() };
        }
        if (t === 'symbol') {
            return null;
        }
        if (t === 'function') {
            return null;
        }

        if (seen.has(value)) {
            return { __r__: seen.get(value) };
        }

        const id = String(nextId);
        nextId += 1;
        seen.set(value, id);

        let node;

        if (Array.isArray(value)) {
            const items = [];
            for (const entry of value) {
                items.push(walk(entry));
            }
            node = { __t__: 'Array', items };
        } else if (value instanceof Set) {
            const sortable = [...value].map((entry) => ({
                serialized: walk(entry),
                key: _orderKey(entry)
            }));
            sortable.sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
            node = { __t__: 'Set', items: sortable.map((s) => s.serialized) };
        } else if (value instanceof Map) {
            const sortable = [...value.entries()].map(([k, v]) => ({
                serialized: [walk(k), walk(v)],
                key: _orderKey(k)
            }));
            sortable.sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
            node = { __t__: 'Map', entries: sortable.map((s) => s.serialized) };
        } else if (value instanceof Date) {
            node = { __t__: 'Date', ms: value.getTime() };
        } else if (value instanceof RegExp) {
            node = { __t__: 'RegExp', source: value.source, flags: value.flags };
        } else if (Buffer.isBuffer(value)) {
            node = { __t__: 'Buffer', base64: value.toString('base64') };
        } else if (_isPlainObject(value)) {
            const fields = {};
            for (const key of _enumerateInstanceKeys(value)) {
                const fieldValue = value[key];
                if (typeof fieldValue === 'function' || typeof fieldValue === 'symbol') {
                    continue;
                }
                fields[key] = walk(fieldValue);
            }
            node = { __t__: 'Object', fields };
        } else {
            const className = _classNameOf(value);
            const ctor = value.constructor;
            if (className !== 'Object') {
                registerClass(className, ctor);
            }
            const isCard = _isCardLike(value);
            const fields = {};
            const closures = {};
            for (const key of _enumerateInstanceKeys(value)) {
                if (key === '_events' || key === '_eventsCount' || key === '_maxListeners') {
                    continue;
                }
                const fieldValue = value[key];
                if (typeof fieldValue === 'symbol') {
                    continue;
                }
                if (typeof fieldValue === 'function') {
                    const closureMeta = _captureSelfMethodClosure(fieldValue);
                    if (closureMeta) {
                        closures[key] = closureMeta;
                    }
                    continue;
                }
                const injection = _maybeInjection(className, isCard, key, fieldValue);
                if (injection !== undefined) {
                    fields[key] = injection;
                    continue;
                }
                fields[key] = walk(fieldValue);
            }
            node = { __t__: 'Instance', className, fields };
            if (Object.keys(closures).length > 0) {
                node.closures = closures;
            }
            if (isCard && typeof value.id === 'string') {
                node.cardId = value.id;
            }
        }

        nodes[id] = node;
        return { __r__: id };
    }

    const rootRef = walk(game);

    return {
        mode: 'blob',
        schema: SCHEMA_VERSION,
        root: rootRef,
        nodes
    };
}

function _captureSelfMethodClosure(fn) {
    let src;
    try {
        src = Function.prototype.toString.call(fn);
    } catch (_e) {
        return null;
    }
    if (typeof src !== 'string') {
        return null;
    }
    const match = src.match(/^\s*\(\s*\)\s*=>\s*(?:return\s+)?this\.([A-Za-z_$][\w$]*)\s*\(/);
    if (match) {
        return { kind: 'self-method-no-args', method: match[1], src };
    }
    const blockMatch = src.match(
        /^\s*\(\s*\)\s*=>\s*\{\s*(?:return\s+)?this\.([A-Za-z_$][\w$]*)\s*\(\s*\)\s*;?\s*\}\s*$/
    );
    if (blockMatch) {
        return { kind: 'self-method-no-args', method: blockMatch[1], src };
    }
    if (_isReevalSafeSource(src)) {
        return { kind: 'fn-source', src };
    }
    return null;
}

function _isReevalSafeSource(src) {
    if (typeof src !== 'string') {
        return false;
    }
    if (src.length > 4096) {
        return false;
    }
    if (/\bfunction\b\s*\*/.test(src)) {
        return false;
    }
    if (/\b(eval|Function|require|process|globalThis|global|import)\b/.test(src)) {
        return false;
    }
    return /^\s*(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>/.test(src) || /^\s*function\b/.test(src);
}

function _maybeInjection(className, isCard, key, value) {
    if (value === null || value === undefined) {
        return undefined;
    }
    if (key === 'cardData') {
        if (isCard) {
            const id = typeof value === 'object' && typeof value.id === 'string' ? value.id : null;
            if (id) {
                return { __inject__: 'card-data-by-id', cardId: id };
            }
        } else if (className === 'Game') {
            return { __inject__: 'game-card-data' };
        } else if (className === 'InProcessEngine') {
            return { __inject__: 'game-card-data' };
        }
    }
    if (key === 'router' && className === 'Game') {
        return { __inject__: 'router' };
    }
    return undefined;
}

function _orderKey(value) {
    if (value === null || value === undefined) {
        return ` :${String(value)}`;
    }
    const t = typeof value;
    if (t === 'string') {
        return `s:${value}`;
    }
    if (t === 'number') {
        return `n:${value}`;
    }
    if (t === 'boolean') {
        return `b:${value}`;
    }
    if (t === 'object') {
        const ctor = value.constructor && value.constructor.name;
        const tag = ctor || 'Object';
        if (typeof value.uuid === 'string') {
            return `o:${tag}:${value.uuid}`;
        }
        if (typeof value.id === 'string') {
            return `o:${tag}:${value.id}`;
        }
        return `o:${tag}:${value}`;
    }
    return `?:${String(value)}`;
}

function restoreFromBlob(blob, ctx = {}) {
    if (!blob || typeof blob !== 'object') {
        throw new Error('restoreFromBlob: blob must be a non-null object');
    }
    if (blob.mode !== 'blob') {
        throw new Error(`restoreFromBlob: expected mode='blob', got mode=${blob.mode}`);
    }
    if (blob.schema !== SCHEMA_VERSION) {
        throw new Error(`restoreFromBlob: schema version ${blob.schema} not supported`);
    }
    const { nodes, root } = blob;
    if (!nodes || typeof nodes !== 'object' || !root || typeof root !== 'object') {
        throw new Error('restoreFromBlob: malformed blob (missing nodes or root)');
    }

    const realized = Object.create(null);

    for (const [id, node] of Object.entries(nodes)) {
        realized[id] = _allocateShell(node);
    }

    for (const [id, node] of Object.entries(nodes)) {
        _populateShell(realized[id], node, realized, ctx);
    }

    _rebindClosures(nodes, realized);

    _rebuildCardAbilities(realized);

    _pruneInertPrompts(realized);

    return _resolveRef(root, realized, ctx);
}

function _pruneInertPrompts(realized) {
    for (const id of Object.keys(realized)) {
        const obj = realized[id];
        if (!obj || typeof obj !== 'object') {
            continue;
        }
        const ctorName = obj.constructor && obj.constructor.name;
        if (ctorName !== 'GamePipeline') {
            continue;
        }
        if (Array.isArray(obj.pipeline)) {
            obj.pipeline = obj.pipeline.filter((step) => !_isInertPrompt(step));
        }
        if (Array.isArray(obj.queue)) {
            obj.queue = obj.queue.filter((step) => !_isInertPrompt(step));
        }
    }
}

function _isInertPrompt(step) {
    if (!step || typeof step !== 'object') {
        return false;
    }
    const ctorName = step.constructor && step.constructor.name;
    if (ctorName === 'SimpleStep' && typeof step.continueFunc !== 'function') {
        return true;
    }
    if (ctorName !== 'HandlerMenuPrompt') {
        return false;
    }
    const props = step.properties;
    if (!props || typeof props !== 'object') {
        return true;
    }
    const handlers = props.handlers;
    if (
        handlers === undefined &&
        props.cardHandler === undefined &&
        props.choiceHandler === undefined
    ) {
        return true;
    }
    if (Array.isArray(handlers) && handlers.some((h) => typeof h !== 'function')) {
        return true;
    }
    if (props.cardHandler !== undefined && typeof props.cardHandler !== 'function') {
        return true;
    }
    if (props.choiceHandler !== undefined && typeof props.choiceHandler !== 'function') {
        return true;
    }
    return false;
}

function hasActiveInertPrompt(game) {
    if (!game || !game.pipeline) {
        return false;
    }
    return _pipelineHasInertPrompt(game.pipeline);
}

function _pipelineHasInertPrompt(pipelineLike) {
    if (!pipelineLike) {
        return false;
    }
    const steps = Array.isArray(pipelineLike.pipeline) ? pipelineLike.pipeline : [];
    const queue = Array.isArray(pipelineLike.queue) ? pipelineLike.queue : [];
    for (const step of steps.concat(queue)) {
        if (!step || typeof step !== 'object') {
            continue;
        }
        const ctorName = step.constructor && step.constructor.name;
        if (ctorName === 'HandlerMenuPrompt') {
            return true;
        }
        if (step.pipeline && _pipelineHasInertPrompt(step.pipeline)) {
            return true;
        }
    }
    return false;
}

function _rebuildCardAbilities(realized) {
    const cards = [];
    for (const id of Object.keys(realized)) {
        const obj = realized[id];
        if (!obj || typeof obj !== 'object') {
            continue;
        }
        if (Array.isArray(obj) || obj instanceof Set || obj instanceof Map) {
            continue;
        }
        if (_isCardLike(obj) && typeof obj.setupAbilities === 'function') {
            cards.push(obj);
        }
    }

    for (const card of cards) {
        if (_cardNeedsAbilityRebuild(card)) {
            _rebuildSingleCardAbilities(card);
        }
    }
}

function _cardNeedsAbilityRebuild(card) {
    if (!card.abilities || typeof card.abilities !== 'object') {
        return false;
    }
    const persistent = Array.isArray(card.abilities.persistentEffects)
        ? card.abilities.persistentEffects
        : [];
    for (const tpl of persistent) {
        if (tpl && Array.isArray(tpl.ref) && tpl.ref.length > 0) {
            return true;
        }
    }
    const keywordPersistent = Array.isArray(card.abilities.keywordPersistentEffects)
        ? card.abilities.keywordPersistentEffects
        : [];
    for (const tpl of keywordPersistent) {
        if (tpl && Array.isArray(tpl.ref) && tpl.ref.length > 0) {
            return true;
        }
    }
    return false;
}

function _rebuildSingleCardAbilities(card) {
    if (!card.abilities || typeof card.abilities !== 'object') {
        return;
    }
    const oldPersistent = Array.isArray(card.abilities.persistentEffects)
        ? card.abilities.persistentEffects.slice()
        : [];
    const oldKeywordPersistent = Array.isArray(card.abilities.keywordPersistentEffects)
        ? card.abilities.keywordPersistentEffects.slice()
        : [];

    const oldRefsPersistent = oldPersistent.map((tpl) =>
        tpl && Array.isArray(tpl.ref) ? tpl.ref : []
    );
    const oldRefsKeywordPersistent = oldKeywordPersistent.map((tpl) =>
        tpl && Array.isArray(tpl.ref) ? tpl.ref : []
    );

    const savedAbilities = card.abilities;
    card.abilities = {
        actions: [],
        reactions: [],
        persistentEffects: [],
        keywordReactions: [],
        keywordPersistentEffects: []
    };

    const oldActions = Array.isArray(savedAbilities.actions) ? savedAbilities.actions : [];
    const oldReactions = Array.isArray(savedAbilities.reactions) ? savedAbilities.reactions : [];
    const oldKeywordReactions = Array.isArray(savedAbilities.keywordReactions)
        ? savedAbilities.keywordReactions
        : [];

    let setupOk = true;
    try {
        card.setupAbilities();
    } catch (_e) {
        setupOk = false;
    }

    if (!setupOk) {
        card.abilities = savedAbilities;
        return;
    }

    const freshPersistent = card.abilities.persistentEffects.slice();
    const freshKeywordPersistent = card.abilities.keywordPersistentEffects.slice();
    const freshActions = card.abilities.actions.slice();
    const freshReactions = card.abilities.reactions.slice();
    const freshKeywordReactions = card.abilities.keywordReactions.slice();

    for (const reaction of freshReactions.concat(freshKeywordReactions)) {
        if (reaction && typeof reaction.unregisterEvents === 'function') {
            try {
                reaction.unregisterEvents();
            } catch (_e) {
                // ignore
            }
        }
    }

    card.abilities = savedAbilities;

    _patchAbilityShallow(oldActions, freshActions);
    _patchAbilityShallow(oldReactions, freshReactions);
    _patchAbilityShallow(oldKeywordReactions, freshKeywordReactions);
    _reregisterEvents(oldReactions);
    _reregisterEvents(oldKeywordReactions);

    if (!setupOk) {
        return;
    }

    for (let i = 0; i < Math.min(oldPersistent.length, freshPersistent.length); i += 1) {
        _restoreTemplateClosures(oldPersistent[i], freshPersistent[i]);
        const refs = oldRefsPersistent[i];
        const tpl = freshPersistent[i];
        if (refs.length === 0 || !tpl) {
            continue;
        }
        for (const cardEffect of refs) {
            _patchCardEffectFromTemplate(cardEffect, tpl);
        }
    }

    for (
        let i = 0;
        i < Math.min(oldKeywordPersistent.length, freshKeywordPersistent.length);
        i += 1
    ) {
        _restoreTemplateClosures(oldKeywordPersistent[i], freshKeywordPersistent[i]);
        const refs = oldRefsKeywordPersistent[i];
        const tpl = freshKeywordPersistent[i];
        if (refs.length === 0 || !tpl) {
            continue;
        }
        for (const cardEffect of refs) {
            _patchCardEffectFromTemplate(cardEffect, tpl);
        }
    }
}

function _restoreTemplateClosures(oldTpl, freshTpl) {
    if (!oldTpl || !freshTpl || typeof oldTpl !== 'object' || typeof freshTpl !== 'object') {
        return;
    }
    for (const key of Object.keys(freshTpl)) {
        const v = freshTpl[key];
        if (typeof v === 'function') {
            oldTpl[key] = v;
        } else if (Array.isArray(v) && v.every((x) => typeof x === 'function')) {
            oldTpl[key] = v.slice();
        }
    }
}

function _patchAbilityShallow(oldList, freshList) {
    if (!Array.isArray(oldList) || !Array.isArray(freshList)) {
        return;
    }
    const limit = Math.min(oldList.length, freshList.length);
    for (let i = 0; i < limit; i += 1) {
        const oldA = oldList[i];
        const freshA = freshList[i];
        if (!oldA || !freshA || typeof oldA !== 'object' || typeof freshA !== 'object') {
            continue;
        }
        for (const key of Object.getOwnPropertyNames(freshA)) {
            const freshVal = freshA[key];
            if (typeof freshVal === 'function') {
                oldA[key] = freshVal;
            } else if (freshVal && typeof freshVal === 'object' && _isPlainObject(freshVal)) {
                if (!oldA[key] || !_isPlainObject(oldA[key])) {
                    oldA[key] = {};
                }
                _copyPlainObjectClosures(freshVal, oldA[key]);
            } else if (
                freshVal &&
                typeof freshVal === 'object' &&
                (key === 'gameAction' ||
                    key === 'effect' ||
                    key === 'cost' ||
                    key === 'target' ||
                    key === 'targets')
            ) {
                oldA[key] = freshVal;
            }
        }
    }
}

function _copyPlainObjectClosures(src, dst) {
    for (const key of Object.keys(src)) {
        const v = src[key];
        if (typeof v === 'function') {
            dst[key] = v;
        } else if (v && typeof v === 'object' && _isPlainObject(v)) {
            if (!dst[key] || typeof dst[key] !== 'object') {
                dst[key] = {};
            }
            _copyPlainObjectClosures(v, dst[key]);
        }
    }
}

function _reregisterEvents(abilities) {
    if (!Array.isArray(abilities)) {
        return;
    }
    for (const ability of abilities) {
        if (!ability || typeof ability !== 'object') continue;
        if (typeof ability.registerEvents !== 'function') continue;
        ability.events = null;
        try {
            ability.registerEvents();
        } catch (_e) {
            // ignore
        }
    }
}

function _patchCardEffectFromTemplate(cardEffect, template) {
    if (!cardEffect || typeof cardEffect !== 'object') {
        return;
    }
    if (template && typeof template.condition === 'function') {
        cardEffect.condition = template.condition;
    } else if (typeof cardEffect.condition !== 'function') {
        cardEffect.condition = () => true;
    }
    if (template && typeof template.match === 'function') {
        cardEffect.match = template.match;
    } else if (template && template.match !== undefined && typeof template.match !== 'function') {
        cardEffect.match = template.match;
    } else if (typeof cardEffect.match !== 'function' && cardEffect.match === undefined) {
        cardEffect.match = () => true;
    }
}

function _rebindClosures(nodes, realized) {
    const closureBearers = [];
    for (const [id, node] of Object.entries(nodes)) {
        if ((node.__t__ !== 'Instance' && node.__t__ !== 'Object') || !node.closures) {
            continue;
        }
        closureBearers.push({ id, instance: realized[id], closures: node.closures });
    }
    if (closureBearers.length === 0) {
        return;
    }

    const referrers = _buildReferrerIndex(realized);

    for (const bearer of closureBearers) {
        for (const [field, meta] of Object.entries(bearer.closures)) {
            if (!meta || typeof meta !== 'object') {
                continue;
            }
            const closureThis = _pickClosureThis(bearer.instance, meta, referrers);
            if (meta.kind === 'self-method-no-args' && typeof meta.method === 'string') {
                if (closureThis && typeof closureThis[meta.method] === 'function') {
                    bearer.instance[field] = closureThis[meta.method].bind(closureThis);
                    continue;
                }
            }
            if (typeof meta.src === 'string') {
                const fn = _reevalClosure(meta.src, closureThis || bearer.instance);
                if (typeof fn === 'function') {
                    bearer.instance[field] = fn;
                }
            }
        }
    }
}

function _instanceHasMethod(obj, methodName) {
    if (!obj || typeof obj !== 'object') {
        return false;
    }
    if (typeof obj[methodName] === 'function') {
        return true;
    }
    return false;
}

function _pickClosureThis(bearer, meta, referrers) {
    const methodName = meta && typeof meta.method === 'string' ? meta.method : null;

    if (methodName) {
        const candidates = referrers.get(bearer);
        if (candidates && candidates.size > 0) {
            const withMethod = [];
            for (const candidate of candidates) {
                if (_instanceHasMethod(candidate, methodName)) {
                    withMethod.push(candidate);
                }
            }
            if (withMethod.length > 0) {
                const nonGame = withMethod.filter(
                    (c) => c && c.constructor && c.constructor.name !== 'Game'
                );
                if (nonGame.length > 0) {
                    return nonGame[0];
                }
                return withMethod[0];
            }
        }
        const fromGraph = _findOwnerByMethodGlobally(bearer, methodName, referrers);
        if (fromGraph) {
            return fromGraph;
        }
    }

    if (bearer && typeof bearer === 'object') {
        if (bearer.source && typeof bearer.source === 'object') {
            return bearer.source;
        }
        if (bearer.card && typeof bearer.card === 'object') {
            return bearer.card;
        }
    }
    return bearer;
}

function _findOwnerByMethodGlobally(bearer, methodName, referrers) {
    const visited = new Set();
    let frontier = [bearer];
    let depth = 0;
    const maxDepth = 4;

    while (frontier.length > 0 && depth < maxDepth) {
        const nextFrontier = [];
        let bestNonGame = null;
        let bestGame = null;
        for (const cur of frontier) {
            if (visited.has(cur)) {
                continue;
            }
            visited.add(cur);
            const refs = referrers.get(cur);
            if (!refs) {
                continue;
            }
            for (const owner of refs) {
                if (visited.has(owner)) {
                    continue;
                }
                if (_instanceHasMethod(owner, methodName)) {
                    if (owner.constructor && owner.constructor.name !== 'Game') {
                        if (!bestNonGame) {
                            bestNonGame = owner;
                        }
                    } else if (!bestGame) {
                        bestGame = owner;
                    }
                }
                nextFrontier.push(owner);
            }
        }
        if (bestNonGame) {
            return bestNonGame;
        }
        if (bestGame) {
            return bestGame;
        }
        frontier = nextFrontier;
        depth += 1;
    }

    return null;
}

function _buildReferrerIndex(realized) {
    const referrers = new Map();
    const ids = Object.keys(realized);
    for (const id of ids) {
        const obj = realized[id];
        if (!obj || typeof obj !== 'object') {
            continue;
        }
        if (Array.isArray(obj) || obj instanceof Set || obj instanceof Map) {
            continue;
        }
        const proto = Object.getPrototypeOf(obj);
        if (proto === Object.prototype || proto === null) {
            continue;
        }
        for (const key of Object.getOwnPropertyNames(obj)) {
            const value = obj[key];
            _collectReferences(obj, value, referrers, 0);
        }
    }
    return referrers;
}

function _collectReferences(owner, value, referrers, depth) {
    if (depth > 3 || value === null || value === undefined) {
        return;
    }
    if (typeof value !== 'object') {
        return;
    }
    if (Array.isArray(value)) {
        for (const item of value) {
            _addReferrer(owner, item, referrers);
            if (item && typeof item === 'object' && Array.isArray(item)) {
                _collectReferences(owner, item, referrers, depth + 1);
            }
        }
        return;
    }
    if (value instanceof Set) {
        for (const item of value) {
            _addReferrer(owner, item, referrers);
        }
        return;
    }
    if (value instanceof Map) {
        for (const [, v] of value) {
            _addReferrer(owner, v, referrers);
        }
        return;
    }
    const proto = Object.getPrototypeOf(value);
    if (proto === Object.prototype || proto === null) {
        for (const key of Object.keys(value)) {
            _addReferrer(owner, value[key], referrers);
        }
        return;
    }
    _addReferrer(owner, value, referrers);
}

function _addReferrer(owner, child, referrers) {
    if (!child || typeof child !== 'object') {
        return;
    }
    if (Array.isArray(child) || child instanceof Set || child instanceof Map) {
        return;
    }
    let set = referrers.get(child);
    if (!set) {
        set = new Set();
        referrers.set(child, set);
    }
    set.add(owner);
}

let _reevalScopeCache = null;

function _buildReevalScope(bearer) {
    if (_reevalScopeCache === null) {
        const scope = {};
        for (const [name, ctor] of classRegistry.entries()) {
            if (/^[A-Za-z_$][\w$]*$/.test(name)) {
                scope[name] = ctor;
            }
        }
        try {
            const types = require(path.join(KEYTEKI_GAME_DIR, 'Events', 'types.js'));
            if (types && typeof types === 'object') {
                for (const [k, v] of Object.entries(types)) {
                    if (/^[A-Za-z_$][\w$]*$/.test(k)) {
                        scope[k] = v;
                    }
                }
            }
        } catch (_e) {
            // ignore
        }
        try {
            scope._ = require('underscore');
        } catch (_e) {
            // ignore
        }
        _reevalScopeCache = scope;
    }
    const game =
        bearer && typeof bearer === 'object'
            ? bearer.game || (bearer.source && bearer.source.game) || null
            : null;
    return { ..._reevalScopeCache, game };
}

function _reevalClosure(src, bearer) {
    if (typeof src !== 'string') {
        return null;
    }
    try {
        const scope = _buildReevalScope(bearer);
        const argNames = Object.keys(scope);
        const argValues = argNames.map((k) => scope[k]);
        const factory = new Function(...argNames, 'return ' + src);
        return factory.call(bearer, ...argValues);
    } catch (_e) {
        try {
            const factory = new Function('return ' + src);
            return factory.call(bearer);
        } catch (_e2) {
            return null;
        }
    }
}

function _invalidateReevalScopeCache() {
    _reevalScopeCache = null;
}

function _allocateShell(node) {
    switch (node.__t__) {
        case 'Array':
            return [];
        case 'Set':
            return new Set();
        case 'Map':
            return new Map();
        case 'Date':
            return new Date(node.ms);
        case 'RegExp':
            return new RegExp(node.source, node.flags);
        case 'Buffer':
            return Buffer.from(node.base64, 'base64');
        case 'Number':
            return Number(node.value);
        case 'BigInt':
            return BigInt(node.value);
        case 'Object':
            return {};
        case 'Instance': {
            const ctor = classRegistry.get(node.className);
            if (!ctor) {
                throw new Error(
                    `restoreFromBlob: unknown class '${node.className}' (registry has ${classRegistry.size} entries)`
                );
            }
            return Object.create(ctor.prototype);
        }
        default:
            throw new Error(`restoreFromBlob: unknown node type '${node.__t__}'`);
    }
}

function _populateShell(target, node, realized, ctx) {
    switch (node.__t__) {
        case 'Array':
            for (const item of node.items) {
                target.push(_resolveRef(item, realized, ctx));
            }
            return;
        case 'Set':
            for (const item of node.items) {
                target.add(_resolveRef(item, realized, ctx));
            }
            return;
        case 'Map':
            for (const [k, v] of node.entries) {
                target.set(_resolveRef(k, realized, ctx), _resolveRef(v, realized, ctx));
            }
            return;
        case 'Date':
        case 'RegExp':
        case 'Buffer':
        case 'Number':
        case 'BigInt':
            return;
        case 'Object':
        case 'Instance': {
            const fields = node.fields || {};
            for (const [key, val] of Object.entries(fields)) {
                target[key] = _resolveRef(val, realized, ctx);
            }
            return;
        }
        default:
            throw new Error(`_populateShell: unknown node type '${node.__t__}'`);
    }
}

function _resolveRef(value, realized, ctx) {
    if (value === null || value === undefined) {
        return value;
    }
    if (typeof value !== 'object') {
        return value;
    }
    if (Array.isArray(value)) {
        return value;
    }
    if (typeof value.__r__ === 'string') {
        const target = realized[value.__r__];
        if (target === undefined) {
            throw new Error(`restoreFromBlob: dangling ref __r__='${value.__r__}'`);
        }
        return target;
    }
    if (typeof value.__inject__ === 'string') {
        return _resolveInjection(value, ctx);
    }
    if (typeof value.__t__ === 'string') {
        switch (value.__t__) {
            case 'Number':
                return Number(value.value);
            case 'BigInt':
                return BigInt(value.value);
            default:
                return value;
        }
    }
    return value;
}

function _resolveInjection(spec, ctx) {
    const ctxRef = ctx || {};
    switch (spec.__inject__) {
        case 'card-data-by-id': {
            const cardId = spec.cardId;
            if (typeof cardId !== 'string') {
                return null;
            }
            if (ctxRef.cardData && ctxRef.cardData[cardId]) {
                return ctxRef.cardData[cardId];
            }
            return null;
        }
        case 'game-card-data':
            return ctxRef.cardData || null;
        case 'router':
            return ctxRef.router || _DEFAULT_ROUTER;
        default:
            return null;
    }
}

const _DEFAULT_ROUTER = {
    gameWon: () => {},
    playerLeft: () => {},
    handleError: (_game, error) => {
        throw error;
    }
};

function _eagerLoadDirectory(dirPath) {
    let entries;
    try {
        entries = fs.readdirSync(dirPath, { withFileTypes: true });
    } catch (_e) {
        return;
    }
    for (const entry of entries) {
        const fullPath = path.join(dirPath, entry.name);
        if (entry.isDirectory()) {
            if (entry.name === 'cards') {
                _eagerLoadCardsDirectory(fullPath);
                continue;
            }
            _eagerLoadDirectory(fullPath);
            continue;
        }
        if (!entry.isFile() || !entry.name.endsWith('.js')) {
            continue;
        }
        try {
            const mod = require(fullPath);
            _registerExportedClasses(mod);
        } catch (_e) {
            // ignore — some modules are not requireable in isolation
        }
    }
}

function _eagerLoadCardsDirectory(dirPath) {
    try {
        const cardsIndex = require(dirPath);
        if (cardsIndex && typeof cardsIndex === 'object') {
            for (const key of Object.keys(cardsIndex)) {
                const ctor = cardsIndex[key];
                if (typeof ctor === 'function' && typeof ctor.name === 'string') {
                    registerClass(ctor.name, ctor);
                }
            }
        }
    } catch (_e) {
        // ignore
    }
}

function _registerExportedClasses(mod) {
    if (typeof mod === 'function' && typeof mod.name === 'string' && mod.name.length > 0) {
        registerClass(mod.name, mod);
        return;
    }
    if (mod && typeof mod === 'object') {
        for (const key of Object.keys(mod)) {
            const value = mod[key];
            if (
                typeof value === 'function' &&
                typeof value.name === 'string' &&
                value.name.length > 0
            ) {
                registerClass(value.name, value);
            }
        }
    }
}

let _eagerLoaded = false;

function eagerLoadKeytekiClasses() {
    if (_eagerLoaded) {
        return;
    }
    _eagerLoaded = true;
    _eagerLoadDirectory(KEYTEKI_GAME_DIR);
}

// Eager loading was previously enabled here but caused side-effect issues
// when keyteki modules were require()'d in an unexpected order. The walker
// registers classes lazily at snapshot time via registerClass(), which is
// sufficient for in-process snapshot/restore. For cross-process restore
// (where a fresh process must rehydrate a blob), call eagerLoadKeytekiClasses()
// explicitly before restoreFromBlob.

module.exports = {
    SCHEMA_VERSION,
    buildBlobSnapshot,
    restoreFromBlob,
    registerClass,
    getRegisteredClass,
    eagerLoadKeytekiClasses,
    hasActiveInertPrompt
};
