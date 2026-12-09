// Pruebas de i18n.js (idioma, modo accesible, persistencia) con jsdom.
"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const RAIZ = path.join(__dirname, "..", "..", "app");
const CODIGO = fs.readFileSync(path.join(RAIZ, "static", "js", "i18n.js"), "utf8");
const BASE = `<!doctype html><html lang="es"><head><title>x</title></head><body>
<button id="btn-accesibilidad" aria-pressed="false"></button>
<select id="selector-idioma"><option value="es">Castellano</option><option value="gl">Galego</option><option value="en">English</option></select>
<p id="a" data-i18n="nav.explorar">Explorador</p>
<p id="b" data-i18n="res.ver_corte" data-i18n-args='{"t":"01:00"}'>Ver corte desde 01:00</p>
</body></html>`;

async function montar(almacen = {}) {
  const dom = new JSDOM(BASE, { runScripts: "outside-only", url: "http://localhost/" });
  Object.entries(almacen).forEach(([k, v]) => dom.window.localStorage.setItem(k, v));
  if (dom.window.document.readyState === "loading")
    await new Promise((r) => dom.window.document.addEventListener("DOMContentLoaded", r));
  dom.window.eval(CODIGO);
  return dom.window;
}

test("los tres diccionarios tienen las mismas claves y marcadores", async () => {
  const { DICCIONARIOS: d } = (await montar()).mdf;
  assert.deepEqual(Object.keys(d).sort(), ["en", "es", "gl"]);
  const marcas = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
  for (const l of ["gl", "en"]) {
    assert.deepEqual(Object.keys(d[l]).sort(), Object.keys(d.es).sort(), l);
    for (const k of Object.keys(d.es)) assert.equal(marcas(d[l][k]), marcas(d.es[k]), `${l}:${k}`);
  }
});

test("todas las claves usadas en las plantillas existen", async () => {
  const { DICCIONARIOS: d } = (await montar()).mdf;
  const dir = path.join(RAIZ, "templates");
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".html"))) {
    const txt = fs.readFileSync(path.join(dir, f), "utf8");
    const claves = [...txt.matchAll(/data-i18n(?:-pagina)?="([\w.]+)"/g)].map((m) => m[1]);
    for (const m of txt.matchAll(/data-i18n-attr="([^"]+)"/g))
      m[1].split(";").forEach((p) => p.includes(":") && claves.push(p.split(":")[1]));
    for (const c of claves) assert.ok(c in d.es, `${f}: ${c}`);
  }
});

test("cambiar de idioma traduce sin recargar y se guarda", async () => {
  const w = await montar();
  w.mdf.fijarIdioma("en");
  assert.equal(w.document.getElementById("a").textContent, "Explorer");
  assert.match(w.document.getElementById("b").textContent, /01:00/);
  assert.equal(w.document.documentElement.lang, "en");
  assert.equal(w.localStorage.getItem("mdf.idioma"), "en");
  w.mdf.fijarIdioma("es");
  assert.equal(w.document.getElementById("a").textContent, "Explorador");
});

test("el idioma guardado se aplica al cargar", async () => {
  const w = await montar({ "mdf.idioma": "gl" });
  assert.equal(w.document.documentElement.lang, "gl");
  assert.equal(w.mdf.t("res.ver_corte", { t: "01:00" }), w.mdf.DICCIONARIOS.gl["res.ver_corte"].replace("{t}", "01:00"));
  assert.equal(w.document.getElementById("b").textContent, w.mdf.t("res.ver_corte", { t: "01:00" }));
});

test("el modo accesible alterna la clase, aria-pressed y persiste; es independiente del idioma", async () => {
  const w = await montar();
  const html = w.document.documentElement;
  w.mdf.fijarAccesible(true);
  assert.ok(html.classList.contains("accesible"));
  assert.equal(w.document.getElementById("btn-accesibilidad").getAttribute("aria-pressed"), "true");
  assert.equal(w.localStorage.getItem("mdf.accesibilidad"), "1");
  w.mdf.fijarIdioma("en");
  assert.ok(html.classList.contains("accesible"));
  w.mdf.fijarAccesible(false);
  assert.ok(!html.classList.contains("accesible"));
  assert.equal(w.document.getElementById("a").textContent, "Explorer");
  assert.ok((await montar({ "mdf.accesibilidad": "1" })).document.documentElement.classList.contains("accesible"));
});
