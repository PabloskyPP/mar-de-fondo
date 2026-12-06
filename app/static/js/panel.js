// Repinta la tabla de subidas cada 5 s sin recargar la página.
(function () {
  "use strict";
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
})();
