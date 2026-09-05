# Tennis Momentum Dynamics

Start with [the current handover](HANDOVER.md) and [handover history](handoffs/CHANGELOG.md).
The versioning workflow is in [handoffs/README.md](handoffs/README.md).

The Python project is in [`reproduction_bundle`](reproduction_bundle/README.md).

The production research path remains gated. A separate real-data demonstration is available:
**UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE**.

```bash
cd reproduction_bundle
make unsafe-demo
```

This target explicitly supplies `--allow-known-leakage`. See
[the demonstration instructions](reproduction_bundle/docs/unsafe_demo.md) for environment setup,
source acquisition, safeguards, outputs, and verification.

Raw licensed datasets, local environments and generated runs are excluded from Git.
