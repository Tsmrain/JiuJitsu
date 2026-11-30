-- ==============================================================================
-- MIGRACIÓN 22: LOGO OPCIONAL DEL GYM EN SUCURSALES
-- ==============================================================================
ALTER TABLE sucursales
    ADD COLUMN IF NOT EXISTS logo_url TEXT;

DROP FUNCTION IF EXISTS admin_create_sucursal(text, text, text, text, numeric, numeric);
DROP FUNCTION IF EXISTS admin_create_sucursal(text, text, text, text, numeric, numeric, text, text, text);
DROP FUNCTION IF EXISTS admin_create_sucursal(text, text, text, text, numeric, numeric, text, text, text, text);
CREATE OR REPLACE FUNCTION admin_create_sucursal(
    p_nombre text,
    p_pais text,
    p_ciudad text,
    p_direccion text,
    p_latitud numeric,
    p_longitud numeric,
    p_google_maps_url text DEFAULT NULL,
    p_horarios text DEFAULT NULL,
    p_precios text DEFAULT NULL,
    p_logo_url text DEFAULT NULL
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
    precios text,
    logo_url text
) AS $$
DECLARE
    new_id uuid;
BEGIN
    INSERT INTO sucursales (nombre, pais, ciudad, direccion, latitud, longitud, google_maps_url, horarios, precios, logo_url)
    VALUES (p_nombre, p_pais, p_ciudad, p_direccion, p_latitud, p_longitud, p_google_maps_url, p_horarios, p_precios, p_logo_url)
    RETURNING sucursales.id INTO new_id;

    RETURN QUERY
    SELECT s.id, s.nombre, s.pais, s.ciudad, s.direccion, s.latitud, s.longitud, s.google_maps_url, s.horarios, s.precios, s.logo_url
    FROM sucursales s
    WHERE s.id = new_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_create_sucursal(text, text, text, text, numeric, numeric, text, text, text, text) TO anon;

DROP FUNCTION IF EXISTS admin_update_sucursal(uuid, text, text, text, text, numeric, numeric);
DROP FUNCTION IF EXISTS admin_update_sucursal(uuid, text, text, text, text, numeric, numeric, text, text, text);
DROP FUNCTION IF EXISTS admin_update_sucursal(uuid, text, text, text, text, numeric, numeric, text, text, text, text);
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
    p_precios text DEFAULT NULL,
    p_logo_url text DEFAULT NULL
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
    precios text,
    logo_url text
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
        precios = p_precios,
        logo_url = p_logo_url
    WHERE sucursales.id = p_sucursal_id;

    RETURN QUERY
    SELECT s.id, s.nombre, s.pais, s.ciudad, s.direccion, s.latitud, s.longitud, s.google_maps_url, s.horarios, s.precios, s.logo_url
    FROM sucursales s
    WHERE s.id = p_sucursal_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION admin_update_sucursal(uuid, text, text, text, text, numeric, numeric, text, text, text, text) TO anon;
