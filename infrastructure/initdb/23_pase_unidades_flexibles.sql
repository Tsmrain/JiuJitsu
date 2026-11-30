-- ==============================================================================
-- MIGRACIÓN 23: SOPORTE FLEXIBLE DE PASES (HORA, DÍA, SEMANA, MES)
-- Por defecto mantiene el esquema mensual (30 días), permitiendo activar pases
-- por hora, día, semana o mes según la tarifa de cada academia.
-- ==============================================================================

ALTER TABLE activaciones_pases
    ADD COLUMN IF NOT EXISTS unidad VARCHAR(15) DEFAULT 'mes',
    ADD COLUMN IF NOT EXISTS cantidad INT DEFAULT 1;

DROP FUNCTION IF EXISTS activar_pase_alumno(UUID, UUID, INT);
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
BEGIN
    SELECT * INTO v_profesor FROM usuarios WHERE id = p_profesor_id AND rol IN ('profesor', 'admin');
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Profesor o Administrador no autorizado';
    END IF;

    SELECT * INTO v_alumno FROM usuarios WHERE id = p_alumno_id AND rol = 'alumno';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Alumno no encontrado';
    END IF;

    IF v_profesor.rol = 'profesor' AND v_profesor.sucursal_id != v_alumno.sucursal_id THEN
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
    WHERE id = p_alumno_id;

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
