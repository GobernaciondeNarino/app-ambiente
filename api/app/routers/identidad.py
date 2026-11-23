"""Identidad del sitio (logotipo y pie institucional). Contrato idéntico a ``portal/api/lib/identidad.php``.

    GET    /api/identidad/logo          → logotipo propio (404 si no hay)
    GET    /api/admin/identidad         → ajustes (administrador)
    PUT    /api/admin/identidad         → {mostrar_logo, mostrar_pie, logo_alt}
    POST   /api/admin/identidad/logo    → multipart «archivo»: PNG, JPEG o WebP de hasta 1 MB
    DELETE /api/admin/identidad/logo    → vuelve al logotipo institucional
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import Settings, request_settings
from ..db import get_session
from ..models import User
from ..security import require_admin
from ..services import identidad
from ..services.layers import audit


def _settings(request: Request) -> Settings:
    return request_settings(request)


router = APIRouter(prefix="/api", tags=["identidad del sitio"])


@router.api_route("/identidad/logo", methods=["GET", "HEAD"])
def logo(settings: Settings = Depends(_settings)) -> FileResponse:
    ruta = identidad.ruta_logo(settings, identidad.ajustes(settings))
    if ruta is None:
        raise HTTPException(404, "No hay un logotipo propio: se usa el institucional.")
    # La URL lleva la versión (?v=): cada logotipo nuevo tiene otra dirección
    return FileResponse(
        ruta,
        media_type=identidad.tipo_de(ruta),
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/admin/identidad")
def ver(user: User = Depends(require_admin), settings: Settings = Depends(_settings)) -> dict:
    return identidad.publica(settings)


@router.put("/admin/identidad")
def cambiar(
    datos: dict, user: User = Depends(require_admin), session: Session = Depends(get_session), settings: Settings = Depends(_settings)
) -> dict:
    a = identidad.validar_ajustes(datos, identidad.ajustes(settings))
    identidad.guardar(settings, a)
    audit(session, user.username, "identidad", "sitio", ", ".join(datos))
    session.commit()
    return identidad.publica(settings, a)


@router.post("/admin/identidad/logo", status_code=201)
async def subir_logo(
    archivo: UploadFile = File(..., description="Logotipo: PNG, JPEG o WebP de hasta 1 MB"),
    user: User = Depends(require_admin),
    session: Session = Depends(get_session),
    settings: Settings = Depends(_settings),
) -> dict:
    contenido = await archivo.read(identidad.LOGO_MAX_BYTES + 1)
    a = identidad.guardar_logo(settings, identidad.ajustes(settings), contenido)
    audit(session, user.username, "identidad_logo", "sitio", f"logotipo propio {a['logo_archivo']}")
    session.commit()
    return identidad.publica(settings, a)


@router.delete("/admin/identidad/logo")
def quitar_logo(user: User = Depends(require_admin), session: Session = Depends(get_session), settings: Settings = Depends(_settings)) -> dict:
    a = identidad.quitar_logo(settings, identidad.ajustes(settings))
    audit(session, user.username, "identidad_logo", "sitio", "logotipo institucional")
    session.commit()
    return identidad.publica(settings, a)
