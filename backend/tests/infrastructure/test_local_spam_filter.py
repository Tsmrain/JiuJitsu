import pytest
from unittest.mock import MagicMock, patch
import numpy as np
from corpocmente.infrastructure.ai.local_spam_filter import LocalSpamFilter

def _setup_filter(label_probs):
    f = LocalSpamFilter.__new__(LocalSpamFilter)
    f.clf = MagicMock()
    f.clf.predict_proba.return_value = np.array([label_probs])
    f.labels = ["guard", "standing"]
    f.min_bjj_ratio = 0.60
    f.min_interaction_frames = 1
    f.num_frames = 4
    f.yolo = MagicMock()
    return f

def test_bjj_acepta():
    f = _setup_filter([0.92, 0.08])
    with patch.object(f, "_extraer_poses", return_value=([[0]*51], [[0]*51])):
        with patch("cv2.VideoCapture") as m:
            cap = MagicMock(); cap.isOpened.return_value = True
            cap.get.return_value = 100; cap.read.return_value = (True, np.zeros((100,100,3)))
            m.return_value = cap
            assert f.validar_es_jiujitsu("/fake.mp4") is True

def test_standing_rechaza():
    f = _setup_filter([0.05, 0.95])
    with patch.object(f, "_extraer_poses", return_value=([[0]*51], [[0]*51])):
        with patch("cv2.VideoCapture") as m:
            cap = MagicMock(); cap.isOpened.return_value = True
            cap.get.return_value = 100; cap.read.return_value = (True, np.zeros((100,100,3)))
            m.return_value = cap
            assert f.validar_es_jiujitsu("/fake.mp4") is False

def test_sin_personas_rechaza():
    f = _setup_filter([0.5, 0.5])
    with patch.object(f, "_extraer_poses", return_value=None):
        with patch("cv2.VideoCapture") as m:
            cap = MagicMock(); cap.isOpened.return_value = True
            cap.get.return_value = 100; cap.read.return_value = (True, np.zeros((100,100,3)))
            m.return_value = cap
            assert f.validar_es_jiujitsu("/fake.mp4") is False

def test_guard_rechaza_evidencia_insuficiente():
    """Un video con solo 2 frames de interacción (< min_interaction_frames=5) se rechaza aunque ambos sean BJJ."""
    f = LocalSpamFilter.__new__(LocalSpamFilter)
    f.clf = MagicMock()
    f.clf.predict_proba.return_value = np.array([[0.95, 0.05]])
    f.labels = ["guard", "standing"]
    f.min_bjj_ratio = 0.60
    f.min_interaction_frames = 5
    f.num_frames = 10
    f.yolo = MagicMock()

    call_count = {"n": 0}
    def fake_poses(frame):
        call_count["n"] += 1
        # Solo los primeros 2 frames tienen 2 personas
        if call_count["n"] <= 2:
            return [[0]*51], [[0]*51]
        return None

    with patch.object(f, "_extraer_poses", side_effect=fake_poses):
        with patch("cv2.VideoCapture") as m:
            cap = MagicMock(); cap.isOpened.return_value = True
            cap.get.return_value = 100
            cap.read.return_value = (True, np.zeros((100,100,3)))
            m.return_value = cap
            assert f.validar_es_jiujitsu("/fake.mp4") is False


def test_validar_video_dominio_jiujitsu_rechaza_con_vlm_y_cachea(tmp_path):
    """validar_video_dominio_jiujitsu usa Qwen3-VL como juez visual primario y cachea por SHA-256."""
    from corpocmente.application.services import jiujitsu_classifier as jc

    video_fake = tmp_path / "ballet_test.mov"
    video_fake.write_bytes(b"fake mov bytes for domain cache test")
    jc._DOMAIN_CACHE.clear()

    with patch("corpocmente.infrastructure.ai.local_vlm_adapter.LocalVLMAdapter", return_value=MagicMock()), \
         patch.object(jc, "clasificar_video_jiujitsu", return_value={"es_jiujitsu": False, "score": 0.0, "frames_si": 0, "frames_total": 6}) as mock_clf:
        res1 = jc.validar_video_dominio_jiujitsu(video_fake)
        res2 = jc.validar_video_dominio_jiujitsu(video_fake)

    assert res1["es_jiujitsu"] is False
    assert res1["metodo"] == "qwen3_vl"
    assert res2 == res1
    mock_clf.assert_called_once()


def test_primer_frame_y_validar_spam_rechazan_video_no_jiujitsu_con_422():
    """Tanto /evaluaciones/validar-spam como /evaluaciones/primer-frame rechazan videos no BJJ con 422."""
    from fastapi.testclient import TestClient
    from corpocmente.main import app
    from corpocmente.ui.api.auth_routes import _sign_token

    client = TestClient(app)
    token = _sign_token({"uid": "00000000-0000-0000-0000-000000000001", "role": "profesor", "email": "p@test.com", "sucursal_id": "00000000-0000-0000-0000-000000000001"})
    headers = {"Authorization": f"Bearer {token}"}

    with patch("corpocmente.application.services.jiujitsu_classifier.validar_video_dominio_jiujitsu", return_value={"es_jiujitsu": False, "metodo": "qwen3_vl", "score": 0.0}):
        r_spam = client.post(
            "/api/v1/evaluaciones/validar-spam",
            headers=headers,
            files={"video": ("Bailarina de Ballet.mov", b"video bytes", "video/quicktime")},
        )
        assert r_spam.status_code == 422

        r_pf = client.post(
            "/api/v1/evaluaciones/primer-frame",
            headers=headers,
            files={"video": ("Bailarina de Ballet.mov", b"video bytes", "video/quicktime")},
        )
        assert r_pf.status_code == 422
