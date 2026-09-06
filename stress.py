from __future__ import annotations

from pathlib import Path
from typing import Any

import h5py
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
STRESS_MODEL_PATH = BASE_DIR / "lam_model.h5"

STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]

# 20 survey items for frontend rendering
FEATURE_CONFIG: list[dict[str, Any]] = [
    {'name': 'q1', 'label': 'Câu 1', 'question': 'Trong 1 tuần gần đây, bạn có cảm thấy áp lực vì bài tập hoặc kiểm tra không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q2', 'label': 'Câu 2', 'question': 'Bạn có thấy khó tập trung khi học không?', 'type': 'range', 'min': 0, 'max': 4, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q3', 'label': 'Câu 3', 'question': 'Bạn có cảm thấy mệt mỏi dù không làm việc nặng không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q4', 'label': 'Câu 4', 'question': 'Bạn có khó ngủ hoặc ngủ không ngon không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q5', 'label': 'Câu 5', 'question': 'Bạn có thấy lo lắng trước các kỳ thi hoặc bài thuyết trình không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q6', 'label': 'Câu 6', 'question': 'Bạn có thấy chán học hoặc mất hứng thú học tập không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q7', 'label': 'Câu 7', 'question': 'Bạn có cảm thấy mình đang phải cố gắng quá sức để theo kịp việc học không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q8', 'label': 'Câu 8', 'question': 'Bạn có hay suy nghĩ tiêu cực về kết quả học tập của mình không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q9', 'label': 'Câu 9', 'question': 'Bạn có cảm thấy áp lực từ kỳ vọng của gia đình hoặc thầy cô không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q10', 'label': 'Câu 10', 'question': 'Bạn có thấy khó cân bằng giữa học tập và nghỉ ngơi không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q11', 'label': 'Câu 11', 'question': 'Bạn có thấy cơ thể căng cứng, đau đầu hoặc hồi hộp khi học không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q12', 'label': 'Câu 12', 'question': 'Bạn có dễ cáu gắt hoặc khó chịu trong thời gian gần đây không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q13', 'label': 'Câu 13', 'question': 'Bạn có thấy mình học lâu nhưng hiệu quả không cao không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q14', 'label': 'Câu 14', 'question': 'Bạn có cảm thấy sợ mắc lỗi hoặc sợ bị đánh giá kém không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q15', 'label': 'Câu 15', 'question': 'Bạn có hay trì hoãn việc học vì cảm thấy quá tải không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q16', 'label': 'Câu 16', 'question': 'Bạn có cảm thấy khó thư giãn ngay cả khi đã nghỉ không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q17', 'label': 'Câu 17', 'question': 'Bạn có thấy khối lượng việc học mỗi ngày là quá nhiều không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q18', 'label': 'Câu 18', 'question': 'Bạn có cảm thấy áp lực khi so sánh bản thân với bạn bè không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q19', 'label': 'Câu 19', 'question': 'Bạn có thấy dễ nản khi gặp bài khó hoặc điểm chưa tốt không?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Không', 'right_label': 'Rất nhiều'},
    {'name': 'q20', 'label': 'Câu 20', 'question': 'Nhìn chung, bạn đánh giá mức căng thẳng học tập hiện tại của mình như thế nào?', 'type': 'range', 'min': 0, 'max': 5, 'step': 1, 'left_label': 'Rất thấp', 'right_label': 'Rất cao'},
]

# Survey field name -> (min, max), the single source of truth for each
# field's own valid range (they are not all 0-5: q2 caps at 4). Derived once
# from FEATURE_CONFIG so callers that need per-field bounds -- the demo's
# server-side validator and its synthetic-answer generator -- read the same
# values the frontend renders instead of each re-deriving their own copy.
FEATURE_RANGES: dict[str, tuple[int, int]] = {
    item['name']: (item['min'], item['max']) for item in FEATURE_CONFIG
}


class H5DenseSurveyModel:
    def __init__(self, path: Path):
        self.path = path
        self.weights: list[np.ndarray] = []
        self.biases: list[np.ndarray] = []
        self.available = False
        if not path.exists():
            print(f"[WARN] Không tìm thấy file mô hình stress: {path}")
            return
        try:
            self.weights, self.biases = self._load_parameters(path)
            self.available = True
        except Exception as exc:  # pragma: no cover - safe fallback path
            print(f"[WARN] Không load được mô hình stress: {exc}")

    @staticmethod
    def _load_parameters(path: Path) -> tuple[list[np.ndarray], list[np.ndarray]]:
        with h5py.File(path, 'r') as f:
            root = f['model_weights']
            dense_names = sorted([name for name in root.keys() if name.startswith('dense_')], key=lambda x: int(x.split('_')[1]))
            weights: list[np.ndarray] = []
            biases: list[np.ndarray] = []
            for name in dense_names:
                # keras 3 saved layout in this file: model_weights/dense_x/sequential_x/dense_x/{kernel,bias}
                layer_group = root[name]
                subgroups = list(layer_group.keys())
                if not subgroups:
                    continue
                seq_group = layer_group[subgroups[0]]
                final_group = seq_group[name]
                weights.append(np.array(final_group['kernel'], dtype=np.float32))
                biases.append(np.array(final_group['bias'], dtype=np.float32))
        if not weights:
            raise RuntimeError('Không đọc được trọng số từ file lam_model.h5')
        return weights, biases

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if not self.available:
            raise RuntimeError(
                "Mô hình stress chưa sẵn sàng. Kiểm tra file lam_model.h5 và cài h5py."
            )
        output = x.astype(np.float32)
        for i, (w, b) in enumerate(zip(self.weights, self.biases)):
            output = output @ w + b
            if i < len(self.weights) - 1:
                output = np.maximum(output, 0.0)  # ReLU
        output = output - np.max(output, axis=1, keepdims=True)
        exp = np.exp(output)
        probs = exp / np.sum(exp, axis=1, keepdims=True)
        return probs


def normalize_survey_input(payload: dict[str, Any]) -> np.ndarray:
    values: list[float] = []
    for item in FEATURE_CONFIG:
        name = item['name']
        raw = payload.get(name, 0)
        try:
            values.append(float(raw))
        except (TypeError, ValueError):
            values.append(0.0)
    arr = np.array(values, dtype=np.float32).reshape(1, -1)
    if arr.shape[1] != 20:
        raise ValueError('Mô hình stress cần đúng 20 đầu vào.')
    return arr


stress_model = H5DenseSurveyModel(STRESS_MODEL_PATH)
