/* Vista previa local de una miniatura antes de enviarla.
 *
 * La imagen se decodifica con createImageBitmap y se dibuja en un <canvas>: no se crea ninguna
 * URL ni se asigna nada a atributos src/href, así que el contenido del fichero nunca se
 * interpreta como HTML ni como URL. Solo se aceptan los tipos que admite el servidor.
 */
(function () {
  "use strict";
  var TIPOS = /^image\/(jpeg|png|webp)$/;
  var MAX_BYTES = 5 * 1024 * 1024;

  function valida(f) {
    if (!f) return null;
    if (!TIPOS.test(f.type)) return "La imagen debe ser JPEG, PNG o WebP";
    if (f.size > MAX_BYTES) return "La imagen pasa de 5 MB";
    return "";
  }

  function pintar(lienzo, f) {
    lienzo.hidden = true;
    if (!f || valida(f) || typeof window.createImageBitmap !== "function") return Promise.resolve(false);
    return window.createImageBitmap(f).then(function (bmp) {
      var ancho = Math.min(640, bmp.width);
      lienzo.width = ancho;
      lienzo.height = Math.max(1, Math.round(bmp.height * ancho / bmp.width));
      lienzo.getContext("2d").drawImage(bmp, 0, 0, lienzo.width, lienzo.height);
      if (bmp.close) bmp.close();
      lienzo.hidden = false;
      return true;
    }, function () { return false; });
  }

  function enlazar(entrada) {
    var lienzo = document.getElementById(entrada.getAttribute("data-previa"));
    if (!lienzo || !lienzo.getContext) return;
    entrada.addEventListener("change", function () {
      var f = entrada.files && entrada.files[0];
      var error = valida(f);
      entrada.setCustomValidity(error || "");
      pintar(lienzo, f);
    });
    if (entrada.form) entrada.form.addEventListener("reset", function () { lienzo.hidden = true; });
  }

  window.MiniaturaPrevia = { valida: valida };
  Array.prototype.forEach.call(document.querySelectorAll("input[type=file][data-previa]"), enlazar);
})();
