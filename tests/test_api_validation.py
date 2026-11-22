from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


client = TestClient(app)


class FakePredictionService:
    def predict(self, image_bytes):
        return {
            "ai_status": "selesai",
            "photo_status": "layak_dinilai",
            "lighting_class": "redup",
            "confidence": 0.91,
            "model_version": "test-model",
            "message": "Foto berhasil dianalisis.",
        }




def image_bytes(format_name: str = "JPEG") -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (32, 32), color="navy").save(buffer, format=format_name)
    return buffer.getvalue()


def test_validate_returns_complete_backend_contract_for_valid_jpeg(monkeypatch):
    monkeypatch.setattr("app.api.routes.prediction_service", FakePredictionService())
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("road.jpg", image_bytes(), "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == response.json()["request_id"]
    assert response.json()["ai_status"] == "selesai"
    assert response.json()["lighting_class"] == "redup"
    assert response.json()["confidence"] == 0.91
    assert response.json()["photo_status"] == "layak_dinilai"
    assert response.json()["success"] is True
    assert response.json()["request_id"]
    assert response.json()["message"] == "Foto berhasil dianalisis."


def test_validate_rejects_unsupported_media_type():
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("notes.txt", b"not an image", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_validate_rejects_invalid_image_content():
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("fake.jpg", b"not an image", "image/jpeg")},
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_IMAGE"


def test_validate_requires_service_token_when_configured(monkeypatch):
    monkeypatch.setattr("app.api.routes.AI_SERVICE_TOKEN", "test-secret")
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("road.jpg", image_bytes(), "image/jpeg")},
    )

    assert response.status_code == 401
    assert response.json()["error_code"] == "UNAUTHORIZED"


def test_validate_accepts_configured_service_token(monkeypatch):
    monkeypatch.setattr("app.api.routes.AI_SERVICE_TOKEN", "test-secret")
    monkeypatch.setattr("app.api.routes.prediction_service", FakePredictionService())
    response = client.post(
        "/api/v1/ai/validate",
        headers={"Authorization": "Bearer test-secret"},
        files={"image": ("road.jpg", image_bytes(), "image/jpeg")},
    )

    assert response.status_code == 200


def test_validate_rejects_upload_over_hard_limit(monkeypatch):
    monkeypatch.setattr("app.api.routes.MAX_UPLOAD_SIZE_BYTES", 16)
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("road.jpg", b"x" * 17, "image/jpeg")},
    )

    assert response.status_code == 413
    assert response.json()["error_code"] == "FILE_TOO_LARGE"


def test_validate_rejects_configured_limit_above_hard_cap(monkeypatch):
    monkeypatch.setattr("app.core.config.os.getenv", lambda key, default=None: "20" if key == "MAX_UPLOAD_SIZE_MB" else default)
    import importlib
    from app.core import config

    importlib.reload(config)
    assert config.MAX_UPLOAD_SIZE_MB == 10


def test_validate_rejects_mime_and_actual_format_mismatch():
    response = client.post(
        "/api/v1/ai/validate",
        files={"image": ("road.png", image_bytes("PNG"), "image/jpeg")},
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_IMAGE"
