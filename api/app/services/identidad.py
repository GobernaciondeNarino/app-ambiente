"""Identidad del sitio: logotipo (el institucional o uno propio), mostrar u ocultar el logotipo y
mostrar u ocultar el pie institucional.

Se guarda en ``<datos>/identidad.json`` y el logotipo propio en ``<datos>/identidad/logo.<ext>``.
Misma lógica y mismo contrato que ``portal/api/lib/identidad.php``.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path

from fastapi import HTTPException

from ..config import Settings

LOGO_MAX_BYTES = 1048576
LOGO_LADO_MAX = 4000
# Tipos admitidos (SVG no: puede llevar código y se abriría en el origen del geoportal)
TIPOS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
ALT_DEFECTO = "Gobernación de Nariño"
ARCHIVO_RE = re.compile(r"^logo\.(png|jpg|webp)$")


def _ruta_ajustes(settings: Settings) -> Path:
    return settings.data_dir / "identidad.json"


def ajustes(settings: Settings) -> dict:
    try:
        g = json.loads(_ruta_ajustes(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        g = {}
    g = g if isinstance(g, dict) else {}
    alt = g.get("logo_alt")
    return {
        "mostrar_logo": bool(g.get("mostrar_logo", True)),
        "mostrar_pie": bool(g.get("mostrar_pie", True)),
        "logo_alt": alt if isinstance(alt, str) and alt.strip() else ALT_DEFECTO,
        "logo_archivo": g["logo_archivo"] if isinstance(g.get("logo_archivo"), str) else "",
        "logo_version": g["logo_version"] if isinstance(g.get("logo_version"), str) else "",
    }


def guardar(settings: Settings, a: dict) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    _ruta_ajustes(settings).write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")


def ruta_logo(settings: Settings, a: dict) -> Path | None:
    """Ruta del logotipo propio guardado, o None si no hay (o se perdió el archivo)."""
    if not ARCHIVO_RE.match(a["logo_archivo"]):
        return None
    ruta = settings.data_dir / "identidad" / a["logo_archivo"]
    return ruta if ruta.is_file() else None


def publica(settings: Settings, a: dict | None = None) -> dict:
    """Lo que necesitan la portada y el administrador (forma idéntica en la edición PHP)."""
    a = a if a is not None else ajustes(settings)
    propio = ruta_logo(settings, a) is not None
    return {
        "mostrar_logo": a["mostrar_logo"],
        "mostrar_pie": a["mostrar_pie"],
        "logo_alt": a["logo_alt"],
        "logo_propio": propio,
        # None = el logotipo institucional que trae el sitio (assets/img/logo-gobernacion-narino.png)
        "logo_url": f"{settings.public_base_url}/api/identidad/logo?v={a['logo_version']}" if propio else None,
    }


def validar_ajustes(d: dict, a: dict) -> dict:
    a = dict(a)
    for k in ("mostrar_logo", "mostrar_pie"):
        if k not in d:
            continue
        if not isinstance(d[k], bool):
            raise HTTPException(422, f"{k}: debe ser verdadero o falso.")
        a[k] = d[k]
    if "logo_alt" in d:
        if not isinstance(d["logo_alt"], str):
            raise HTTPException(422, "logo_alt: debe ser un texto.")
        alt = " ".join(d["logo_alt"].split())
        if not alt or len(alt) > 120:
            raise HTTPException(422, "logo_alt: entre 1 y 120 caracteres (describe el logotipo para lectores de pantalla).")
        a["logo_alt"] = alt
    return a


def validar_logo(contenido: bytes) -> tuple[str, str]:
    """Valida el archivo por su contenido (no por la extensión) y devuelve (tipo MIME, extensión)."""
    if not contenido:
        raise HTTPException(422, "El archivo del logotipo está vacío.")
    if len(contenido) > LOGO_MAX_BYTES:
        raise HTTPException(413, "El logotipo supera 1 MB. Redúzcalo (p. ej. a 400 px de alto) e intente de nuevo.")
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        tipo = "image/png"
    elif contenido.startswith(b"\xff\xd8\xff"):
        tipo = "image/jpeg"
    elif contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        tipo = "image/webp"
    else:
        raise HTTPException(422, "Formato no admitido: use PNG, JPEG o WebP (SVG no se admite).")
    from PIL import Image

    try:
        with Image.open(io.BytesIO(contenido)) as img:
            img.verify()
            ancho, alto = img.size
            mime = Image.MIME.get(img.format or "")
    except Exception as exc:  # noqa: BLE001 — cualquier fallo de lectura es «no es una imagen»
        raise HTTPException(422, "El archivo no es una imagen válida.") from exc
    if mime != tipo:
        raise HTTPException(422, "El archivo no es una imagen válida.")
    if min(ancho, alto) < 16 or max(ancho, alto) > LOGO_LADO_MAX:
        raise HTTPException(422, f"El logotipo debe medir entre 16 y {LOGO_LADO_MAX} px por lado.")
    return tipo, TIPOS[tipo]


def guardar_logo(settings: Settings, a: dict, contenido: bytes) -> dict:
    _, ext = validar_logo(contenido)
    carpeta = settings.data_dir / "identidad"
    carpeta.mkdir(parents=True, exist_ok=True)
    anterior = ruta_logo(settings, a)
    destino = carpeta / f"logo.{ext}"
    destino.write_bytes(contenido)
    if anterior is not None and anterior != destino:
        anterior.unlink(missing_ok=True)
    a = dict(a, logo_archivo=f"logo.{ext}", logo_version=hashlib.sha256(contenido).hexdigest()[:12])
    guardar(settings, a)
    return a


def quitar_logo(settings: Settings, a: dict) -> dict:
    anterior = ruta_logo(settings, a)
    if anterior is not None:
        anterior.unlink(missing_ok=True)
    a = dict(a, logo_archivo="", logo_version="")
    guardar(settings, a)
    return a


def tipo_de(ruta: Path) -> str:
    return next((t for t, e in TIPOS.items() if ruta.suffix == f".{e}"), "application/octet-stream")
