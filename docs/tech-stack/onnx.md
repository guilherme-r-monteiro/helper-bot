# ONNX & ONNX Runtime — Tech Stack Reference

**Pinned versions:** `onnx >= 1.17`, `onnxruntime >= 1.20` (Python), `onnxruntime-node >= 1.20` (Node).
**Fetched:** 2026-05-05
**Canonical docs:**
- ONNX format: <https://onnx.ai/onnx/>
- ONNX Runtime (Python): <https://onnxruntime.ai/docs/api/python/>
- ONNX Runtime Node: <https://onnxruntime.ai/docs/get-started/with-javascript/node.html>
- npm package: <https://www.npmjs.com/package/onnxruntime-node>

---

## Why ONNX (the cross-language boundary)

Train in Python (PyTorch). Inference at live-play time runs in Node alongside keyteki, with no Python in the latency hot path. ONNX is the export format that bridges them. This boundary is REQ-019.

## Project-specific patterns

### Export from PyTorch

```python
torch.onnx.export(
    model,
    dummy_input,
    out_path,
    input_names=["state"],
    output_names=["policy_logits", "value"],
    dynamic_axes={"state": {0: "batch"}},
    opset_version=20,
)
```

Acceptance test (REQ-019): export a fixed checkpoint, run a fixed test state through both PyTorch and `onnxruntime-node`, assert outputs match within `1e-4` absolute tolerance.

### Inference in Node (live-play + local-lobby adapters)

```javascript
const ort = require('onnxruntime-node');

const session = await ort.InferenceSession.create('releases/v1/policy.onnx');
const tensor = new ort.Tensor('float32', encodedState, [1, STATE_DIM]);
const { policy_logits, value } = await session.run({ state: tensor });
```

The Node wrapper lives in `node/src/inference/` and exposes a single async function `predict(state) -> { policyLogits, value }`. Engine adapters depend on this interface; the underlying ONNX session is constructed once at process start.

### Inference bundle (released artifact)

Per REQ-005 outputs §5.5: `releases/<version>/` contains:
- `policy.onnx` — the exported model
- `state-encoder.json` — the deterministic state-encoding schema (card vocabulary, feature layout, dimensions)
- `manifest.json` — version, training run ID, git commit, evaluation summary

The Node inference code reads `state-encoder.json` to know how to encode game state; this is how the encoder definition crosses the language boundary.

## Gotchas

- **Opset version drift.** `onnxruntime-node` lags Python ORT by 1-2 opsets. If export fails to load in Node, downgrade `opset_version` first.
- **Dynamic axes are mandatory** for variable batch sizes — without them, exported models accept only batch-size-1.
- **No control flow ops in the export graph.** Loops and `if`-conditioned branches in the encoder must run *outside* the model (in Python encoder code at training; in JS encoder code at inference). The model is a pure tensor function.
- **Memory:** `onnxruntime-node` does NOT release GPU memory between sessions. Create one session per process, never per game.
- **Native binary:** `onnxruntime-node` ships prebuilt binaries for major platforms but not Alpine. Use Debian-based Docker base if containerized.

## When to query context7

For specific API surface, query `/microsoft/onnxruntime` (Python) or check the Node docs URL above. Update this file with project-specific gotchas as we hit them.
