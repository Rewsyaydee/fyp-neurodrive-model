# NeuroDrive Core Package

This package contains the signal-processing code used by the FYP2 pipeline. It is
independent of Flask, LSL, and the dashboard so that it can be tested offline and
reused by the recorder, the analysis scripts, and the web application.

## Modules

| Module | Purpose |
|---|---|
| `features.py` | Per-channel filtering, Welch PSD, relative band power, TBR, alpha/theta, FAA, RASM/DASM, and the 29-feature primary vector. |
| `artifacts.py` | Flat/rail/amplitude checks, per-channel quality scores and reasons, and epoch-level quality records. |
| `signal_gate.py` | Preflight clean-signal accumulator used before auto-starting the protocol. |

## Quick example

```python
import numpy as np
from neurodrive.features import FeatureExtractor

fs = 256.0
epoch = np.random.randn(4, 512)  # AF7, AF8, TP9, TP10
extractor = FeatureExtractor()
features = extractor.extract(epoch, fs)
primary_vector = extractor.transform_primary(epoch, fs)
print(len(features), primary_vector.shape)  # 72, (29,)
```

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use synthetic sine waves with known frequency content. They do not
require a headset.

## Design notes

- Data shape is `(channels, samples)`, channel order `AF7, AF8, TP9, TP10`.
- Offline analysis uses zero-phase filtering. For live causal use, pass
  `zero_phase=False` and manage filter state in the caller.
- The 29 primary features are: 20 relative band powers, 8 ratio features, and
  FAA. Absolute power and RASM/DASM are retained for descriptive and sensitivity
  analyses.
- OpenMuse decodes EEG with `EEG_SCALE = 1450.0 / 16383.0` into 0–1450 µV
  unipolar values (midpoint ~725 µV). The raw CSV keeps these values; filtering
  removes the DC offset. Raw rail checks use `1450`, while peak-to-peak
  amplitude checks run on the filtered epoch.
- These are research features, not clinical biomarkers.
