from unittest.mock import MagicMock, patch
from uuid import uuid4
import jwt as pyjwt
import numpy as np
import torch
from fastapi.testclient import TestClient

from corpocmente.config import settings
from corpocmente.main import app
from corpocmente.domain.services.person_selection import (
    determinar_rol_vertical,
    enriquecer_roles_verticales,
    mensaje_rol_incorrecto,
)
from corpocmente.domain.services.session_manager import SessionStateManager
from corpocmente.infrastructure.ai.adapters import YOLOPoseAdapter

client = TestClient(app)


def _make_token(role="alumno", uid=None):
    return pyjwt.encode(
        {"sub": "test_user", "uid": uid or str(uuid4()), "role": role},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def test_determinar_rol_vertical_arriba_y_abajo():
    personas = [
        {"idx": 0, "bbox": [60.0, 480.0, 220.0, 560.0]},   # cy = 520 (abajo)
        {"idx": 1, "bbox": [180.0, 300.0, 340.0, 440.0]},  # cy = 370 (arriba)
    ]
    assert determinar_rol_vertical(personas, 1) == "arriba"
    assert determinar_rol_vertical(personas, 0) == "abajo"
    assert determinar_rol_vertical([personas[0]], 0) is None

    enriquecidas = enriquecer_roles_verticales([dict(p) for p in personas])
    assert enriquecidas[0]["rol"] == "abajo"
    assert enriquecidas[1]["rol"] == "arriba"


def _build_mock_tracked_result(detections):
    r = MagicMock()
    r.orig_img = np.full((720, 1280, 3), 120, dtype=np.uint8)
    arr = np.zeros((len(detections), 17, 3), dtype=np.float32)
    xyxy = []
    tids = []
    confs = []
    for i, (cx, cy, bw, bh, tid) in enumerate(detections):
        for j in range(17):
            arr[i, j] = [cx + (j % 3) * 4, cy - 20.0 + (j // 3) * 4, 0.9]
        xyxy.append([cx - bw / 2.0, cy - bh / 2.0, cx + bw / 2.0, cy + bh / 2.0])
        tids.append(tid)
        confs.append(0.9)
    r.keypoints = MagicMock()
    r.keypoints.data = torch.from_numpy(arr)
    r.boxes = MagicMock()
    r.boxes.__len__.return_value = len(detections)
    r.boxes.id = torch.tensor(tids, dtype=torch.int64)
    r.boxes.xyxy = torch.tensor(xyxy, dtype=torch.float32)
    r.boxes.conf = torch.tensor(confs, dtype=torch.float32)
    return r


def test_extraer_secuencia_respeta_idx_0_y_target_bbox_tras_merge_inicial():
    """
    Reproduce el escenario real de Escape de Guardia:
    - Frame 0 tiene 1 caja fusionada (tid=1, dura 2 frames y desaparece)
    - Frames 2..19 separan tid=2 (arriba, cy=350, área mayor) y tid=4 (abajo, cy=560, área menor)
    Si target_bbox apunta abajo (cy=560), debe elegir tid=4 y NO el dominante de arriba (tid=2).
    Si persona_idx_inicial=0 sin target_bbox, debe elegir idx=0 y no ignorar 0.
    """
    frames = []
    frames.append(_build_mock_tracked_result([(240.0, 440.0, 260.0, 320.0, 1)]))
    frames.append(_build_mock_tracked_result([(240.0, 445.0, 260.0, 320.0, 1)]))
    for _ in range(18):
        # primero arriba (tid=2, área más grande), segundo abajo (tid=4)
        frames.append(_build_mock_tracked_result([
            (260.0, 350.0, 200.0, 180.0, 2),
            (150.0, 560.0, 160.0, 100.0, 4),
        ]))

    mock_model = MagicMock()
    mock_model.track.return_value = frames
    adapter = YOLOPoseAdapter(colab_url="")
    adapter._get_model = MagicMock(return_value=mock_model)

    with patch("os.path.exists", return_value=True), patch("cv2.VideoCapture") as mock_cap:
        cap = MagicMock()
        cap.get.side_effect = lambda prop: 1280.0 if prop == 3 else 720.0
        mock_cap.return_value = cap

        # 1) Selección por target_bbox apuntando abajo (con +15% padding típico de primer-frame)
        res_abajo = adapter.extraer_secuencia(
            "dummy.mp4",
            persona_idx_inicial=1,
            target_bbox=[55.0, 500.0, 245.0, 620.0],
            target_frame_idx=0,
        )
        assert res_abajo["track_id_seleccionado"] == 4

        # 2) Selección por target_bbox apuntando arriba
        res_arriba = adapter.extraer_secuencia(
            "dummy.mp4",
            persona_idx_inicial=0,
            target_bbox=[140.0, 245.0, 380.0, 455.0],
            target_frame_idx=0,
        )
        assert res_arriba["track_id_seleccionado"] == 2

        # 3) Verificar que persona_idx_inicial=0 sin target_bbox elige idx=0 aunque idx=1 tenga mayor área
        frames_idx0 = [
            _build_mock_tracked_result([(150.0, 560.0, 140.0, 90.0, 10), (260.0, 350.0, 260.0, 220.0, 20)])
            for _ in range(10)
        ]
        mock_model.track.return_value = frames_idx0
        res_idx0 = adapter.extraer_secuencia("dummy.mp4", persona_idx_inicial=0)
        assert res_idx0["track_id_seleccionado"] == 10


def test_recuperacion_espacial_post_oclusion_sin_saltar_al_oponente():
    """
    Reproduce Americana (persona de abajo):
    - Frames 0..14: tid=1 (arriba) y tid=2 (abajo). Se elige abajo (tid=2).
    - Frames 15..19: tid=2 queda tapado (solo aparece tid=1 arriba). No debe robar tid=1.
    - Frames 20..29: reaparece el cuerpo de abajo con nuevo ID tid=4 -> recupera 2->4 sin perder track.
    """
    frames = []
    for _ in range(15):
        frames.append(_build_mock_tracked_result([
            (320.0, 240.0, 260.0, 260.0, 1),  # arriba (oponente original)
            (280.0, 460.0, 240.0, 160.0, 2),  # abajo (seleccionado)
        ]))
    for _ in range(5):
        frames.append(_build_mock_tracked_result([
            (310.0, 310.0, 280.0, 260.0, 1),  # oclusión breve sobre el de abajo
        ]))
    for _ in range(10):
        frames.append(_build_mock_tracked_result([
            (320.0, 240.0, 260.0, 260.0, 1),
            (285.0, 455.0, 240.0, 160.0, 4),  # reaparece abajo con nuevo ID=4
        ]))

    mock_model = MagicMock()
    mock_model.track.return_value = frames
    adapter = YOLOPoseAdapter(colab_url="")
    adapter._get_model = MagicMock(return_value=mock_model)

    with patch("os.path.exists", return_value=True), patch("cv2.VideoCapture") as mock_cap:
        cap = MagicMock()
        cap.get.side_effect = lambda prop: 640.0 if prop == 3 else 640.0
        mock_cap.return_value = cap
        res = adapter.extraer_secuencia(
            "dummy.mp4",
            persona_idx_inicial=1,
            target_bbox=[140.0, 360.0, 420.0, 560.0],
            target_frame_idx=0,
        )

    assert res["track_id_seleccionado"] == 2
    assert res["tracking_stats"]["perdido_definitivamente_en_frame"] is None
    assert res["tracking_stats"]["frames_principal"] == 25  # 15 de tid=2 + 10 de tid=4
    assert res["cobertura"] >= 0.80
    # Durante la oclusión (frames 15..19) debe quedar en ceros y NO copiar a tid=1
    assert res["secuencia_kpts"][17][0] == 0.0


def test_seleccionar_persona_y_analizar_validan_coincidencia_arriba_abajo(tmp_path):
    """Si profesor registró 'arriba' y alumno elige 'abajo', rechaza con 422 pidiendo seleccionar la otra persona."""
    alumno_uid = str(uuid4())
    token = _make_token(role="alumno", uid=alumno_uid)
    tecnica_id = str(uuid4())
    session_id = str(uuid4())

    fake_video = str(tmp_path / "alumno_test.mp4")
    with open(fake_video, "wb") as f:
        f.write(b"fakevideo")

    SessionStateManager.crear_sesion(
        session_id=session_id,
        video_path=fake_video,
        personas_detectadas=[
            {"idx": 0, "bbox": [890.0, 315.0, 1270.0, 775.0], "confianza": 0.9, "keypoints_validos": 16},  # cy=545 (arriba)
            {"idx": 1, "bbox": [660.0, 650.0, 1150.0, 865.0], "confianza": 0.88, "keypoints_validos": 14}, # cy=757.5 (abajo)
        ],
        frame_idx=0,
    )

    with patch(
        "corpocmente.infrastructure.persistence.qdrant_adapter.QdrantVectorAdapter.obtener_rol_objetivo_tecnica",
        return_value="arriba",
    ):
        # 1) Selecciona persona de abajo (idx=1) -> 422
        res_bad = client.post(
            f"/api/v1/evaluaciones/{session_id}/seleccionar-persona",
            headers={"Authorization": f"Bearer {token}"},
            json={"persona_idx": 1, "tecnica_id": tecnica_id, "idioma": "es"},
        )
        assert res_bad.status_code == 422
        assert "otra persona" in res_bad.json()["detail"].lower()
        assert "arriba" in res_bad.json()["detail"].lower()
        assert "abajo" in res_bad.json()["detail"].lower()

        # 2) Cambia y selecciona persona de arriba (idx=0) -> 200 OK
        res_ok = client.post(
            f"/api/v1/evaluaciones/{session_id}/seleccionar-persona",
            headers={"Authorization": f"Bearer {token}"},
            json={"persona_idx": 0, "tecnica_id": tecnica_id, "idioma": "es"},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["rol_persona_seleccionada"] == "arriba"
        assert res_ok.json()["persona_idx_seleccionada"] == 0

    # 3) También verifica defensa en /evaluaciones/analizar si se saltó tecnica_id en seleccionar-persona
    SessionStateManager.seleccionar_persona(session_id, 1)  # fuerza rol abajo en sesión
    with patch("corpocmente.ui.api.routes.get_db") as mock_db_getter, \
         patch("corpocmente.ui.api.auth_routes.check_student_subscription", return_value={"activo": True}), \
         patch("corpocmente.infrastructure.persistence.qdrant_adapter.QdrantVectorAdapter") as mock_q_cls:
        mock_db = MagicMock()
        mock_db.rpc.return_value = [{"id": str(uuid4()), "url_video_gcs": fake_video}]
        mock_db_getter.return_value = mock_db
        mock_q = MagicMock()
        mock_q._get_patron_activo_db.return_value = str(uuid4())
        mock_q.tiene_patrones_en_qdrant.return_value = True
        mock_q.obtener_rol_objetivo_tecnica.return_value = "arriba"
        mock_q_cls.return_value = mock_q

        res_eval = client.post(
            "/api/v1/evaluaciones/analizar",
            headers={"Authorization": f"Bearer {token}"},
            data={
                "tecnica_id": tecnica_id,
                "tecnica_nombre": "Escape de Guardia",
                "alumno_id": alumno_uid,
                "session_id": session_id,
                "persona_idx": 1,
                "idioma": "es",
            },
        )
        assert res_eval.status_code == 422
        assert "otra persona" in res_eval.json()["detail"].lower()
