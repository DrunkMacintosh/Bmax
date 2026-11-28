"""One-time export of the emotion model from a torch state_dict (.pth) to ONNX
(model_weights.onnx), which is what the app serves with onnxruntime.

Model: InceptionResNetV1 (VGGFace2 backbone) + 3-class head, trained in
github.com/DrunkMacintosh/EFFICIENTNET_B0-for-emotion-recognition-of-FER-2013-dataset
(v7: 88.90% test accuracy with flip TTA). The weights file is
`v7/face_emotion_v7.pth` in the Hugging Face repo Hieule1/face-emotion-retrain.
It is ~112 MB, over GitHub's 100 MB file limit, so it is NOT committed here.

The exported graph includes test-time augmentation: it averages the logits of the
image and its horizontal mirror, exactly how the model was evaluated. Input is a
(N, 3, 160, 160) float32 tensor scaled to [-1, 1]; output is (N, 3) logits in the
order Happy, Neutral, Sad.

This is a DEV tool, not part of the runtime. torch is intentionally NOT in
requirements.txt (the app uses onnxruntime). Run once and commit the .onnx:

    pip install torch torchvision onnx onnxruntime
    pip install facenet-pytorch --no-deps
    python tools/convert_to_onnx.py path/to/face_emotion_v7.pth
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from facenet_pytorch import InceptionResnetV1

BASE = Path(__file__).resolve().parent.parent
ONNX = BASE / "model_weights.onnx"
IMG_SIZE = 160


class FaceEmotionNet(nn.Module):
    """Same layout as the training script, so the state_dict loads strictly."""

    def __init__(self, num_classes: int = 3):
        super().__init__()
        # classify=False: forward() returns the 512-d face embedding.
        self.backbone = InceptionResnetV1(pretrained=None, classify=False)
        # Training built the backbone with pretrained='vggface2', which adds this
        # 8631-identity layer. forward() never uses it, but it is in the checkpoint,
        # so recreate it for a strict load (the ONNX export drops it).
        self.backbone.logits = nn.Linear(512, 8631)
        self.head = nn.Sequential(nn.Dropout(0.3), nn.Linear(512, num_classes))

    def forward(self, x):
        return self.head(self.backbone(x))


class WithFlipTTA(nn.Module):
    def __init__(self, model: nn.Module):
        super().__init__()
        self.model = model

    def forward(self, x):
        return (self.model(x) + self.model(torch.flip(x, dims=[3]))) * 0.5


def build_model(pth: Path) -> nn.Module:
    model = FaceEmotionNet()
    state = torch.load(pth, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    model.eval()
    return WithFlipTTA(model).eval()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pth", type=Path, help="trained weights, e.g. face_emotion_v7.pth")
    ap.add_argument("--out", type=Path, default=ONNX)
    args = ap.parse_args()

    model = build_model(args.pth)
    dummy = torch.randn(1, 3, IMG_SIZE, IMG_SIZE)
    # dynamo=False -> legacy TorchScript exporter, which embeds weights inline so
    # the result is a single self-contained .onnx (no external .data sidecar).
    torch.onnx.export(
        model, dummy, str(args.out),
        input_names=["input"], output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=13,
        dynamo=False,
    )
    size_mb = args.out.stat().st_size / 1e6
    print(f"Exported {args.out} ({size_mb:.1f} MB)")

    # Sanity check: ONNX output must match torch output (and pick the same class).
    import onnxruntime as ort

    def softmax(x):
        e = np.exp(x - x.max())
        return e / e.sum()

    sess = ort.InferenceSession(str(args.out), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0].name
    rng = np.random.default_rng(0)
    agree, max_prob_diff = 0, 0.0
    for _ in range(30):
        x = rng.uniform(-1, 1, (1, 3, IMG_SIZE, IMG_SIZE)).astype(np.float32)
        with torch.no_grad():
            t = model(torch.from_numpy(x)).numpy()[0]
        o = sess.run(None, {inp: x})[0][0]
        agree += int(np.argmax(t) == np.argmax(o))
        max_prob_diff = max(max_prob_diff, float(np.abs(softmax(t) - softmax(o)).max()))
    print(f"argmax agreement: {agree}/30 | max softmax prob diff: {max_prob_diff:.5f}")
    assert agree == 30, "predictions diverge from torch — conversion failed"
    assert max_prob_diff < 1e-3, "probabilities diverge from torch — conversion failed"
    if size_mb > 95:
        print("WARNING: file is close to GitHub's 100 MB limit.")
    print("Sanity check passed.")


if __name__ == "__main__":
    main()
