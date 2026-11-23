"""Identidad del sitio: logotipo propio o institucional, mostrar u ocultar logotipo y pie."""

from __future__ import annotations

import io

from PIL import Image


def imagen(formato: str = "PNG", lado: int = 64) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (lado, lado // 2), (16, 161, 59)).save(buf, format=formato)
    return buf.getvalue()


def test_por_defecto_logo_y_pie_institucionales(client):
    ident = client.get("/api/config").json()["identidad"]
    assert ident == {
        "mostrar_logo": True,
        "mostrar_pie": True,
        "logo_alt": "Gobernación de Nariño",
        "logo_propio": False,
        "logo_url": None,
    }
    assert client.get("/api/identidad/logo").status_code == 404


def test_ajustes_exigen_administrador(client):
    assert client.get("/api/admin/identidad").status_code == 401
    assert client.put("/api/admin/identidad", json={"mostrar_pie": False}).status_code == 401
    r = client.post("/api/admin/identidad/logo", files={"archivo": ("l.png", imagen(), "image/png")})
    assert r.status_code == 401


def test_ocultar_logo_y_pie(client, auth):
    r = client.put("/api/admin/identidad", json={"mostrar_logo": False, "mostrar_pie": False, "logo_alt": "  Escudo   de Nariño "}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["mostrar_logo"] is False and r.json()["logo_alt"] == "Escudo de Nariño"
    ident = client.get("/api/config").json()["identidad"]
    assert ident["mostrar_logo"] is False and ident["mostrar_pie"] is False
    # Un cambio parcial conserva el resto
    r = client.put("/api/admin/identidad", json={"mostrar_pie": True}, headers=auth)
    assert r.json()["mostrar_pie"] is True and r.json()["mostrar_logo"] is False
    bitacora = client.get("/api/admin/bitacora", headers=auth).json()
    assert any(b["action"] == "identidad" for b in bitacora)


def test_ajustes_no_validos(client, auth):
    assert client.put("/api/admin/identidad", json={"mostrar_pie": "no"}, headers=auth).status_code == 422
    assert client.put("/api/admin/identidad", json={"logo_alt": "   "}, headers=auth).status_code == 422
    assert client.put("/api/admin/identidad", json={"logo_alt": "x" * 121}, headers=auth).status_code == 422


def test_logo_propio_y_volver_al_institucional(client, auth):
    png = imagen()
    r = client.post("/api/admin/identidad/logo", files={"archivo": ("logo.png", png, "image/png")}, headers=auth)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["logo_propio"] is True and d["logo_url"].startswith("http://portal.test/api/identidad/logo?v=")
    assert client.get("/api/config").json()["identidad"]["logo_url"] == d["logo_url"]
    r = client.get("/api/identidad/logo")
    assert r.status_code == 200 and r.content == png
    assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    # Otro formato reemplaza al anterior y cambia la versión de la URL
    r = client.post("/api/admin/identidad/logo", files={"archivo": ("x.bin", imagen("WEBP"), "application/octet-stream")}, headers=auth)
    assert r.status_code == 201 and r.json()["logo_url"] != d["logo_url"]
    assert client.get("/api/identidad/logo").headers["content-type"] == "image/webp"
    r = client.delete("/api/admin/identidad/logo", headers=auth)
    assert r.status_code == 200 and r.json()["logo_propio"] is False and r.json()["logo_url"] is None
    assert client.get("/api/identidad/logo").status_code == 404


def test_logo_rechaza_svg_y_falsos(client, auth):
    def subir(nombre: str, datos: bytes, tipo: str):
        return client.post("/api/admin/identidad/logo", files={"archivo": (nombre, datos, tipo)}, headers=auth)

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert subir("logo.svg", svg, "image/svg+xml").status_code == 422
    # Cabecera de PNG con contenido que no es imagen
    assert subir("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 200, "image/png").status_code == 422
    assert subir("logo.png", imagen(lado=8), "image/png").status_code == 422
    assert subir("logo.png", b"", "image/png").status_code == 422
    grande = b"\x89PNG\r\n\x1a\n" + b"0" * (1048576 + 10)
    assert subir("logo.png", grande, "image/png").status_code == 413
    assert client.get("/api/config").json()["identidad"]["logo_propio"] is False
