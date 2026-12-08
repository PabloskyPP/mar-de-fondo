// Pruebas de planTrozos (panel.js) con node, sin navegador.
"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const { planTrozos, clasificarRespuesta } = require(path.join(__dirname, "..", "..", "app", "static", "js", "panel.js"));

test("un fichero vacío no tiene trozos", () => {
  assert.deepEqual(planTrozos(0, 10), []);
});

test("25 bytes en trozos de 10: tres trozos, el último más corto", () => {
  assert.deepEqual(planTrozos(25, 10), [
    { n: 0, inicio: 0, fin: 10 },
    { n: 1, inicio: 10, fin: 20 },
    { n: 2, inicio: 20, fin: 25 },
  ]);
});

test("tamaño múltiplo del trozo", () => {
  assert.deepEqual(planTrozos(20, 10).map((t) => t.fin), [10, 20]);
});

test("5xx, 408 y 429 se reintentan aunque el cuerpo sea HTML de Cloudflare", () => {
  [500, 502, 503, 504, 524, 408, 429].forEach((st) =>
    assert.equal(clasificarRespuesta(st, false, "http://x/panel/subidas/t/trozos/0").tipo, "reintentable"));
});

test("413 es definitivo con su mensaje", () => {
  const c = clasificarRespuesta(413, false, "http://x/panel/subidas/t/trozos/0");
  assert.equal(c.tipo, "definitivo");
  assert.equal(c.mensaje, "El servidor rechazó el trozo por tamaño; avisa al equipo técnico");
});

test("400 y 404 son definitivos; 200 es correcto", () => {
  assert.equal(clasificarRespuesta(400, false, "http://x/a").tipo, "definitivo");
  assert.equal(clasificarRespuesta(404, false, "http://x/a").tipo, "definitivo");
  assert.equal(clasificarRespuesta(200, false, "http://x/a").tipo, "ok");
});

test("la sesión caducada se reconoce por la redirección o por la URL final", () => {
  assert.equal(clasificarRespuesta(200, true, "http://x/panel/entrar").tipo, "sesion");
  assert.equal(clasificarRespuesta(200, false, "http://x/panel/entrar").tipo, "sesion");
  assert.match(clasificarRespuesta(200, true, "http://x/panel/entrar").mensaje, /sesión/);
  assert.notEqual(clasificarRespuesta(502, false, "http://x/panel/subidas/t/terminar").tipo, "sesion");
});
