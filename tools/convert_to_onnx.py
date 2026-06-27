"""One-time export of the EfficientNet-B0 emotion model from the torch
state_dict (model_weights.pth) to ONNX (model_weights.onnx).

This is a DEV tool, not part of the runtime. It requires torch + torchvision
installed locally (they are intentionally NOT in requirements.txt — the app runs
inference via onnxruntime instead). Run once and commit the resulting .onnx:

    pip install torch torchvision onnx onnxruntime
    python tools/convert_to_onnx.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torchvision import models

BASE = Path(__file__).resolve().parent.parent
PTH = BASE / "model_weights.pth"
ONNX = BASE / "model_weights.onnx"


def build_model() -> nn.Module:
    model = models.efficientnet_b0(weights=None)
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.2, inplace=True),
        nn.Linear(1280, 3),
    )
    state = torch.load(PTH, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    model.eval()
    return model


def main() -> None:
    model = build_model()
    dummy = torch.randn(1, 3, 224, 224)
    # dynamo=False -> legacy TorchScript exporter, which embeds weights inline so
    # the result is a single self-contained .onnx (no external .data sidecar).
    torch.onnx.export(
        model, dummy, str(ONNX),
        input_names=["input"], output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=13,
        dynamo=False,
    )
    print(f"Exported {ONNX}")

    # Sanity check: ONNX output must match torch output (and pick the same class).
    import onnxruntime as ort

    def softmax(x):
        e = np.exp(x - x.max())
        return e / e.sum()

    sess = ort.InferenceSession(str(ONNX), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0].name
    rng = np.random.default_rng(0)
    agree, max_prob_diff = 0, 0.0
    for _ in range(30):
        x = rng.standard_normal((1, 3, 224, 224)).astype(np.float32)
        with torch.no_grad():
            t = model(torch.from_numpy(x)).numpy()[0]
        o = sess.run(None, {inp: x})[0][0]
        agree += int(np.argmax(t) == np.argmax(o))
        max_prob_diff = max(max_prob_diff, float(np.abs(softmax(t) - softmax(o)).max()))
    # The app uses softmax probabilities + argmax, so those are what must match.
    # Raw logits can differ by a constant offset that softmax cancels.
    print(f"argmax agreement: {agree}/30 | max softmax prob diff: {max_prob_diff:.4f}")
    assert agree == 30, "predictions diverge from torch — conversion failed"
    assert max_prob_diff < 1e-2, "probabilities diverge from torch — conversion failed"
    print("Sanity check passed.")


if __name__ == "__main__":
    main()
