-- ==============================================================================
-- MIGRACIÓN 24: PROFESORES MULTI-SUCURSAL (N:M) Y VALIDACIÓN DE REGISTRO
-- 1. Soporta que un profesor dicte clases en una o varias sucursales.
-- 2. Permite contar profesores asignados por sucursal para bloquear registros en sedes sin profesor.
-- 3. Asegura aislamiento estricto de alumnos y profesores por sus sucursales asignadas.
-- ==============================================================================

CREATE TABLE IF NOT EXISTS profesor_sucursales (
    profesor_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    sucursal_id UUID NOT NULL REFERENCES sucursales(id) ON DELETE CASCADE,
    fecha_asignacion TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (profesor_id, sucursal_id)
);

CREATE INDEX IF NOT EXISTS idx_prof_sucursales_sucursal ON profesor_sucursales(sucursal_id);

-- Backfill de todos los profesores existentes
INSERT INTO profesor_sucursales (profesor_id, sucursal_id)
SELECT id, sucursal_id
FROM usuarios
WHERE rol = 'profesor' AND sucursal_id IS NOT NULL
ON CONFLICT DO NOTHING;

-- 1. Conteo de profesores asignados por sucursal (para catálogo y bloqueo de registro sin profesor)
DROP FUNCTION IF EXISTS sucursales_profesores_counts();
CREATE OR REPLACE FUNCTION sucursales_profesores_counts()
RETURNS TABLE(
    sucursal_id uuid,
    profesores_count bigint
) AS $$
BEGIN
    RETURN QUERY
    SELECT s.id AS sucursal_id,
           COUNT(DISTINCT u.id)::bigint AS profesores_count
    FROM sucursales s
    LEFT JOIN usuarios u ON u.rol = 'profesor' AND (
        u.sucursal_id = s.id
        OR EXISTS (
            SELECT 1 FROM profesor_sucursales ps
            WHERE ps.profesor_id = u.id AND ps.sucursal_id = s.id
        )
    )
    GROUP BY s.id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION sucursales_profesores_counts() TO anon, alumno, profesor, admin;

-- 2. Listar profesores (filtra por profesor_sucursales N:M y retorna todas sus sedes)
DROP FUNCTION IF EXISTS admin_list_profesores(uuid);
CREATE OR REPLACE FUNCTION admin_list_profesores(p_sucursal_id uuid DEFAULT NULL)
RETURNS TABLE(
    id uuid,
    nombre_completo varchar,
    username varchar,
    email varchar,
    avatar_url text,
    sucursal_id uuid,
    sucursal_nombre varchar,
    sucursales_ids uuid[],
    sucursales_nombres text[]
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        u.id,
        u.nombre_completo,
        u.username,
        u.email,
        u.avatar_url,
        u.sucursal_id,
        COALESCE(s.nombre, 'Sucursal Eliminada')::varchar AS sucursal_nombre,
        COALESCE(
            NULLIF(ARRAY_AGG(DISTINCT ps.sucursal_id) FILTER (WHERE ps.sucursal_id IS NOT NULL), '{}'),
            CASE WHEN u.sucursal_id IS NOT NULL THEN ARRAY[u.sucursal_id] ELSE '{}'::uuid[] END
        ) AS sucursales_ids,
        COALESCE(
            NULLIF(ARRAY_AGG(DISTINCT s2.nombre::text) FILTER (WHERE s2.nombre IS NOT NULL), '{}'),
            CASE WHEN s.nombre IS NOT NULL THEN ARRAY[s.nombre::text] ELSE '{}'::text[] END
        ) AS sucursales_nombres
    FROM usuarios u
    LEFT JOIN sucursales s ON s.id = u.sucursal_id
    LEFT JOIN profesor_sucursales ps ON ps.profesor_id = u.id
    LEFT JOIN sucursales s2 ON s2.id = ps.sucursal_id
    WHERE u.rol = 'profesor'
      AND (
          p_sucursal_id IS NULL
          OR u.sucursal_id = p_sucursal_id
          OR EXISTS (
              SELECT 1 FROM profesor_sucursales ps_f
              WHERE ps_f.profesor_id = u.id AND ps_f.sucursal_id = p_sucursal_id
          )
      )
    GROUP BY u.id, s.nombre
    ORDER BY u.fecha_registro;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_list_profesores(uuid) TO anon, alumno, profesor, admin;

-- 3. Listar usuarios (incluye sedes asignadas para profesores multi-sucursal)
DROP FUNCTION IF EXISTS admin_list_users();
CREATE OR REPLACE FUNCTION admin_list_users()
RETURNS TABLE(
    id uuid,
    nombre_completo varchar,
    username varchar,
    email varchar,
    rol varchar,
    avatar_url text,
    sucursal_id uuid,
    sucursal_nombre varchar,
    estado_suscripcion varchar,
    fecha_expiracion timestamptz,
    sucursales_ids uuid[],
    sucursales_nombres text[]
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        u.id,
        u.nombre_completo,
        u.username,
        u.email,
        u.rol,
        u.avatar_url,
        u.sucursal_id,
        COALESCE(s.nombre, 'Sucursal Eliminada')::varchar AS sucursal_nombre,
        u.estado_suscripcion,
        u.fecha_expiracion,
        CASE
            WHEN u.rol = 'profesor' THEN COALESCE(
                NULLIF(ARRAY(SELECT ps.sucursal_id FROM profesor_sucursales ps WHERE ps.profesor_id = u.id), '{}'),
                CASE WHEN u.sucursal_id IS NOT NULL THEN ARRAY[u.sucursal_id] ELSE '{}'::uuid[] END
            )
            ELSE CASE WHEN u.sucursal_id IS NOT NULL THEN ARRAY[u.sucursal_id] ELSE '{}'::uuid[] END
        END AS sucursales_ids,
        CASE
            WHEN u.rol = 'profesor' THEN COALESCE(
                NULLIF(ARRAY(
                    SELECT s2.nombre::text
                    FROM profesor_sucursales ps
                    JOIN sucursales s2 ON s2.id = ps.sucursal_id
                    WHERE ps.profesor_id = u.id
                ), '{}'),
                CASE WHEN s.nombre IS NOT NULL THEN ARRAY[s.nombre::text] ELSE '{}'::text[] END
            )
            ELSE CASE WHEN s.nombre IS NOT NULL THEN ARRAY[s.nombre::text] ELSE '{}'::text[] END
        END AS sucursales_nombres
    FROM usuarios u
    LEFT JOIN sucursales s ON s.id = u.sucursal_id
    ORDER BY u.fecha_registro DESC;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_list_users() TO anon, alumno, profesor, admin;

-- 4. Crear profesor con soporte multi-sucursal
DROP FUNCTION IF EXISTS admin_create_profesor(text, text, text, text, uuid, text, text);
DROP FUNCTION IF EXISTS admin_create_profesor(text, text, text, text, uuid, text, text, uuid[]);
CREATE OR REPLACE FUNCTION admin_create_profesor(
    p_nombre_completo text,
    p_username text,
    p_email text,
    p_password text,
    p_sucursal_id uuid,
    p_rol text DEFAULT 'profesor',
    p_idioma_preferido text DEFAULT 'es',
    p_sucursales_ids uuid[] DEFAULT NULL
)
RETURNS TABLE(
    id uuid,
    nombre_completo varchar,
    username varchar,
    email varchar,
    rol varchar,
    avatar_url text,
    sucursal_id uuid,
    sucursal_nombre varchar,
    idioma_preferido varchar,
    estado_suscripcion varchar,
    fecha_expiracion timestamptz,
    sucursales_ids uuid[],
    sucursales_nombres text[]
) AS $$
DECLARE
    v_new_id uuid;
    v_rol_clean text := lower(trim(COALESCE(p_rol, 'profesor')));
    v_lang_clean text := lower(trim(COALESCE(p_idioma_preferido, 'es')));
    v_branches uuid[];
    v_primary_branch uuid;
BEGIN
    IF v_rol_clean NOT IN ('profesor', 'alumno') THEN
        RAISE EXCEPTION 'ROL_INVALIDO';
    END IF;
    IF v_lang_clean NOT IN ('es', 'pt', 'en') THEN
        v_lang_clean := 'es';
    END IF;

    IF p_sucursales_ids IS NOT NULL AND array_length(p_sucursales_ids, 1) > 0 THEN
        v_branches := p_sucursales_ids;
        v_primary_branch := p_sucursales_ids[1];
    ELSE
        v_branches := ARRAY[p_sucursal_id];
        v_primary_branch := p_sucursal_id;
    END IF;

    INSERT INTO usuarios (
        nombre_completo,
        username,
        email,
        password_hash,
        rol,
        sucursal_id,
        idioma_preferido,
        estado_suscripcion,
        fecha_expiracion
    )
    VALUES (
        trim(p_nombre_completo),
        trim(p_username),
        lower(trim(p_email)),
        crypt(p_password, gen_salt('bf')),
        v_rol_clean,
        v_primary_branch,
        v_lang_clean,
        CASE WHEN v_rol_clean = 'profesor' THEN 'activo' ELSE 'pendiente' END,
        NULL
    )
    RETURNING usuarios.id INTO v_new_id;

    IF v_rol_clean = 'profesor' THEN
        INSERT INTO profesor_sucursales (profesor_id, sucursal_id)
        SELECT v_new_id, b_id
        FROM unnest(v_branches) AS b_id
        WHERE b_id IS NOT NULL
        ON CONFLICT DO NOTHING;
    END IF;

    RETURN QUERY
    SELECT
        u.id,
        u.nombre_completo,
        u.username,
        u.email,
        u.rol,
        u.avatar_url,
        u.sucursal_id,
        COALESCE(s.nombre, 'Sucursal Eliminada')::varchar AS sucursal_nombre,
        COALESCE(u.idioma_preferido, 'es')::varchar AS idioma_preferido,
        COALESCE(u.estado_suscripcion, 'activo')::varchar AS estado_suscripcion,
        u.fecha_expiracion,
        ARRAY(SELECT ps.sucursal_id FROM profesor_sucursales ps WHERE ps.profesor_id = u.id) AS sucursales_ids,
        ARRAY(SELECT s2.nombre::text FROM profesor_sucursales ps JOIN sucursales s2 ON s2.id = ps.sucursal_id WHERE ps.profesor_id = u.id) AS sucursales_nombres
    FROM usuarios u
    LEFT JOIN sucursales s ON s.id = u.sucursal_id
    WHERE u.id = v_new_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_create_profesor(text, text, text, text, uuid, text, text, uuid[]) TO anon;

-- 5. Modificar / promover profesor con soporte multi-sucursal
DROP FUNCTION IF EXISTS admin_manage_profesor(uuid, text, text, text, text, uuid, text, text);
DROP FUNCTION IF EXISTS admin_manage_profesor(uuid, text, text, text, text, uuid, text, text, uuid[]);
CREATE OR REPLACE FUNCTION admin_manage_profesor(
    p_user_id uuid,
    p_nombre_completo text DEFAULT NULL,
    p_username text DEFAULT NULL,
    p_email text DEFAULT NULL,
    p_password text DEFAULT NULL,
    p_sucursal_id uuid DEFAULT NULL,
    p_rol text DEFAULT NULL,
    p_idioma_preferido text DEFAULT NULL,
    p_sucursales_ids uuid[] DEFAULT NULL
)
RETURNS TABLE(
    id uuid,
    nombre_completo varchar,
    username varchar,
    email varchar,
    rol varchar,
    avatar_url text,
    sucursal_id uuid,
    sucursal_nombre varchar,
    idioma_preferido varchar,
    estado_suscripcion varchar,
    fecha_expiracion timestamptz,
    sucursales_ids uuid[],
    sucursales_nombres text[]
) AS $$
DECLARE
    v_rol_clean text;
    v_lang_clean text;
    v_final_rol text;
    v_primary_branch uuid;
BEGIN
    IF p_rol IS NOT NULL AND trim(p_rol) <> '' THEN
        v_rol_clean := lower(trim(p_rol));
        IF v_rol_clean NOT IN ('profesor', 'alumno') THEN
            RAISE EXCEPTION 'ROL_INVALIDO';
        END IF;
    ELSE
        v_rol_clean := NULL;
    END IF;

    IF p_idioma_preferido IS NOT NULL AND trim(p_idioma_preferido) <> '' THEN
        v_lang_clean := lower(trim(p_idioma_preferido));
        IF v_lang_clean NOT IN ('es', 'pt', 'en') THEN
            v_lang_clean := NULL;
        END IF;
    ELSE
        v_lang_clean := NULL;
    END IF;

    IF p_sucursales_ids IS NOT NULL AND array_length(p_sucursales_ids, 1) > 0 THEN
        v_primary_branch := p_sucursales_ids[1];
    ELSE
        v_primary_branch := p_sucursal_id;
    END IF;

    UPDATE usuarios u2
    SET
        nombre_completo = COALESCE(NULLIF(trim(p_nombre_completo), ''), u2.nombre_completo),
        username = COALESCE(NULLIF(trim(p_username), ''), u2.username),
        email = COALESCE(NULLIF(lower(trim(p_email)), ''), u2.email),
        password_hash = CASE
            WHEN p_password IS NOT NULL AND trim(p_password) <> ''
            THEN crypt(p_password, gen_salt('bf'))
            ELSE u2.password_hash
        END,
        sucursal_id = COALESCE(v_primary_branch, u2.sucursal_id),
        rol = COALESCE(v_rol_clean, u2.rol),
        idioma_preferido = COALESCE(v_lang_clean, u2.idioma_preferido),
        estado_suscripcion = CASE
            WHEN COALESCE(v_rol_clean, u2.rol) IN ('profesor', 'admin') THEN 'activo'
            ELSE u2.estado_suscripcion
        END,
        fecha_expiracion = CASE
            WHEN COALESCE(v_rol_clean, u2.rol) IN ('profesor', 'admin') THEN NULL
            ELSE u2.fecha_expiracion
        END
    WHERE u2.id = p_user_id
    RETURNING u2.rol, u2.sucursal_id INTO v_final_rol, v_primary_branch;

    IF v_final_rol = 'profesor' THEN
        IF p_sucursales_ids IS NOT NULL AND array_length(p_sucursales_ids, 1) > 0 THEN
            DELETE FROM profesor_sucursales WHERE profesor_id = p_user_id;
            INSERT INTO profesor_sucursales (profesor_id, sucursal_id)
            SELECT p_user_id, b_id
            FROM unnest(p_sucursales_ids) AS b_id
            WHERE b_id IS NOT NULL
            ON CONFLICT DO NOTHING;
        ELSIF p_sucursal_id IS NOT NULL THEN
            DELETE FROM profesor_sucursales WHERE profesor_id = p_user_id;
            INSERT INTO profesor_sucursales (profesor_id, sucursal_id)
            VALUES (p_user_id, p_sucursal_id)
            ON CONFLICT DO NOTHING;
        ELSE
            INSERT INTO profesor_sucursales (profesor_id, sucursal_id)
            VALUES (p_user_id, v_primary_branch)
            ON CONFLICT DO NOTHING;
        END IF;
    ELSIF v_final_rol = 'alumno' THEN
        DELETE FROM profesor_sucursales WHERE profesor_id = p_user_id;
    END IF;

    RETURN QUERY
    SELECT
        u.id,
        u.nombre_completo,
        u.username,
        u.email,
        u.rol,
        u.avatar_url,
        u.sucursal_id,
        COALESCE(s.nombre, 'Sucursal Eliminada')::varchar AS sucursal_nombre,
        COALESCE(u.idioma_preferido, 'es')::varchar AS idioma_preferido,
        COALESCE(u.estado_suscripcion, 'activo')::varchar AS estado_suscripcion,
        u.fecha_expiracion,
        ARRAY(SELECT ps.sucursal_id FROM profesor_sucursales ps WHERE ps.profesor_id = u.id) AS sucursales_ids,
        ARRAY(SELECT s2.nombre::text FROM profesor_sucursales ps JOIN sucursales s2 ON s2.id = ps.sucursal_id WHERE ps.profesor_id = u.id) AS sucursales_nombres
    FROM usuarios u
    LEFT JOIN sucursales s ON s.id = u.sucursal_id
    WHERE u.id = p_user_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_manage_profesor(uuid, text, text, text, text, uuid, text, text, uuid[]) TO anon;

-- 6. Pendientes de activación considerando todas las sucursales de cada profesor
CREATE OR REPLACE FUNCTION get_alumnos_pendientes(p_profesor_id UUID)
RETURNS TABLE(
    id UUID,
    nombre_completo VARCHAR,
    username VARCHAR,
    email VARCHAR,
    sucursal_id UUID,
    sucursal_nombre VARCHAR,
    avatar_url TEXT,
    fecha_registro TIMESTAMPTZ,
    estado_suscripcion VARCHAR,
    fecha_expiracion TIMESTAMPTZ
) AS $$
DECLARE
    v_profesor usuarios;
BEGIN
    SELECT * INTO v_profesor FROM usuarios WHERE usuarios.id = p_profesor_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Usuario no encontrado';
    END IF;

    IF v_profesor.rol = 'admin' THEN
        RETURN QUERY
        SELECT u.id, u.nombre_completo, u.username, u.email, u.sucursal_id, s.nombre,
               u.avatar_url, u.fecha_registro, u.estado_suscripcion, u.fecha_expiracion
        FROM usuarios u
        JOIN sucursales s ON u.sucursal_id = s.id
        WHERE u.rol = 'alumno'
          AND (u.estado_suscripcion = 'pendiente' OR u.estado_suscripcion = 'expirado' OR (u.fecha_expiracion IS NOT NULL AND u.fecha_expiracion < NOW()))
        ORDER BY u.fecha_registro DESC;
    ELSE
        RETURN QUERY
        SELECT u.id, u.nombre_completo, u.username, u.email, u.sucursal_id, s.nombre,
               u.avatar_url, u.fecha_registro, u.estado_suscripcion, u.fecha_expiracion
        FROM usuarios u
        JOIN sucursales s ON u.sucursal_id = s.id
        WHERE u.rol = 'alumno'
          AND (
              u.sucursal_id = v_profesor.sucursal_id
              OR EXISTS (
                  SELECT 1 FROM profesor_sucursales ps
                  WHERE ps.profesor_id = p_profesor_id AND ps.sucursal_id = u.sucursal_id
              )
          )
          AND (u.estado_suscripcion = 'pendiente' OR u.estado_suscripcion = 'expirado' OR (u.fecha_expiracion IS NOT NULL AND u.fecha_expiracion < NOW()))
        ORDER BY u.fecha_registro DESC;
    END IF;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION get_alumnos_pendientes(UUID) TO anon, alumno, profesor, admin;

-- 7. Activar pase permitiendo que cualquier profesor asignado a esa sucursal (multi-sede) active al alumno
DROP FUNCTION IF EXISTS activar_pase_alumno(UUID, UUID, INT, INT, TEXT);
CREATE OR REPLACE FUNCTION activar_pase_alumno(
    p_alumno_id UUID,
    p_profesor_id UUID,
    p_dias INT DEFAULT 30,
    p_cantidad INT DEFAULT NULL,
    p_unidad TEXT DEFAULT NULL
) RETURNS JSONB AS $$
DECLARE
    v_alumno usuarios;
    v_profesor usuarios;
    v_nueva_expiracion TIMESTAMPTZ;
    v_unidad TEXT;
    v_cantidad INT;
    v_dias_audit INT;
    v_interval INTERVAL;
    v_autorizado BOOLEAN := FALSE;
BEGIN
    SELECT * INTO v_profesor FROM usuarios WHERE usuarios.id = p_profesor_id AND rol IN ('profesor', 'admin');
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Profesor o Administrador no autorizado';
    END IF;

    SELECT * INTO v_alumno FROM usuarios WHERE usuarios.id = p_alumno_id AND rol = 'alumno';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Alumno no encontrado';
    END IF;

    IF v_profesor.rol = 'admin' THEN
        v_autorizado := TRUE;
    ELSE
        v_autorizado := (
            v_profesor.sucursal_id = v_alumno.sucursal_id
            OR EXISTS (
                SELECT 1 FROM profesor_sucursales ps
                WHERE ps.profesor_id = p_profesor_id AND ps.sucursal_id = v_alumno.sucursal_id
            )
        );
    END IF;

    IF NOT v_autorizado THEN
        RAISE EXCEPTION 'El profesor solo puede activar alumnos de su propia sucursal';
    END IF;

    v_unidad := LOWER(TRIM(COALESCE(p_unidad, '')));
    v_cantidad := COALESCE(p_cantidad, 1);

    IF v_unidad = 'día' THEN
        v_unidad := 'dia';
    END IF;

    IF v_cantidad <= 0 THEN
        RAISE EXCEPTION 'Cantidad de pase inválida';
    END IF;

    IF v_unidad = 'hora' THEN
        v_interval := (v_cantidad || ' hours')::INTERVAL;
        v_dias_audit := 0;
    ELSIF v_unidad = 'dia' THEN
        v_interval := (v_cantidad || ' days')::INTERVAL;
        v_dias_audit := v_cantidad;
    ELSIF v_unidad = 'semana' THEN
        v_dias_audit := v_cantidad * 7;
        v_interval := (v_dias_audit || ' days')::INTERVAL;
    ELSIF v_unidad = 'mes' THEN
        v_dias_audit := v_cantidad * 30;
        v_interval := (v_dias_audit || ' days')::INTERVAL;
    ELSIF v_unidad = '' THEN
        v_dias_audit := COALESCE(p_dias, 30);
        IF v_dias_audit <= 0 THEN
            RAISE EXCEPTION 'Días de pase inválidos';
        END IF;
        v_interval := (v_dias_audit || ' days')::INTERVAL;
        v_unidad := CASE WHEN v_dias_audit = 30 THEN 'mes' ELSE 'dia' END;
        v_cantidad := CASE WHEN v_dias_audit = 30 THEN 1 ELSE v_dias_audit END;
    ELSE
        RAISE EXCEPTION 'Unidad de pase no soportada: %', v_unidad;
    END IF;

    IF v_alumno.fecha_expiracion IS NOT NULL AND v_alumno.fecha_expiracion > NOW() THEN
        v_nueva_expiracion := v_alumno.fecha_expiracion + v_interval;
    ELSE
        v_nueva_expiracion := NOW() + v_interval;
    END IF;

    UPDATE usuarios
    SET estado_suscripcion = 'activo',
        fecha_expiracion = v_nueva_expiracion
    WHERE usuarios.id = p_alumno_id;

    INSERT INTO activaciones_pases (alumno_id, profesor_id, sucursal_id, fecha_expiracion, dias_activados, unidad, cantidad)
    VALUES (p_alumno_id, p_profesor_id, v_alumno.sucursal_id, v_nueva_expiracion, v_dias_audit, v_unidad, v_cantidad);

    RETURN jsonb_build_object(
        'success', true,
        'alumno_id', p_alumno_id,
        'nombre_completo', v_alumno.nombre_completo,
        'estado_suscripcion', 'activo',
        'fecha_expiracion', v_nueva_expiracion,
        'profesor_id', p_profesor_id,
        'unidad', v_unidad,
        'cantidad', v_cantidad
    );
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION activar_pase_alumno(UUID, UUID, INT, INT, TEXT) TO anon, alumno, profesor, admin;

-- 8. Listar alumnos incluyendo todas las sucursales de un profesor multi-sede
DROP FUNCTION IF EXISTS admin_list_alumnos(uuid);
DROP FUNCTION IF EXISTS admin_list_alumnos(uuid, uuid);
CREATE OR REPLACE FUNCTION admin_list_alumnos(
    p_sucursal_id uuid DEFAULT NULL,
    p_profesor_id uuid DEFAULT NULL
)
RETURNS TABLE(
    id uuid,
    nombre_completo varchar,
    username varchar,
    email varchar,
    avatar_url text,
    sucursal_id uuid,
    sucursal_nombre varchar
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        u.id,
        u.nombre_completo,
        u.username,
        u.email,
        u.avatar_url,
        u.sucursal_id,
        COALESCE(s.nombre, 'Sucursal Eliminada')::varchar AS sucursal_nombre
    FROM usuarios u
    LEFT JOIN sucursales s ON s.id = u.sucursal_id
    WHERE u.rol = 'alumno'
      AND (
          CASE
              WHEN p_profesor_id IS NOT NULL THEN (
                  u.sucursal_id = (SELECT u_p.sucursal_id FROM usuarios u_p WHERE u_p.id = p_profesor_id)
                  OR EXISTS (
                      SELECT 1 FROM profesor_sucursales ps
                      WHERE ps.profesor_id = p_profesor_id AND ps.sucursal_id = u.sucursal_id
                  )
              )
              ELSE (p_sucursal_id IS NULL OR u.sucursal_id = p_sucursal_id)
          END
      )
    ORDER BY u.fecha_registro;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_list_alumnos(uuid, uuid) TO anon, alumno, profesor, admin;
