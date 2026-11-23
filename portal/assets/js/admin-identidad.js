/*
 * Administrador — Identidad del sitio: logotipo (institucional o propio), mostrar u ocultar el
 * logotipo y mostrar u ocultar el pie institucional. API: /api/admin/identidad y /api/admin/identidad/logo.
 */
(function () {
  "use strict";

  const A = window.AdminGeoportal;
  const { notificar, aplicarIdentidad } = window.Institucional;
  if (!A) return;
  const $ = (s) => document.querySelector(s);
  const LOGO_INSTITUCIONAL = "../assets/img/logo-gobernacion-narino.png";
  const MAX_BYTES = 1048576;

  /** Pinta el formulario y la muestra, y aplica la identidad al propio administrador. */
  function pintar(d) {
    const f = $("#form-identidad");
    A.limpiarErrores(f);
    f.mostrar_logo.checked = d.mostrar_logo;
    f.mostrar_pie.checked = d.mostrar_pie;
    f.logo_alt.value = d.logo_alt;
    const img = $("#logo-actual");
    img.src = d.logo_url || LOGO_INSTITUCIONAL;
    img.alt = d.logo_alt;
    img.hidden = !d.mostrar_logo;
    $("#logo-sin").hidden = d.mostrar_logo;
    $("#logo-origen").textContent =
      (d.logo_propio ? "Se usa un logotipo propio." : "Se usa el logotipo institucional de la Gobernación de Nariño.") +
      (d.mostrar_logo ? "" : " Está oculto en el encabezado y en el pie.");
    $("#logo-institucional").hidden = !d.logo_propio;
    aplicarIdentidad(d, true);
  }

  async function verIdentidad() {
    pintar(await A.api("/admin/identidad"));
  }
  A.vistas.identidad = verIdentidad;

  $("#form-identidad").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    if (!A.validar(f)) return;
    try {
      const d = await A.api("/admin/identidad", {
        method: "PUT",
        json: { mostrar_logo: f.mostrar_logo.checked, mostrar_pie: f.mostrar_pie.checked, logo_alt: f.logo_alt.value.trim() },
      });
      pintar(d);
      notificar("Identidad del sitio guardada. La portada la aplica en la próxima visita o al recargar.");
    } catch (ex) {
      if (ex.message !== "Sesión expirada") notificar(A.errorDelServidor(f, ex.message), "error");
    }
  });

  $("#form-logo").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    const campo = $("#logo-archivo");
    if (!A.validar(f)) return;
    const archivo = campo.files[0];
    if (!/^image\/(png|jpeg|webp)$/.test(archivo.type)) {
      A.errorEnCampo(campo, "Use una imagen PNG, JPEG o WebP (SVG no se admite).");
      campo.focus();
      return;
    }
    if (archivo.size > MAX_BYTES) {
      A.errorEnCampo(campo, "El logotipo supera 1 MB. Redúzcalo e intente de nuevo.");
      campo.focus();
      return;
    }
    const datos = new FormData();
    datos.append("archivo", archivo);
    try {
      const d = await A.api("/admin/identidad/logo", { method: "POST", body: datos });
      f.reset();
      pintar(d);
      notificar(d.mostrar_logo ? "Logotipo propio publicado." : "Logotipo propio guardado. Está oculto: active «Mostrar el logotipo» para verlo.");
    } catch (ex) {
      if (ex.message === "Sesión expirada") return;
      A.errorEnCampo(campo, ex.message);
      notificar(ex.message, "error");
    }
  });

  $("#logo-institucional").addEventListener("click", async () => {
    if (!confirm("¿Volver al logotipo institucional? El logotipo propio se eliminará del servidor.")) return;
    try {
      pintar(await A.api("/admin/identidad/logo", { method: "DELETE" }));
      notificar("Se usa de nuevo el logotipo institucional.");
    } catch (ex) {
      if (ex.message !== "Sesión expirada") notificar(ex.message, "error");
    }
  });
})();
