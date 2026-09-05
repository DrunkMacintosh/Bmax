from __future__ import annotations

import io
import os
from pathlib import Path

import numpy as np
from flask import Flask, jsonify, render_template, request
from PIL import Image

import db
from auth_routes import create_auth_blueprint
from demo_routes import create_demo_blueprint
from diary_routes import create_diary_blueprint
from emotion import EMOTION_LABELS, emotion_model
from rules import combine_rule, emotion_analysis, survey_analysis, survey_recommendations
from stress import FEATURE_CONFIG, STRESS_LABELS, normalize_survey_input, stress_model

# -----------------------------------------------------------------------------
# Paths
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / 'templates'
STATIC_DIR = BASE_DIR / 'static'

# -----------------------------------------------------------------------------
# App
# -----------------------------------------------------------------------------
app = Flask(__name__, template_folder=str(TEMPLATE_DIR), static_folder=str(STATIC_DIR))
# Cap request bodies (face-photo uploads) to limit memory-exhaustion / decompression-bomb risk.
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB

# Session signing key — required for password login. Fail fast if absent.
app.secret_key = os.environ.get('SECRET_KEY')
if not app.secret_key:
    raise RuntimeError('SECRET_KEY chưa được thiết lập. Hãy đặt biến môi trường SECRET_KEY.')
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    # Set COOKIE_SECURE=1 in production (HTTPS); leave off for local http testing.
    SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE', '0') == '1',
    # Don't let browsers cache static JS/CSS — avoids stale diary.js during iteration.
    SEND_FILE_MAX_AGE_DEFAULT=0,
)

# -----------------------------------------------------------------------------
# Auth + diary blueprints. Guarded so the legacy prediction endpoints still boot
# even if DATABASE_URL is not configured.
# -----------------------------------------------------------------------------
try:
    _engine = db.get_engine()
    app.register_blueprint(create_auth_blueprint(_engine))
    app.register_blueprint(create_diary_blueprint(
        _engine, emotion_model, stress_model, combine_rule, normalize_survey_input, STRESS_LABELS,
    ))
except Exception as exc:  # pragma: no cover - surfaced in logs at boot
    print(f'[WARN] Diary database not configured: {exc}')

# Demo mode needs no database, so it registers unconditionally — it stays
# available even when DATABASE_URL is misconfigured.
app.register_blueprint(create_demo_blueprint(
    stress_model, normalize_survey_input, STRESS_LABELS, combine_rule, FEATURE_CONFIG,
))


# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------
@app.get('/')
def home():
    return render_template('diary.html', feature_config=FEATURE_CONFIG)


@app.post('/predict_stress')
def predict_stress():
    try:
        payload = request.get_json(force=True, silent=False) or {}
        x = normalize_survey_input(payload)
        probs = stress_model.predict_proba(x)[0]
        idx = int(np.argmax(probs))
        label = STRESS_LABELS[idx]
        color, icon, analysis = survey_analysis(label)
        return jsonify({
            'ok': True,
            'raw_label': label,
            'level': label,
            'confidence': round(float(probs[idx]) * 100, 2),
            'analysis': analysis,
            'recommendations': survey_recommendations(label),
            'icon': icon,
            'color': color,
            'probabilities': {name: round(float(prob) * 100, 2) for name, prob in zip(STRESS_LABELS, probs)}
        })
    except Exception as exc:
        print(f'[ERROR] predict_stress: {exc}')
        return jsonify({'ok': False, 'message': 'Lỗi dự đoán stress. Vui lòng thử lại.'}), 400


@app.post('/predict_emotion')
def predict_emotion():
    try:
        if 'image' not in request.files:
            return jsonify({'ok': False, 'message': 'Không tìm thấy file ảnh trong request.'}), 400
        file = request.files['image']
        if file.filename == '':
            return jsonify({'ok': False, 'message': 'Bạn chưa chọn ảnh.'}), 400
        image = Image.open(io.BytesIO(file.read()))
        result = emotion_model.predict(image)
        return jsonify({
            'ok': True,
            'raw_label': result['label'],
            'label': result['label'],
            'confidence': result['confidence'],
            'analysis': emotion_analysis(result['label']),
            'probabilities': result['probs']
        })
    except Exception as exc:
        print(f'[ERROR] predict_emotion: {exc}')
        return jsonify({'ok': False, 'message': 'Lỗi dự đoán cảm xúc. Vui lòng thử lại.'}), 400


@app.post('/predict_combined')
def predict_combined():
    try:
        payload = request.get_json(force=True, silent=False) or {}
        survey_label = str(payload.get('survey_label', '')).strip()
        image_label = str(payload.get('image_label', '')).strip()
        if not survey_label or not image_label:
            return jsonify({'ok': False, 'message': 'Cần đủ survey_label và image_label.'}), 400
        data = combine_rule(survey_label, image_label)
        return jsonify({'ok': True, **data})
    except Exception as exc:
        print(f'[ERROR] predict_combined: {exc}')
        return jsonify({'ok': False, 'message': 'Lỗi kết hợp kết quả. Vui lòng thử lại.'}), 400


@app.get('/health')
def health():
    return jsonify({
        'ok': True,
        'stress_model_loaded': True,
        'emotion_model_loaded': emotion_model.path.exists(),
        'emotion_runtime_ready': emotion_model.available,
        'stress_labels': STRESS_LABELS,
        'emotion_labels': EMOTION_LABELS,
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
