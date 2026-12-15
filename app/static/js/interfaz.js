/* Mar de Fondo · comportamiento común de la interfaz: barra lateral, paneles,
   filas de proyectos, selección de vídeos y comprobación del registro. */
(function () {
  "use strict";

  var CLAVE_LATERAL = "mdf-lateral-oculta";

  function t(clave, args, defecto) {
    var i18n = window.mdf;
    if (i18n && typeof i18n.t === "function") {
      var texto = i18n.t(clave, args);
      if (texto) return texto;
    }
    return defecto;
  }

  function guardar(clave, valor) {
    try { window.localStorage.setItem(clave, valor); } catch (e) { /* sin almacenamiento */ }
  }

  function leer(clave) {
    try { return window.localStorage.getItem(clave); } catch (e) { return null; }
  }

  function barraLateral() {
    var boton = document.getElementById("btn-lateral");
    var marco = document.getElementById("marco");
    var lateral = document.getElementById("lateral");
    if (!boton || !marco || !lateral) return;
    function aplicar(oculta) {
      marco.classList.toggle("lateral-oculta", oculta);
      lateral.hidden = oculta;
      boton.setAttribute("aria-expanded", oculta ? "false" : "true");
      boton.firstElementChild.textContent = oculta ? ">>" : "<<";
      var clave = oculta ? "lat.mostrar" : "lat.ocultar";
      var texto = t(clave, null, oculta ? "Mostrar la barra lateral" : "Ocultar la barra lateral");
      boton.setAttribute("data-i18n-attr", "title:" + clave + ";aria-label:" + clave);
      boton.title = texto;
      boton.setAttribute("aria-label", texto);
    }
    // En pantallas estrechas empieza plegada salvo que se haya abierto a mano.
    var guardado = leer(CLAVE_LATERAL);
    var estrecha = window.matchMedia && window.matchMedia("(max-width: 48rem)").matches;
    aplicar(guardado === null ? !!estrecha : guardado === "1");
    boton.addEventListener("click", function () {
      var oculta = !marco.classList.contains("lateral-oculta");
      aplicar(oculta);
      guardar(CLAVE_LATERAL, oculta ? "1" : "0");
    });
  }

  function paneles() {
    document.addEventListener("click", function (ev) {
      var abre = ev.target.closest("[data-abre]");
      if (abre) {
        var panel = document.getElementById(abre.getAttribute("data-abre"));
        if (panel) {
          panel.hidden = false;
          abre.setAttribute("aria-expanded", "true");
          var campo = panel.querySelector("input, button");
          if (campo) campo.focus();
        }
        return;
      }
      var cierra = ev.target.closest("[data-cierra]");
      if (cierra) {
        var id = cierra.getAttribute("data-cierra");
        var p = document.getElementById(id);
        if (p) p.hidden = true;
        var origen = document.querySelector('[data-abre="' + id + '"]');
        if (origen) { origen.setAttribute("aria-expanded", "false"); origen.focus(); }
      }
    });
  }

  function filasProyectos() {
    document.addEventListener("click", function (ev) {
      var fila = ev.target.closest("tr[data-fila-abre]");
      if (!fila) return;
      // El menú ⋯ y los controles propios de la fila no abren el proyecto.
      if (ev.target.closest(".menu-fila, button, a, input, label, summary, select")) return;
      var form = document.getElementById(fila.getAttribute("data-fila-abre"));
      if (form) form.submit();
    });
    // Un menú abierto se cierra al abrir otro o con Escape.
    document.addEventListener("toggle", function (ev) {
      var d = ev.target;
      if (!d.classList || !d.classList.contains("menu") || !d.open) return;
      document.querySelectorAll("details.menu[open]").forEach(function (otro) {
        if (otro !== d) otro.open = false;
      });
    }, true);
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "Escape") return;
      var abierto = document.querySelector("details.menu[open], details.crear-proyecto[open]");
      if (abierto) {
        abierto.open = false;
        var s = abierto.querySelector("summary");
        if (s) s.focus();
      }
    });
  }

  function confirmaciones() {
    document.addEventListener("submit", function (ev) {
      var form = ev.target;
      var clave = form.getAttribute && form.getAttribute("data-confirma");
      if (clave && !window.confirm(t(clave, null, "¿Seguro?"))) ev.preventDefault();
    });
  }

  function seleccionVideos() {
    var form = document.getElementById("form-borrar");
    if (!form) return;
    var boton = document.getElementById("btn-borrar-videos");
    var contador = document.getElementById("seleccion-n");
    var casillas = Array.prototype.slice.call(
      document.querySelectorAll('input[type="checkbox"][form="form-borrar"]'));

    function marcadas() { return casillas.filter(function (c) { return c.checked; }); }

    function actualizar() {
      var n = marcadas().length;
      casillas.forEach(function (c) {
        var ficha = c.closest(".ficha");
        if (ficha) ficha.classList.toggle("ficha-marcada", c.checked);
      });
      form.classList.toggle("con-seleccion", n > 0);
      boton.disabled = n === 0;
      boton.textContent = n > 1
        ? t("vid.eliminar_n", { n: n }, "Eliminar vídeos de este proyecto")
        : t("vid.eliminar", null, "Eliminar vídeo de este proyecto");
      contador.textContent = n ? t("vid.seleccionados", { n: n }, n + " seleccionados") : "";
    }

    casillas.forEach(function (c) { c.addEventListener("change", actualizar); });
    form.addEventListener("submit", function (ev) {
      var n = marcadas().length;
      if (!n) { ev.preventDefault(); return; }
      var texto = n > 1
        ? t("vid.confirma_n", { n: n }, "¿Eliminar " + n + " vídeos de este proyecto? No se puede deshacer.")
        : t("vid.confirma", null, "¿Eliminar este vídeo del proyecto? No se puede deshacer.");
      if (!window.confirm(texto)) ev.preventDefault();
    });
    document.addEventListener("mdf:idioma", actualizar);
    actualizar();
  }

  function registro() {
    var form = document.getElementById("form-registro");
    if (!form) return;
    var error = document.getElementById("reg-error");
    form.addEventListener("submit", function (ev) {
      var email = form.elements.email.value.trim();
      var c1 = form.elements.contrasena.value;
      var c2 = form.elements.repetir.value;
      var min = parseInt(form.getAttribute("data-min"), 10) || 0;
      var msg = "";
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) msg = t("reg.err_email", null, "Escribe un correo válido.");
      else if (c1.length < min) msg = t("reg.err_corta", { n: min }, "La contraseña es demasiado corta.");
      else if (c1 !== c2) msg = t("reg.err_distintas", null, "Las contraseñas no coinciden.");
      if (msg) {
        ev.preventDefault();
        error.textContent = msg;
        error.hidden = false;
      }
    });
  }

  // Tolerancia semántica y umbral de confianza: el número junto a cada barra sigue al deslizador.
  function tolerancia() {
    Array.prototype.forEach.call(document.querySelectorAll("input[data-tolerancia]"), function (r) {
      var salida = document.getElementById(r.id + "-valor");
      if (!salida) return;
      function pintar() {
        salida.textContent = Number(r.value).toFixed(
          Number(r.dataset.decimales || 1)
        );
      }
      r.addEventListener("input", pintar);
      pintar();
    });
  }

  // Sugerencias de búsqueda: al pulsar una, se escribe en la caja (la persona decide si busca).
  function sugerencias() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-sugerencia]"), function (b) {
      b.addEventListener("click", function () {
        var q = document.getElementById("q");
        if (!q) return;
        q.value = b.getAttribute("data-sugerencia");
        q.focus();
      });
    });
  }

  // Si una miniatura no carga, se vuelve a las iniciales (o se oculta).
  function miniaturasRotas() {
    Array.prototype.forEach.call(document.querySelectorAll("img.miniatura, img.miniatura-mini"), function (img) {
      function cambiar() {
        var ini = img.getAttribute("data-iniciales");
        if (ini) {
          var span = document.createElement("span");
          span.className = img.getAttribute("data-clase") || "retrato";
          span.setAttribute("aria-hidden", "true");
          span.textContent = ini;
          img.replaceWith(span);
        } else {
          img.hidden = true;
        }
        var aviso = img.getAttribute("data-error-id") && document.getElementById(img.getAttribute("data-error-id"));
        if (aviso) aviso.hidden = false;
      }
      if (img.complete && img.naturalWidth === 0 && img.getAttribute("src")) cambiar();
      else img.addEventListener("error", cambiar);
    });
  }

  function iniciar() {
    tolerancia();
    sugerencias();
    miniaturasRotas();
    barraLateral();
    paneles();
    filasProyectos();
    confirmaciones();
    seleccionVideos();
    registro();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar);
  else iniciar();
})();
