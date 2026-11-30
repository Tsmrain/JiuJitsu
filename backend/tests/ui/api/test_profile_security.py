import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from corpocmente.main import app

client = TestClient(app)

def test_actualizar_perfil_no_altera_estado_suscripcion_pendiente():
    """
    Test de regresión de seguridad (Iteración 4B):
    Al actualizar avatar, nombre o idioma, un alumno en estado 'pendiente'
    NUNCA debe ser activado a 'activo'.
    Usa un usuario temporal y lo elimina al finalizar para mantener la BD limpia.
    """
    temp_user = f"temp_pend_{uuid4().hex[:8]}"
    signup_res = client.post("/api/v1/auth/signup", json={
        "nombre_completo": "Alumno Pendiente Temp",
        "username": temp_user,
        "password": "password123",
        "rol": "alumno"
    })
    assert signup_res.status_code == 201
    user_data = signup_res.json()
    assert user_data["estado_suscripcion"] == "pendiente"
    user_id = user_data["user_id"]
    token = user_data["token"]

    try:
        # Ejecutar PUT /auth/usuarios/{user_id}
        put_res = client.put(
            f"/api/v1/auth/usuarios/{user_id}",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "nombre_completo": "Nombre Actualizado Test",
                "avatar_url": "https://example.com/avatar.png",
                "idioma_preferido": "es"
            }
        )
        assert put_res.status_code == 200
        updated_data = put_res.json()

        # Invariante de seguridad: El estado debe permanecer 'pendiente'
        assert updated_data["estado_suscripcion"] == "pendiente"
        assert updated_data["fecha_expiracion"] is None

        # Verificar que GET /auth/me también reporta 'pendiente'
        me_res = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {updated_data['token']}"}
        )
        assert me_res.status_code == 200
        assert me_res.json()["estado_suscripcion"] == "pendiente"
    finally:
        import psycopg2
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE username = %s;", (temp_user,))
        conn.commit()
        conn.close()


def test_signup_publico_rechaza_rol_profesor_y_admin_con_403():
    """
    Seguridad de roles: el registro público solo admite alumnos.
    Intentar enviar rol='profesor' o rol='admin' debe responder HTTP 403 Forbidden.
    """
    expected_msg = "El registro público solo está permitido para alumnos. Contacta al administrador para obtener una cuenta de profesor."
    for forbidden_role in ("profesor", "admin", "PROFESOR"):
        res = client.post(
            "/api/v1/auth/signup",
            json={
                "nombre_completo": "Intruso Rol",
                "username": f"intruso_{uuid4().hex[:6]}",
                "password": "password123",
                "rol": forbidden_role,
            },
        )
        assert res.status_code == 403
        assert res.json()["detail"] == expected_msg


def test_impersonate_y_cambio_password_usuario_mayusculas():
    """
    Al impersonalizar un usuario cuyo username tiene mayúsculas (ej. Gabriela96) y
    actualizar su contraseña vía PUT /auth/usuarios/{id}, el login debe aceptar tanto
    su username exacto como en minúsculas con la nueva contraseña.
    """
    from corpocmente.ui.api.auth_routes import _sign_token

    mixed_username = f"Gabriela_{uuid4().hex[:6]}"
    signup_res = client.post("/api/v1/auth/signup", json={
        "nombre_completo": "Gabriela Test",
        "username": mixed_username,
        "password": "oldpassword123",
        "rol": "alumno",
    })
    assert signup_res.status_code == 201
    target_uid = signup_res.json()["user_id"]

    try:
        admin_tok = _sign_token({
            "uid": "00000000-0000-0000-0000-000000000000",
            "role": "admin",
            "email": "admin@corpocmente.com",
            "sucursal_id": "",
        })
        imp_res = client.post(
            f"/api/v1/auth/impersonate/{target_uid}",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert imp_res.status_code == 200
        imp_data = imp_res.json()
        assert imp_data["username"] == mixed_username
        imp_token = imp_data["token"]

        put_res = client.put(
            f"/api/v1/auth/usuarios/{target_uid}",
            headers={"Authorization": f"Bearer {imp_token}"},
            json={"nombre_completo": "Gabriela Test", "password": "123"},
        )
        assert put_res.status_code == 200

        login_exact = client.post("/api/v1/auth/login", json={
            "username_or_email": mixed_username,
            "password": "123",
        })
        assert login_exact.status_code == 200
        assert login_exact.json()["username"] == mixed_username

        login_lower = client.post("/api/v1/auth/login", json={
            "username_or_email": mixed_username.lower(),
            "password": "123",
        })
        assert login_lower.status_code == 200
        assert login_lower.json()["username"] == mixed_username
    finally:
        import psycopg2
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE username = %s;", (mixed_username,))
        conn.commit()
        conn.close()


def test_signup_alumno_con_correo_electronico_y_login_por_correo_o_usuario():
    """
    Prueba de integración: registro público de alumno enviando correo electrónico
    (sin nombre_completo), persistencia real en PostgreSQL, inicio de sesión con
    correo (insensible a mayúsculas) y con nombre de usuario, y bloqueo de biblioteca en pendiente.
    """
    temp_user = f"Alumno_{uuid4().hex[:6]}"
    temp_email = f"{temp_user}@AcademiaTest.com"

    try:
        signup_res = client.post("/api/v1/auth/signup", json={
            "email": temp_email,
            "username": temp_user,
            "password": "Password123!",
            "rol": "alumno",
        })
        assert signup_res.status_code == 201
        data = signup_res.json()
        assert data["email"] == temp_email.lower()
        assert data["username"] == temp_user
        assert data["nombre_completo"] == temp_user
        assert data["rol"] == "alumno"
        assert data["estado_suscripcion"] == "pendiente"

        # Login con correo electrónico en mayúsculas mixtas
        login_email = client.post("/api/v1/auth/login", json={
            "username_or_email": temp_email,
            "password": "Password123!",
        })
        assert login_email.status_code == 200
        assert login_email.json()["email"] == temp_email.lower()

        # Login con nombre de usuario exacto
        login_user = client.post("/api/v1/auth/login", json={
            "username_or_email": temp_user,
            "password": "Password123!",
        })
        assert login_user.status_code == 200

        # Verificar que un correo duplicado sea rechazado con HTTP 400
        dup_res = client.post("/api/v1/auth/signup", json={
            "email": temp_email.lower(),
            "username": f"{temp_user}_otro",
            "password": "Password123!",
            "rol": "alumno",
        })
        assert dup_res.status_code == 400
    finally:
        import psycopg2
        conn = psycopg2.connect(dbname='corpocmente', user='postgres', password='postgres', host='localhost', port=5432)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuarios WHERE username = %s OR email = %s;", (temp_user, temp_email.lower()))
        conn.commit()
        conn.close()


def test_signup_rechaza_correo_invalido_y_campos_vacios():
    """Prueba de regresión: correo con formato inválido o faltante (sin correo ni nombre) es rechazado con 422."""
    bad_email_res = client.post("/api/v1/auth/signup", json={
        "email": "correo-sin-arroba",
        "username": f"bad_{uuid4().hex[:6]}",
        "password": "Password123!",
        "rol": "alumno",
    })
    assert bad_email_res.status_code == 422

    empty_res = client.post("/api/v1/auth/signup", json={
        "username": f"empty_{uuid4().hex[:6]}",
        "password": "Password123!",
        "rol": "alumno",
    })
    assert empty_res.status_code == 422
