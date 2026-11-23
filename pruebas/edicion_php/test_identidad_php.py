"""Identidad del sitio en la edición PHP + MySQL: logotipo propio o institucional, mostrar u ocultar
logotipo y pie. Mismas comprobaciones que api/tests/test_identidad.py. El sitio vive en /geoportal/."""

from __future__ import annotations

import io

import httpx
import pytest
from conftest import instalar_sitio
from PIL import Image
from test_edicion_php import CLAVE


def imagen(formato: str = "PNG", lado: int = 64) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (lado, lado // 2), (16, 161, 59)).save(buf, format=formato)
    return buf.getvalue()


@pytest.fixture(scope="module")
def s(sitio):
    jwt = instalar_sitio(sitio, CLAVE)
    with httpx.Client(base_url=sitio["url"].rstrip("/"), timeout=30) as c:
        yield {"c": c, "auth": {"Authorization": f"Bearer {jwt}"}, "url": sitio["url"].rstrip("/"), "datos": sitio["datos"]}


def test_por_defecto_logo_y_pie_institucionales(s):
    c = s["c"]
    assert c.get("/api/config").json()["identidad"] == {
        "mostrar_logo": True,
        "mostrar_pie": True,
        "logo_alt": "Gobernación de Nariño",
        "logo_propio": False,
        "logo_url": None,
    }
    assert c.get("/api/identidad/logo").status_code == 404


def test_ajustes_exigen_administrador(s):
    c = s["c"]
    assert c.get("/api/admin/identidad").status_code == 401
    assert c.put("/api/admin/identidad", json={"mostrar_pie": False}).status_code == 401
    assert c.post("/api/admin/identidad/logo", files={"archivo": ("l.png", imagen(), "image/png")}).status_code == 401


def test_ocultar_logo_y_pie(s):
    c, auth = s["c"], s["auth"]
    r = c.put("/api/admin/identidad", json={"mostrar_logo": False, "mostrar_pie": False, "logo_alt": "  Escudo   de Nariño "}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["mostrar_logo"] is False and r.json()["logo_alt"] == "Escudo de Nariño"
    ident = c.get("/api/config").json()["identidad"]
    assert ident["mostrar_logo"] is False and ident["mostrar_pie"] is False
    r = c.put("/api/admin/identidad", json={"mostrar_pie": True}, headers=auth)
    assert r.json()["mostrar_pie"] is True and r.json()["mostrar_logo"] is False
    assert any(b["action"] == "identidad" for b in c.get("/api/admin/bitacora", headers=auth).json())
    assert c.patch("/api/admin/identidad", json={}, headers=auth).status_code == 405


def test_ajustes_no_validos(s):
    c, auth = s["c"], s["auth"]
    assert c.put("/api/admin/identidad", json={"mostrar_pie": "no"}, headers=auth).status_code == 422
    assert c.put("/api/admin/identidad", json={"logo_alt": "   "}, headers=auth).status_code == 422
    assert c.put("/api/admin/identidad", json={"logo_alt": "x" * 121}, headers=auth).status_code == 422


def test_logo_propio_y_volver_al_institucional(s):
    c, auth = s["c"], s["auth"]
    png = imagen()
    r = c.post("/api/admin/identidad/logo", files={"archivo": ("logo.png", png, "image/png")}, headers=auth)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["logo_propio"] is True and d["logo_url"].startswith(s["url"] + "/api/identidad/logo?v=")
    assert c.get("/api/config").json()["identidad"]["logo_url"] == d["logo_url"]
    r = c.get("/api/identidad/logo")
    assert r.status_code == 200 and r.content == png
    assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    assert (s["datos"] / "identidad" / "logo.png").is_file()
    r = c.post("/api/admin/identidad/logo", files={"archivo": ("x.bin", imagen("WEBP"), "application/octet-stream")}, headers=auth)
    assert r.status_code == 201 and r.json()["logo_url"] != d["logo_url"]
    assert c.get("/api/identidad/logo").headers["content-type"] == "image/webp"
    assert not (s["datos"] / "identidad" / "logo.png").exists()
    r = c.delete("/api/admin/identidad/logo", headers=auth)
    assert r.status_code == 200 and r.json()["logo_propio"] is False and r.json()["logo_url"] is None
    assert c.get("/api/identidad/logo").status_code == 404


def test_logo_rechaza_svg_y_falsos(s):
    c, auth = s["c"], s["auth"]

    def subir(nombre: str, datos: bytes, tipo: str):
        return c.post("/api/admin/identidad/logo", files={"archivo": (nombre, datos, tipo)}, headers=auth)

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert subir("logo.svg", svg, "image/svg+xml").status_code == 422
    assert subir("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 200, "image/png").status_code == 422
    assert subir("logo.png", imagen(lado=8), "image/png").status_code == 422
    assert subir("logo.png", b"", "image/png").status_code == 422
    assert subir("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * (1048576 + 10), "image/png").status_code == 413
    assert c.get("/api/config").json()["identidad"]["logo_propio"] is False
