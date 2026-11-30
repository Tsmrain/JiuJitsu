-- ==============================================================================
-- MIGRACIÓN 26: GARANTIZAR VIDEO DE REFERENCIA E INSTRUCTOR REAL EN REPORTES
-- ==============================================================================

-- 1. Ordenar get_video_referencia_by_tecnica por el video más reciente
DROP FUNCTION IF EXISTS public.get_video_referencia_by_tecnica(uuid);
CREATE OR REPLACE FUNCTION public.get_video_referencia_by_tecnica(p_tecnica_id uuid)
RETURNS TABLE(id uuid, url_video_gcs character varying, profesor_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    RETURN QUERY
    SELECT vr.id, vr.url_video_gcs, vr.profesor_id
    FROM videos_referencia vr
    WHERE vr.tecnica_id = p_tecnica_id
    ORDER BY vr.fecha_subida DESC NULLS LAST, vr.id DESC
    LIMIT 1;
END;
$$;
GRANT EXECUTE ON FUNCTION public.get_video_referencia_by_tecnica(uuid) TO public, anon, alumno, profesor, admin, postgres;

-- 2. Ordenar get_tecnicas_with_videos cronológicamente por fecha_subida ASC
DROP FUNCTION IF EXISTS get_tecnicas_with_videos();
CREATE FUNCTION get_tecnicas_with_videos()
RETURNS TABLE(
    id UUID, nombre VARCHAR, nivel_cinturon VARCHAR, video_id UUID,
    video_profesor_id UUID, video_url VARCHAR, tiene_patron BOOLEAN,
    mensaje_profesor TEXT
) AS $$
BEGIN
    RETURN QUERY
    SELECT t.id, t.nombre, t.nivel_cinturon, vr.id, vr.profesor_id, vr.url_video_gcs,
           (EXISTS (SELECT 1 FROM patrones_referencia pr WHERE pr.tecnica_id = t.id AND pr.activo = TRUE)), t.mensaje_profesor
    FROM tecnicas t
    LEFT JOIN videos_referencia vr ON vr.tecnica_id = t.id
    ORDER BY t.nombre ASC, vr.fecha_subida ASC NULLS LAST, vr.id ASC NULLS LAST;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
GRANT EXECUTE ON FUNCTION get_tecnicas_with_videos() TO public, anon, alumno, profesor, admin, postgres;

-- 3. Actualizar get_evaluacion_by_id con fallback a cualquier video_referencia de la técnica
DROP FUNCTION IF EXISTS public.get_evaluacion_by_id(uuid);
CREATE OR REPLACE FUNCTION public.get_evaluacion_by_id(p_evaluacion_id uuid)
  RETURNS TABLE(
    id uuid,
    alumno_id uuid,
    tecnica_id uuid,
    tecnica_nombre character varying,
    estado character varying,
    porcentaje_similitud numeric,
    feedback_gemini_es text,
    feedback_gemini_pt text,
    feedback_summary text,
    url_video_alumno text,
    video_referencia_url character varying,
    video_referencia_profesor_nombre character varying
  )
  LANGUAGE plpgsql
  SECURITY DEFINER
AS $function$
BEGIN
    RETURN QUERY
    SELECT
        e.id,
        e.alumno_id,
        e.tecnica_id,
        COALESCE(t.nombre, 'Técnica')::varchar AS tecnica_nombre,
        e.estado,
        e.porcentaje_similitud,
        e.feedback_gemini_es,
        e.feedback_gemini_pt,
        e.feedback_summary,
        e.url_video_alumno::text,
        COALESCE(vr.url_video_gcs, '')::varchar AS video_referencia_url,
        COALESCE(u_prof.nombre_completo, 'Profesor')::varchar AS video_referencia_profesor_nombre
    FROM evaluaciones_alumnos e
    LEFT JOIN tecnicas t ON t.id = e.tecnica_id
    LEFT JOIN LATERAL (
        SELECT vr_sub.id, vr_sub.url_video_gcs, vr_sub.profesor_id
        FROM videos_referencia vr_sub
        WHERE vr_sub.id = e.video_referencia_id
           OR vr_sub.tecnica_id = e.tecnica_id
        ORDER BY (CASE WHEN vr_sub.id = e.video_referencia_id THEN 0 ELSE 1 END),
                 vr_sub.fecha_subida DESC NULLS LAST,
                 vr_sub.id DESC
        LIMIT 1
    ) vr ON TRUE
    LEFT JOIN usuarios u_prof ON u_prof.id = vr.profesor_id
    WHERE e.id = p_evaluacion_id;
END;
$function$;
GRANT EXECUTE ON FUNCTION public.get_evaluacion_by_id(uuid) TO public, anon, alumno, profesor, admin, postgres;

-- 4. Actualizar admin_list_evaluaciones_alumno con el mismo fallback para Mi Progreso y Panel Instructor
DROP FUNCTION IF EXISTS admin_list_evaluaciones_alumno(UUID);
CREATE OR REPLACE FUNCTION admin_list_evaluaciones_alumno(p_alumno_id UUID)
RETURNS TABLE(
    id UUID,
    tecnica_id UUID,
    tecnica_nombre VARCHAR,
    porcentaje_similitud NUMERIC,
    estado VARCHAR,
    feedback_gemini_es TEXT,
    feedback_gemini_pt TEXT,
    feedback_summary TEXT,
    fecha_evaluacion TIMESTAMPTZ,
    url_video_alumno TEXT,
    video_referencia_url TEXT,
    video_referencia_profesor_nombre VARCHAR,
    sucursal_id UUID,
    sucursal_nombre VARCHAR
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        e.id,
        e.tecnica_id,
        COALESCE(t.nombre, 'Técnica')::VARCHAR,
        e.porcentaje_similitud,
        e.estado,
        e.feedback_gemini_es,
        e.feedback_gemini_pt,
        e.feedback_summary,
        e.fecha_evaluacion,
        e.url_video_alumno::TEXT,
        vr.url_video_gcs::TEXT,
        COALESCE(u_prof.nombre_completo, 'Profesor')::VARCHAR,
        e.sucursal_id,
        COALESCE(s.nombre, 'Sucursal no registrada')::VARCHAR AS sucursal_nombre
    FROM evaluaciones_alumnos e
    LEFT JOIN tecnicas t ON t.id = e.tecnica_id
    LEFT JOIN LATERAL (
        SELECT vr_sub.id, vr_sub.url_video_gcs, vr_sub.profesor_id
        FROM videos_referencia vr_sub
        WHERE vr_sub.id = e.video_referencia_id
           OR vr_sub.tecnica_id = e.tecnica_id
        ORDER BY (CASE WHEN vr_sub.id = e.video_referencia_id THEN 0 ELSE 1 END),
                 vr_sub.fecha_subida DESC NULLS LAST,
                 vr_sub.id DESC
        LIMIT 1
    ) vr ON TRUE
    LEFT JOIN usuarios u_prof ON u_prof.id = vr.profesor_id
    LEFT JOIN sucursales s ON s.id = e.sucursal_id
    WHERE e.alumno_id = p_alumno_id
      AND COALESCE(e.estado, '') NOT IN ('cancelado', 'procesando', 'en_progreso_worker')
    ORDER BY e.fecha_evaluacion DESC;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
GRANT EXECUTE ON FUNCTION admin_list_evaluaciones_alumno(UUID) TO public, anon, alumno, profesor, admin, postgres;

-- 5. Backfill en evaluaciones_alumnos históricas sin video_referencia_id
UPDATE evaluaciones_alumnos e
SET video_referencia_id = sub.vr_id
FROM (
    SELECT DISTINCT ON (vr.tecnica_id) vr.tecnica_id, vr.id AS vr_id
    FROM videos_referencia vr
    ORDER BY vr.tecnica_id, vr.fecha_subida DESC NULLS LAST, vr.id DESC
) sub
WHERE e.tecnica_id = sub.tecnica_id
  AND e.video_referencia_id IS NULL;

NOTIFY pgrst, 'reload schema';
