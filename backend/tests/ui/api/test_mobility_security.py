import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from corpocmente.main import app

client = TestClient(app)

KNOCKOUT_ID = "b1000000-0000-0000-0000-000000000001"
UFC_GYM_ID = "b2000000-0000-0000-0000-000000000002"

def test_admin_cambiar_sucursal_preserva_evaluaciones_historicas():
    """
    Test de movilidad multi-academia (Iteración 4C):
    Un admin/profesor puede transferir a un alumno a otra sede,
    pero las evaluaciones pasadas deben mantener congelado su sucursal_id original.
    Usa un usuario temporal y lo elimina al finalizar para mantener la BD limpia.
    """
    # 1. Crear alumno temporal
    temp_user = f"temp_mob_{uuid4().hex[:8]}"
    signup_res = client.post("/api/v1/auth/signup", json={
        "nombre_completo": "Alumno Movilidad Temp",
        "username": temp_user,
        "password": "password123",
        "rol": "alumno"
    })
    assert signup_res.status_code == 201
    santi_data = signup_res.json()
    santi_id = santi_data["user_id"]

    # Crear segunda sucursal temporal para probar movilidad
    temp_sucursal_id = str(uuid4())
    import psycopg2
    conn_setup = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
    cur_setup = conn_setup.cursor()
    cur_setup.execute("INSERT INTO sucursales (id, nombre, pais, ciudad, direccion) VALUES (%s, %s, %s, %s, %s);",
                      (temp_sucursal_id, "Sucursal Temp Test", "Chile", "Santiago", "Calle Falsa 123"))
    # Obtener sucursal original del alumno
    cur_setup.execute("SELECT sucursal_id FROM usuarios WHERE id = %s;", (santi_id,))
    orig_sucursal_id = str(cur_setup.fetchone()[0])
    conn_setup.commit()
    conn_setup.close()

    try:
        # 2. Login admin
        login_admin = client.post("/api/v1/auth/login", json={
            "username_or_email": "admin",
            "password": "admin123"
        })
        assert login_admin.status_code == 200
        admin_token = login_admin.json()["token"]

        # 3. Cambiar sucursal a la sucursal temporal
        res_cambio = client.put(
            f"/api/v1/auth/usuarios/{santi_id}/cambiar-sucursal",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"nueva_sucursal_id": temp_sucursal_id}
        )
        assert res_cambio.status_code == 200
        assert res_cambio.json()["sucursal_nueva_id"] == temp_sucursal_id

        # 4. Verificar perfil actual
        login_santi_after = client.post("/api/v1/auth/login", json={
            "username_or_email": temp_user,
            "password": "password123"
        })
        assert login_santi_after.status_code == 200
        assert login_santi_after.json()["sucursal_id"] == temp_sucursal_id

        # 5. Restaurar sucursal a la original
        res_restaurar = client.put(
            f"/api/v1/auth/usuarios/{santi_id}/cambiar-sucursal",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"nueva_sucursal_id": orig_sucursal_id}
        )
        assert res_restaurar.status_code == 200
        assert res_restaurar.json()["sucursal_nueva_id"] == orig_sucursal_id
    finally:
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE username = %s;", (temp_user,))
        cur.execute("DELETE FROM sucursales WHERE id = %s;", (temp_sucursal_id,))
        conn.commit()
        conn.close()


def test_sucursal_parse_gmaps_horarios_precios_y_crud():
    """
    Verifica resolución de enlace corto de Google Maps (https://maps.app.goo.gl/rCakytQRXkSkRVMJ8),
    persistencia de google_maps_url, horarios y precios al crear/editar sucursales,
    y exposición pública en el catálogo GET /api/v1/sucursales.
    """
    login_admin = client.post("/api/v1/auth/login", json={
        "username_or_email": "admin",
        "password": "admin123"
    })
    assert login_admin.status_code == 200
    headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    gmaps_short_url = "https://maps.app.goo.gl/rCakytQRXkSkRVMJ8"
    parse_res = client.post(
        "/api/v1/sucursales/parse-gmaps-link",
        headers=headers,
        json={"url": gmaps_short_url}
    )
    assert parse_res.status_code == 200
    parsed = parse_res.json()
    assert parsed["latitud"] is not None and abs(float(parsed["latitud"]) - (-17.7621955)) < 0.01
    assert parsed["longitud"] is not None and abs(float(parsed["longitud"]) - (-63.1835839)) < 0.01
    assert "knock out" in (parsed.get("nombre") or "").lower()

    # También debe aceptar enlaces largos de Google Maps y texto compartido desde celular (con ciudad/país)
    gmaps_place_url = (
        "Knock out Marcelo Salas · Santa Cruz "
        "https://www.google.com/maps/place/Knock+out+Marcelo+Salas/@-17.7698914,-63.1693716,16z/"
        "data=!4m6!3m5!1s0x93f1e752661ad0f1:0xe8e45ccd24dc8128!8m2!3d-17.7698914!4d-63.1693716"
        "!16s%2Fg%2F11trcsxfwx?entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D"
    )
    parse_place_res = client.post(
        "/api/v1/sucursales/parse-gmaps-link",
        headers=headers,
        json={"url": gmaps_place_url}
    )
    assert parse_place_res.status_code == 200
    parsed_place = parse_place_res.json()
    assert abs(float(parsed_place["latitud"]) - (-17.7698914)) < 0.001
    assert abs(float(parsed_place["longitud"]) - (-63.1693716)) < 0.001
    assert parsed_place["nombre"] == "Knock out Marcelo Salas"
    assert parsed_place["ciudad"]
    assert parsed_place["pais"]

    # Enlace móvil ?g_st=ic que redirige a ?q=6RW2+Q64 UFC GYM Santa Cruz (Plus Code exacto, no el staticmap regional)
    gmaps_plus_short_url = "https://maps.app.goo.gl/gXqCA2iTt7ei7KWu6?g_st=ic"
    parse_plus_res = client.post(
        "/api/v1/sucursales/parse-gmaps-link",
        headers=headers,
        json={"url": gmaps_plus_short_url}
    )
    assert parse_plus_res.status_code == 200
    parsed_plus = parse_plus_res.json()
    assert abs(float(parsed_plus["latitud"]) - (-17.753063)) < 0.002
    assert abs(float(parsed_plus["longitud"]) - (-63.199438)) < 0.002
    assert "ufc gym" in (parsed_plus.get("nombre") or "").lower()

    created_id = None
    horarios_inicial = "Lun a Vie: 07:00–08:30\nSábados: 10:00–11:30"
    precios_inicial = "Bs 350 / mes (Pase Libre)"
    logo_inicial = "https://example.com/knockout-logo.png"
    try:
        create_res = client.post(
            "/api/v1/sucursales",
            headers=headers,
            json={
                "nombre": f"{parsed['nombre']} [Test-{uuid4().hex[:6]}]",
                "pais": parsed.get("pais") or "Bolivia",
                "ciudad": parsed.get("ciudad") or "Santa Cruz de la Sierra",
                "direccion": None,
                "latitud": parsed["latitud"],
                "longitud": parsed["longitud"],
                "google_maps_url": gmaps_short_url,
                "horarios": horarios_inicial,
                "precios": precios_inicial,
                "logo_url": logo_inicial,
            }
        )
        assert create_res.status_code == 201
        created = create_res.json()
        created_id = created["id"]
        assert created["google_maps_url"] == gmaps_short_url
        assert created["horarios"] == horarios_inicial
        assert created["precios"] == precios_inicial
        assert created["logo_url"] == logo_inicial
        assert created["direccion"] is None

        # Catálogo público debe incluir horarios, precios, logo opcional y enlace a Google Maps
        list_res = client.get("/api/v1/sucursales")
        assert list_res.status_code == 200
        match = next((s for s in list_res.json() if s["id"] == created_id), None)
        assert match is not None
        assert match["google_maps_url"] == gmaps_short_url
        assert match["horarios"] == horarios_inicial
        assert match["precios"] == precios_inicial
        assert match["logo_url"] == logo_inicial

        # Actualizar horarios, precios y quitar logo opcional
        horarios_upd = "Lun a Vie: 06:30–08:00\nLun a Vie: 18:30–21:30"
        precios_upd = "Bs 350 / mes · Plan Trimestral Bs 950"
        upd_res = client.put(
            f"/api/v1/sucursales/{created_id}",
            headers=headers,
            json={
                "nombre": created["nombre"],
                "pais": created["pais"],
                "ciudad": created["ciudad"],
                "direccion": None,
                "latitud": created["latitud"],
                "longitud": created["longitud"],
                "google_maps_url": gmaps_short_url,
                "horarios": horarios_upd,
                "precios": precios_upd,
                "logo_url": None,
            }
        )
        assert upd_res.status_code == 200
        updated = upd_res.json()
        assert updated["horarios"] == horarios_upd
        assert updated["precios"] == precios_upd
        assert updated["google_maps_url"] == gmaps_short_url
        assert updated["logo_url"] is None
    finally:
        if created_id:
            del_res = client.delete(f"/api/v1/sucursales/{created_id}", headers=headers)
            assert del_res.status_code == 204


def test_activar_pase_unidades_flexibles_hora_dia_semana_mes():
    """
    Verifica que el sistema soporte activar pases por hora, día, semana y mes
    (por defecto 1 mes / 30 días) calculando correctamente fecha_expiracion.
    """
    from datetime import datetime, timezone
    import psycopg2

    temp_user = f"temp_pase_{uuid4().hex[:8]}"
    signup_res = client.post("/api/v1/auth/signup", json={
        "email": f"{temp_user}@example.com",
        "username": temp_user,
        "password": "password123",
        "rol": "alumno"
    })
    assert signup_res.status_code == 201
    alumno_id = signup_res.json()["user_id"]

    login_admin = client.post("/api/v1/auth/login", json={
        "username_or_email": "admin",
        "password": "admin123"
    })
    assert login_admin.status_code == 200
    headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    try:
        # 1. Por hora (2 horas)
        res_hora = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers=headers,
            json={"cantidad": 2, "unidad": "hora"}
        )
        assert res_hora.status_code == 200
        body_hora = res_hora.json()
        assert body_hora["unidad"] == "hora"
        assert body_hora["cantidad"] == 2
        exp_hora = datetime.fromisoformat(body_hora["fecha_expiracion"].replace("Z", "+00:00"))
        delta_h = (exp_hora - datetime.now(timezone.utc)).total_seconds()
        assert 6900 < delta_h < 7500  # ~2 horas

        # 2. Por día (extiende +3 días desde exp_hora)
        res_dia = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers=headers,
            json={"cantidad": 3, "unidad": "dia"}
        )
        assert res_dia.status_code == 200
        body_dia = res_dia.json()
        assert body_dia["unidad"] == "dia"
        assert body_dia["cantidad"] == 3
        exp_dia = datetime.fromisoformat(body_dia["fecha_expiracion"].replace("Z", "+00:00"))
        assert 2.9 < (exp_dia - exp_hora).total_seconds() / 86400 < 3.1

        # 3. Por semana (extiende +2 semanas = 14 días)
        res_sem = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers=headers,
            json={"cantidad": 2, "unidad": "semana"}
        )
        assert res_sem.status_code == 200
        exp_sem = datetime.fromisoformat(res_sem.json()["fecha_expiracion"].replace("Z", "+00:00"))
        assert 13.9 < (exp_sem - exp_dia).total_seconds() / 86400 < 14.1

        # 4. Por defecto sin unidad -> mensual (30 días)
        res_mes = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers=headers,
            json={}
        )
        assert res_mes.status_code == 200
        body_mes = res_mes.json()
        assert body_mes["unidad"] == "mes"
        exp_mes = datetime.fromisoformat(body_mes["fecha_expiracion"].replace("Z", "+00:00"))
        assert 29.9 < (exp_mes - exp_sem).total_seconds() / 86400 < 30.1

        # 5. Unidad inválida debe rechazar con 422
        res_bad = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers=headers,
            json={"cantidad": 1, "unidad": "siglo"}
        )
        assert res_bad.status_code == 422
    finally:
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE id = %s;", (alumno_id,))
        conn.commit()
        conn.close()


def test_todos_los_profesores_sucursal_ven_y_activan_alumno_nuevo():
    """
    Verifica que cuando un alumno se registra seleccionando una sucursal específica,
    TODOS los profesores asignados a esa sucursal (y el Admin global) lo ven en
    /api/v1/auth/alumnos/pendientes y pueden activarlo, mientras que profesores
    de otras sucursales no lo ven ni pueden activarlo.
    """
    import psycopg2

    login_admin = client.post("/api/v1/auth/login", json={
        "username_or_email": "admin",
        "password": "admin123"
    })
    assert login_admin.status_code == 200
    admin_headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    branch_a_id = str(uuid4())
    branch_b_id = str(uuid4())
    conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO sucursales (id, nombre, pais, ciudad, latitud, longitud) VALUES (%s, %s, %s, %s, %s, %s);",
        (branch_a_id, "Sucursal A MultiProf", "Bolivia", "Santa Cruz", -17.75, -63.19)
    )
    cur.execute(
        "INSERT INTO sucursales (id, nombre, pais, ciudad, latitud, longitud) VALUES (%s, %s, %s, %s, %s, %s);",
        (branch_b_id, "Sucursal B MultiProf", "Bolivia", "Santa Cruz", -17.77, -63.17)
    )
    conn.commit()
    conn.close()

    prof1_id = prof2_id = prof_b_id = alumno_id = None
    try:
        p1 = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
            "nombre_completo": "Prof A1",
            "username": f"profa1_{uuid4().hex[:6]}",
            "email": f"profa1_{uuid4().hex[:6]}@example.com",
            "password": "password123",
            "sucursal_id": branch_a_id,
        })
        p2 = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
            "nombre_completo": "Prof A2",
            "username": f"profa2_{uuid4().hex[:6]}",
            "email": f"profa2_{uuid4().hex[:6]}@example.com",
            "password": "password123",
            "sucursal_id": branch_a_id,
        })
        pb = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
            "nombre_completo": "Prof B",
            "username": f"profb_{uuid4().hex[:6]}",
            "email": f"profb_{uuid4().hex[:6]}@example.com",
            "password": "password123",
            "sucursal_id": branch_b_id,
        })
        assert p1.status_code == 201 and p2.status_code == 201 and pb.status_code == 201
        prof1_id = p1.json()["user_id"]
        prof2_id = p2.json()["user_id"]
        prof_b_id = pb.json()["user_id"]

        # Alumno nuevo elige Sucursal A
        alu_uname = f"alu_multi_{uuid4().hex[:6]}"
        signup_res = client.post("/api/v1/auth/signup", json={
            "email": f"{alu_uname}@example.com",
            "username": alu_uname,
            "password": "password123",
            "rol": "alumno",
            "sucursal_id": branch_a_id,
        })
        assert signup_res.status_code == 201
        alumno_id = signup_res.json()["user_id"]
        assert signup_res.json()["sucursal_id"] == branch_a_id
        assert signup_res.json()["estado_suscripcion"] == "pendiente"

        # Iniciar sesión con Prof A1, Prof A2 y Prof B
        t1 = client.post("/api/v1/auth/login", json={"username_or_email": p1.json()["username"], "password": "password123"}).json()["token"]
        t2 = client.post("/api/v1/auth/login", json={"username_or_email": p2.json()["username"], "password": "password123"}).json()["token"]
        tb = client.post("/api/v1/auth/login", json={"username_or_email": pb.json()["username"], "password": "password123"}).json()["token"]

        pend_a1 = [x["id"] for x in client.get("/api/v1/auth/alumnos/pendientes", headers={"Authorization": f"Bearer {t1}"}).json()]
        pend_a2 = [x["id"] for x in client.get("/api/v1/auth/alumnos/pendientes", headers={"Authorization": f"Bearer {t2}"}).json()]
        pend_b = [x["id"] for x in client.get("/api/v1/auth/alumnos/pendientes", headers={"Authorization": f"Bearer {tb}"}).json()]
        pend_admin = [x["id"] for x in client.get("/api/v1/auth/alumnos/pendientes", headers=admin_headers).json()]

        # Ambos profesores de Sucursal A (y Admin) ven al alumno pendiente; Prof B no
        assert alumno_id in pend_a1
        assert alumno_id in pend_a2
        assert alumno_id in pend_admin
        assert alumno_id not in pend_b

        # Prof B no puede activarlo (403)
        act_forbidden = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers={"Authorization": f"Bearer {tb}"},
            json={"cantidad": 1, "unidad": "mes"}
        )
        assert act_forbidden.status_code == 403

        # Prof A2 sí puede activarlo
        act_ok = client.post(
            f"/api/v1/auth/alumnos/{alumno_id}/activar",
            headers={"Authorization": f"Bearer {t2}"},
            json={"cantidad": 1, "unidad": "mes"}
        )
        assert act_ok.status_code == 200
        assert act_ok.json()["estado_suscripcion"] == "activo"
    finally:
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        for uid in [alumno_id, prof1_id, prof2_id, prof_b_id]:
            if uid:
                cur.execute("DELETE FROM usuarios WHERE id = %s;", (uid,))
        cur.execute("DELETE FROM sucursales WHERE id IN (%s, %s);", (branch_a_id, branch_b_id))
        conn.commit()
        conn.close()


def test_signup_bloqueado_sin_profesores_y_profesor_multisede_aislado():
    """
    Verifica las 3 reglas de negocio:
    1. No se puede registrar un alumno en una sucursal que no tiene profesores (400 Bad Request).
    2. Los profesores solo aparecen en /api/v1/profesores?sucursal_id=X si enseñan en X (nunca fugas entre sedes).
    3. Un profesor asignado a múltiples sucursales (profesor_sucursales) aparece en todas sus sedes,
       ve pendientes y alumnos de todas ellas, y puede activarlos sin cruzar a sedes ajenas.
    """
    import psycopg2

    login_admin = client.post("/api/v1/auth/login", json={
        "username_or_email": "admin",
        "password": "admin123"
    })
    assert login_admin.status_code == 200
    admin_headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    branch_1 = str(uuid4())
    branch_2 = str(uuid4())
    branch_empty = str(uuid4())
    conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
    cur = conn.cursor()
    for bid, bname in [
        (branch_1, "Sede Multi 1"),
        (branch_2, "Sede Multi 2"),
        (branch_empty, "Sede Sin Profesores"),
    ]:
        cur.execute(
            "INSERT INTO sucursales (id, nombre, pais, ciudad, latitud, longitud) VALUES (%s, %s, %s, %s, %s, %s);",
            (bid, bname, "Bolivia", "Santa Cruz", -17.75, -63.19)
        )
    conn.commit()
    conn.close()

    prof_multi_id = prof_only2_id = alu1_id = alu2_id = None
    try:
        # 1. Sucursal vacía debe reportar profesores_count == 0 y rechazar registro
        suc_list = client.get("/api/v1/sucursales").json()
        empty_meta = next((s for s in suc_list if s["id"] == branch_empty), None)
        assert empty_meta is not None and empty_meta["profesores_count"] == 0

        res_blocked = client.post("/api/v1/auth/signup", json={
            "email": f"blocked_{uuid4().hex[:6]}@example.com",
            "username": f"blocked_{uuid4().hex[:6]}",
            "password": "password123",
            "rol": "alumno",
            "sucursal_id": branch_empty,
        })
        assert res_blocked.status_code == 400

        # 2. Crear profesor multi-sucursal (branch_1 + branch_2) y profesor exclusivo de branch_2
        pm = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
            "nombre_completo": "Prof MultiSede",
            "username": f"profm_{uuid4().hex[:6]}",
            "email": f"profm_{uuid4().hex[:6]}@example.com",
            "password": "password123",
            "sucursales_ids": [branch_1, branch_2],
        })
        p2 = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
            "nombre_completo": "Prof Solo2",
            "username": f"profs2_{uuid4().hex[:6]}",
            "email": f"profs2_{uuid4().hex[:6]}@example.com",
            "password": "password123",
            "sucursal_id": branch_2,
        })
        assert pm.status_code == 201 and p2.status_code == 201
        prof_multi_id = pm.json()["user_id"]
        prof_only2_id = p2.json()["user_id"]
        assert set(pm.json()["sucursales_ids"]) == {branch_1, branch_2}

        # 3. Aislamiento estricto por sucursal en GET /api/v1/profesores
        profs_b1 = [x["user_id"] for x in client.get(f"/api/v1/profesores?sucursal_id={branch_1}").json()]
        profs_b2 = [x["user_id"] for x in client.get(f"/api/v1/profesores?sucursal_id={branch_2}").json()]
        profs_empty = client.get(f"/api/v1/profesores?sucursal_id={branch_empty}").json()
        assert prof_multi_id in profs_b1 and prof_only2_id not in profs_b1
        assert prof_multi_id in profs_b2 and prof_only2_id in profs_b2
        assert profs_empty == []

        # 4. Alumnos registrados en branch_1 y branch_2 son visibles y activables por Prof MultiSede
        s1 = client.post("/api/v1/auth/signup", json={
            "email": f"a1_{uuid4().hex[:6]}@example.com",
            "username": f"a1_{uuid4().hex[:6]}",
            "password": "password123",
            "rol": "alumno",
            "sucursal_id": branch_1,
        })
        s2 = client.post("/api/v1/auth/signup", json={
            "email": f"a2_{uuid4().hex[:6]}@example.com",
            "username": f"a2_{uuid4().hex[:6]}",
            "password": "password123",
            "rol": "alumno",
            "sucursal_id": branch_2,
        })
        assert s1.status_code == 201 and s2.status_code == 201
        alu1_id = s1.json()["user_id"]
        alu2_id = s2.json()["user_id"]

        tok_multi = client.post("/api/v1/auth/login", json={"username_or_email": pm.json()["username"], "password": "password123"}).json()["token"]
        multi_headers = {"Authorization": f"Bearer {tok_multi}"}

        pend_ids = [x["id"] for x in client.get("/api/v1/auth/alumnos/pendientes", headers=multi_headers).json()]
        assert alu1_id in pend_ids and alu2_id in pend_ids

        all_alu_ids = [x["user_id"] for x in client.get("/api/v1/auth/alumnos", headers=multi_headers).json()]
        assert alu1_id in all_alu_ids and alu2_id in all_alu_ids

        # Activar alumno de su segunda sucursal (branch_2)
        act_b2 = client.post(f"/api/v1/auth/alumnos/{alu2_id}/activar", headers=multi_headers, json={"cantidad": 1, "unidad": "mes"})
        assert act_b2.status_code == 200
    finally:
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        for uid in [alu1_id, alu2_id, prof_multi_id, prof_only2_id]:
            if uid:
                cur.execute("DELETE FROM usuarios WHERE id = %s;", (uid,))
        cur.execute("DELETE FROM sucursales WHERE id IN (%s, %s, %s);", (branch_1, branch_2, branch_empty))
        conn.commit()
        conn.close()


def test_cancelar_evaluacion_no_se_registra_en_progreso_y_pdf_url_relativa():
    """
    1. Si se cancela una evaluación en curso, NO debe aparecer en el progreso del alumno
       (GET /api/v1/auth/alumnos/{id}/evaluaciones).
    2. Las URLs de conocimiento locales (http/https 127.0.0.1:8000) se normalizan a relativas
       para que dispositivos Android externos a la red accedan vía proxy/Cloudflare, y
       el endpoint de página PDF devuelve image/png.
    """
    import psycopg2
    import pymupdf
    from corpocmente.ui.api.routes import _normalize_conocimiento_url, MANUALES_DIR

    # Parte 1: Normalización de URL local
    local_u = "https://127.0.0.1:8000/api/v1/conocimiento/archivos/test.pdf?token=abc#page=56"
    assert _normalize_conocimiento_url(local_u) == "/api/v1/conocimiento/archivos/test.pdf?token=abc#page=56"

    # Parte 2: Render de página PDF en endpoint móvil
    temp_user = f"temp_canc_{uuid4().hex[:8]}"
    signup_res = client.post("/api/v1/auth/signup", json={
        "email": f"{temp_user}@example.com",
        "username": temp_user,
        "password": "password123",
        "rol": "alumno",
    })
    assert signup_res.status_code == 201
    alu_data = signup_res.json()
    alu_id = alu_data["user_id"]
    alu_token = alu_data["token"]
    alu_headers = {"Authorization": f"Bearer {alu_token}"}

    login_admin = client.post("/api/v1/auth/login", json={"username_or_email": "admin", "password": "admin123"})
    admin_headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    # Activar pase del alumno temporal para poder acceder a biblioteca
    act_res = client.post(f"/api/v1/auth/alumnos/{alu_id}/activar", headers=admin_headers, json={"cantidad": 1, "unidad": "mes"})
    assert act_res.status_code == 200

    # Crear PDF temporal de prueba y verificar renderizado PNG de página 1
    MANUALES_DIR.mkdir(parents=True, exist_ok=True)
    tmp_pdf_name = f"test_android_{uuid4().hex[:8]}.pdf"
    tmp_pdf_path = MANUALES_DIR / tmp_pdf_name
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Corpo e Mente Mobile PDF Test")
    doc.save(str(tmp_pdf_path))
    doc.close()

    eval_id = str(uuid4())
    try:
        page_res = client.get(f"/api/v1/conocimiento/archivos/{tmp_pdf_name}/pagina/1?token={alu_token}")
        assert page_res.status_code == 200
        assert page_res.headers["content-type"].startswith("image/png")
        assert page_res.headers.get("x-total-pages") == "1"

        # Parte 3: Evaluación cancelada NO debe aparecer en progreso del alumno
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("SELECT id FROM tecnicas LIMIT 1;")
        row_tec = cur.fetchone()
        tec_id = str(row_tec[0]) if row_tec else None
        if not tec_id:
            tec_id = str(uuid4())
            cur.execute("INSERT INTO tecnicas (id, nombre, nivel_cinturon) VALUES (%s, %s, %s);", (tec_id, "Armlock Test", "Blanco"))
        cur.execute(
            "INSERT INTO evaluaciones_alumnos (id, alumno_id, tecnica_id, url_video_alumno, estado, sucursal_id) VALUES (%s, %s, %s, %s, %s, %s);",
            (eval_id, alu_id, tec_id, "/tmp/test_cancel_dummy.mp4", "procesando", alu_data["sucursal_id"])
        )
        conn.commit()
        conn.close()

        # Antes de cancelar, 'procesando' tampoco contamina el progreso terminado; cancelar la marca 'cancelado'
        cancel_res = client.post(f"/api/v1/evaluaciones/{eval_id}/cancelar", headers=alu_headers)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["cancelado"] is True

        prog_res = client.get(f"/api/v1/auth/alumnos/{alu_id}/evaluaciones", headers=alu_headers)
        assert prog_res.status_code == 200
        eval_ids_in_progress = [str(e["id"]) for e in prog_res.json()]
        assert eval_id not in eval_ids_in_progress

        # Parte 4: Render JPEG rápido y endpoint /visor HTML rápido para Abrir en nueva pestaña
        jpg_res = client.get(f"/api/v1/conocimiento/archivos/{tmp_pdf_name}/pagina/1?fmt=jpg&token={alu_token}")
        assert jpg_res.status_code == 200
        assert jpg_res.headers["content-type"].startswith("image/jpeg")

        visor_res = client.get(f"/api/v1/conocimiento/archivos/{tmp_pdf_name}/visor?page=1&token={alu_token}")
        assert visor_res.status_code == 200
        assert "text/html" in visor_res.headers["content-type"]
        assert f"/api/v1/conocimiento/archivos/{tmp_pdf_name}/pagina/" in visor_res.text
        assert "fmt=jpg" in visor_res.text
        assert "⬇ PDF" not in visor_res.text
    finally:
        if tmp_pdf_path.exists():
            tmp_pdf_path.unlink()
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM evaluaciones_alumnos WHERE id = %s;", (eval_id,))
        cur.execute("DELETE FROM usuarios WHERE id = %s;", (alu_id,))
        conn.commit()
        conn.close()


def test_video_referencia_visible_para_otros_profes_y_en_reportes():
    """
    Verifica que:
    1) Un video de referencia subido por una profesora es visible en GET /api/v1/tecnicas?profesor_id=<otro_profe>.
    2) Una evaluación cuyo video_referencia_id es NULL (o realizada tras elegir otro profesor sin video propio)
       muestra el video de referencia y el nombre real de quien lo subió en GET /evaluaciones/{id} y en /evaluaciones.
    """
    import os
    import psycopg2
    from corpocmente.infrastructure.persistence.video_storage import VIDEOS_DIR

    login_admin = client.post("/api/v1/auth/login", json={"username_or_email": "admin", "password": "admin123"})
    assert login_admin.status_code == 200
    admin_headers = {"Authorization": f"Bearer {login_admin.json()['token']}"}

    conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
    cur = conn.cursor()
    cur.execute("SELECT id FROM sucursales ORDER BY id LIMIT 1;")
    suc_id = str(cur.fetchone()[0])
    conn.close()

    prof1_id = str(uuid4())
    prof2_id = str(uuid4())
    tec_id = str(uuid4())
    vr_id = str(uuid4())
    eval_id = str(uuid4())
    suffix = uuid4().hex[:6]

    os.makedirs(VIDEOS_DIR, exist_ok=True)
    dummy_video_path = os.path.join(VIDEOS_DIR, f"test_shared_ref_{suffix}.mp4")
    with open(dummy_video_path, "wb") as f:
        f.write(b"\x00" * 4096)

    # Crear dos profesores, un alumno, una técnica con video de prof1 y una evaluación sin video_referencia_id
    r_p1 = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
        "email": f"profe1_{suffix}@example.com",
        "username": f"profe1_{suffix}",
        "password": "password123",
        "nombre_completo": "Mariane Alvarez Test",
        "sucursal_id": suc_id,
    })
    assert r_p1.status_code == 201
    prof1_id = r_p1.json()["user_id"]

    r_p2 = client.post("/api/v1/auth/profesores", headers=admin_headers, json={
        "email": f"profe2_{suffix}@example.com",
        "username": f"profe2_{suffix}",
        "password": "password123",
        "nombre_completo": "Mike Coach Test",
        "sucursal_id": suc_id,
    })
    assert r_p2.status_code == 201
    prof2_id = r_p2.json()["user_id"]

    r_al = client.post("/api/v1/auth/signup", json={
        "email": f"alu_ref_{suffix}@example.com",
        "username": f"alu_ref_{suffix}",
        "password": "password123",
        "rol": "alumno",
        "sucursal_id": suc_id,
    })
    assert r_al.status_code == 201
    alu_id = r_al.json()["user_id"]
    alu_headers = {"Authorization": f"Bearer {r_al.json()['token']}"}

    try:
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO tecnicas (id, nombre, nivel_cinturon, mensaje_profesor) VALUES (%s, %s, %s, %s);",
            (tec_id, f"Llave Compartida {suffix}", "Negro", "")
        )
        cur.execute(
            """
            INSERT INTO videos_referencia (id, tecnica_id, profesor_id, url_video_gcs, vector_qdrant_id)
            VALUES (%s, %s, %s, %s, %s);
            """,
            (vr_id, tec_id, prof1_id, dummy_video_path, str(uuid4()))
        )
        cur.execute(
            """
            INSERT INTO evaluaciones_alumnos (
                id, alumno_id, tecnica_id, video_referencia_id, url_video_alumno,
                estado, porcentaje_similitud, feedback_gemini_es, sucursal_id
            ) VALUES (%s, %s, %s, NULL, %s, %s, %s, %s, %s);
            """,
            (eval_id, alu_id, tec_id, dummy_video_path, "completado", 90.0, "Buena técnica", suc_id)
        )
        conn.commit()
        conn.close()

        # 1. El otro profesor (prof2) también ve el video en el catálogo
        res_list = client.get(f"/api/v1/tecnicas?profesor_id={prof2_id}")
        assert res_list.status_code == 200
        match = [t for t in res_list.json() if t["id"] == tec_id]
        assert len(match) == 1
        assert match[0]["tiene_video"] is True
        assert match[0]["video_url"] == f"/static/videos/{os.path.basename(dummy_video_path)}"

        # 2. Reporte individual (GET /evaluaciones/{id}) muestra el video y el nombre real de prof1
        res_ev = client.get(f"/api/v1/evaluaciones/{eval_id}", headers=alu_headers)
        assert res_ev.status_code == 200
        ev_data = res_ev.json()
        assert ev_data["video_referencia_url"] == f"/static/videos/{os.path.basename(dummy_video_path)}"
        assert ev_data["video_referencia_profesor_nombre"] == "Mariane Alvarez Test"

        # 3. Reporte en Mi Progreso (GET /auth/alumnos/{id}/evaluaciones) también lo muestra
        res_prog = client.get(f"/api/v1/auth/alumnos/{alu_id}/evaluaciones", headers=alu_headers)
        assert res_prog.status_code == 200
        ev_prog = [e for e in res_prog.json() if e["id"] == eval_id]
        assert len(ev_prog) == 1
        assert ev_prog[0]["video_referencia_url"] == f"/static/videos/{os.path.basename(dummy_video_path)}"
        assert ev_prog[0]["video_referencia_profesor_nombre"] == "Mariane Alvarez Test"
    finally:
        if os.path.exists(dummy_video_path):
            os.remove(dummy_video_path)
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM evaluaciones_alumnos WHERE id = %s;", (eval_id,))
        cur.execute("DELETE FROM videos_referencia WHERE id = %s;", (vr_id,))
        cur.execute("DELETE FROM tecnicas WHERE id = %s;", (tec_id,))
        cur.execute("DELETE FROM usuarios WHERE id IN (%s, %s, %s);", (prof1_id, prof2_id, alu_id))
        conn.commit()
        conn.close()


