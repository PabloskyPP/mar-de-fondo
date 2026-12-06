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
if (typeof module !== "undefined") module.exports = { planTrozos: planTrozos };

// Repinta la tabla de subidas cada 5 s sin recargar la página.
(function () {
  "use strict";
  if (typeof document === "undefined") return;
  var cuerpo = document.getElementById("tabla-subidas");
  var vacio = document.getElementById("sin-subidas");
  if (!cuerpo) return;

  function celda(texto) {
    var td = document.createElement("td");
    td.textContent = texto || "";
    return td;
  }

  function pintar(subidas) {
    cuerpo.textContent = "";
    subidas.forEach(function (s) {
      var tr = document.createElement("tr");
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
      tr.appendChild(tdAccion);
      cuerpo.appendChild(tr);
    });
    if (vacio) vacio.hidden = subidas.length > 0;
  }

  function actualizar() {
    fetch("/panel/api/subidas", { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw new Error("sin sesión");
        return r.json();
      })
      .then(pintar)
      .catch(function () { /* se reintenta en el siguiente ciclo */ });
  }

  setInterval(actualizar, 5000);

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

  // Respuesta JSON del servidor; si no lo es (p. ej. la sesión caducó), error claro.
  function leerJson(r) {
    return r.json().then(function (d) { return { r: r, d: d }; }, function () {
      var e = new Error("Se ha cerrado la sesión. Vuelve a entrar y repite la subida.");
      e.definitivo = true;
      throw e;
    });
  }

  function pedir(url, opciones) {
    return fetch(url, Object.assign({ credentials: "same-origin" }, opciones)).then(leerJson).then(function (x) {
      if (x.r.ok) return x.d;
      var e = new Error((x.d && x.d.error) || "Error del servidor");
      e.definitivo = x.r.status < 500; // un 4xx no mejora reintentando
      e.estado = x.r.status;
      throw e;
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
    return pedir("/panel/subidas/" + estado.token + "/terminar", { method: "POST" }).then(function () {
      estado = null;
      form.reset();
      barra.hidden = true;
      texto.textContent = "Subido. Se procesará solo; verás el avance en la lista.";
      reintentar.hidden = true;
      actualizar();
    });
  }

  function empezar() {
    var archivo = form.elements.video.files[0];
    return pedir("/panel/subidas/iniciar", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        persona: form.elements.persona.value, idioma: form.elements.idioma.value,
        nombre: archivo.name, tamano: archivo.size,
      }),
    }).then(function (d) {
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
      if (e.estado === 404 && estado) estado = null; // el servidor ya no la tiene: se empieza de nuevo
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
