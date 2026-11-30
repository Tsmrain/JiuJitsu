-- ==============================================================================
-- DISEÑO DE BASE DE DATOS HÍBRIDA (CAPA RELACIONAL) - ITERACIÓN C2
-- Metodología: Michael V. Mannino (Normalización 3NF / BCNF)
-- ==============================================================================

-- Habilitar extensión para UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Tabla: sucursales
CREATE TABLE sucursales (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nombre VARCHAR(100) NOT NULL,
    pais VARCHAR(50) NOT NULL,
    ciudad VARCHAR(50) NOT NULL,
    direccion VARCHAR(200),
    latitud NUMERIC(10, 7),
    longitud NUMERIC(10, 7),
    google_maps_url TEXT,
    horarios TEXT,
    precios TEXT,
    logo_url TEXT,
    idioma_predeterminado VARCHAR(10) DEFAULT 'es',
    fecha_registro TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Tabla: usuarios (Contiene alumnos, profesores y admins)
CREATE TABLE usuarios (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    sucursal_id UUID NOT NULL REFERENCES sucursales(id) ON DELETE RESTRICT,
    nombre_completo VARCHAR(150) NOT NULL,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('admin', 'profesor', 'alumno')),
    idioma_preferido VARCHAR(10) DEFAULT 'es',
    avatar_url TEXT,
    fecha_registro TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2b. Tabla puente N:M: profesor_sucursales (un profesor puede dictar clases en varias sedes)
CREATE TABLE IF NOT EXISTS profesor_sucursales (
    profesor_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    sucursal_id UUID NOT NULL REFERENCES sucursales(id) ON DELETE CASCADE,
    fecha_asignacion TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (profesor_id, sucursal_id)
);

-- 3. Tabla: tecnicas
CREATE TABLE tecnicas (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nombre VARCHAR(100) NOT NULL,
    nivel_cinturon VARCHAR(20) NOT NULL,
    patron_activo_id UUID NULL
);

-- 4. Tabla: videos_referencia (Videos base para comparar)
CREATE TABLE videos_referencia (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tecnica_id UUID NOT NULL REFERENCES tecnicas(id) ON DELETE CASCADE,
    profesor_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    url_video_gcs VARCHAR(255) NOT NULL,
    duracion_segundos NUMERIC(5,2),
    vector_qdrant_id UUID UNIQUE NOT NULL,
    fecha_subida TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Tabla: evaluaciones_alumnos (Resultados de inferencia)
CREATE TABLE evaluaciones_alumnos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    alumno_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    tecnica_id UUID NOT NULL REFERENCES tecnicas(id) ON DELETE CASCADE,
    video_referencia_id UUID NOT NULL REFERENCES videos_referencia(id) ON DELETE CASCADE,
    url_video_alumno VARCHAR(255) NOT NULL,
    porcentaje_similitud NUMERIC(5,2),
    feedback_gemini_es TEXT,
    feedback_gemini_pt TEXT,
    feedback_summary TEXT,
    vector_qdrant_id UUID UNIQUE,
    estado VARCHAR(30) NOT NULL DEFAULT 'procesando',
    fecha_evaluacion TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Índices adicionales para rendimiento
CREATE INDEX idx_usuarios_sucursal ON usuarios(sucursal_id);
CREATE INDEX idx_videos_referencia_tecnica ON videos_referencia(tecnica_id);
CREATE INDEX idx_evaluaciones_alumno ON evaluaciones_alumnos(alumno_id);
