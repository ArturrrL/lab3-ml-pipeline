"""Інтеграційні тести сервісу (pytest + requests) проти запущеного контейнера.

    API_URL=http://localhost:8000 pytest tests/ -v --junitxml=test-results/junit.xml
"""
from __future__ import annotations

import io
import json
import math
import os
import struct
import wave
from pathlib import Path

import pytest
import requests

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
SAMPLES = Path(__file__).resolve().parent.parent / "samples"
EXPECTED = json.loads((SAMPLES / "expected.json").read_text(encoding="utf-8"))
TIMEOUT = 10


def make_wav(seconds: float, sr: int = 16000, channels: int = 1, freq: float = 440.0) -> bytes:
    """Синусоїда у WAV (PCM16) без numpy."""
    n = int(seconds * sr)
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / sr))) * channels for i in range(n)
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(frames)
    return buf.getvalue()


def post_file(name: str, data: bytes, ctype: str = "audio/wav") -> requests.Response:
    return requests.post(f"{API_URL}/predict", files={"file": (name, data, ctype)}, timeout=TIMEOUT)


@pytest.fixture(scope="session")
def model_info() -> dict:
    r = requests.get(f"{API_URL}/model-info", timeout=TIMEOUT)
    assert r.status_code == 200
    return r.json()


def test_health():
    r = requests.get(f"{API_URL}/health", timeout=TIMEOUT)
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_model_info_schema(model_info):
    for key in ("architecture", "classes", "num_params", "model_size_kb", "accuracy",
                "model_version", "git_commit"):
        assert key in model_info, key
    assert model_info["classes"] == ["yes", "no", "up", "down"]
    assert model_info["num_params"] > 0
    assert 0 < model_info["model_size_kb"] < 10_000
    assert 0 <= model_info["accuracy"] <= 100


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_predict_schema(name, model_info):
    r = post_file(name, (SAMPLES / name).read_bytes())
    assert r.status_code == 200
    body = r.json()
    assert body["label"] in model_info["classes"]
    assert set(body["probabilities"]) == set(model_info["classes"])
    assert math.isclose(sum(body["probabilities"].values()), 1.0, abs_tol=1e-3)
    assert body["confidence"] == max(body["probabilities"].values())
    assert body["latency_ms"] > 0


def test_predict_resamples_stereo_44k():
    """Стерео 44.1 кГц, 0.5 с: сервіс сам зводить у моно, ресемплить і доповнює до 1 с."""
    r = post_file("tone.wav", make_wav(0.5, sr=44100, channels=2))
    assert r.status_code == 200


def test_bad_file_returns_400():
    r = post_file("bad.txt", (SAMPLES / "bad.txt").read_bytes(), "text/plain")
    assert r.status_code == 400


def test_empty_file_returns_400():
    assert post_file("empty.wav", b"").status_code == 400


def test_too_long_audio_returns_400():
    assert post_file("long.wav", make_wav(11.0, sr=8000)).status_code == 400


def test_missing_file_returns_422():
    r = requests.post(f"{API_URL}/predict", timeout=TIMEOUT)
    assert r.status_code == 422


def test_openapi_docs_available():
    assert requests.get(f"{API_URL}/docs", timeout=TIMEOUT).status_code == 200
