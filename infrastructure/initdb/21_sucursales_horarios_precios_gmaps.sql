-- ==============================================================================
-- MIGRACIÓN 21: ENLACE GOOGLE MAPS, HORARIOS Y PRECIOS POR SUCURSAL
-- ==============================================================================
ALTER TABLE sucursales
    ADD COLUMN IF NOT EXISTS google_maps_url TEXT,
    ADD COLUMN IF NOT EXISTS horarios TEXT,
    ADD COLUMN IF NOT EXISTS precios TEXT;

DROP FUNCTION IF EXISTS admin_create_sucursal(text, text, text, text, numeric, numeric);
DROP FUNCTION IF EXISTS admin_create_sucursal(text, text, text, text, numeric, numeric, text, text, text);
CREATE OR REPLACE FUNCTION admin_create_sucursal(
    p_nombre text,
    p_pais text,
    p_ciudad text,
    p_direccion text,
    p_latitud numeric,
    p_longitud numeric,
    p_google_maps_url text DEFAULT NULL,
    p_horarios text DEFAULT NULL,
    p_precios text DEFAULT NULL
)
RETURNS TABLE(
    id uuid,
    nombre varchar,
    pais varchar,
    ciudad varchar,
    direccion varchar,
    latitud numeric,
    longitud numeric,
    google_maps_url text,
    horarios text,
    precios text
) AS $$
DECLARE
    new_id uuid;
BEGIN
    INSERT INTO sucursales (nombre, pais, ciudad, direccion, latitud, longitud, google_maps_url, horarios, precios)
    VALUES (p_nombre, p_pais, p_ciudad, p_direccion, p_latitud, p_longitud, p_google_maps_url, p_horarios, p_precios)
    RETURNING sucursales.id INTO new_id;

    RETURN QUERY
    SELECT s.id, s.nombre, s.pais, s.ciudad, s.direccion, s.latitud, s.longitud, s.google_maps_url, s.horarios, s.precios
    FROM sucursales s
    WHERE s.id = new_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_create_sucursal(text, text, text, text, numeric, numeric, text, text, text) TO anon;

DROP FUNCTION IF EXISTS admin_update_sucursal(uuid, text, text, text, text, numeric, numeric);
DROP FUNCTION IF EXISTS admin_update_sucursal(uuid, text, text, text, text, numeric, numeric, text, text, text);
CREATE OR REPLACE FUNCTION admin_update_sucursal(
    p_sucursal_id uuid,
    p_nombre text,
    p_pais text,
    p_ciudad text,
    p_direccion text,
    p_latitud numeric,
    p_longitud numeric,
    p_google_maps_url text DEFAULT NULL,
    p_horarios text DEFAULT NULL,
    p_precios text DEFAULT NULL
)
RETURNS TABLE(
    id uuid,
    nombre varchar,
    pais varchar,
    ciudad varchar,
    direccion varchar,
    latitud numeric,
    longitud numeric,
    google_maps_url text,
    horarios text,
    precios text
) AS $$
BEGIN
    UPDATE sucursales
    SET
        nombre = p_nombre,
        pais = p_pais,
        ciudad = p_ciudad,
        direccion = p_direccion,
        latitud = p_latitud,
        longitud = p_longitud,
        google_maps_url = COALESCE(p_google_maps_url, sucursales.google_maps_url),
        horarios = p_horarios,
        precios = p_precios
    WHERE sucursales.id = p_sucursal_id;

    RETURN QUERY
    SELECT s.id, s.nombre, s.pais, s.ciudad, s.direccion, s.latitud, s.longitud, s.google_maps_url, s.horarios, s.precios
    FROM sucursales s
    WHERE s.id = p_sucursal_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_update_sucursal(uuid, text, text, text, text, numeric, numeric, text, text, text) TO anon;

-- Poblar valores iniciales en la sede existente si aún no tiene horarios/precios cargados
UPDATE sucursales
SET
    horarios = COALESCE(horarios, E'Lun a Vie: 07:00–08:30 · 19:30–21:00\nSábados: 10:00–11:30'),
    precios = COALESCE(precios, 'Bs 350 / mes (Pase Libre)')
WHERE horarios IS NULL OR precios IS NULL;
