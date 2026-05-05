# keyteki Engine — Integration Reference

**Source:** `keyteki/` working copy in this repo.
**Canonical:** <https://github.com/keyteki/keyteki>
**Synthesized from:** `keyteki/AGENTS.md`, `keyteki/server/AGENTS.md`, `keyteki/test/AGENTS.md`, direct source inspection 2026-05-05.

This is **the most important integration reference in the project**. Every engine adapter (headless / local-lobby / live) consumes keyteki — so understanding its surface is the difference between a clean port and a leaky one.

---

## Repo layout (what we care about)

```
keyteki/
├── server/
│   ├── game/
│   │   ├── game.js              ← Game class — main controller; constructable directly
│   │   ├── player.js            ← Player class — hand, deck, archives, creatures, artifacts
│   │   ├── Card.js              ← Base card class
│   │   ├── EffectEngine.js      ← Persistent effects
│   │   ├── GameActions/         ← Atomic actions (deal damage, draw, capture, etc.)
│   │   └── cards/<Set>/         ← Per-card implementations (one .js per card)
│   ├── lobby.js                 ← socket.io server; auth + matchmaking
│   ├── gamenode/                ← Per-game process orchestration
│   └── socket.js                ← Wraps socket.io socket with auth context
├── test/
│   └── helpers/
│       ├── gameflowwrapper.js          ← Constructs Game without lobby/gamenode (← THIS is our headless adapter foundation)
│       ├── playerinteractionwrapper.js ← High-level player methods (over Game.cardClicked / Game.menuButton)
│       ├── deckbuilder.js              ← Deck construction from card data
│       └── integrationhelper.js        ← Test-harness setup that vitest specs use
├── keyteki-json-data/packs/<Set>.json  ← Card metadata; top-level `cards` array
└── docs/                               ← Engine-internal docs (game-actions, keywords, etc.)
```

## Three integration modes — same logical port

### a. Headless (REQ-001) — direct in-process Game construction

Foundation: lift `keyteki/test/helpers/gameflowwrapper.js`. It does:

```javascript
const Game = require('./server/game/game.js');

const router = {
    gameWon: () => {},
    playerLeft: () => {},
    handleError: (game, error) => { throw error; }
};
const details = { name: 'bot-game', id: 1, owner: 'bot', saveGameId: 1, players: [/* 2 players */] };
const game = new Game(details, { router, cardData });
game.started = true;
```

Then drive the game by calling `game.cardClicked(playerName, cardId)` and `game.menuButton(playerName, arg, uuid, method)`. The Game emits state updates that the adapter polls.

**Our headless adapter wraps this in a Node CLI that pytest's integration tests subprocess into.** No socket layer. No lobby. Pure function: state in, state + action result out.

### b. Local lobby (REQ-002) — socket.io client to local keyteki

Run keyteki via `docker-compose up --build` or `npm run dev:db && npm run dev:lobby && npm run dev:gamenode`. Web client at `http://localhost:4000`. Test accounts: `test0`/`test1`, password `password`.

Bot connects as a socket.io client speaking keyteki's lobby protocol. Same protocol as the React client — `socket.on('authenticate', ...)`, then game-creation events, then per-game events.

**Our local-lobby adapter is a socket.io client that authenticates as a bot user, joins/creates a lobby, and forwards game state to the same decision interface used by the headless adapter.**

### c. Live thecrucible.online (REQ-003) — same socket protocol, public host

Identical to (b) but with the public URL and real credentials. Coordinated with keyteki maintainers (Discord channel `#development`) before deployment.

## Game class — key methods (the action surface)

From `server/game/game.js`:

| Method | Signature | Purpose |
|--------|-----------|---------|
| `new Game(details, options)` | constructor | Construct; `options.router` is required |
| `cardClicked(playerName, cardId)` | line 323 | Player chooses/plays a card |
| `menuButton(playerName, arg, uuid, method)` | line 769 | Player picks a menu prompt option (e.g. choose a house) |
| `emitEvent(eventName, params)` | line 1021 | Internal event emission — we read this to observe state |
| `started` | property | Set to true after setup; controls whether actions are accepted |

Action enumeration is **prompt-driven**: at any decision point, the engine has set up a "current prompt" describing what the active player must choose (a card, a menu option, etc.). The adapter reads the prompt to know the legal action space, picks an action, and calls `cardClicked` or `menuButton`.

## Card data

JSON at `keyteki-json-data/packs/<Set>.json`, top-level `cards` array. Query with `jq`:

```bash
jq '.cards[] | select(.id == "dark-discovery")' keyteki/keyteki-json-data/packs/DT.json
```

Card identity = `card.id`. The bot's observation encoder must produce a defined embedding for every `card.id` in every pack we enable (REQ-007).

## Sets directory layout

Implementations are in `server/game/cards/<set-prefix>/<CardName>.js`. Set prefixes seen: `01-Core`, `04-MM`, `12-PV`, `DT`, etc.

## Test framework

**vitest** (config: `keyteki/vitest.config.mjs`). Run with `DEBUG_TEST=1 npm test`. Our Node-side E2E tests will be vitest specs colocated under `node/test/`, reusing `keyteki/test/helpers/` for the engine harness.

## Gotchas / things that bit prior bots in card games generally

- **`Game` is stateful and `EventEmitter`-based.** Don't share a Game across games — construct one per game.
- **The action prompt can be "wait for opponent"**, not just "your turn." The adapter must distinguish "active player must act" from "just observe." Failure to handle this is the most common adapter bug in card-game RL.
- **Forced abilities and triggered effects open sub-prompts.** A single "play a card" action can spawn 3-5 sub-prompts before control returns to normal flow. Adapter must handle prompt chains, not just per-turn actions.
- **Anomalies / Evil Twin / House-shifted variants** are distinct card identities even though their abilities mirror originals. Encoder must treat each `card.id` as distinct.
- **Adaptive / sealed formats** use chains and bidding (see `keyteki/server/game/game.js:35` — `this.adaptive`). v1 stays on standard archon; sealed is out of scope.
- **`router.handleError`** is keyteki's panic channel. Our headless adapter sets it to throw — any engine-internal error becomes a failed game with full stack.

## Coordination requirement

REQ-003 (live deployment) requires a heads-up to the keyteki maintainers via Discord (`#development`) before connecting a bot to the public server. This is captured as a Phase-pre-launch task in the backlog, not a coding blocker for the rest of the work.
