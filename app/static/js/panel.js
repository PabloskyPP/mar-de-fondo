// Subida por trozos y lista de subidas del panel.
// Cloudflare rechaza cuerpos de más de 100 MB: el navegador parte el vídeo y el servidor lo junta.

// Plan de trozos: [{n, inicio, fin}] (fin exclusivo). Pura, se prueba con node.
function planTrozos(tamano, trozo) {
  "use strict";
  var plan = [];
  for (var inicio = 0, n = 0; inicio < tamano; inicio += trozo, n++) {
    plan.push({ n: n, inicio: inicio, fin: Math.min(inicio + trozo, tamano) });
  }
  return plan;
}

// Qué hacer con una respuesta, mirando antes el código que el cuerpo (Cloudflare contesta
// con HTML en un 502, 524 o 413). tipo: "ok", "reintentable", "definitivo" o "sesion".
function clasificarRespuesta(status, redirigida, url) {
  "use strict";
  if (redirigida || /\/panel\/entrar\/?(\?.*)?$/.test(url || "")) {
    return { tipo: "sesion", mensaje: "Se ha cerrado la sesión. Vuelve a entrar y repite la subida." };
  }
  if (status === 413) {
    return { tipo: "definitivo",
             mensaje: "El servidor rechazó el trozo por tamaño; avisa al equipo técnico" };
  }
  if (status >= 500 || status === 408 || status === 429) {
    return { tipo: "reintentable", mensaje: "El servidor no responde ahora mismo (código " + status + ")" };
  }
  if (status >= 200 && status < 300) return { tipo: "ok", mensaje: "" };
  return { tipo: "definitivo", mensaje: "Error del servidor (código " + status + ")" };
}
if (typeof module !== "undefined") module.exports = { planTrozos: planTrozos, clasificarRespuesta: clasificarRespuesta };

// Repinta la tabla de subidas cada 5 s sin recargar la página.
(function () {
  "use strict";
  if (typeof document === "undefined") return;
  var cuerpo = document.getElementById("tabla-subidas");
  var vacio = document.getElementById("sin-subidas");
  var sinCoincidencias = document.getElementById("sin-coincidencias");
  var buscarEl = document.getElementById("buscar-subidas");
  var ordenEl = document.getElementById("orden-subidas");
  if (!cuerpo) return;
  // Proyecto de esta página: una respuesta de otro proyecto (tras cambiar) no se pinta.
  var proyecto = cuerpo.getAttribute("data-proyecto") || "";

  function celda(texto) {
    var td = document.createElement("td");
    td.textContent = texto || "";
    return td;
  }

  function pintar(subidas) {
    var marcadas = Array.prototype.map.call(
      cuerpo.querySelectorAll("input[name=subida]:checked"), function (m) { return m.value; });
    cuerpo.textContent = "";
    subidas.forEach(function (s) {
      var tr = document.createElement("tr");
      var tdMarca = document.createElement("td");
      if (s.estado === "categorizado" || s.estado === "error") {
        var marca = document.createElement("input");
        marca.type = "checkbox";
        marca.name = "subida";
        marca.value = String(s.id);
        marca.setAttribute("form", "form-mover");
        marca.setAttribute("aria-label", "Elegir " + s.persona);
        marca.checked = marcadas.indexOf(String(s.id)) !== -1;
        tdMarca.appendChild(marca);
      }
      tr.appendChild(tdMarca);
      var tdMini = document.createElement("td");
      tdMini.className = "celda-miniatura";
      if (s.miniatura) {
        var img = document.createElement("img");
        img.className = "miniatura-mini";
        img.src = s.miniatura;
        img.alt = "";
        tdMini.appendChild(img);
      } else {
        var ini = document.createElement("span");
        ini.className = "retrato retrato-mini";
        ini.setAttribute("aria-hidden", "true");
        ini.textContent = (s.persona || "").charAt(0).toUpperCase();
        tdMini.appendChild(ini);
      }
      var enlaceMini = document.createElement("a");
      enlaceMini.href = "/panel/subidas/" + encodeURIComponent(s.id) + "/miniatura";
      enlaceMini.textContent = "Miniatura";
      tdMini.appendChild(enlaceMini);
      tr.appendChild(tdMini);
      var tdPersona = document.createElement("td");
      if (s.estado === "categorizado") {
        var a = document.createElement("a");
        a.href = "/entrevista/" + encodeURIComponent(s.interview_id);
        a.textContent = s.persona;
        tdPersona.appendChild(a);
      } else {
        tdPersona.textContent = s.persona;
      }
      tr.appendChild(tdPersona);
      tr.appendChild(celda(s.estado_texto));
      tr.appendChild(celda(s.error));
      tr.appendChild(celda((s.actualizado || "").replace("T", " ").replace("Z", "")));
      var tdAccion = document.createElement("td");
      if (s.puede_reintentar) {
        var form = document.createElement("form");
        form.method = "post";
        form.action = "/panel/subidas/" + encodeURIComponent(s.id) + "/reintentar";
        var boton = document.createElement("button");
        boton.className = "boton";
        boton.type = "submit";
        boton.textContent = "Reintentar";
        form.appendChild(boton);
        tdAccion.appendChild(form);
      }
      if (s.puede_borrar) {
        var formBorrar = document.createElement("form");
        formBorrar.method = "post";
        formBorrar.action = "/panel/subidas/" + encodeURIComponent(s.id) + "/borrar";
        formBorrar.addEventListener("submit", function (ev) {
          if (!window.confirm("¿Borrar esta entrevista y todo lo generado?")) ev.preventDefault();
        });
        var botonBorrar = document.createElement("button");
        botonBorrar.className = "boton";
        botonBorrar.type = "submit";
        botonBorrar.textContent = "Borrar";
        formBorrar.appendChild(botonBorrar);
        tdAccion.appendChild(formBorrar);
      }
      tr.appendChild(tdAccion);
      cuerpo.appendChild(tr);
    });
    var filtrando = !!(buscarEl && buscarEl.value.trim());
    if (vacio) vacio.hidden = subidas.length > 0 || filtrando;
    if (sinCoincidencias) sinCoincidencias.hidden = subidas.length > 0 || !filtrando;
  }

  function filtros() {
    var q = "";
    if (buscarEl) q += "&buscar=" + encodeURIComponent(buscarEl.value);
    if (ordenEl) q += "&orden=" + encodeURIComponent(ordenEl.value);
    return q;
  }

  function actualizar() {
    var pedido = proyecto;
    var pedidoFiltros = filtros();
    fetch("/panel/api/subidas?proyecto=" + encodeURIComponent(proyecto) + pedidoFiltros, { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw new Error("sin sesión");
        return r.json();
      })
      .then(function (subidas) {
        if (pedido !== (cuerpo.getAttribute("data-proyecto") || "")) return;
        if (subidas.some(function (s) { return String(s.proyecto_id) !== pedido; })) return;
        if (pedidoFiltros !== filtros()) return; // el usuario cambió la búsqueda mientras tanto
        pintar(subidas);
      })
      .catch(function () { /* se reintenta en el siguiente ciclo */ });
  }

  setInterval(actualizar, 5000);

  // Buscar y ordenar sin recargar: la URL se actualiza para poder compartirla o volver.
  var espera = null;
  function alCambiarFiltros() {
    clearTimeout(espera);
    espera = setTimeout(function () {
      if (window.history && history.replaceState) {
        var params = new URLSearchParams(filtros().slice(1));
        history.replaceState(null, "", "/panel?" + params.toString());
      }
      actualizar();
    }, 250);
  }
  if (buscarEl) buscarEl.addEventListener("input", alCambiarFiltros);
  if (ordenEl) ordenEl.addEventListener("change", alCambiarFiltros);

  // --- Subida por trozos ---------------------------------------------------------
  var form = document.getElementById("form-subida");
  if (!form || !window.File || !window.fetch) return; // sin JS el formulario usa /panel/subir

  var barra = document.getElementById("subida-progreso");
  var texto = document.getElementById("subida-texto");
  var errorEl = document.getElementById("subida-error");
  var enviar = document.getElementById("subida-enviar");
  var reintentar = document.getElementById("subida-reintentar");
  var estado = null; // {archivo, token, trozo, plan, recibidos}
  var ocupado = false;

  function esperar(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  function mostrarError(mensaje) {
    errorEl.textContent = mensaje;
    errorEl.hidden = false;
  }

  function progreso(recibidos, total) {
    var pct = total ? Math.floor((recibidos * 100) / total) : 0;
    barra.hidden = false;
    barra.max = total;
    barra.value = recibidos;
    texto.hidden = false;
    texto.textContent = "Subiendo… " + pct + " %";
  }

  function pedir(url, opciones) {
    return fetch(url, Object.assign({ credentials: "same-origin" }, opciones)).then(function (r) {
      var c = clasificarRespuesta(r.status, r.redirected, r.url);
      var falla = function (mensaje, definitivo) {
        var e = new Error(mensaje);
        e.definitivo = definitivo;
        e.estado = r.status;
        return e;
      };
      if (c.tipo === "sesion") throw falla(c.mensaje, true);
      if (c.tipo === "reintentable" || c.tipo === "definitivo" && r.status === 413) {
        throw falla(c.mensaje, c.tipo === "definitivo");
      }
      return r.json().then(function (d) { return d; }, function () { return null; }).then(function (d) {
        if (c.tipo === "ok") {
          if (d === null) throw falla("Respuesta inesperada del servidor", true);
          return d;
        }
        throw falla((d && d.error) || c.mensaje, true);
      });
    });
  }

  function enviarTrozo(t) {
    var intento = 0;
    function probar() {
      intento++;
      return pedir("/panel/subidas/" + estado.token + "/trozos/" + t.n, {
        method: "PUT", body: estado.archivo.slice(t.inicio, t.fin),
      }).catch(function (e) {
        if (e.definitivo || intento >= 3) throw e;
        return esperar(1000 * intento).then(probar);
      });
    }
    return probar();
  }

  function trozosPendientes() {
    // El servidor tiene `recibidos` bytes seguidos: se sigue desde el primer trozo que falta.
    var primero = Math.floor(estado.recibidos / estado.trozo);
    return estado.plan.filter(function (t) { return t.n >= primero; });
  }

  function subirPendientes() {
    return trozosPendientes().reduce(function (p, t) {
      return p.then(function () {
        return enviarTrozo(t).then(function (d) {
          estado.recibidos = d.recibidos;
          progreso(estado.recibidos, estado.archivo.size);
        });
      });
    }, Promise.resolve());
  }

  function terminar() {
    texto.textContent = "Comprobando el vídeo…";
    var imagen = form.elements.miniatura && form.elements.miniatura.files[0];
    return pedir("/panel/subidas/" + estado.token + "/terminar", { method: "POST" }).then(function (d) {
      estado = null;
      form.reset();
      barra.hidden = true;
      texto.textContent = "Subido. Se procesará solo; verás el avance en la lista.";
      reintentar.hidden = true;
      return (imagen && d && d.id ? subirMiniatura(d.id, imagen) : Promise.resolve()).then(actualizar);
    });
  }

  // La miniatura elegida en el formulario se guarda en cuanto existe la subida. Si falla, el
  // vídeo ya está subido: se avisa y se puede poner después desde «Miniatura».
  function subirMiniatura(id, imagen) {
    var datos = new FormData();
    datos.append("imagen", imagen);
    return fetch("/panel/subidas/" + encodeURIComponent(id) + "/miniatura", {
      method: "POST", body: datos, credentials: "same-origin",
    }).then(function (r) { return r.ok; }, function () { return false; }).then(function (ok) {
      if (!ok) texto.textContent = "Subido, pero la miniatura no se guardó: ponla desde «Miniatura».";
    });
  }

  function empezar() {
    var archivo = form.elements.video.files[0];
    var anterior = estado && estado.token;
    estado = null;
    // La subida anterior quedó a medias: se libera su carpeta antes de empezar otra.
    var limpiar = anterior
      ? fetch("/panel/subidas/" + anterior, { method: "DELETE", credentials: "same-origin" }).catch(function () {})
      : Promise.resolve();
    return limpiar.then(function () { return pedir("/panel/subidas/iniciar", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        persona: form.elements.persona.value, idioma: form.elements.idioma.value,
        proyecto_id: Number(form.elements.proyecto_id.value),
        nombre: archivo.name, tamano: archivo.size,
      }),
    }); }).then(function (d) {
      estado = { archivo: archivo, token: d.token, trozo: d.trozo_bytes,
                 plan: planTrozos(archivo.size, d.trozo_bytes), recibidos: 0 };
    });
  }

  function ejecutar(arranque) {
    if (ocupado) return;
    ocupado = true;
    errorEl.hidden = true;
    reintentar.hidden = true;
    enviar.disabled = true;
    arranque().then(function () {
      progreso(estado.recibidos, estado.archivo.size);
      return subirPendientes();
    }).then(terminar).catch(function (e) {
      if (e.estado === 404 && estado && estado.recibidos >= estado.archivo.size) {
        // Ya estaba todo enviado y el servidor no conoce el token: la respuesta se perdió
        // y la subida se registró. Se enseña la lista, no un error.
        estado = null;
        form.reset();
        barra.hidden = true;
        texto.hidden = false;
        texto.textContent = "La subida ya estaba registrada";
        reintentar.hidden = true;
        actualizar();
        return;
      }
      if (e.estado === 404) estado = null; // el servidor ya no la tiene: se empieza de nuevo
      mostrarError(e.message);
      texto.hidden = true;
      // Solo se puede seguir si la subida está empezada y el fallo es de red o del servidor.
      reintentar.hidden = !estado || !!e.definitivo;
    }).then(function () {
      ocupado = false;
      enviar.disabled = false;
    });
  }

  form.addEventListener("submit", function (ev) {
    if (!form.elements.video.files.length) return;
    ev.preventDefault();
    ejecutar(empezar);
  });
  reintentar.addEventListener("click", function () {
    ejecutar(function () { return Promise.resolve(); });
  });
})();
