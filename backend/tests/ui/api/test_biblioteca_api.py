from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from uuid import uuid4

from corpocmente.main import app
from corpocmente.ui.api.auth_routes import _sign_token

client = TestClient(app)


@pytest.fixture(autouse=True)
def _suscripcion_activa_por_defecto(request, monkeypatch):
    """Mantiene activos los tokens de alumno en pruebas funcionales, salvo en pruebas explícitas de bloqueo."""
    if "pendiente" in request.node.name or "expirada" in request.node.name or "inactiva" in request.node.name:
        return
    monkeypatch.setattr(
        "corpocmente.ui.api.auth_routes.check_student_subscription",
        lambda _uid: {"estado_suscripcion": "activo", "activo": True, "rol": "alumno"},
    )

def _auth_headers(role="alumno"):
    user_id = str(uuid4())
    token = _sign_token({
        "uid": user_id,
        "role": role,
        "email": f"{role}@test.com",
        "sucursal_id": str(uuid4())
    })
    return {"Authorization": f"Bearer {token}"}


def test_biblioteca_buscar_sin_auth_retorna_401():
    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "armbar", "idioma": "es"}
    )
    assert response.status_code == 401


def test_biblioteca_buscar_query_vacia():
    headers = _auth_headers()
    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "   ", "idioma": "es"},
        headers=headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["resultados"] == []


@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.buscar_biblioteca")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.generar_embedding_texto")
def test_biblioteca_buscar_exitoso(mock_qwen_emb, mock_qwen_init, mock_rag_search, mock_rag_init):
    mock_qwen_emb.return_value = [0.1] * 2048
    mock_rag_search.return_value = [
        {
            "id": "item-1",
            "score": 0.89,
            "contenido_texto": "Keep your elbow tight on the armbar.",
            "media_url": "/api/v1/conocimiento/media/paginas/Jiu-Jitsu-University/pagina_555.jpg",
            "media_path": "/tmp/pagina_555.jpg",
            "pagina": 555,
            "fuente_nombre": "Jiu-Jitsu University.pdf",
            "cita": "Jiu-Jitsu University.pdf, p. 555"
        }
    ]

    headers = _auth_headers()
    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "armbar", "idioma": "es", "limit": 5},
        headers=headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "armbar"
    assert data["total"] == 1
    assert "answer" in data
    assert len(data["sources"]) == 1
    assert data["sources"][0]["index"] == 1
    assert data["sources"][0]["pagina"] == 555
    assert len(data["resultados"]) == 1
    res = data["resultados"][0]
    assert res["pagina"] == 555
    assert "/pagina_555.jpg" in res["media_url"]
    assert "Keep your elbow tight" in res["contenido_texto"]


def test_local_vlm_rag_chat_incluye_top3_citas_inline():
    from corpocmente.infrastructure.ai.local_vlm_adapter import LocalVLMAdapter

    vlm = object.__new__(LocalVLMAdapter)
    vlm.model_name = "mock"
    vlm.model = MagicMock()
    vlm.processor = MagicMock()
    vlm.processor.apply_chat_template.return_value = "PROMPT"

    chunks = [
        {"cita": "Manual A, p. 10", "contenido_texto": "Primer paso: controlar la muñeca.", "pagina": 10},
        {"cita": "Manual B, p. 20", "contenido_texto": "Segundo paso: subir la cadera.", "pagina": 20},
        {"cita": "Manual C, p. 30", "contenido_texto": "Tercer paso: cruzar la pierna.", "pagina": 30},
        {"cita": "Manual D, p. 40", "contenido_texto": "Cuarto fragmento excluido.", "pagina": 40},
    ]

    with patch("mlx_vlm.generate", return_value="Controla la muñeca [1] y sube la cadera [2] antes de cruzar [3].") as mock_gen:
        ans = vlm.generar_respuesta_rag_chat("¿Cómo hacer armbar?", chunks, idioma="es")

    assert "[1]" in ans and "[2]" in ans and "[3]" in ans
    template_msgs = vlm.processor.apply_chat_template.call_args[0][0]
    prompt_txt = template_msgs[0]["content"][0]["text"]
    assert "Manual A, p. 10" in prompt_txt
    assert "Manual C, p. 30" in prompt_txt
    assert "Manual D, p. 40" not in prompt_txt
    mock_gen.assert_called_once()


def test_listar_manuales_sin_auth_retorna_401():
    response = client.get("/api/v1/conocimiento/manuales")
    assert response.status_code == 401


def test_listar_manuales_autenticado_retorna_lista():
    headers = _auth_headers()
    response = client.get("/api/v1/conocimiento/manuales", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_servir_manual_sin_auth_retorna_401():
    response = client.get("/api/v1/conocimiento/manuales/Jiu-Jitsu%20University.pdf")
    assert response.status_code == 401


def test_servir_manual_autenticado_stream_pdf():
    repo_root = Path(__file__).resolve().parents[4]
    target_dir = repo_root / "backend" / "storage" / "manuales"
    target_dir.mkdir(parents=True, exist_ok=True)
    test_pdf = target_dir / "test_manual.pdf"
    test_pdf.write_bytes(b"%PDF-1.4 dummy content for unit testing stream response " + b" " * 1024)
    try:
        headers = _auth_headers()
        response = client.get("/api/v1/conocimiento/manuales/test_manual.pdf", headers=headers)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "inline" in response.headers.get("content-disposition", "")
    finally:
        if test_pdf.exists():
            test_pdf.unlink()


def test_servir_manual_con_query_token():
    repo_root = Path(__file__).resolve().parents[4]
    target_dir = repo_root / "backend" / "storage" / "manuales"
    target_dir.mkdir(parents=True, exist_ok=True)
    test_pdf = target_dir / "test_manual_query.pdf"
    test_pdf.write_bytes(b"%PDF-1.4 dummy content for query token test " + b" " * 1024)
    try:
        user_id = str(uuid4())
        token = _sign_token({"uid": user_id, "role": "alumno", "email": "a@test.com", "sucursal_id": str(uuid4())})
        response = client.get(f"/api/v1/conocimiento/manuales/test_manual_query.pdf?token={token}")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
    finally:
        if test_pdf.exists():
            test_pdf.unlink()


def test_servir_manual_inexistente_retorna_404():
    headers = _auth_headers()
    response = client.get("/api/v1/conocimiento/manuales/LibroQueNoExiste.pdf", headers=headers)
    assert response.status_code == 404


@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.buscar_biblioteca")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.generar_embedding_texto")
def test_biblioteca_query_rewriting_cognitivo(mock_qwen_emb, mock_qwen_init, mock_rag_search, mock_rag_init):
    mock_qwen_emb.return_value = [0.1] * 2048
    mock_rag_search.return_value = []

    headers = _auth_headers()
    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "defensa de llave de brazo", "idioma": "es"},
        headers=headers
    )
    assert response.status_code == 200
    # Verifica que el embedding se genero usando la query expandida
    mock_qwen_emb.assert_called_once()
    called_query = mock_qwen_emb.call_args[0][0]
    assert "defensa" in called_query.lower()
    assert any(term in called_query.lower() for term in ["escape", "survive", "defend"])


@patch("corpocmente.ui.api.routes.get_db")
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter.buscar_biblioteca_multimodal")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.__init__", return_value=None)
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.generar_embedding_texto")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter.generar_embedding_imagen")
def test_biblioteca_buscar_multimodal_con_imagen(mock_qwen_img, mock_qwen_txt, mock_qwen_init, mock_rag_search_multi, mock_rag_init, mock_get_db, tmp_path):
    mock_get_db.return_value.rpc.return_value = []
    mock_qwen_txt.return_value = [0.1] * 2048
    mock_qwen_img.return_value = [0.2] * 2048
    mock_rag_search_multi.return_value = [
        {
            "id": "item-multi-1",
            "score": 0.95,
            "contenido_texto": "Defensa visual de llave de brazo desde la guardia.",
            "media_url": "/api/v1/conocimiento/media/paginas/Jiu-Jitsu-University/pagina_137.jpg",
            "pagina": 137,
            "fuente_nombre": "Jiu-Jitsu University.pdf",
            "cita": "Jiu-Jitsu University.pdf, p. 137"
        }
    ]

    # Crear frame dummy en /tmp/corpocmente_frames
    import os
    frames_dir = Path("/tmp/corpocmente_frames")
    frames_dir.mkdir(parents=True, exist_ok=True)
    dummy_frame = frames_dir / "critico_dummy_test.jpg"
    with open(dummy_frame, "wb") as f:
        f.write(b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xFF\xDB\x00C\x00")

    headers = _auth_headers()
    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={
            "query": "escape de montada",
            "idioma": "es",
            "imagen_url": "/static/frames/critico_dummy_test.jpg",
            "limit": 5
        },
        headers=headers
    )

    assert response.status_code == 200
    data = response.json()
    assert data["busqueda_multimodal"] is True
    assert data["imagen_procesada"] is not None
    assert "critico_dummy_test.jpg" in data["imagen_procesada"]
    assert data["total"] == 1
    assert data["resultados"][0]["id"] == "item-multi-1"
    mock_qwen_img.assert_called_once()
    mock_rag_search_multi.assert_called_once()


def test_qdrant_rag_adapter_buscar_biblioteca_filtra_por_alcance_global():
    """Verifica que buscar_biblioteca filtre por alcance='global' y no restrinja a fuente_tipo='manual_pdf'."""
    from corpocmente.infrastructure.persistence.qdrant_rag_adapter import QdrantRAGAdapter
    from qdrant_client.models import Filter, FieldCondition, MatchValue

    adapter = object.__new__(QdrantRAGAdapter)
    adapter.collection_name = "rag_knowledge"
    mock_client = MagicMock()

    mock_hit_txt = MagicMock()
    mock_hit_txt.id = "pt-txt"
    mock_hit_txt.score = 0.88
    mock_hit_txt.payload = {
        "contenido_texto": "Principios de guardia cerrada.",
        "texto_asociado": "Detalle extra.",
        "fuente_nombre": "Apuntes TXT",
        "fuente_tipo": "texto",
        "fuente_url": "/api/v1/conocimiento/archivos/apuntes.txt",
        "alcance": "global",
    }
    mock_client.search.return_value = [mock_hit_txt]
    adapter.client = mock_client

    resultados = adapter.buscar_biblioteca([0.1] * 2048, limit=5)

    assert len(resultados) == 1
    assert resultados[0]["fuente_nombre"] == "Apuntes TXT"
    assert resultados[0]["fuente_tipo"] == "texto"
    assert "Detalle extra." in resultados[0]["contenido_texto"]

    call_kwargs = mock_client.search.call_args.kwargs
    query_filter = call_kwargs["query_filter"]
    assert isinstance(query_filter, Filter)
    assert len(query_filter.must) == 1
    assert query_filter.must[0].key == "alcance"
    assert query_filter.must[0].match.value == "global"


@patch("corpocmente.infrastructure.persistence.postgrest_client.PostgrestClient.rpc")
def test_listar_manuales_consulta_postgres_y_devuelve_todos_los_formatos(mock_rpc):
    """El catálogo debe consultar teoria_referencia en PostgreSQL y retornar PDF, TXT y DOCX."""
    mock_rpc.return_value = [
        {
            "fuente_nombre": "BJJ",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/bjj_manual.pdf",
            "fuente_tipo": "manual",
        },
        {
            "fuente_nombre": "BJJ",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/bjj_manual.pdf",
            "fuente_tipo": "manual",
        },
        {
            "fuente_nombre": "Notas de Clase",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/notas.txt",
            "fuente_tipo": "texto",
        },
        {
            "fuente_nombre": "Manual Word",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/manual.docx",
            "fuente_tipo": "docx",
        },
    ]

    headers = _auth_headers()
    response = client.get("/api/v1/conocimiento/manuales", headers=headers)
    assert response.status_code == 200
    data = response.json()

    nombres = {item["fuente_nombre"]: item for item in data}
    assert "BJJ" in nombres
    assert nombres["BJJ"]["formato"] == "pdf"
    assert nombres["BJJ"]["total_chunks"] == 2
    assert "Notas de Clase" in nombres
    assert nombres["Notas de Clase"]["formato"] == "txt"
    assert "Manual Word" in nombres
    assert nombres["Manual Word"]["formato"] == "docx"


def test_descargar_archivo_conocimiento_con_query_token(monkeypatch, tmp_path):
    from corpocmente.ui.api import routes as knowledge_routes
    monkeypatch.setattr(knowledge_routes, "MANUALES_DIR", tmp_path)
    txt_file = tmp_path / "manual_prueba.txt"
    txt_file.write_text("Contenido de prueba para TXT.", encoding="utf-8")

    user_id = str(uuid4())
    token = _sign_token({"uid": user_id, "role": "alumno", "email": "a@test.com", "sucursal_id": str(uuid4())})
    response = client.get(f"/api/v1/conocimiento/archivos/manual_prueba.txt?token={token}")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "Contenido de prueba" in response.text


def test_rag_chat_prompt_humanizado_sin_jerga_bd(monkeypatch):
    import sys
    from types import SimpleNamespace
    from corpocmente.infrastructure.ai.local_vlm_adapter import LocalVLMAdapter

    adapter = object.__new__(LocalVLMAdapter)
    adapter.model = MagicMock()
    adapter.processor = None

    captured_prompts = []

    def fake_generate(model, processor, prompt, images, **kwargs):
        captured_prompts.append(prompt)
        return "Mantén tu postura baja y controla las solapas con calma en el tatami [1]."

    monkeypatch.setitem(sys.modules, "mlx_vlm", SimpleNamespace(generate=fake_generate))

    res = adapter.generar_respuesta_rag_chat(
        query="¿Cómo hacer pasaje de guardia?",
        chunks=[{"cita": "Instrucciones del Profesor (Pasaje de Guardia)", "contenido_texto": "Controla ambas solapas y mantén presión lateral."}],
        idioma="es",
    )
    assert "profesor de Jiu-Jitsu Brasileño" in captured_prompts[0]
    assert "No uses lenguaje técnico de bases de datos" in captured_prompts[0]
    assert "[1]" in res

    empty_res = adapter.generar_respuesta_rag_chat(query="duda desconocida", chunks=[], idioma="es")
    assert "fragmentos" not in empty_res.lower()
    assert "instructor" in empty_res.lower() or "profesor" in empty_res.lower()


@patch("corpocmente.ui.api.routes.get_db")
@patch("corpocmente.infrastructure.ai.local_vlm_adapter.LocalVLMAdapter")
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter")
def test_buscar_en_biblioteca_inyecta_mensaje_profesor_de_tecnica_coincidente(
    mock_qwen_cls, mock_rag_cls, mock_vlm_cls, mock_get_db
):
    mock_qwen = mock_qwen_cls.return_value
    mock_qwen.generar_embedding_texto.return_value = [0.2] * 2048

    mock_rag = mock_rag_cls.return_value
    mock_rag.buscar_biblioteca.return_value = [
        {
            "id": "manual-1",
            "score": 0.85,
            "cita": "Jiu-Jitsu University, p. 45",
            "fuente_nombre": "Jiu-Jitsu University",
            "pagina": 45,
            "contenido_texto": "Pin the hips before stepping over.",
        }
    ]

    mock_db = MagicMock()
    mock_db.rpc.return_value = [
        {
            "id": str(uuid4()),
            "nombre": "Pasaje de Guardia",
            "mensaje_profesor": "Asegura las rodillas juntas del compañero y presiona su cadera antes de pasar.",
        }
    ]
    mock_get_db.return_value = mock_db

    mock_vlm = mock_vlm_cls.return_value
    mock_vlm.reescribir_query_cognitiva.return_value = "pasaje de guardia"
    mock_vlm.generar_respuesta_rag_chat.return_value = (
        "Para hacer el pasaje de guardia, asegura sus rodillas juntas y presiona la cadera antes de cruzar [1][2]."
    )

    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "pasaje de guardia", "idioma": "es"},
        headers=_auth_headers(),
    )
    assert response.status_code == 200
    data = response.json()
    assert "Instrucciones del Profesor (Pasaje de Guardia)" in data["sources"][0]["cita"]
    assert "rodillas juntas" in data["sources"][0]["contenido_texto"]
    chunks_passed = mock_vlm.generar_respuesta_rag_chat.call_args.args[1]
    assert chunks_passed[0]["fuente_tipo"] == "instructor_message"


def test_local_vlm_extrae_seccion_relevante_multipagina_y_exige_no_mezclar(monkeypatch):
    import sys
    from types import SimpleNamespace
    from corpocmente.infrastructure.ai.local_vlm_adapter import LocalVLMAdapter

    adapter = object.__new__(LocalVLMAdapter)
    adapter.model = MagicMock()
    adapter.processor = None

    captured_prompts = []

    def fake_generate(model, processor, prompt, images, **kwargs):
        captured_prompts.append(prompt)
        return "Para hacer el Armbar desde la montada, controla la manga y cruza la pierna [1].\n\nFuentes:\n[1] Guia Jiujitsu, p. 56"

    monkeypatch.setitem(sys.modules, "mlx_vlm", SimpleNamespace(generate=fake_generate))

    bloque_multipagina = (
        "[Página 42]\nRASPAGEM NA MEIA GUARDA III\n" + ("Texto de relleno de raspagem. " * 60) + "\n\n"
        "[Página 56]\nCHAVE DE BRAÇO NA MONTADA (ARMLOCK)\nPartindo da montada, fazer pegada na manga e passar a perna sobre a cabeça."
    )
    res = adapter.generar_respuesta_rag_chat(
        query="llave de brazo como se hace",
        chunks=[{"fuente_nombre": "Guia Jiujitsu", "contenido_texto": bloque_multipagina}],
        idioma="es",
    )
    prompt_enviado = captured_prompts[0]
    assert "CHAVE DE BRAÇO NA MONTADA (ARMLOCK)" in prompt_enviado
    assert "NO inventes pasos ni mezcles nombres de técnicas" in prompt_enviado
    assert "símbolo de asterisco (*)" in prompt_enviado
    assert "Guia Jiujitsu, p. 56" in prompt_enviado
    assert "[1]" in res


def test_resolver_nombre_fuente_real_evita_genericos():
    from corpocmente.ui.api.routes import _resolver_nombre_fuente_real

    assert _resolver_nombre_fuente_real("Libro 1", "BJJ-GuiaCompleto.pdf") == "BJJ-GuiaCompleto.pdf"
    assert _resolver_nombre_fuente_real("", "Jiu-Jitsu University.pdf") == "Jiu-Jitsu University.pdf"
    assert _resolver_nombre_fuente_real("Manual de Guardia", "archivo.pdf") == "Manual de Guardia"


@patch("corpocmente.ui.api.routes.get_db")
@patch("corpocmente.infrastructure.ai.local_vlm_adapter.LocalVLMAdapter")
@patch("corpocmente.infrastructure.persistence.qdrant_rag_adapter.QdrantRAGAdapter")
@patch("corpocmente.infrastructure.ai.qwen_adapter.QwenEmbeddingAdapter")
def test_buscar_en_biblioteca_prioriza_pagina_especifica_y_resuelve_pagina(
    mock_qwen_cls, mock_rag_cls, mock_vlm_cls, mock_get_db
):
    mock_get_db.return_value.rpc.return_value = []
    mock_qwen_cls.return_value.generar_embedding_texto.return_value = [0.1] * 2048
    mock_vlm = mock_vlm_cls.return_value
    mock_vlm.reescribir_query_cognitiva.return_value = "llave de brazo armbar"
    mock_vlm.generar_respuesta_rag_chat.return_value = "Respuesta [1].\n\n[1] Guia Jiujitsu, p. 56"

    mock_rag_cls.return_value.buscar_biblioteca.return_value = [
        {
            "id": "gigante-1",
            "score": 0.61,
            "fuente_nombre": "Guia Jiujitsu",
            "fuente_tipo": "manual_pdf",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/guia.pdf",
            "media_url": None,
            "pagina": None,
            "cita": "Guia Jiujitsu",
            "contenido_texto": "[Página 42]\nRaspagem na meia guarda.\n" + ("x " * 1500) + "\n[Página 62]\nAmericana na lateral.",
        },
        {
            "id": "pag-56",
            "score": 0.60,
            "fuente_nombre": "Guia Jiujitsu",
            "fuente_tipo": "manual_pdf",
            "fuente_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/guia.pdf",
            "media_url": "http://127.0.0.1:8000/api/v1/conocimiento/archivos/guia.pdf#page=56",
            "pagina": 56,
            "cita": "Guia Jiujitsu, p. 56",
            "contenido_texto": "[Imagen: Página 56 del manual PDF] 54 CHAVE DE BRAÇO NA MONTADA (ARMLOCK) Partindo da montada...",
        },
    ]

    response = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "llave de brazo como se hace", "idioma": "es"},
        headers=_auth_headers(),
    )
    assert response.status_code == 200
    data = response.json()
    assert data["sources"][0]["id"] == "pag-56"
    assert data["sources"][0]["pagina"] == 56
    assert data["sources"][0]["cita"] == "Guia Jiujitsu, p. 56"
    assert data["sources"][1]["id"] == "gigante-1"
    assert data["sources"][1]["pagina"] in (42, 62)
    assert data["sources"][1]["media_url"] is None


@pytest.mark.parametrize("estado", ["pendiente", "expirado"])
def test_alumno_con_mensualidad_inactiva_no_puede_acceder_biblioteca(monkeypatch, estado):
    """Un alumno con Pase de Tatami pendiente o expirado recibe 403 en todos los endpoints de biblioteca."""
    monkeypatch.setattr(
        "corpocmente.ui.api.auth_routes.check_student_subscription",
        lambda _uid: {"estado_suscripcion": estado, "activo": False, "rol": "alumno"},
    )
    headers = _auth_headers(role="alumno")

    r_buscar = client.post(
        "/api/v1/conocimiento/biblioteca/buscar",
        json={"query": "armbar", "idioma": "es"},
        headers=headers,
    )
    assert r_buscar.status_code == 403

    r_list = client.get("/api/v1/conocimiento/manuales", headers=headers)
    assert r_list.status_code == 403

    r_manual = client.get("/api/v1/conocimiento/manuales/cualquier.pdf", headers=headers)
    assert r_manual.status_code == 403

    r_arch = client.get("/api/v1/conocimiento/archivos/cualquier.txt", headers=headers)
    assert r_arch.status_code == 403

    r_pag = client.get("/api/v1/conocimiento/media/paginas/Manual/pagina_1.jpg", headers=headers)
    assert r_pag.status_code == 403

    r_teoria = client.get(f"/api/v1/conocimiento/teoria/{uuid4()}", headers=headers)
    assert r_teoria.status_code == 403


def test_profesor_accede_biblioteca_sin_validar_mensualidad_pendiente(monkeypatch):
    """Profesores y administradores acceden siempre a la biblioteca."""
    monkeypatch.setattr(
        "corpocmente.ui.api.auth_routes.check_student_subscription",
        lambda _uid: {"estado_suscripcion": "pendiente", "activo": False, "rol": "alumno"},
    )
    headers = _auth_headers(role="profesor")
    r_list = client.get("/api/v1/conocimiento/manuales", headers=headers)
    assert r_list.status_code == 200


def test_storage_root_es_persistente_fuera_de_tmp(monkeypatch):
    """Sin CORPOCMENTE_DATA_DIR, storage_root debe apuntar a backend/storage y no a /tmp."""
    from corpocmente.config import storage_root

    monkeypatch.delenv("CORPOCMENTE_DATA_DIR", raising=False)
    root = storage_root()
    assert not str(root).startswith("/tmp/")
    assert not str(root).startswith("/private/tmp/")
    assert root.name == "storage"
    assert root.parent.name == "backend"


@patch("corpocmente.infrastructure.persistence.postgrest_client.PostgrestClient.rpc")
def test_listar_manuales_reporta_disponibilidad_y_resuelve_pdf_en_archivos(mock_rpc, monkeypatch, tmp_path):
    """El catálogo indica archivo_disponible según exista el archivo físico en almacenamiento."""
    from corpocmente.ui.api import routes as knowledge_routes

    monkeypatch.setattr(knowledge_routes, "MANUALES_DIR", tmp_path)
    pdf_ok = tmp_path / "manual_ok.pdf"
    pdf_ok.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n")

    mock_rpc.return_value = [
        {
            "fuente_nombre": "Manual Persistente",
            "fuente_url": "/api/v1/conocimiento/archivos/manual_ok.pdf",
            "fuente_tipo": "manual_pdf",
        },
        {
            "fuente_nombre": "Manual Perdido",
            "fuente_url": "/api/v1/conocimiento/archivos/manual_perdido.pdf",
            "fuente_tipo": "manual_pdf",
        },
    ]

    headers = _auth_headers(role="alumno")
    res = client.get("/api/v1/conocimiento/manuales", headers=headers)
    assert res.status_code == 200
    by_name = {item["fuente_nombre"]: item for item in res.json()}
    assert by_name["Manual Persistente"]["archivo_disponible"] is True
    assert by_name["Manual Perdido"]["archivo_disponible"] is False

    dl = client.get("/api/v1/conocimiento/archivos/manual_ok.pdf", headers=headers)
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")





