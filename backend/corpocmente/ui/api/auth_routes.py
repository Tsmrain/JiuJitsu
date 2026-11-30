from datetime import datetime, timedelta, timezone
import os
import shutil
import logging
from typing import List, Optional, Union, Dict, Any
from uuid import UUID, uuid4
from fastapi import APIRouter, HTTPException, status, Header
from pydantic import BaseModel, EmailStr, Field, field_validator
import urllib.request
import urllib.parse
import json
import re
import jwt as pyjwt

from corpocmente.infrastructure.persistence.postgrest_client import PostgrestClient
from corpocmente.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Autenticación y Sucursales"])

# Modelos Pydantic DTO
class LoginRequest(BaseModel):
    username_or_email: str
    password: str

def _validate_username_str(v: str) -> str:
    v = v.strip()
    if not re.match(r"^[a-zA-Z0-9_]+$", v):
        raise ValueError("El nombre de usuario solo puede contener letras, números y guiones bajos (sin espacios ni caracteres especiales)")
    return v


class SignupRequest(BaseModel):
    email: Optional[str] = None
    nombre_completo: Optional[str] = None
    username: str
    password: str
    rol: str = "alumno" # Registro público restringido estrictamente a 'alumno'
    sucursal_id: Optional[UUID] = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return _validate_username_str(v)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().lower()
        if clean == "":
            return None
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Formato de correo electrónico inválido.")
        return clean

class LoginResponse(BaseModel):
    token: str
    user_id: UUID
    nombre_completo: str
    username: str
    email: str
    rol: str
    avatar_url: Optional[str] = None
    sucursal_id: Optional[UUID] = None
    sucursal_nombre: str
    sucursales_ids: List[UUID] = Field(default_factory=list)
    sucursales_nombres: List[str] = Field(default_factory=list)
    idioma_preferido: Optional[str] = "es"
    estado_suscripcion: Optional[str] = None
    fecha_expiracion: Optional[str] = None

class AlumnoPendienteResponse(BaseModel):
    id: UUID
    nombre_completo: str
    username: str
    email: str
    sucursal_id: Optional[UUID] = None
    sucursal_nombre: str
    avatar_url: Optional[str] = None
    fecha_registro: Optional[datetime] = None
    estado_suscripcion: str
    fecha_expiracion: Optional[datetime] = None

class ActivarPaseRequest(BaseModel):
    dias: Optional[int] = None
    cantidad: Optional[int] = None
    unidad: Optional[str] = None  # 'hora' | 'dia' | 'semana' | 'mes'
    notas: Optional[str] = None

class ActivarPaseResponse(BaseModel):
    success: bool
    alumno_id: UUID
    nombre_completo: Optional[str] = None
    estado_suscripcion: str
    fecha_expiracion: Optional[datetime] = None
    profesor_id: UUID
    unidad: Optional[str] = None
    cantidad: Optional[int] = None

class CambiarSucursalRequest(BaseModel):
    nueva_sucursal_id: UUID
    notas: Optional[str] = None

class CambiarSucursalResponse(BaseModel):
    success: bool
    user_id: UUID
    nombre_completo: str
    username: str
    sucursal_anterior_id: Optional[UUID] = None
    sucursal_nueva_id: UUID
    sucursal_nueva_nombre: str
    mensaje: str

class SucursalCreate(BaseModel):
    nombre: str
    pais: str
    ciudad: str
    direccion: Optional[str] = None
    latitud: float
    longitud: float
    google_maps_url: Optional[str] = None
    horarios: Optional[str] = None
    precios: Optional[str] = None
    logo_url: Optional[str] = None

class SucursalResponse(BaseModel):
    id: UUID
    nombre: str
    pais: str
    ciudad: str
    direccion: Optional[str] = None
    latitud: float
    longitud: float
    google_maps_url: Optional[str] = None
    horarios: Optional[str] = None
    precios: Optional[str] = None
    logo_url: Optional[str] = None
    profesores_count: int = 0

class ProfesorResponse(BaseModel):
    user_id: UUID
    nombre_completo: str
    username: str
    email: str
    avatar_url: Optional[str] = None
    sucursal_id: Optional[UUID] = None
    sucursal_nombre: str
    sucursales_ids: List[UUID] = Field(default_factory=list)
    sucursales_nombres: List[str] = Field(default_factory=list)

class ParseGmapsRequest(BaseModel):
    url: str

class ParseGmapsResponse(BaseModel):
    nombre: Optional[str] = None
    pais: Optional[str] = None
    ciudad: Optional[str] = None
    direccion: Optional[str] = None
    latitud: float
    longitud: float

class UserUpdateRequest(BaseModel):
    nombre_completo: Optional[str] = None
    password: Optional[str] = None
    avatar_url: Optional[str] = None
    idioma_preferido: Optional[str] = None

class IdiomaUpdateRequest(BaseModel):
    idioma: str

def _validate_email_str(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    clean = v.strip().lower()
    if clean == "":
        return None
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
        raise ValueError("Formato de correo electrónico inválido.")
    return clean


class AdminCreateProfesorRequest(BaseModel):
    nombre_completo: str
    username: str
    password: str
    email: Optional[str] = None
    sucursal_id: Optional[UUID] = None
    sucursales_ids: Optional[List[UUID]] = None
    idioma_preferido: str = "es"

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return _validate_username_str(v)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        return _validate_email_str(v)

class AdminUpdateProfesorRequest(BaseModel):
    nombre_completo: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    sucursal_id: Optional[UUID] = None
    sucursales_ids: Optional[List[UUID]] = None
    rol: Optional[str] = None
    idioma_preferido: Optional[str] = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_username_str(v)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        return _validate_email_str(v)


def get_db():
    return PostgrestClient()

def get_user_idioma(user_id: Union[str, UUID]) -> str:
    db = get_db()
    try:
        res = db.rpc("get_user_idioma", {"p_user_id": str(user_id)})
        if res and isinstance(res, str) and res.strip():
            return res.strip().lower()
    except Exception as e:
        logger.debug(f"Error getting user idioma: {e}")
    return "es"

def set_user_idioma(user_id: Union[str, UUID], idioma: str) -> str:
    db = get_db()
    clean_lang = idioma.strip().lower() if idioma else "es"
    if clean_lang not in ["es", "pt", "en"]:
        clean_lang = "es"
    try:
        res = db.rpc("set_user_idioma", {"p_user_id": str(user_id), "p_idioma": clean_lang})
        if res:
            return res.strip().lower()
    except Exception as e:
        logger.warning(f"Error setting user idioma: {e}")
    return clean_lang

def clean_fallback_summary(feedback: Optional[str]) -> str:
    if not feedback:
        return "Technique feedback"
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", feedback.strip())
    summary = sentences[0].strip() if sentences else feedback.strip()
    if "(" in summary and ")" not in summary[summary.rfind("("):]:
        summary = summary[:summary.rfind("(")].rstrip(" ,;:")
    words = summary.split()
    if len(words) > 8:
        summary = " ".join(words[:8]) + "..."
    return summary

def _decode_jwt(authorization: Optional[str]) -> dict:
    """
    Decodifica y verifica un JWT firmado (HS256).
    Lanza HTTPException 401 si falta el header, está malformado o expiró.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required."
        )

    token_str = authorization[7:].strip()

    try:
        payload = pyjwt.decode(
            token_str,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired."
        )
    except pyjwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token or signature."
        )

    if not payload.get("uid") or not payload.get("role"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incomplete token."
        )

    return payload


def require_admin(authorization: Optional[str]) -> dict:
    """Verifica JWT válido + rol admin."""
    payload = _decode_jwt(authorization)
    if payload.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required."
        )
    return payload


def require_staff(authorization: Optional[str]) -> dict:
    """Verifica JWT válido + rol admin o profesor."""
    payload = _decode_jwt(authorization)
    if payload.get("role") not in ["admin", "profesor"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff privileges required (admin or professor)."
        )
    return payload


def require_auth(authorization: Optional[str]) -> dict:
    """Verifica JWT válido (cualquier rol)."""
    return _decode_jwt(authorization)


def check_student_subscription(user_id: Union[str, UUID]) -> dict:
    """
    Verifica si un usuario (especialmente alumno) cuenta con suscripción activa ('Pase de Tatami').
    - Administradores y profesores siempre están activos.
    - Alumnos deben tener estado_suscripcion == 'activo' y fecha_expiracion > NOW().
    """
    db = get_db()
    try:
        profile_list = db.rpc("get_user_profile", {"user_id": str(user_id)})
        profile = profile_list[0] if profile_list else None
    except Exception:
        profile = None

    if not profile:
        try:
            users = db.get("usuarios", {"id": f"eq.{user_id}"})
            profile = users[0] if users else None
        except Exception:
            profile = None

    if not profile:
        return {"estado_suscripcion": "inactivo", "activo": False}

    rol = profile.get("rol", "alumno")
    if rol in ("admin", "profesor"):
        return {"estado_suscripcion": "activo", "activo": True, "rol": rol}

    estado = profile.get("estado_suscripcion", "pendiente")
    expiracion = profile.get("fecha_expiracion")

    if estado != "activo":
        return {
            "estado_suscripcion": estado or "pendiente",
            "activo": False,
            "fecha_expiracion": expiracion,
            "rol": rol
        }

    if expiracion:
        try:
            if isinstance(expiracion, str):
                exp_dt = datetime.fromisoformat(expiracion.replace("Z", "+00:00"))
            else:
                exp_dt = expiracion
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp_dt:
                return {
                    "estado_suscripcion": "expirado",
                    "activo": False,
                    "fecha_expiracion": expiracion,
                    "rol": rol
                }
        except Exception as ex:
            pass

    return {
        "estado_suscripcion": "activo",
        "activo": True,
        "fecha_expiracion": expiracion,
        "rol": rol
    }


def require_active_subscription(authorization: Optional[str] = Header(None)) -> dict:
    """
    Candado de Seguridad (Iteración 4A):
    Verifica autenticación y que los alumnos tengan su Pase de Tatami activo.
    Lanza 403 Forbidden si la suscripción del alumno está pendiente o expirada.
    """
    caller = require_auth(authorization)
    role = caller.get("role")
    if role in ("admin", "profesor"):
        return caller

    sub_info = check_student_subscription(caller.get("uid"))
    if not sub_info.get("activo"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Suscripción inactiva. Solicita tu Pase de Tatami al profesor."
        )
    return caller


def _sign_token(payload: dict) -> str:
    """
    Firma un payload con HS256 y fecha de expiración.
    El payload debe contener: uid, role, email, sucursal_id.
    """
    now = datetime.now(timezone.utc)
    to_encode = {
        **payload,
        "iat": now,
        "exp": now + timedelta(hours=settings.JWT_EXPIRATION_HOURS)
    }
    return pyjwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

# Endpoints
@router.post("/auth/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(req: LoginRequest):
    """
    Endpoint de Autenticación por Nombre de Usuario / Email y Contraseña.
    Utiliza RPC de PostgREST para delegar la autenticación a PostgreSQL.
    """
    db = get_db()
    
    # 1. Llamar al RPC authenticate (SECURITY DEFINER en PostgreSQL — no expone la tabla usuarios a anon)
    raw_identifier = req.username_or_email.strip()
    token_resp = None
    candidates = [raw_identifier]
    if raw_identifier.lower() != raw_identifier:
        candidates.append(raw_identifier.lower())

    for candidate in candidates:
        try:
            resp = db.rpc("authenticate", {
                "email": candidate,
                "password": req.password
            })
            if resp and resp.get("token"):
                token_resp = resp
                break
        except Exception:
            continue

    # PostgREST puede devolver {"token": None} si el RPC retorna NULL (credenciales inválidas)
    if not token_resp or not token_resp.get("token"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password."
        )

    try:
        legacy_payload = json.loads(token_resp["token"])
    except (KeyError, json.JSONDecodeError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password."
        )

    # Firmar JWT real
    signed_token = _sign_token({
        "uid": legacy_payload["uid"],
        "role": legacy_payload.get("role", "alumno"),
        "email": legacy_payload.get("email", ""),
        "sucursal_id": legacy_payload.get("sucursal_id", "")
    })

    # Obtener perfil
    try:
        profile_list = db.rpc("get_user_profile", {"user_id": legacy_payload["uid"]})
        profile = profile_list[0] if profile_list else None
    except Exception:
        profile = None

    idioma_actual = get_user_idioma(legacy_payload["uid"])

    raw_sub = profile.get("estado_suscripcion") if profile else None
    if not raw_sub:
        raw_sub = "activo" if legacy_payload.get("role") in ("admin", "profesor") else "pendiente"
    raw_exp = str(profile.get("fecha_expiracion")) if (profile and profile.get("fecha_expiracion")) else None

    if not profile:
        return LoginResponse(
            token=signed_token,
            user_id=UUID(legacy_payload["uid"]),
            nombre_completo=legacy_payload.get("email", "").split("@")[0].replace(".", " ").title(),
            username=legacy_payload.get("email", "").split("@")[0],
            email=legacy_payload.get("email", ""),
            rol=legacy_payload.get("role", "alumno"),
            avatar_url=None,
            sucursal_id=UUID(legacy_payload["sucursal_id"]) if legacy_payload.get("sucursal_id") else None,
            sucursal_nombre="Sucursal Principal",
            idioma_preferido=idioma_actual,
            estado_suscripcion=raw_sub,
            fecha_expiracion=raw_exp
        )

    sucursal_nombre = "Sucursal Eliminada"
    if profile.get("sucursal_id"):
        try:
            sucursales = db.get("sucursales", {"id": f"eq.{profile['sucursal_id']}"})
            if sucursales:
                sucursal_nombre = sucursales[0]["nombre"]
        except Exception:
            pass

    return LoginResponse(
        token=signed_token,
        user_id=UUID(profile["id"]),
        nombre_completo=profile["nombre_completo"],
        username=profile["username"],
        email=profile["email"],
        rol=profile["rol"],
        avatar_url=profile.get("avatar_url"),
        sucursal_id=UUID(profile["sucursal_id"]) if profile.get("sucursal_id") else None,
        sucursal_nombre=sucursal_nombre,
        idioma_preferido=idioma_actual,
        estado_suscripcion=raw_sub,
        fecha_expiracion=raw_exp
    )


@router.post("/auth/signup", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def signup(req: SignupRequest):
    """
    Registro público de cuentas estrictamente para Alumnos (`rol="alumno"`).
    Rechaza intentos de registrar cuentas de Profesor o Administrador con HTTP 403 Forbidden.
    Usa RPC SECURITY DEFINER: password se hashea en la BD, sin exponer la tabla.
    """
    db = get_db()
    rol_solicitado = (req.rol or "alumno").lower().strip()
    if rol_solicitado != "alumno":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El registro público solo está permitido para alumnos. Contacta al administrador para obtener una cuenta de profesor."
        )
    rol_final = "alumno"

    usr_clean = req.username.strip().lower()
    if not req.email and not (req.nombre_completo and req.nombre_completo.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debes ingresar tu correo electrónico."
        )
    usr_email = req.email if req.email else f"{usr_clean}@mock.com"
    nombre_final = (
        req.nombre_completo.strip()
        if (req.nombre_completo and req.nombre_completo.strip())
        else req.username.strip()
    )

    # Validar sucursal y que cuente con al menos 1 profesor asignado
    counts_map: Dict[str, int] = {}
    has_counts = False
    try:
        counts_rows = db.rpc("sucursales_profesores_counts", {})
        if isinstance(counts_rows, list):
            has_counts = True
            for r in counts_rows:
                counts_map[str(r["sucursal_id"])] = int(r.get("profesores_count") or 0)
    except Exception:
        has_counts = False

    sucursal = None
    if req.sucursal_id:
        sucursales = db.get("sucursales", {"id": f"eq.{req.sucursal_id}"})
        if not sucursales:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sucursal no encontrada."
            )
        sucursal = sucursales[0]
        if has_counts and counts_map.get(str(sucursal["id"]), 0) <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La sucursal seleccionada aún no tiene profesores asignados. Por favor elige otra sede con instructores disponibles."
            )

    if not sucursal:
        all_sucursales = db.get("sucursales", {})
        if all_sucursales:
            if has_counts:
                sucursales_con_profs = [s for s in all_sucursales if counts_map.get(str(s["id"]), 0) > 0]
                if not sucursales_con_profs:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="No hay sucursales con profesores disponibles para registro en este momento."
                    )
                sucursal = sucursales_con_profs[0]
            else:
                sucursal = all_sucursales[0]
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No academies registered in the system. Please create an academy first."
            )

    try:
        created_users = db.rpc("public_signup", {
            "p_nombre_completo": nombre_final,
            "p_username": req.username.strip(),
            "p_email": usr_email,
            "p_password": req.password,
            "p_rol": rol_final,
            "p_sucursal_id": sucursal["id"]
        })
    except Exception as e:
        resp_body = getattr(getattr(e, "response", None), "text", "") or ""
        err = f"{e} {resp_body}".lower()
        if any(k in err for k in ("unique", "duplicate", "23505", "409", "conflict")):
            if "email" in err:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Email '{usr_email}' is already registered."
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Username '{req.username}' is already registered."
            )
        raise

    if not created_users:
        raise HTTPException(status_code=500, detail="Error creating user.")
    created_user = created_users[0] if isinstance(created_users, list) else created_users

    signed_token = _sign_token({
        "uid": str(created_user["id"]),
        "role": created_user["rol"],
        "email": created_user["email"],
        "sucursal_id": str(created_user["sucursal_id"])
    })

    return LoginResponse(
        token=signed_token,
        user_id=UUID(created_user["id"]),
        nombre_completo=created_user["nombre_completo"],
        username=created_user["username"],
        email=created_user["email"],
        rol=created_user["rol"],
        avatar_url=created_user.get("avatar_url"),
        sucursal_id=UUID(created_user["sucursal_id"]),
        sucursal_nombre=sucursal["nombre"],
        idioma_preferido="es",
        estado_suscripcion=created_user.get("estado_suscripcion", "pendiente" if created_user["rol"] == "alumno" else "activo"),
        fecha_expiracion=str(created_user.get("fecha_expiracion")) if created_user.get("fecha_expiracion") else None
    )

@router.get("/auth/usuarios", response_model=List[LoginResponse], status_code=status.HTTP_200_OK)
async def listar_usuarios(authorization: Optional[str] = Header(None)):
    """
    Lista todos los usuarios (para vista de administrador).
    Usa RPC SECURITY DEFINER para no exponer la tabla usuarios a anon.
    """
    require_admin(authorization)
    db = get_db()
    usuarios = db.rpc("admin_list_users", {})

    resultado = []
    for u in usuarios:
        resultado.append(LoginResponse(
            token="",
            user_id=UUID(u["id"]),
            nombre_completo=u["nombre_completo"],
            username=u["username"],
            email=u["email"],
            rol=u["rol"],
            avatar_url=u.get("avatar_url"),
            sucursal_id=UUID(u["sucursal_id"]) if u.get("sucursal_id") else None,
            sucursal_nombre=u.get("sucursal_nombre") or "Sucursal Eliminada",
            sucursales_ids=[UUID(str(sid)) for sid in (u.get("sucursales_ids") or []) if sid],
            sucursales_nombres=[str(sn) for sn in (u.get("sucursales_nombres") or []) if sn],
            idioma_preferido=get_user_idioma(u["id"]),
            estado_suscripcion=u.get("estado_suscripcion") or ("activo" if u.get("rol") in ("admin", "profesor") else "pendiente"),
            fecha_expiracion=str(u.get("fecha_expiracion")) if u.get("fecha_expiracion") else None
        ))
    return resultado

@router.put("/auth/usuarios/{user_id}", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def update_usuario(user_id: UUID, req: UserUpdateRequest, authorization: Optional[str] = Header(None)):
    """
    Actualizar perfil de usuario (nombre, contraseña, foto base64).
    - Admin puede actualizar a cualquier usuario.
    - Usuario normal solo puede actualizarse a sí mismo.
    Usa RPC SECURITY DEFINER: password se hashea en la BD.
    Bajo ninguna circunstancia altera estado_suscripcion ni fecha_expiracion.
    """
    caller = require_auth(authorization)

    # Autorización: admin O el propio usuario
    caller_uid = caller.get("uid")
    caller_role = caller.get("role")
    if caller_role != "admin" and str(user_id) != str(caller_uid):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this profile."
        )

    db = get_db()

    if req.idioma_preferido is not None:
        set_user_idioma(user_id, req.idioma_preferido)

    updated_list = db.rpc("admin_update_user", {
        "p_user_id": str(user_id),
        "p_nombre": req.nombre_completo,
        "p_password": req.password if (req.password and req.password.strip() != "") else None,
        "p_avatar_url": req.avatar_url
    })
    if not updated_list:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    updated = updated_list[0]
    idioma_actual = get_user_idioma(updated["id"])

    signed_token = _sign_token({
        "uid": str(updated["id"]),
        "role": updated["rol"],
        "email": updated["email"],
        "sucursal_id": str(updated["sucursal_id"]) if updated.get("sucursal_id") else ""
    })

    sub_status = updated.get("estado_suscripcion")
    if not sub_status:
        sub_status = "activo" if updated.get("rol") in ("admin", "profesor") else "pendiente"
    exp_status = str(updated.get("fecha_expiracion")) if updated.get("fecha_expiracion") else None

    return LoginResponse(
        token=signed_token,
        user_id=UUID(updated["id"]),
        nombre_completo=updated["nombre_completo"],
        username=updated["username"],
        email=updated["email"],
        rol=updated["rol"],
        avatar_url=updated.get("avatar_url"),
        sucursal_id=UUID(updated["sucursal_id"]) if updated.get("sucursal_id") else None,
        sucursal_nombre=updated.get("sucursal_nombre") or "Sucursal Eliminada",
        idioma_preferido=idioma_actual,
        estado_suscripcion=sub_status,
        fecha_expiracion=exp_status
    )

def _row_to_login_response(u: Dict[str, Any], token: str = "") -> LoginResponse:
    """Convierte una fila de usuario devuelta por RPC en LoginResponse uniforme."""
    rol = u.get("rol", "profesor")
    sub_status = u.get("estado_suscripcion") or ("activo" if rol in ("admin", "profesor") else "pendiente")
    raw_ids = u.get("sucursales_ids") or ([u["sucursal_id"]] if u.get("sucursal_id") else [])
    raw_names = u.get("sucursales_nombres") or ([u["sucursal_nombre"]] if u.get("sucursal_nombre") else [])
    return LoginResponse(
        token=token,
        user_id=UUID(str(u["id"])),
        nombre_completo=u["nombre_completo"],
        username=u["username"],
        email=u["email"],
        rol=rol,
        avatar_url=u.get("avatar_url"),
        sucursal_id=UUID(str(u["sucursal_id"])) if u.get("sucursal_id") else None,
        sucursal_nombre=u.get("sucursal_nombre") or "Sucursal Eliminada",
        sucursales_ids=[UUID(str(sid)) for sid in raw_ids if sid],
        sucursales_nombres=[str(sn) for sn in raw_names if sn],
        idioma_preferido=(u.get("idioma_preferido") or "es").lower(),
        estado_suscripcion=sub_status,
        fecha_expiracion=str(u["fecha_expiracion"]) if u.get("fecha_expiracion") else None,
    )

@router.post("/auth/profesores", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def crear_profesor_admin(
    req: AdminCreateProfesorRequest,
    authorization: Optional[str] = Header(None),
):
    """Crea una nueva cuenta de Profesor activa asignada a una o varias sucursales (solo Admin)."""
    require_admin(authorization)
    if not req.nombre_completo.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El nombre completo es obligatorio.")
    if not req.password or len(req.password.strip()) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La contraseña debe tener al menos 6 caracteres.")

    lang_clean = (req.idioma_preferido or "es").strip().lower()
    if lang_clean not in ("es", "pt", "en"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Idioma no soportado. Valores permitidos: 'es', 'pt', 'en'.")

    branch_ids = list(dict.fromkeys([b for b in (req.sucursales_ids or []) if b]))
    if not branch_ids and req.sucursal_id:
        branch_ids = [req.sucursal_id]
    if not branch_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Debes asignar al menos una sucursal al profesor.")
    primary_branch = req.sucursal_id if (req.sucursal_id and req.sucursal_id in branch_ids) else branch_ids[0]

    db = get_db()
    for b_id in branch_ids:
        sucursales = db.get("sucursales", {"id": f"eq.{b_id}"})
        if not sucursales:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sucursal no encontrada.")

    usr_clean = req.username.strip()
    usr_email = str(req.email).strip().lower() if req.email else f"{usr_clean.lower()}@corpocmente.com"

    try:
        rpc_params: Dict[str, Any] = {
            "p_nombre_completo": req.nombre_completo.strip(),
            "p_username": usr_clean,
            "p_email": usr_email,
            "p_password": req.password,
            "p_sucursal_id": str(primary_branch),
            "p_rol": "profesor",
            "p_idioma_preferido": lang_clean,
            "p_sucursales_ids": [str(b) for b in branch_ids],
        }
        rows = db.rpc("admin_create_profesor", rpc_params)
    except Exception as e:
        err = str(e).lower()
        if "unique" in err or "duplicate" in err or "23505" in err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre de usuario o correo electrónico ya está registrado.",
            )
        raise

    if not rows:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No se pudo crear el profesor.")
    created = rows[0] if isinstance(rows, list) else rows
    return _row_to_login_response(created)

@router.put("/auth/profesores/{user_id}", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def actualizar_profesor_admin(
    user_id: UUID,
    req: AdminUpdateProfesorRequest,
    authorization: Optional[str] = Header(None),
):
    """Modifica nombre, usuario, correo, contraseña opcional, sucursal(es), idioma o rol de un profesor (solo Admin)."""
    caller = require_admin(authorization)
    caller_uid = str(caller.get("uid") or "")

    if req.password is not None and req.password.strip() != "" and len(req.password.strip()) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La contraseña debe tener al menos 6 caracteres.")

    lang_clean = None
    if req.idioma_preferido is not None and req.idioma_preferido.strip() != "":
        lang_clean = req.idioma_preferido.strip().lower()
        if lang_clean not in ("es", "pt", "en"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Idioma no soportado. Valores permitidos: 'es', 'pt', 'en'.")

    rol_clean = None
    if req.rol is not None and req.rol.strip() != "":
        rol_clean = req.rol.strip().lower()
        if rol_clean not in ("profesor", "alumno"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rol no válido. Valores permitidos: 'profesor', 'alumno'.")
        if str(user_id) == caller_uid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No puedes cambiar el rol de tu propia cuenta de administrador.")

    branch_ids = list(dict.fromkeys([b for b in (req.sucursales_ids or []) if b])) if req.sucursales_ids is not None else None
    if branch_ids is not None and len(branch_ids) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Debes asignar al menos una sucursal al profesor.")
    primary_branch = req.sucursal_id
    if branch_ids:
        primary_branch = req.sucursal_id if (req.sucursal_id and req.sucursal_id in branch_ids) else branch_ids[0]

    db = get_db()
    branches_to_check = branch_ids if branch_ids is not None else ([primary_branch] if primary_branch else [])
    for b_id in branches_to_check:
        sucursales = db.get("sucursales", {"id": f"eq.{b_id}"})
        if not sucursales:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sucursal no encontrada.")

    try:
        rows = db.rpc("admin_manage_profesor", {
            "p_user_id": str(user_id),
            "p_nombre_completo": req.nombre_completo.strip() if req.nombre_completo else None,
            "p_username": req.username.strip() if req.username else None,
            "p_email": str(req.email).strip().lower() if req.email else None,
            "p_password": req.password if (req.password and req.password.strip() != "") else None,
            "p_sucursal_id": str(primary_branch) if primary_branch else None,
            "p_rol": rol_clean,
            "p_idioma_preferido": lang_clean,
            "p_sucursales_ids": [str(b) for b in branch_ids] if branch_ids is not None else None,
        })
    except Exception as e:
        err = str(e).lower()
        if "unique" in err or "duplicate" in err or "23505" in err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre de usuario o correo electrónico ya está registrado en otra cuenta.",
            )
        raise

    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profesor no encontrado.")
    updated = rows[0] if isinstance(rows, list) else rows
    return _row_to_login_response(updated)

@router.put("/auth/usuarios/{user_id}/idioma", response_model=Dict[str, Any], status_code=status.HTTP_200_OK)
async def actualizar_idioma_usuario(
    user_id: UUID,
    req: IdiomaUpdateRequest,
    authorization: Optional[str] = Header(None)
):
    """
    Actualiza la preferencia de idioma del usuario ('es', 'pt', 'en').
    Cualquier usuario autenticado puede cambiar su propio idioma, o admin a cualquiera.
    """
    caller = require_auth(authorization)
    caller_uid = caller.get("uid")
    caller_role = caller.get("role")
    if caller_role != "admin" and str(user_id) != str(caller_uid):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this preference."
        )

    clean_lang = req.idioma.lower().strip()
    if clean_lang not in ["es", "pt", "en"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idioma no soportado. Valores permitidos: 'es', 'pt', 'en'."
        )

    res = set_user_idioma(user_id, clean_lang)
    return {"user_id": str(user_id), "idioma_preferido": res}

@router.put("/auth/usuarios/{user_id}/cambiar-sucursal", response_model=CambiarSucursalResponse, status_code=status.HTTP_200_OK)
async def cambiar_sucursal_usuario(
    user_id: UUID,
    req: CambiarSucursalRequest,
    authorization: Optional[str] = Header(None)
):
    """
    Permite a un Administrador o Profesor reasignar la sucursal activa de un alumno.
    Integridad Referencial: Las evaluaciones previas conservan la sucursal donde se realizaron.
    """
    caller = require_staff(authorization)
    db = get_db()
    try:
        res = db.rpc("admin_cambiar_sucursal_usuario", {
            "p_user_id": str(user_id),
            "p_nueva_sucursal_id": str(req.nueva_sucursal_id)
        })
    except Exception as e:
        logger.error(f"Error cambiando sucursal: {e}")
        raise HTTPException(status_code=400, detail=str(e))

    if not res:
        raise HTTPException(status_code=404, detail="Usuario o sucursal no encontrados.")

    data = res[0]
    return CambiarSucursalResponse(
        success=True,
        user_id=UUID(data["id"]),
        nombre_completo=data["nombre_completo"],
        username=data["username"],
        sucursal_anterior_id=UUID(data["sucursal_anterior_id"]) if data.get("sucursal_anterior_id") else None,
        sucursal_nueva_id=UUID(data["sucursal_nueva_id"]),
        sucursal_nueva_nombre=data["sucursal_nueva_nombre"],
        mensaje="Sucursal actualizada exitosamente. Historial de evaluaciones previas preservado intacto."
    )

@router.get("/auth/me", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def get_mi_perfil(authorization: Optional[str] = Header(None)):
    """Retorna el perfil completo del usuario autenticado actual, incluyendo su idioma_preferido."""
    caller = require_auth(authorization)
    raw_token = ""
    if authorization and authorization.startswith("Bearer "):
        raw_token = authorization.split("Bearer ", 1)[1].strip()
    elif authorization:
        raw_token = authorization.strip()

    uid = caller.get("uid")
    db = get_db()
    try:
        profile_list = db.rpc("get_user_profile", {"user_id": str(uid)})
        profile = profile_list[0] if profile_list else None
    except Exception:
        profile = None

    idioma = get_user_idioma(uid)

    raw_sub = profile.get("estado_suscripcion") if profile else None
    if not raw_sub:
        raw_sub = "activo" if caller.get("role") in ("admin", "profesor") else "pendiente"
    raw_exp = str(profile.get("fecha_expiracion")) if (profile and profile.get("fecha_expiracion")) else None

    if not profile:
        return LoginResponse(
            token=raw_token,
            user_id=UUID(uid),
            nombre_completo=caller.get("email", "").split("@")[0].replace(".", " ").title(),
            username=caller.get("email", "").split("@")[0],
            email=caller.get("email", ""),
            rol=caller.get("role", "alumno"),
            avatar_url=None,
            sucursal_id=UUID(caller["sucursal_id"]) if caller.get("sucursal_id") else None,
            sucursal_nombre="Sucursal Principal",
            idioma_preferido=idioma,
            estado_suscripcion=raw_sub,
            fecha_expiracion=raw_exp
        )

    sucursal_nombre = "Sucursal Eliminada"
    if profile.get("sucursal_id"):
        try:
            sucursales = db.get("sucursales", {"id": f"eq.{profile['sucursal_id']}"})
            if sucursales:
                sucursal_nombre = sucursales[0]["nombre"]
        except Exception:
            pass

    return LoginResponse(
        token=raw_token,
        user_id=UUID(profile["id"]),
        nombre_completo=profile["nombre_completo"],
        username=profile["username"],
        email=profile["email"],
        rol=profile["rol"],
        avatar_url=profile.get("avatar_url"),
        sucursal_id=UUID(profile["sucursal_id"]) if profile.get("sucursal_id") else None,
        sucursal_nombre=sucursal_nombre,
        idioma_preferido=idioma,
        estado_suscripcion=raw_sub,
        fecha_expiracion=raw_exp
    )

@router.post("/auth/impersonate/{user_id}", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def impersonate_user(user_id: UUID, authorization: Optional[str] = Header(None)):
    """
    Permite a un administrador tomar la sesión de cualquier usuario por ID sin contraseña.
    """
    require_admin(authorization)
    db = get_db()
    users = db.rpc("admin_get_user_full", {"p_user_id": str(user_id)})
    if not users:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user = users[0]
    signed_token = _sign_token({
        "uid": str(user["id"]),
        "role": user["rol"],
        "email": user["email"],
        "sucursal_id": str(user["sucursal_id"]) if user.get("sucursal_id") else ""
    })
    idioma = get_user_idioma(user["id"])
    raw_sub = user.get("estado_suscripcion") or ("activo" if user.get("rol") in ("admin", "profesor") else "pendiente")
    raw_exp = str(user.get("fecha_expiracion")) if user.get("fecha_expiracion") else None

    return LoginResponse(
        token=signed_token,
        user_id=UUID(user["id"]),
        nombre_completo=user["nombre_completo"],
        username=user["username"],
        email=user["email"],
        rol=user["rol"],
        avatar_url=user.get("avatar_url"),
        sucursal_id=UUID(user["sucursal_id"]) if user.get("sucursal_id") else None,
        sucursal_nombre=user.get("sucursal_nombre") or "Sucursal Eliminada",
        idioma_preferido=idioma,
        estado_suscripcion=raw_sub,
        fecha_expiracion=raw_exp
    )


@router.delete("/auth/usuarios/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_usuario(
    user_id: UUID,
    reasignar_a: Optional[UUID] = None,
    auto_reasignar: bool = False,
    authorization: Optional[str] = Header(None),
):
    """
    Elimina un usuario del sistema (solo Admin).
    - Impide auto-eliminación del administrador en sesión.
    - Si es profesor con videos/patrones/teoría asociados, exige reasignación
      (`reasignar_a` o `auto_reasignar=true` para reasignar al administrador).
    - Si es alumno, Postgres ejecuta limpieza en cascada de evaluaciones y pases.
    """
    caller = require_admin(authorization)
    caller_uid = str(caller.get("uid") or "")
    if str(user_id) == caller_uid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes eliminar tu propia cuenta de administrador.",
        )

    target_reassign = reasignar_a
    if target_reassign is None and auto_reasignar and caller_uid:
        target_reassign = UUID(caller_uid)

    db = get_db()
    rows = db.rpc(
        "admin_delete_user",
        {
            "p_user_id": str(user_id),
            "p_caller_id": caller_uid or None,
            "p_reasignar_a": str(target_reassign) if target_reassign else None,
        },
    )
    result = rows[0] if isinstance(rows, list) and rows else (rows if isinstance(rows, dict) else {})
    if not result:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error eliminando usuario.")

    reason = result.get("reason")
    if reason == "NOT_FOUND":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if reason == "SELF_DELETE_FORBIDDEN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes eliminar tu propia cuenta de administrador.",
        )
    if reason == "PROFESOR_HAS_CONTENT":
        refs = result.get("reassigned_count") or 0
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"El profesor tiene {refs} recursos asociados (videos, patrones o teoría). "
                "Reasígnalos a otro usuario antes de eliminar (auto_reasignar=true)."
            ),
        )
    if not result.get("deleted"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not delete user.")
    return None

@router.get("/sucursales", response_model=List[SucursalResponse], status_code=status.HTTP_200_OK)
async def listar_sucursales():
    """
    Lista todas las sucursales globales registradas con sus coordenadas geográficas
    y conteo de profesores asignados.
    """
    db = get_db()
    sucursales = db.get("sucursales")
    counts_map: Dict[str, int] = {}
    try:
        counts_rows = db.rpc("sucursales_profesores_counts", {})
        if isinstance(counts_rows, list):
            for r in counts_rows:
                counts_map[str(r["sucursal_id"])] = int(r.get("profesores_count") or 0)
    except Exception:
        pass
    return [
        SucursalResponse(
            id=UUID(s["id"]),
            profesores_count=counts_map.get(str(s["id"]), 0),
            **{k: v for k, v in s.items() if k != "id"}
        )
        for s in sucursales
    ]

@router.get("/profesores", response_model=List[ProfesorResponse], status_code=status.HTTP_200_OK)
async def listar_profesores(sucursal_id: Optional[UUID] = None):
    """
    Lista los profesores registrados, opcionalmente filtrados por sucursal (incluyendo multi-sucursal).
    Usa RPC SECURITY DEFINER para no exponer la tabla usuarios a anon.
    """
    db = get_db()
    params = {}
    if sucursal_id:
        params["p_sucursal_id"] = str(sucursal_id)
    profesores = db.rpc("admin_list_profesores", params)

    resultado = []
    for p in profesores:
        raw_ids = p.get("sucursales_ids") or ([p["sucursal_id"]] if p.get("sucursal_id") else [])
        raw_names = p.get("sucursales_nombres") or ([p["sucursal_nombre"]] if p.get("sucursal_nombre") else [])
        resultado.append(ProfesorResponse(
            user_id=UUID(p["id"]),
            nombre_completo=p["nombre_completo"],
            username=p["username"],
            email=p["email"],
            avatar_url=p.get("avatar_url"),
            sucursal_id=UUID(p["sucursal_id"]) if p.get("sucursal_id") else None,
            sucursal_nombre=p.get("sucursal_nombre") or "Sucursal Eliminada",
            sucursales_ids=[UUID(str(sid)) for sid in raw_ids if sid],
            sucursales_nombres=[str(sn) for sn in raw_names if sn],
        ))

    return resultado

@router.get("/auth/alumnos", response_model=List[LoginResponse], status_code=status.HTTP_200_OK)
async def listar_alumnos(
    p_sucursal_id: Optional[UUID] = None,
    authorization: Optional[str] = Header(None)
):
    """
    Lista alumnos (para panel del profesor).
    - Profesor: ve alumnos de todas sus sucursales asignadas.
    - Admin: ve todos.
    """
    caller = require_auth(authorization)

    db = get_db()
    params = {}
    if caller.get("role") == "profesor":
        params["p_profesor_id"] = str(caller.get("uid"))
    elif caller.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor or administrator privileges required."
        )
    elif p_sucursal_id:
        params["p_sucursal_id"] = str(p_sucursal_id)

    try:
        alumnos = db.rpc("admin_list_alumnos", params)
    except Exception:
        alumnos = []

    resultado = []
    for a in alumnos:
        resultado.append(LoginResponse(
            token="",
            user_id=UUID(a["id"]),
            nombre_completo=a["nombre_completo"],
            username=a["username"],
            email=a["email"],
            rol="alumno",
            avatar_url=a.get("avatar_url"),
            sucursal_id=UUID(a["sucursal_id"]) if a.get("sucursal_id") else None,
            sucursal_nombre=a.get("sucursal_nombre") or "Sucursal Eliminada"
        ))
    return resultado


@router.get("/auth/alumnos/pendientes", response_model=List[AlumnoPendienteResponse], status_code=status.HTTP_200_OK)
async def listar_alumnos_pendientes(
    authorization: Optional[str] = Header(None)
):
    """
    Devuelve la lista de alumnos con estado_suscripcion = 'pendiente' o expirados
    que pertenezcan a la misma sucursal del profesor (o todas si es admin).
    """
    caller = require_staff(authorization)
    db = get_db()
    profesor_id = caller.get("uid")

    try:
        pendientes = db.rpc("get_alumnos_pendientes", {"p_profesor_id": str(profesor_id)})
    except Exception as e:
        logger.error(f"Error calling get_alumnos_pendientes: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al consultar alumnos pendientes: {str(e)}"
        )

    resultado = []
    for p in pendientes:
        resultado.append(AlumnoPendienteResponse(
            id=UUID(p["id"]),
            nombre_completo=p.get("nombre_completo", ""),
            username=p.get("username", ""),
            email=p.get("email", ""),
            sucursal_id=UUID(p["sucursal_id"]) if p.get("sucursal_id") else None,
            sucursal_nombre=p.get("sucursal_nombre") or "Sucursal Principal",
            avatar_url=p.get("avatar_url"),
            fecha_registro=p.get("fecha_registro"),
            estado_suscripcion=p.get("estado_suscripcion", "pendiente"),
            fecha_expiracion=p.get("fecha_expiracion")
        ))
    return resultado


@router.post("/auth/alumnos/{alumno_id}/activar", response_model=ActivarPaseResponse, status_code=status.HTTP_200_OK)
@router.post("/alumnos/{alumno_id}/activar", response_model=ActivarPaseResponse, status_code=status.HTTP_200_OK)
async def activar_pase_tatami(
    alumno_id: UUID,
    req: Optional[ActivarPaseRequest] = None,
    authorization: Optional[str] = Header(None)
):
    """
    Activa el 'Pase de Tatami' por hora, día, semana o mes (por defecto 1 mes / 30 días)
    tras verificación de pago presencial.
    Solo accesible por profesores de la misma sucursal o administradores.
    """
    caller = require_staff(authorization)
    db = get_db()
    profesor_id = caller.get("uid")

    unidad = None
    cantidad = None
    dias = 30

    if req:
        if req.unidad is not None and req.unidad.strip() != "":
            unidad_norm = req.unidad.strip().lower().replace("día", "dia")
            if unidad_norm not in ("hora", "dia", "semana", "mes"):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Unsupported billing unit. Allowed values: hora, dia, semana, mes."
                )
            unidad = unidad_norm
            cantidad = req.cantidad if req.cantidad is not None else 1
            if cantidad <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Duration quantity must be greater than zero."
                )
        elif req.dias is not None:
            if req.dias <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Days must be greater than zero."
                )
            dias = req.dias

    try:
        res = db.rpc("activar_pase_alumno", {
            "p_alumno_id": str(alumno_id),
            "p_profesor_id": str(profesor_id),
            "p_dias": dias,
            "p_cantidad": cantidad,
            "p_unidad": unidad,
        })
        if isinstance(res, str):
            res = json.loads(res)
        logger.info(
            f"[AUDITORIA] Pase de Tatami activado para alumno {alumno_id} por {caller.get('email')} ({profesor_id}) "
            f"[{res.get('cantidad')} {res.get('unidad')}]."
        )
        return ActivarPaseResponse(
            success=True,
            alumno_id=alumno_id,
            nombre_completo=res.get("nombre_completo"),
            estado_suscripcion=res.get("estado_suscripcion", "activo"),
            fecha_expiracion=res.get("fecha_expiracion"),
            profesor_id=UUID(profesor_id),
            unidad=res.get("unidad"),
            cantidad=res.get("cantidad"),
        )
    except Exception as e:
        resp_text = getattr(getattr(e, "response", None), "text", "") or ""
        logger.error(f"Error activando pase de alumno: {e} {resp_text}")
        err_msg = f"{e} {resp_text}"
        if "El profesor solo puede activar alumnos de su propia sucursal" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only activate students from your own branch/academy."
            )
        if "Alumno no encontrado" in err_msg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not activate pass: {e}"
        )

@router.get("/auth/alumnos/{alumno_id}/evaluaciones", status_code=status.HTTP_200_OK)
async def listar_evaluaciones_alumno(
    alumno_id: UUID,
    authorization: Optional[str] = Header(None)
):
    """
    Lista hasta 50 evaluaciones para el historial propio o el panel del profesor.
    - Profesor: solo puede ver alumnos de su sucursal.
    - Admin: cualquier alumno.
    """
    caller = require_auth(authorization)

    db = get_db()

    es_propio_alumno = caller.get("role") == "alumno" and str(caller.get("uid")) == str(alumno_id)

    # El alumno puede consultar su propio historial; el personal conserva el acceso actual.
    if caller.get("role") == "profesor":
        caller_uid = str(caller.get("uid") or "")
        caller_sucursal = caller.get("sucursal_id")
        allowed_branches = {str(caller_sucursal)} if caller_sucursal else set()
        try:
            profs = db.rpc("admin_list_profesores", {})
            for pr in profs or []:
                if str(pr.get("id")) == caller_uid:
                    for sid in (pr.get("sucursales_ids") or []):
                        allowed_branches.add(str(sid))
                    if pr.get("sucursal_id"):
                        allowed_branches.add(str(pr["sucursal_id"]))
        except Exception:
            pass

        if not allowed_branches:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token missing academy.")

        alumno = db.rpc("admin_get_user_full", {"p_user_id": str(alumno_id)})
        if not alumno:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
        if str(alumno[0].get("sucursal_id")) not in allowed_branches:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot view students from another academy."
            )
    elif caller.get("role") != "admin" and not es_propio_alumno:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor or administrator privileges required."
        )

    try:
        evaluaciones = db.rpc("admin_list_evaluaciones_alumno", {"p_alumno_id": str(alumno_id)})
    except Exception:
        evaluaciones = []

    evaluaciones = [
        ev for ev in (evaluaciones or [])
        if (ev.get("estado") or "").lower() not in ("cancelado", "procesando", "en_progreso_worker")
    ]

    for evaluacion in evaluaciones:
        if not evaluacion.get("feedback_summary"):
            evaluacion["feedback_summary"] = clean_fallback_summary(evaluacion.get("feedback_gemini_es") or evaluacion.get("feedback_gemini_pt"))

        # Recuperar metadata del timestamp del error y articulaciones si existe
        eval_id_str = str(evaluacion.get("id"))
        meta_file = f"/tmp/corpocmente_frames/meta_{eval_id_str}.json"
        evaluacion["articulaciones_criticas"] = evaluacion.get("articulaciones_criticas") or []
        evaluacion["nombres_articulaciones_criticas"] = evaluacion.get("nombres_articulaciones_criticas") or []

        if os.path.exists(meta_file):
            try:
                with open(meta_file, "r", encoding="utf-8") as mf:
                    meta_json = json.load(mf)
                    evaluacion["timestamp_error_segundos"] = meta_json.get("timestamp_error_segundos", 0.0)
                    if not evaluacion["articulaciones_criticas"]:
                        evaluacion["articulaciones_criticas"] = meta_json.get("articulaciones_criticas", [])
                    if not evaluacion["nombres_articulaciones_criticas"]:
                        evaluacion["nombres_articulaciones_criticas"] = meta_json.get("nombres_articulaciones_criticas", [])
            except Exception:
                evaluacion["timestamp_error_segundos"] = 0.0
        else:
            evaluacion["timestamp_error_segundos"] = evaluacion.get("timestamp_error_segundos", 0.0)

        user_idioma = get_user_idioma(alumno_id)
        from corpocmente.infrastructure.ai.adapters import obtener_nombres_articulaciones
        joints_source = evaluacion["nombres_articulaciones_criticas"] or evaluacion["articulaciones_criticas"] or []
        evaluacion["nombres_articulaciones_criticas"] = obtener_nombres_articulaciones(joints_source, idioma=user_idioma)

        critico_frame = f"/tmp/corpocmente_frames/critico_{eval_id_str}.jpg"
        if os.path.exists(critico_frame):
            evaluacion["frame_error_url"] = f"/static/frames/critico_{eval_id_str}.jpg"
        else:
            evaluacion["frame_error_url"] = None

        from corpocmente.infrastructure.persistence.video_storage import resolver_video_estatico

        evaluacion["url_video_alumno"] = resolver_video_estatico(
            evaluacion.get("url_video_alumno"),
            es_referencia=False,
        )
        evaluacion["video_referencia_url"] = resolver_video_estatico(
            evaluacion.get("video_referencia_url"),
            es_referencia=True,
            tecnica_id=evaluacion.get("tecnica_id"),
            tecnica_nombre=evaluacion.get("tecnica_nombre"),
            db=db,
        )
    return evaluaciones or []

@router.post("/sucursales", response_model=SucursalResponse, status_code=status.HTTP_201_CREATED)
async def crear_sucursal(nueva: SucursalCreate, authorization: Optional[str] = Header(None)):
    """
    Permite al Administrador registrar una nueva sucursal marcando la latitud y longitud.
    Usa RPC SECURITY DEFINER (anon no tiene INSERT en sucursales).
    """
    require_admin(authorization)
    db = get_db()
    created = db.rpc("admin_create_sucursal", {
        "p_nombre": nueva.nombre,
        "p_pais": nueva.pais,
        "p_ciudad": nueva.ciudad,
        "p_direccion": nueva.direccion,
        "p_latitud": float(nueva.latitud),
        "p_longitud": float(nueva.longitud),
        "p_google_maps_url": nueva.google_maps_url.strip() if nueva.google_maps_url and nueva.google_maps_url.strip() else None,
        "p_horarios": nueva.horarios.strip() if nueva.horarios and nueva.horarios.strip() else None,
        "p_precios": nueva.precios.strip() if nueva.precios and nueva.precios.strip() else None,
        "p_logo_url": nueva.logo_url.strip() if nueva.logo_url and nueva.logo_url.strip() else None,
    })
    if not created:
        raise HTTPException(status_code=500, detail="Error creating academy.")
    c = created[0] if isinstance(created, list) else created
    return SucursalResponse(id=UUID(c["id"]), **{k:v for k,v in c.items() if k != "id"})

@router.put("/sucursales/{sucursal_id}", response_model=SucursalResponse, status_code=status.HTTP_200_OK)
async def actualizar_sucursal(sucursal_id: UUID, req: SucursalCreate, authorization: Optional[str] = Header(None)):
    """
    Permite al Administrador modificar los datos o coordenadas de una sucursal existente.
    Usa RPC SECURITY DEFINER (anon no tiene UPDATE en sucursales).
    """
    require_admin(authorization)
    db = get_db()
    updated = db.rpc("admin_update_sucursal", {
        "p_sucursal_id": str(sucursal_id),
        "p_nombre": req.nombre,
        "p_pais": req.pais,
        "p_ciudad": req.ciudad,
        "p_direccion": req.direccion,
        "p_latitud": float(req.latitud),
        "p_longitud": float(req.longitud),
        "p_google_maps_url": req.google_maps_url.strip() if req.google_maps_url and req.google_maps_url.strip() else None,
        "p_horarios": req.horarios.strip() if req.horarios and req.horarios.strip() else None,
        "p_precios": req.precios.strip() if req.precios and req.precios.strip() else None,
        "p_logo_url": req.logo_url.strip() if req.logo_url and req.logo_url.strip() else None,
    })
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academy not found."
        )
    c = updated[0]
    return SucursalResponse(id=UUID(c["id"]), **{k:v for k,v in c.items() if k != "id"})

@router.delete("/sucursales/{sucursal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_sucursal(sucursal_id: UUID, authorization: Optional[str] = Header(None)):
    """
    Permite al Administrador eliminar una sucursal del sistema.
    Usa RPC SECURITY DEFINER que valida internamente si tiene usuarios vinculados.
    """
    require_admin(authorization)
    db = get_db()
    try:
        deleted_ok = db.rpc("admin_delete_sucursal", {"p_sucursal_id": str(sucursal_id)})
    except Exception as e:
        resp_text = getattr(getattr(e, "response", None), "text", "")
        err = f"{str(e)} {resp_text}".lower()
        if "sucursal_con_usuarios" in err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete academy with linked users. Reassign or delete users first."
            )
        raise

    if not deleted_ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academy not found."
        )
    return None

_OLC_ALPHABET = "23456789CFGHJMPQRVWX"


def _encode_olc_10(lat: float, lng: float) -> str:
    import math
    lat = min(max(lat, -90.0), 90.0 - 1e-12)
    lng = ((lng + 180.0) % 360.0) - 180.0
    lat_val = int(math.floor((lat + 90.0) * 8000.0))
    lng_val = int(math.floor((lng + 180.0) * 8000.0))
    digits = [""] * 10
    for i in range(4, -1, -1):
        digits[2 * i + 1] = _OLC_ALPHABET[lng_val % 20]
        digits[2 * i] = _OLC_ALPHABET[lat_val % 20]
        lat_val //= 20
        lng_val //= 20
    return "".join(digits[:8]) + "+" + "".join(digits[8:10])


def _decode_olc(code: str):
    clean = code.replace("+", "").upper()
    lat, lng = -90.0, -180.0
    lat_res, lng_res = 400.0, 400.0
    for i in range(0, min(len(clean), 10), 2):
        lat_res /= 20.0
        lng_res /= 20.0
        lat += _OLC_ALPHABET.index(clean[i]) * lat_res
        lng += _OLC_ALPHABET.index(clean[i + 1]) * lng_res
    return lat + lat_res / 2.0, lng + lng_res / 2.0


def _recover_plus_code_coords(code: str, ref_lat: Optional[float] = None, ref_lng: Optional[float] = None):
    clean = code.strip().upper()
    if "+" not in clean:
        return None
    plus_pos = clean.index("+")
    if plus_pos >= 8:
        return _decode_olc(clean)
    if ref_lat is None or ref_lng is None:
        return None
    padding_len = 8 - plus_pos
    resolution = 20.0 ** (2 - (padding_len // 2))
    half_res = resolution / 2.0
    ref_full = _encode_olc_10(ref_lat, ref_lng)
    full_code = ref_full[:padding_len] + clean
    lat, lng = _decode_olc(full_code)
    if ref_lat + half_res < lat:
        lat -= resolution
    elif ref_lat - half_res > lat:
        lat += resolution
    if ref_lng + half_res < lng:
        lng -= resolution
    elif ref_lng - half_res > lng:
        lng += resolution
    return lat, lng


def _extract_coords_from_gmaps_text(text: str):
    if not text:
        return None
    pin_matches = re.findall(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", text)
    if pin_matches:
        return float(pin_matches[-1][0]), float(pin_matches[-1][1])
    query_match = re.search(r"(?:q|query|ll|center)=(-?\d+\.\d+)(?:,|%2C)(-?\d+\.\d+)", text, re.I)
    if query_match:
        return float(query_match.group(1)), float(query_match.group(2))
    at_match = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", text)
    if at_match:
        return float(at_match.group(1)), float(at_match.group(2))
    plain_match = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", text)
    if plain_match:
        return float(plain_match.group(1)), float(plain_match.group(2))
    return None


@router.post("/sucursales/parse-gmaps-link", response_model=ParseGmapsResponse, status_code=status.HTTP_200_OK)
async def parse_gmaps_link(req: ParseGmapsRequest, authorization: Optional[str] = Header(None)):
    """
    Servicio backend de scraping y geocodificación para enlaces de Google Maps.
    Requiere autenticación de staff (Admin o Profesor) para mitigar riesgos de SSRF.
    """
    require_staff(authorization)
    raw_input = (req.url or "").strip().strip('"').strip("'")
    url_match = re.search(r"https?://[^\s\"'<>]+", raw_input, re.I)
    url_input = url_match.group(0) if url_match else raw_input

    final_url = url_input
    html_snippet = ""
    coords = _extract_coords_from_gmaps_text(url_input)
    if not coords and url_input.lower().startswith(("http://", "https://")):
        try:
            http_req = urllib.request.Request(
                url_input,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
            )
            with urllib.request.urlopen(http_req, timeout=10) as resp:
                final_url = resp.geturl()
                coords = _extract_coords_from_gmaps_text(final_url)
                if not coords:
                    html_snippet = resp.read(250000).decode("utf-8", errors="ignore")
        except Exception:
            final_url = url_input

    parsed_qs = urllib.parse.parse_qs(urllib.parse.urlparse(final_url).query)
    q_param = urllib.parse.unquote(parsed_qs.get("q", [""])[0]).strip()
    raw_q_match = re.search(r"[?&]q=([^&]+)", final_url)
    raw_q_unquoted = urllib.parse.unquote(raw_q_match.group(1)) if raw_q_match else ""

    # Si Google redirigió a ?q=<PlusCode> <Nombre>, <Ciudad> (sin coordenadas numéricas en la URL),
    # el Plus Code identifica el pin exacto mientras que staticmap?center=... de la vista previa HTML
    # suele ser solo un centro regional aproximado.
    html_coords = _extract_coords_from_gmaps_text(html_snippet)
    plus_match = (
        re.search(r"\b([2-9CFGHJMPQRVWX]{4,8})\+([2-9CFGHJMPQRVWX]{2,3})\b", raw_q_unquoted or final_url, re.I)
        or re.search(r"\b([2-9CFGHJMPQRVWX]*[2-9][2-9CFGHJMPQRVWX]*)\s+([2-9CFGHJMPQRVWX]*[2-9][2-9CFGHJMPQRVWX]*)\b", q_param, re.I)
    )
    if plus_match and (len(plus_match.group(1)) < 4 or len(plus_match.group(1)) > 8 or len(plus_match.group(2)) < 2 or len(plus_match.group(2)) > 3):
        plus_match = None
    if not coords and plus_match:
        plus_code = f"{plus_match.group(1)}+{plus_match.group(2)}".upper()
        ref_lat, ref_lng = html_coords if html_coords else (None, None)
        if (ref_lat is None or ref_lng is None) and "," in q_param:
            locality_q = q_param.split(",", 1)[1].strip()
            if locality_q:
                try:
                    s_url = f"https://nominatim.openstreetmap.org/search?format=json&limit=1&q={urllib.parse.quote(locality_q)}"
                    s_req = urllib.request.Request(s_url, headers={"User-Agent": "CorpoEMenteBJJ/1.0 (academy-branch-locator)"})
                    with urllib.request.urlopen(s_req, timeout=8) as s_resp:
                        s_data = json.loads(s_resp.read().decode("utf-8"))
                        if s_data:
                            ref_lat, ref_lng = float(s_data[0]["lat"]), float(s_data[0]["lon"])
                except Exception:
                    pass
        try:
            recovered = _recover_plus_code_coords(plus_code, ref_lat, ref_lng)
            if recovered:
                coords = recovered
        except Exception as e:
            logger.warning(f"Plus Code recovery failed for {plus_code}: {e}")

    if not coords and html_coords:
        coords = html_coords

    if not coords:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid coordinates found in the provided link."
        )
    lat, lng = coords

    place_name = None
    place_match = re.search(r"\/place\/([^\/@]+)", final_url)
    if place_match:
        raw_name = urllib.parse.unquote(place_match.group(1)).replace("+", " ")
        if not re.search(r"[2-9A-Z]{4,8}\+[2-9A-Z]{2,4}", raw_name, re.I):
            place_name = raw_name[:100]
    elif q_param and not re.match(r"^\s*-?\d+\.\d+\s*,\s*-?\d+\.\d+\s*$", q_param):
        q_main = q_param.split(",", 1)[0].strip()
        q_clean = re.sub(r"\b[2-9CFGHJMPQRVWX]{4,8}[+\s][2-9CFGHJMPQRVWX]{2,3}\b", "", q_main, flags=re.I).strip(" -·,")
        if q_clean:
            place_name = q_clean[:100]

    direccion, ciudad, pais = None, None, None
    nom_url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lng}&addressdetails=1"
    nom_req = urllib.request.Request(
        nom_url,
        headers={"User-Agent": "CorpoEMenteBJJ/1.0 (academy-branch-locator)"}
    )
    try:
        with urllib.request.urlopen(nom_req, timeout=8) as nom_resp:
            nom_data = json.loads(nom_resp.read().decode("utf-8"))
            addr = nom_data.get("address", {})

            road = addr.get("road") or addr.get("pedestrian") or addr.get("building") or addr.get("amenity") or addr.get("university") or ""
            hn = addr.get("house_number")
            house_str = f" #{hn}" if hn else ""
            if road:
                direccion = f"{road}{house_str}"[:200]
            else:
                try:
                    import openlocationcode.openlocationcode as olc
                    full_code = olc.encode(lat, lng, 11)
                    short_code = full_code[4:12]
                    city_str = addr.get("city") or addr.get("town") or addr.get("municipality") or ""
                    direccion = (f"{short_code}, {city_str}" if city_str else short_code)[:200]
                except ImportError:
                    disp = nom_data.get("display_name", "")
                    if disp:
                        direccion = disp.split(",")[0][:200]

            ciudad = addr.get("city") or addr.get("town") or addr.get("municipality") or addr.get("state_district") or addr.get("state")
            pais = addr.get("country")
    except Exception as e:
        logger.warning(f"Nominatim reverse geocode fallback triggered: {e}")

    if not ciudad or not pais:
        try:
            bdc_url = f"https://api.bigdatacloud.net/data/reverse-geocode-client?latitude={lat}&longitude={lng}&localityLanguage=es"
            bdc_req = urllib.request.Request(bdc_url, headers={"User-Agent": "CorpoEMenteBJJ/1.0"})
            with urllib.request.urlopen(bdc_req, timeout=8) as bdc_resp:
                bdc = json.loads(bdc_resp.read().decode("utf-8"))
                ciudad = ciudad or bdc.get("city") or bdc.get("locality") or bdc.get("principalSubdivision")
                pais = pais or bdc.get("countryName")
        except Exception as e:
            logger.warning(f"BigDataCloud reverse geocode fallback error: {e}")

    return ParseGmapsResponse(
        nombre=place_name,
        direccion=direccion[:200] if direccion else None,
        ciudad=ciudad[:50] if ciudad else None,
        pais=pais[:50] if pais else None,
        latitud=lat,
        longitud=lng
    )
