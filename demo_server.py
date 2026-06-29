"""Local-only launcher for capturing demo screenshots of MAXA.

Sets safe default env vars and runs the real Flask app against the bundled
SQLite dev DB so the genuine templates/JS/Chart.js render for screen capture.
Not used in production.
"""
from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)  # so sqlite:///diary_dev.db and model files resolve correctly

os.environ.setdefault("SECRET_KEY", "demo-secret-for-screenshots-only-1234567890")
os.environ.setdefault("DATABASE_URL", "sqlite:///diary_dev.db")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from app import app  # noqa: E402  (import after env is set)
from flask import render_template  # noqa: E402
from stress import FEATURE_CONFIG  # noqa: E402


@app.get("/cap")
def capture_page():
    """Serve the real diary template plus the screenshot capture harness."""
    html = render_template("diary.html", feature_config=FEATURE_CONFIG)
    inject = '<script src="/static/capture.js?v=1"></script>\n</body>'
    return html.replace("</body>", inject)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False, use_reloader=False)
