# PyTorch — Tech Stack Reference

**Pinned version:** PyTorch 2.5+ (CUDA 12.x for the RTX 3050 / RTX 4000 Ada path).
**Fetched:** 2026-05-05
**Canonical docs:** <https://pytorch.org/docs/stable/>
**Context7 ID:** `/pytorch/pytorch` (use `query-docs` for specific API questions during implementation).

---

## Why PyTorch (vs JAX, TF)

Maximum SOTA RL / AlphaZero reference-implementation availability. ONNX export is first-class. The developer wants to learn modern RL — PyTorch is the de-facto research framework.

## Project-specific patterns

### Reproducibility recipe

```python
import os, random
import numpy as np
import torch

def seed_everything(seed: int) -> None:
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
```

REQ-008 acceptance depends on this. CI runs a "two-runs-same-seed" smoke test.

### Model checkpoint contract

Every checkpoint serializes:

```python
torch.save({
    "step": int,
    "model_state_dict": net.state_dict(),
    "optimizer_state_dict": opt.state_dict(),
    "config_hash": str,
    "git_commit": str,
    "seed": int,
}, path)
```

Loading with strict shape match. No bare `state_dict()` saves.

### Training loop shape (AlphaZero-style)

Single canonical loop in `python/src/helperbot/application/train_policy.py`. Self-play episodes append to a replay buffer; supervised loss = cross-entropy on MCTS visit distribution + MSE on game outcome.

### Device placement

`torch.device("cuda" if torch.cuda.is_available() else "cpu")` — and CI fails fast if `cuda` was expected and is missing (REQ-007 error handling).

## Gotchas

- **`DataLoader` workers + `fork` start method on Linux** can hang with CUDA. Use `multiprocessing_context="spawn"` for the self-play episode generator.
- **`torch.compile`** speeds inference but breaks ONNX export of certain graphs — keep training-time compile off until we hit a benchmark plateau.
- **NaN losses** in self-play training are usually due to value-target overflow. Clip rewards to [-1, 1] (KeyForge outcome space).
- **Mixed precision (AMP)** on RTX 3050 is unstable for value heads — disable AMP on the value branch.

## When to query context7

For specific APIs (`torch.nn.Transformer`, `torch.distributions.Categorical`, `torch.optim.AdamW` schedulers): use the `query-docs` tool with `/pytorch/pytorch` rather than reproducing dense API docs here.
