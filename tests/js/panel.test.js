// Pruebas de planTrozos (panel.js) con node, sin navegador.
"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const { planTrozos } = require(path.join(__dirname, "..", "..", "app", "static", "js", "panel.js"));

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
