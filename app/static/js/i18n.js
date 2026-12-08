/* Mar de Fondo · idioma (es/gl/en) y modo accesible.
 *
 * Las plantillas llevan el texto en castellano (idioma por defecto) y marcan lo traducible:
 *   data-i18n="clave"                    sustituye el texto del elemento
 *   data-i18n-args='{"n": 3}'            valores para los {marcadores} de la traducción
 *   data-i18n-attr="placeholder:clave;aria-label:otra"   traduce atributos
 *   <title data-i18n-pagina="clave">     título de la página (se añade « · Mar de Fondo»)
 * Una clave "x.1" es la variante en singular de "x" cuando el argumento n vale 1.
 * Las preferencias se guardan en localStorage y se aplican sin recargar la página.
 * Sin dependencias.
 */
(function (global) {
  "use strict";

  var CLAVE_IDIOMA = "mdf.idioma";
  var CLAVE_ACCESIBLE = "mdf.accesibilidad";
  var IDIOMAS = ["es", "gl", "en"];
  var PREDETERMINADO = "es";

  var DICCIONARIOS = {
    es: {
      "ui.saltar": "Saltar al contenido",
      "ui.preferencias": "Preferencias de visualización",
      "ui.accesibilidad": "Accesibilidad",
      "ui.accesibilidad_titulo": "Activa o desactiva el modo accesible: texto más grande y colores de alto contraste",
      "ui.idioma": "Idioma",
      "ui.idioma_titulo": "Cambiar el idioma de la interfaz",
      "marca.aria": "Mar de Fondo, inicio",
      "marca.sub": "Archivo de memoria oral · aAntena",
      "nav.aria": "Principal",
      "nav.explorar": "Explorar",
      "nav.entrevistas": "Entrevistas",
      "nav.demo": "Búsqueda de demostración",
      "nav.panel": "Panel",
      "pie": "Prototipo de desarrollo. Los resultados son fragmentos próximos en significado a la consulta, no una respuesta verificada ni una garantía de pertinencia.",

      "tit.inicio": "Inicio",
      "tit.entrevistas": "Entrevistas",
      "tit.resultados": "Resultados",

      "inicio.sobretitulo": "Voces para escuchar el territorio",
      "inicio.h1": "Cada recuerdo abre otra historia.",
      "inicio.entradilla": "Explora entrevistas, encuentra relatos y escucha a las personas que los cuentan.",
      "buscar.label": "Buscar en el archivo",
      "buscar.placeholder": "Busca un tema, un lugar o una pregunta, en gallego o castellano",
      "inicio.nota_listo": "Escribe una pregunta o unas palabras, en gallego o castellano: se buscan fragmentos de entrevistas por su significado. La primera consulta tarda unos segundos. Mientras tanto, puedes ver",
      "inicio.nota_listo_enlace": "una búsqueda guardada de ejemplo",
      "inicio.nota_off": "El buscador en directo no está disponible ({motivo}). La caja abre una",
      "inicio.nota_off_enlace": "búsqueda guardada de demostración",
      "inicio.nota_off_fin": "({n} cortes de {m} entrevistas).",
      "inicio.temas": "¿Por dónde quieres empezar?",
      "inicio.voces": "Conoce las voces",
      "inicio.ver_todas": "Ver todas las entrevistas",

      "cat.h1": "Entrevistas",
      "cat.contador_filtrado": "{n} de {m} entrevistas",
      "cat.contador": "{m} entrevistas",
      "cat.filtrar_aria": "Filtrar entrevistas",
      "cat.persona": "Persona",
      "cat.tema": "Tema",
      "cat.lugar": "Lugar",
      "cat.todos": "Todos",
      "cat.filtrar": "Filtrar",
      "cat.quitar": "Quitar filtros",
      "cat.cortes": "{n} cortes en la búsqueda de demostración",
      "cat.cortes.1": "{n} corte en la búsqueda de demostración",
      "cat.sin_cortes": "Sin cortes en la búsqueda de demostración",
      "cat.sin_video": "Vídeo no disponible",
      "cat.abrir": "Abrir entrevista",
      "cat.vacio_titulo": "Ninguna entrevista coincide con estos filtros",
      "cat.vacio_texto": "Prueba con otro nombre o quita los filtros para ver las {m} entrevistas.",

      "err.pagina": "No existe esta página.",
      "err.entrevista": "No existe la entrevista «{id}».",
      "err.codigo": "Código {n}.",
      "err.ver_entrevistas": "Ver las entrevistas",
      "err.inicio": "Ir al inicio",

      "aviso.demo_aria": "Aviso de demostración",
      "aviso.demo_sello": "Demostración",
      "aviso.q_escrito": "Has escrito «{q}», pero el buscador en directo todavía no está conectado. Se muestra la búsqueda guardada",
      "aviso.se_muestra": "Se muestra la búsqueda guardada",
      "aviso.estos_son": "Estos resultados son de una búsqueda guardada",
      "aviso.sobre": "sobre «{c}»",
      "aviso.sin_consulta": "(el archivo exportado no registra el texto de la consulta)",
      "aviso.exportada": ", exportada el {f}",
      "aviso.cortes": "{n} cortes de {m} entrevistas.",
      "aviso.escribe": "Escribe una consulta para buscar en directo.",
      "aviso.no_disp": "El buscador en directo no está disponible: {motivo}.",
      "aviso.vivo_aria": "Búsqueda en directo",
      "aviso.vivo_terminos": ", con las palabras literales {t}",
      "aviso.vivo_solo_temas": ", solo en temas",
      "aviso.vivo_solo_historias": ", solo en historias",
      "aviso.vivo_a": "Son los fragmentos más próximos en significado; no hay umbral de similitud, así que",
      "aviso.vivo_b": "no garantizan que respondan a la pregunta",
      "aviso.vivo_c": ", y que no salga nada no demuestra que nadie hable del asunto.",

      "res.h1": "Resultados",
      "res.buscar": "Buscar",
      "res.opciones": "Opciones de búsqueda",
      "res.buscar_en": "Buscar en",
      "res.tipo_ambos": "Temas e historias",
      "res.tipo_temas": "Solo temas (segmentos continuos)",
      "res.tipo_historias": "Solo historias (pueden tener varios tramos)",
      "res.terminos": "Palabras que deben aparecer literalmente",
      "res.terminos_ph": "p. ej. carburo, Venezuela (separadas por comas)",
      "res.terminos_nota": "Las palabras literales filtran por texto exacto (sin distinguir mayúsculas ni acentos) en el título, el resumen y la transcripción. No sustituyen a la búsqueda por significado: la restringen.",
      "res.modelo": "La primera consulta en directo tarda unos segundos: se carga el modelo.",
      "res.datos_omitidos": "Se han omitido datos no válidos de la lista exportada:",
      "res.sin_video": "Faltan los vídeos de {n} entrevistas:",
      "res.sin_video.1": "Faltan los vídeos de {n} entrevista:",
      "res.sin_video_fin": "Sus cortes siguen listados, pero no se pueden reproducir y se omiten en «Reproducir fragmentos».",
      "res.como": "Cómo se ha construido esta lista",
      "res.como_a": "El índice devolvió {t} temas y {h} historias candidatos",
      "res.como_terminos": "que contienen las palabras indicadas",
      "res.como_b": "Se intercalan por posición (primero la historia) y se omite cada candidato cubierto en un 60 % o más por lo ya incluido de la misma entrevista. Se prefieren como mucho dos fragmentos por persona al principio; el resto no se descarta, pasa al final de la lista.",
      "res.omitidos": "Omitidos por solapamiento con lo ya incluido:",
      "res.cubierto": "{p} % ya cubierto",
      "res.contador": "{n} cortes de ejemplo en {m} entrevistas",
      "res.reproducir": "Reproducir fragmentos",
      "res.plan": "Reproduce {n} tramos ({d}), pasando de una entrevista a otra.",
      "res.plan.1": "Reproduce {n} tramo ({d}), pasando de una entrevista a otra.",
      "res.plan_repetido": "Se evitan {d} que se repetirían por cortes solapados de la misma entrevista.",
      "res.encadenan": "Ver cómo se encadenan",
      "res.tabla_caption": "Tramos de la reproducción encadenada",
      "res.th_orden": "Orden",
      "res.th_persona": "Persona",
      "res.th_intervalo": "Intervalo",
      "res.th_cortes": "Cortes que cubre",
      "res.sin_video_et": "sin vídeo",
      "res.cortes_omitidos": "Cortes omitidos por estar ya incluidos en otros: {l}.",
      "res.reproductor_aria": "Reproductor de fragmentos",
      "res.anterior": "Corte anterior",
      "res.siguiente": "Corte siguiente",
      "res.cerrar": "Cerrar reproductor",
      "res.abrir_corte": "Abrir esta entrevista en el corte",
      "res.corte_n": "Corte {n}",
      "res.parte": "Parte {p} de {t}",
      "res.revisar": "Revisar: {b}",
      "res.reproduciendo": "Reproduciendo",
      "res.texto_completo": "Ver el texto completo del corte",
      "res.ver_corte": "Ver corte desde {t}",
      "res.completa": "Entrevista completa",
      "res.vacio_titulo": "Ningún candidato cumple los filtros",
      "res.vacio_a": "No se ha recuperado ningún fragmento",
      "res.vacio_terminos": "que contenga {t}",
      "res.vacio_b": "Eso no demuestra que nadie hable del asunto: prueba con otras palabras o quita las palabras literales.",
      "res.sin_cortes_titulo": "No hay cortes cargados",
      "res.sin_cortes_a": "No se ha podido leer la búsqueda guardada. Comprueba",
      "res.sin_cortes_y": "y",
      "tipo.Historia": "Historia",
      "tipo.Tema": "Tema",

      "ent.migas_aria": "Migas de pan",
      "ent.volver_resultados": "‹ Volver a resultados",
      "ent.volver_catalogo": "‹ Volver al catálogo",
      "ent.volver_inicio": "‹ Volver al inicio",
      "ent.duracion": "Duración {d}",
      "ent.video_aria": "Vídeo de la entrevista",
      "ent.modo_corte": "Corte",
      "ent.modo_completa": "Entrevista completa",
      "ent.modo_corte_texto": "«{t}», de {a} a {b}. La reproducción se detiene al final del corte.",
      "ent.modo_desde": "Desde {a}, sin límite de final.",
      "ent.modo_sin_limite": "Sin límite de final.",
      "ent.btn_completa": "Seguir viendo la entrevista completa",
      "ent.btn_repetir": "Repetir el corte",
      "ent.btn_volver": "Volver al corte",
      "ent.sin_video_h": "Vídeo no disponible",
      "ent.sin_video_a": "No se encuentra el archivo «{f}» ({m}).",
      "ent.sin_video_b": "Colócalo en la carpeta que indica",
      "ent.sin_video_c": "y recarga la página. Mientras tanto puedes leer los capítulos y la transcripción.",
      "ent.indice_catalogo": "En esta entrevista",
      "ent.indice_busqueda": "Cortes de la búsqueda",
      "ent.poco_fiable": "Transcripción poco fiable",
      "ent.nota_sin_capitulos": "Esta entrevista aún no tiene capítulos propios. Se listan solo los cortes que aparecen en la búsqueda guardada; pulsar uno reproduce ese corte.",
      "ent.nota_nada": "Esta entrevista no tiene capítulos ni cortes en la búsqueda guardada.",
      "ent.cortes_busqueda": "Cortes de esta búsqueda",
      "ent.nota_pulsar": "Pulsar un corte lo reproduce hasta su final; pulsar un capítulo salta a su inicio y sigue sin límite.",
      "ent.transcripcion": "Transcripción",
      "ent.nota_transc_busqueda": "Todavía no hay transcripción completa cargada. Se muestra el texto de los cortes de la búsqueda guardada: no es la entrevista entera.",
      "ent.nota_dudosos": "Los tramos marcados como «transcripción poco fiable» están tal como la entregó el modelo y conviene revisarlos con el audio.",
      "ent.ir_a": "Ir a {t}",
      "ent.pausa": "{s} s de silencio antes",
      "ent.sin_transcripcion": "No hay transcripción disponible para esta entrevista.",
      "ent.contexto": "Contexto y uso",
      "ent.persona": "Persona",
      "ent.identificador": "Identificador",
      "ent.coleccion": "Colección",
      "ent.creditos": "Créditos, fecha y condiciones de uso",
      "ent.creditos_valor": "Pendientes de incorporar a los datos del portal.",
      "ent.procedencia": "Procedencia de los datos",
      "ent.sin_procedencia": "Los archivos cargados no traen datos de procedencia para esta entrevista.",
      "ent.p_transcripcion": "Transcripción",
      "ent.p_archivo": "archivo",
      "ent.p_id": ", identificador",
      "ent.p_idioma": "Idioma detectado",
      "ent.p_prob": "(probabilidad {p} %)",
      "ent.p_duracion": "Duración del audio transcrito",
      "ent.p_origen": "Transcripción de origen",
      "ent.p_generado": "Capítulos generados con",
      "ent.p_modelo": "modelo",
      "ent.p_procesador": ", procesador",
      "ent.p_prompt": ", prompt",
      "ent.p_el": ", el {f}",
      "ent.p_capitulos": "Capítulos",
      "ent.p_n_capitulos": "{n} capítulos",
      "ent.p_n_capitulos.1": "{n} capítulo",
      "ent.p_origen_temas": ", origen",
      "ent.p_idioma_temas": ", idioma",
      "ent.nota_sin_modelo": "Los archivos cargados no indican el modelo, la versión del procesador ni la fecha de generación de capítulos y transcripción.",
      "ent.notas_transc": "Notas sobre la transcripción",

      "js.error_video": "No se puede reproducir el vídeo{codigo}. Puede que el servidor no lo encuentre o que el navegador no admita el formato.",
      "js.codigo": " (código {c})",
      "js.corte": "Corte",
      "js.corte_terminado": "Corte terminado",
      "js.completa": "Entrevista completa",
      "js.corte_texto": "«{t}», de {a} a {b}. La reproducción se detiene al final del corte.",
      "js.fin_texto": "El corte ha terminado en {b}. Puedes seguir con la entrevista completa o repetir el corte.",
      "js.completa_corte": "Sin límite de final. El corte «{t}» era de {a} a {b}.",
      "js.sin_limite": "Sin límite de final.",
      "js.aviso_duracion": "Atención: el vídeo dura {v} y la transcripción corresponde a un audio de {t}. Si no son el mismo material, los capítulos y la transcripción pueden no caer en el instante correcto.",
      "js.une": " · une {n} cortes solapados",
      "js.fuera_rango": "El corte empieza después del final del vídeo; se ha ido al último instante disponible.",
      "js.sin_rangos": "Este navegador no ha podido saltar a ese segundo. El servidor de vídeo debe admitir peticiones por rangos.",
      "js.auto_bloqueado": "El navegador ha bloqueado el inicio automático. Pulsa reproducir para empezar.",
      "js.salio_corte": "Has salido del corte: ahora se reproduce la entrevista completa.",
      "js.tramo": "Tramo {i} de {n}",
      "js.fin_recopilacion": "Fin de la recopilación",
      "js.todo_reproducido": "Se han reproducido todos los tramos. Pulsa «Reproducir fragmentos» para empezar de nuevo.",
      "js.sin_anterior": "No hay un corte anterior con vídeo.",
      "js.omitidos": "Se omiten tramos sin vídeo disponible ({l}).",
      "js.sin_salto": "Este navegador no ha podido saltar a {t}. El servidor de vídeo debe admitir peticiones por rangos.",
      "js.bloqueada": "El navegador ha bloqueado la reproducción. Pulsa reproducir en el vídeo.",
      "js.no_carga": "No se pudo cargar el vídeo de {p}. Se pasa al siguiente corte.",
      "js.salio_tramo": "Has salido del tramo: la reproducción sigue sin límite. Usa «Corte siguiente» para volver a la recopilación."
    },

    gl: {
      "ui.saltar": "Saltar ao contido",
      "ui.preferencias": "Preferencias de visualización",
      "ui.accesibilidad": "Accesibilidade",
      "ui.accesibilidad_titulo": "Activa ou desactiva o modo accesible: texto máis grande e cores de alto contraste",
      "ui.idioma": "Idioma",
      "ui.idioma_titulo": "Cambiar o idioma da interface",
      "marca.aria": "Mar de Fondo, inicio",
      "marca.sub": "Arquivo de memoria oral · aAntena",
      "nav.aria": "Principal",
      "nav.explorar": "Explorar",
      "nav.entrevistas": "Entrevistas",
      "nav.demo": "Busca de demostración",
      "nav.panel": "Panel",
      "pie": "Prototipo de desenvolvemento. Os resultados son fragmentos próximos en significado á consulta, non unha resposta verificada nin unha garantía de pertinencia.",

      "tit.inicio": "Inicio",
      "tit.entrevistas": "Entrevistas",
      "tit.resultados": "Resultados",

      "inicio.sobretitulo": "Voces para escoitar o territorio",
      "inicio.h1": "Cada recordo abre outra historia.",
      "inicio.entradilla": "Explora entrevistas, atopa relatos e escoita as persoas que os contan.",
      "buscar.label": "Buscar no arquivo",
      "buscar.placeholder": "Busca un tema, un lugar ou unha pregunta, en galego ou castelán",
      "inicio.nota_listo": "Escribe unha pregunta ou unhas palabras, en galego ou castelán: búscanse fragmentos de entrevistas polo seu significado. A primeira consulta tarda uns segundos. Mentres tanto, podes ver",
      "inicio.nota_listo_enlace": "unha busca gardada de exemplo",
      "inicio.nota_off": "O buscador en directo non está dispoñible ({motivo}). A caixa abre unha",
      "inicio.nota_off_enlace": "busca gardada de demostración",
      "inicio.nota_off_fin": "({n} cortes de {m} entrevistas).",
      "inicio.temas": "Por onde queres comezar?",
      "inicio.voces": "Coñece as voces",
      "inicio.ver_todas": "Ver todas as entrevistas",

      "cat.h1": "Entrevistas",
      "cat.contador_filtrado": "{n} de {m} entrevistas",
      "cat.contador": "{m} entrevistas",
      "cat.filtrar_aria": "Filtrar entrevistas",
      "cat.persona": "Persoa",
      "cat.tema": "Tema",
      "cat.lugar": "Lugar",
      "cat.todos": "Todos",
      "cat.filtrar": "Filtrar",
      "cat.quitar": "Quitar filtros",
      "cat.cortes": "{n} cortes na busca de demostración",
      "cat.cortes.1": "{n} corte na busca de demostración",
      "cat.sin_cortes": "Sen cortes na busca de demostración",
      "cat.sin_video": "Vídeo non dispoñible",
      "cat.abrir": "Abrir entrevista",
      "cat.vacio_titulo": "Ningunha entrevista coincide con estes filtros",
      "cat.vacio_texto": "Proba con outro nome ou quita os filtros para ver as {m} entrevistas.",

      "err.pagina": "Non existe esta páxina.",
      "err.entrevista": "Non existe a entrevista «{id}».",
      "err.codigo": "Código {n}.",
      "err.ver_entrevistas": "Ver as entrevistas",
      "err.inicio": "Ir ao inicio",

      "aviso.demo_aria": "Aviso de demostración",
      "aviso.demo_sello": "Demostración",
      "aviso.q_escrito": "Escribiches «{q}», pero o buscador en directo aínda non está conectado. Móstrase a busca gardada",
      "aviso.se_muestra": "Móstrase a busca gardada",
      "aviso.estos_son": "Estes resultados son dunha busca gardada",
      "aviso.sobre": "sobre «{c}»",
      "aviso.sin_consulta": "(o arquivo exportado non rexistra o texto da consulta)",
      "aviso.exportada": ", exportada o {f}",
      "aviso.cortes": "{n} cortes de {m} entrevistas.",
      "aviso.escribe": "Escribe unha consulta para buscar en directo.",
      "aviso.no_disp": "O buscador en directo non está dispoñible: {motivo}.",
      "aviso.vivo_aria": "Busca en directo",
      "aviso.vivo_terminos": ", coas palabras literais {t}",
      "aviso.vivo_solo_temas": ", só en temas",
      "aviso.vivo_solo_historias": ", só en historias",
      "aviso.vivo_a": "Son os fragmentos máis próximos en significado; non hai límite de similitude, así que",
      "aviso.vivo_b": "non garanten que respondan á pregunta",
      "aviso.vivo_c": ", e que non saia nada non demostra que ninguén fale do asunto.",

      "res.h1": "Resultados",
      "res.buscar": "Buscar",
      "res.opciones": "Opcións de busca",
      "res.buscar_en": "Buscar en",
      "res.tipo_ambos": "Temas e historias",
      "res.tipo_temas": "Só temas (segmentos continuos)",
      "res.tipo_historias": "Só historias (poden ter varios tramos)",
      "res.terminos": "Palabras que deben aparecer literalmente",
      "res.terminos_ph": "p. ex. carburo, Venezuela (separadas por comas)",
      "res.terminos_nota": "As palabras literais filtran por texto exacto (sen distinguir maiúsculas nin acentos) no título, o resumo e a transcrición. Non substitúen a busca por significado: restrínxena.",
      "res.modelo": "A primeira consulta en directo tarda uns segundos: cárgase o modelo.",
      "res.datos_omitidos": "Omitíronse datos non válidos da lista exportada:",
      "res.sin_video": "Faltan os vídeos de {n} entrevistas:",
      "res.sin_video.1": "Faltan os vídeos de {n} entrevista:",
      "res.sin_video_fin": "Os seus cortes seguen listados, pero non se poden reproducir e omítense en «Reproducir fragmentos».",
      "res.como": "Como se construíu esta lista",
      "res.como_a": "O índice devolveu {t} temas e {h} historias candidatos",
      "res.como_terminos": "que conteñen as palabras indicadas",
      "res.como_b": "Intercálanse por posición (primeiro a historia) e omítese cada candidato cuberto nun 60 % ou máis polo xa incluído da mesma entrevista. Prefírense como moito dous fragmentos por persoa ao principio; o resto non se descarta, pasa ao final da lista.",
      "res.omitidos": "Omitidos por solapamento co xa incluído:",
      "res.cubierto": "{p} % xa cuberto",
      "res.contador": "{n} cortes de exemplo en {m} entrevistas",
      "res.reproducir": "Reproducir fragmentos",
      "res.plan": "Reproduce {n} tramos ({d}), pasando dunha entrevista a outra.",
      "res.plan.1": "Reproduce {n} tramo ({d}), pasando dunha entrevista a outra.",
      "res.plan_repetido": "Evítanse {d} que se repetirían por cortes solapados da mesma entrevista.",
      "res.encadenan": "Ver como se encadean",
      "res.tabla_caption": "Tramos da reprodución encadeada",
      "res.th_orden": "Orde",
      "res.th_persona": "Persoa",
      "res.th_intervalo": "Intervalo",
      "res.th_cortes": "Cortes que cobre",
      "res.sin_video_et": "sen vídeo",
      "res.cortes_omitidos": "Cortes omitidos por estar xa incluídos noutros: {l}.",
      "res.reproductor_aria": "Reprodutor de fragmentos",
      "res.anterior": "Corte anterior",
      "res.siguiente": "Corte seguinte",
      "res.cerrar": "Pechar reprodutor",
      "res.abrir_corte": "Abrir esta entrevista no corte",
      "res.corte_n": "Corte {n}",
      "res.parte": "Parte {p} de {t}",
      "res.revisar": "Revisar: {b}",
      "res.reproduciendo": "Reproducindo",
      "res.texto_completo": "Ver o texto completo do corte",
      "res.ver_corte": "Ver corte desde {t}",
      "res.completa": "Entrevista completa",
      "res.vacio_titulo": "Ningún candidato cumpre os filtros",
      "res.vacio_a": "Non se recuperou ningún fragmento",
      "res.vacio_terminos": "que conteña {t}",
      "res.vacio_b": "Iso non demostra que ninguén fale do asunto: proba con outras palabras ou quita as palabras literais.",
      "res.sin_cortes_titulo": "Non hai cortes cargados",
      "res.sin_cortes_a": "Non se puido ler a busca gardada. Comproba",
      "res.sin_cortes_y": "e",
      "tipo.Historia": "Historia",
      "tipo.Tema": "Tema",

      "ent.migas_aria": "Rastro de navegación",
      "ent.volver_resultados": "‹ Volver aos resultados",
      "ent.volver_catalogo": "‹ Volver ao catálogo",
      "ent.volver_inicio": "‹ Volver ao inicio",
      "ent.duracion": "Duración {d}",
      "ent.video_aria": "Vídeo da entrevista",
      "ent.modo_corte": "Corte",
      "ent.modo_completa": "Entrevista completa",
      "ent.modo_corte_texto": "«{t}», de {a} a {b}. A reprodución detense ao final do corte.",
      "ent.modo_desde": "Desde {a}, sen límite de final.",
      "ent.modo_sin_limite": "Sen límite de final.",
      "ent.btn_completa": "Seguir vendo a entrevista completa",
      "ent.btn_repetir": "Repetir o corte",
      "ent.btn_volver": "Volver ao corte",
      "ent.sin_video_h": "Vídeo non dispoñible",
      "ent.sin_video_a": "Non se atopa o arquivo «{f}» ({m}).",
      "ent.sin_video_b": "Colócao no cartafol que indica",
      "ent.sin_video_c": "e recarga a páxina. Mentres tanto podes ler os capítulos e a transcrición.",
      "ent.indice_catalogo": "Nesta entrevista",
      "ent.indice_busqueda": "Cortes da busca",
      "ent.poco_fiable": "Transcrición pouco fiable",
      "ent.nota_sin_capitulos": "Esta entrevista aínda non ten capítulos propios. Lístanse só os cortes que aparecen na busca gardada; premer un reproduce ese corte.",
      "ent.nota_nada": "Esta entrevista non ten capítulos nin cortes na busca gardada.",
      "ent.cortes_busqueda": "Cortes desta busca",
      "ent.nota_pulsar": "Premer un corte reprodúceo ata o seu final; premer un capítulo salta ao seu inicio e segue sen límite.",
      "ent.transcripcion": "Transcrición",
      "ent.nota_transc_busqueda": "Aínda non hai transcrición completa cargada. Móstrase o texto dos cortes da busca gardada: non é a entrevista enteira.",
      "ent.nota_dudosos": "Os tramos marcados como «transcrición pouco fiable» están tal como os entregou o modelo e convén revisalos co audio.",
      "ent.ir_a": "Ir a {t}",
      "ent.pausa": "{s} s de silencio antes",
      "ent.sin_transcripcion": "Non hai transcrición dispoñible para esta entrevista.",
      "ent.contexto": "Contexto e uso",
      "ent.persona": "Persoa",
      "ent.identificador": "Identificador",
      "ent.coleccion": "Colección",
      "ent.creditos": "Créditos, data e condicións de uso",
      "ent.creditos_valor": "Pendentes de incorporar aos datos do portal.",
      "ent.procedencia": "Procedencia dos datos",
      "ent.sin_procedencia": "Os arquivos cargados non traen datos de procedencia para esta entrevista.",
      "ent.p_transcripcion": "Transcrición",
      "ent.p_archivo": "arquivo",
      "ent.p_id": ", identificador",
      "ent.p_idioma": "Idioma detectado",
      "ent.p_prob": "(probabilidade {p} %)",
      "ent.p_duracion": "Duración do audio transcrito",
      "ent.p_origen": "Transcrición de orixe",
      "ent.p_generado": "Capítulos xerados con",
      "ent.p_modelo": "modelo",
      "ent.p_procesador": ", procesador",
      "ent.p_prompt": ", prompt",
      "ent.p_el": ", o {f}",
      "ent.p_capitulos": "Capítulos",
      "ent.p_n_capitulos": "{n} capítulos",
      "ent.p_n_capitulos.1": "{n} capítulo",
      "ent.p_origen_temas": ", orixe",
      "ent.p_idioma_temas": ", idioma",
      "ent.nota_sin_modelo": "Os arquivos cargados non indican o modelo, a versión do procesador nin a data de xeración de capítulos e transcrición.",
      "ent.notas_transc": "Notas sobre a transcrición",

      "js.error_video": "Non se pode reproducir o vídeo{codigo}. Pode que o servidor non o atope ou que o navegador non admita o formato.",
      "js.codigo": " (código {c})",
      "js.corte": "Corte",
      "js.corte_terminado": "Corte terminado",
      "js.completa": "Entrevista completa",
      "js.corte_texto": "«{t}», de {a} a {b}. A reprodución detense ao final do corte.",
      "js.fin_texto": "O corte terminou en {b}. Podes seguir coa entrevista completa ou repetir o corte.",
      "js.completa_corte": "Sen límite de final. O corte «{t}» era de {a} a {b}.",
      "js.sin_limite": "Sen límite de final.",
      "js.aviso_duracion": "Atención: o vídeo dura {v} e a transcrición corresponde a un audio de {t}. Se non son o mesmo material, os capítulos e a transcrición poden non caer no instante correcto.",
      "js.une": " · une {n} cortes solapados",
      "js.fuera_rango": "O corte comeza despois do final do vídeo; foise ao último instante dispoñible.",
      "js.sin_rangos": "Este navegador non puido saltar a ese segundo. O servidor de vídeo debe admitir peticións por rangos.",
      "js.auto_bloqueado": "O navegador bloqueou o inicio automático. Preme reproducir para comezar.",
      "js.salio_corte": "Saíches do corte: agora reprodúcese a entrevista completa.",
      "js.tramo": "Tramo {i} de {n}",
      "js.fin_recopilacion": "Fin da recompilación",
      "js.todo_reproducido": "Reproducíronse todos os tramos. Preme «Reproducir fragmentos» para comezar de novo.",
      "js.sin_anterior": "Non hai un corte anterior con vídeo.",
      "js.omitidos": "Omítense tramos sen vídeo dispoñible ({l}).",
      "js.sin_salto": "Este navegador non puido saltar a {t}. O servidor de vídeo debe admitir peticións por rangos.",
      "js.bloqueada": "O navegador bloqueou a reprodución. Preme reproducir no vídeo.",
      "js.no_carga": "Non se puido cargar o vídeo de {p}. Pásase ao seguinte corte.",
      "js.salio_tramo": "Saíches do tramo: a reprodución segue sen límite. Usa «Corte seguinte» para volver á recompilación."
    },

    en: {
      "ui.saltar": "Skip to content",
      "ui.preferencias": "Display preferences",
      "ui.accesibilidad": "Accessibility",
      "ui.accesibilidad_titulo": "Turn accessible mode on or off: larger text and high-contrast colours",
      "ui.idioma": "Language",
      "ui.idioma_titulo": "Change the interface language",
      "marca.aria": "Mar de Fondo, home",
      "marca.sub": "Oral memory archive · aAntena",
      "nav.aria": "Main",
      "nav.explorar": "Explore",
      "nav.entrevistas": "Interviews",
      "nav.demo": "Demo search",
      "nav.panel": "Panel",
      "pie": "Development prototype. Results are fragments close in meaning to the query, not a verified answer or a guarantee of relevance.",

      "tit.inicio": "Home",
      "tit.entrevistas": "Interviews",
      "tit.resultados": "Results",

      "inicio.sobretitulo": "Voices to listen to the territory",
      "inicio.h1": "Every memory opens another story.",
      "inicio.entradilla": "Explore interviews, find stories and listen to the people who tell them.",
      "buscar.label": "Search the archive",
      "buscar.placeholder": "Look for a topic, a place or a question, in Galician or Spanish",
      "inicio.nota_listo": "Type a question or a few words, in Galician or Spanish: interview fragments are searched by meaning. The first query takes a few seconds. In the meantime, you can see",
      "inicio.nota_listo_enlace": "a saved example search",
      "inicio.nota_off": "Live search is not available ({motivo}). The box opens a",
      "inicio.nota_off_enlace": "saved demo search",
      "inicio.nota_off_fin": "({n} clips from {m} interviews).",
      "inicio.temas": "Where would you like to start?",
      "inicio.voces": "Meet the voices",
      "inicio.ver_todas": "See all interviews",

      "cat.h1": "Interviews",
      "cat.contador_filtrado": "{n} of {m} interviews",
      "cat.contador": "{m} interviews",
      "cat.filtrar_aria": "Filter interviews",
      "cat.persona": "Person",
      "cat.tema": "Topic",
      "cat.lugar": "Place",
      "cat.todos": "All",
      "cat.filtrar": "Filter",
      "cat.quitar": "Clear filters",
      "cat.cortes": "{n} clips in the demo search",
      "cat.cortes.1": "{n} clip in the demo search",
      "cat.sin_cortes": "No clips in the demo search",
      "cat.sin_video": "Video not available",
      "cat.abrir": "Open interview",
      "cat.vacio_titulo": "No interview matches these filters",
      "cat.vacio_texto": "Try another name or clear the filters to see all {m} interviews.",

      "err.pagina": "This page does not exist.",
      "err.entrevista": "The interview «{id}» does not exist.",
      "err.codigo": "Code {n}.",
      "err.ver_entrevistas": "See the interviews",
      "err.inicio": "Go to the home page",

      "aviso.demo_aria": "Demo notice",
      "aviso.demo_sello": "Demo",
      "aviso.q_escrito": "You typed «{q}», but live search is not connected yet. Showing the saved search",
      "aviso.se_muestra": "Showing the saved search",
      "aviso.estos_son": "These results come from a saved search",
      "aviso.sobre": "about «{c}»",
      "aviso.sin_consulta": "(the exported file does not record the query text)",
      "aviso.exportada": ", exported on {f}",
      "aviso.cortes": "{n} clips from {m} interviews.",
      "aviso.escribe": "Type a query to search live.",
      "aviso.no_disp": "Live search is not available: {motivo}.",
      "aviso.vivo_aria": "Live search",
      "aviso.vivo_terminos": ", with the literal words {t}",
      "aviso.vivo_solo_temas": ", only in topics",
      "aviso.vivo_solo_historias": ", only in stories",
      "aviso.vivo_a": "These are the fragments closest in meaning; there is no similarity threshold, so",
      "aviso.vivo_b": "they do not guarantee that they answer the question",
      "aviso.vivo_c": ", and getting no results does not prove that nobody talks about the subject.",

      "res.h1": "Results",
      "res.buscar": "Search",
      "res.opciones": "Search options",
      "res.buscar_en": "Search in",
      "res.tipo_ambos": "Topics and stories",
      "res.tipo_temas": "Topics only (continuous segments)",
      "res.tipo_historias": "Stories only (may have several parts)",
      "res.terminos": "Words that must appear literally",
      "res.terminos_ph": "e.g. carbide, Venezuela (separated by commas)",
      "res.terminos_nota": "Literal words filter by exact text (ignoring case and accents) in the title, summary and transcript. They do not replace search by meaning: they narrow it down.",
      "res.modelo": "The first live query takes a few seconds: the model is loading.",
      "res.datos_omitidos": "Invalid data was omitted from the exported list:",
      "res.sin_video": "The videos for {n} interviews are missing:",
      "res.sin_video.1": "The video for {n} interview is missing:",
      "res.sin_video_fin": "Their clips are still listed, but they cannot be played and are skipped in “Play fragments”.",
      "res.como": "How this list was built",
      "res.como_a": "The index returned {t} topics and {h} stories as candidates",
      "res.como_terminos": "containing the given words",
      "res.como_b": "They are interleaved by position (story first) and any candidate that is 60 % or more covered by what is already included from the same interview is skipped. At most two fragments per person are preferred at first; the rest is not discarded, it goes to the end of the list.",
      "res.omitidos": "Skipped for overlapping with what is already included:",
      "res.cubierto": "{p} % already covered",
      "res.contador": "{n} sample clips from {m} interviews",
      "res.reproducir": "Play fragments",
      "res.plan": "Plays {n} segments ({d}), moving from one interview to another.",
      "res.plan.1": "Plays {n} segment ({d}), moving from one interview to another.",
      "res.plan_repetido": "{d} that would repeat because of overlapping clips from the same interview are avoided.",
      "res.encadenan": "See how they are chained",
      "res.tabla_caption": "Segments of the chained playback",
      "res.th_orden": "Order",
      "res.th_persona": "Person",
      "res.th_intervalo": "Interval",
      "res.th_cortes": "Clips covered",
      "res.sin_video_et": "no video",
      "res.cortes_omitidos": "Clips skipped because they are already included in others: {l}.",
      "res.reproductor_aria": "Fragment player",
      "res.anterior": "Previous clip",
      "res.siguiente": "Next clip",
      "res.cerrar": "Close player",
      "res.abrir_corte": "Open this interview at the clip",
      "res.corte_n": "Clip {n}",
      "res.parte": "Part {p} of {t}",
      "res.revisar": "Review: {b}",
      "res.reproduciendo": "Playing",
      "res.texto_completo": "See the full text of the clip",
      "res.ver_corte": "Watch clip from {t}",
      "res.completa": "Full interview",
      "res.vacio_titulo": "No candidate meets the filters",
      "res.vacio_a": "No fragment was retrieved",
      "res.vacio_terminos": "containing {t}",
      "res.vacio_b": "That does not prove that nobody talks about the subject: try other words or remove the literal words.",
      "res.sin_cortes_titulo": "No clips loaded",
      "res.sin_cortes_a": "The saved search could not be read. Check",
      "res.sin_cortes_y": "and",
      "tipo.Historia": "Story",
      "tipo.Tema": "Topic",

      "ent.migas_aria": "Breadcrumb",
      "ent.volver_resultados": "‹ Back to results",
      "ent.volver_catalogo": "‹ Back to the catalogue",
      "ent.volver_inicio": "‹ Back to home",
      "ent.duracion": "Duration {d}",
      "ent.video_aria": "Interview video",
      "ent.modo_corte": "Clip",
      "ent.modo_completa": "Full interview",
      "ent.modo_corte_texto": "«{t}», from {a} to {b}. Playback stops at the end of the clip.",
      "ent.modo_desde": "From {a}, with no end limit.",
      "ent.modo_sin_limite": "No end limit.",
      "ent.btn_completa": "Keep watching the full interview",
      "ent.btn_repetir": "Repeat the clip",
      "ent.btn_volver": "Back to the clip",
      "ent.sin_video_h": "Video not available",
      "ent.sin_video_a": "The file «{f}» was not found ({m}).",
      "ent.sin_video_b": "Place it in the folder given by",
      "ent.sin_video_c": "and reload the page. Meanwhile you can read the chapters and the transcript.",
      "ent.indice_catalogo": "In this interview",
      "ent.indice_busqueda": "Clips from the search",
      "ent.poco_fiable": "Unreliable transcription",
      "ent.nota_sin_capitulos": "This interview has no chapters of its own yet. Only the clips that appear in the saved search are listed; selecting one plays that clip.",
      "ent.nota_nada": "This interview has no chapters or clips in the saved search.",
      "ent.cortes_busqueda": "Clips from this search",
      "ent.nota_pulsar": "Selecting a clip plays it to its end; selecting a chapter jumps to its start and continues with no limit.",
      "ent.transcripcion": "Transcript",
      "ent.nota_transc_busqueda": "No full transcript is loaded yet. The text of the clips from the saved search is shown: it is not the whole interview.",
      "ent.nota_dudosos": "Segments marked “unreliable transcription” are exactly as delivered by the model and should be checked against the audio.",
      "ent.ir_a": "Go to {t}",
      "ent.pausa": "{s} s of silence before",
      "ent.sin_transcripcion": "No transcript is available for this interview.",
      "ent.contexto": "Context and use",
      "ent.persona": "Person",
      "ent.identificador": "Identifier",
      "ent.coleccion": "Collection",
      "ent.creditos": "Credits, date and terms of use",
      "ent.creditos_valor": "Still to be added to the portal data.",
      "ent.procedencia": "Data provenance",
      "ent.sin_procedencia": "The loaded files contain no provenance data for this interview.",
      "ent.p_transcripcion": "Transcript",
      "ent.p_archivo": "file",
      "ent.p_id": ", identifier",
      "ent.p_idioma": "Detected language",
      "ent.p_prob": "(probability {p} %)",
      "ent.p_duracion": "Duration of the transcribed audio",
      "ent.p_origen": "Source transcript",
      "ent.p_generado": "Chapters generated with",
      "ent.p_modelo": "model",
      "ent.p_procesador": ", processor",
      "ent.p_prompt": ", prompt",
      "ent.p_el": ", on {f}",
      "ent.p_capitulos": "Chapters",
      "ent.p_n_capitulos": "{n} chapters",
      "ent.p_n_capitulos.1": "{n} chapter",
      "ent.p_origen_temas": ", source",
      "ent.p_idioma_temas": ", language",
      "ent.nota_sin_modelo": "The loaded files do not state the model, the processor version or the generation date of chapters and transcript.",
      "ent.notas_transc": "Notes on the transcript",

      "js.error_video": "The video cannot be played{codigo}. The server may not find it or the browser may not support the format.",
      "js.codigo": " (code {c})",
      "js.corte": "Clip",
      "js.corte_terminado": "Clip finished",
      "js.completa": "Full interview",
      "js.corte_texto": "«{t}», from {a} to {b}. Playback stops at the end of the clip.",
      "js.fin_texto": "The clip ended at {b}. You can continue with the full interview or repeat the clip.",
      "js.completa_corte": "No end limit. The clip «{t}» ran from {a} to {b}.",
      "js.sin_limite": "No end limit.",
      "js.aviso_duracion": "Warning: the video lasts {v} and the transcript corresponds to {t} of audio. If they are not the same material, the chapters and transcript may not fall at the right moment.",
      "js.une": " · merges {n} overlapping clips",
      "js.fuera_rango": "The clip starts after the end of the video; it went to the last available moment.",
      "js.sin_rangos": "This browser could not jump to that second. The video server must support range requests.",
      "js.auto_bloqueado": "The browser blocked autoplay. Press play to start.",
      "js.salio_corte": "You left the clip: the full interview is now playing.",
      "js.tramo": "Segment {i} of {n}",
      "js.fin_recopilacion": "End of the compilation",
      "js.todo_reproducido": "All segments have been played. Press “Play fragments” to start again.",
      "js.sin_anterior": "There is no previous clip with video.",
      "js.omitidos": "Segments without an available video are skipped ({l}).",
      "js.sin_salto": "This browser could not jump to {t}. The video server must support range requests.",
      "js.bloqueada": "The browser blocked playback. Press play on the video.",
      "js.no_carga": "The video of {p} could not be loaded. Moving on to the next clip.",
      "js.salio_tramo": "You left the segment: playback continues with no limit. Use “Next clip” to return to the compilation."
    }
  };

  var estado = { idioma: PREDETERMINADO, accesible: false };

  function leer(clave) {
    try { return global.localStorage.getItem(clave); } catch (e) { return null; }
  }
  function guardar(clave, valor) {
    try { global.localStorage.setItem(clave, valor); } catch (e) { /* sin almacenamiento */ }
  }

  function interpolar(plantilla, params) {
    return plantilla.replace(/\{(\w+)\}/g, function (m, k) {
      return params && Object.prototype.hasOwnProperty.call(params, k) ? String(params[k]) : m;
    });
  }

  /** Traducción de `clave` en el idioma actual; null si la clave no existe en ninguno. */
  function t(clave, params) {
    var d = DICCIONARIOS[estado.idioma];
    var plantilla;
    if (params && params.n === 1 && d[clave + ".1"] !== undefined) plantilla = d[clave + ".1"];
    else plantilla = d[clave];
    if (plantilla === undefined) {
      var es = DICCIONARIOS[PREDETERMINADO];
      plantilla = params && params.n === 1 && es[clave + ".1"] !== undefined ? es[clave + ".1"] : es[clave];
    }
    return plantilla === undefined ? null : interpolar(plantilla, params);
  }

  function argumentos(el) {
    var bruto = el.getAttribute("data-i18n-args");
    if (!bruto) return null;
    try { return JSON.parse(bruto); } catch (e) { return null; }
  }

  function aplicar(raiz) {
    var doc = global.document;
    var base = raiz || doc;
    doc.documentElement.setAttribute("lang", estado.idioma);

    var textos = base.querySelectorAll("[data-i18n]");
    for (var i = 0; i < textos.length; i++) {
      var s = t(textos[i].getAttribute("data-i18n"), argumentos(textos[i]));
      if (s !== null) textos[i].textContent = s;
    }
    var attrs = base.querySelectorAll("[data-i18n-attr]");
    for (var j = 0; j < attrs.length; j++) {
      attrs[j].getAttribute("data-i18n-attr").split(";").forEach(function (par) {
        var corte = par.indexOf(":");
        if (corte < 1) return;
        var v = t(par.slice(corte + 1).trim(), argumentos(attrs[j]));
        if (v !== null) attrs[j].setAttribute(par.slice(0, corte).trim(), v);
      });
    }
    var titulo = doc.querySelector("title[data-i18n-pagina]");
    if (titulo) {
      var p = t(titulo.getAttribute("data-i18n-pagina"));
      if (p !== null) doc.title = p + " · Mar de Fondo";
    }
    var selector = doc.getElementById("selector-idioma");
    if (selector) selector.value = estado.idioma;
  }

  function pintarAccesibilidad() {
    var doc = global.document;
    doc.documentElement.classList.toggle("accesible", estado.accesible);
    var boton = doc.getElementById("btn-accesibilidad");
    if (boton) boton.setAttribute("aria-pressed", estado.accesible ? "true" : "false");
  }

  function avisar(nombre) {
    var doc = global.document;
    if (typeof global.CustomEvent === "function") doc.dispatchEvent(new global.CustomEvent(nombre));
  }

  function fijarIdioma(idioma, guardado) {
    if (IDIOMAS.indexOf(idioma) < 0) idioma = PREDETERMINADO;
    estado.idioma = idioma;
    if (guardado !== false) guardar(CLAVE_IDIOMA, idioma);
    aplicar();
    avisar("mdf:idioma");
  }

  function fijarAccesible(valor) {
    estado.accesible = !!valor;
    guardar(CLAVE_ACCESIBLE, estado.accesible ? "1" : "0");
    pintarAccesibilidad();
    avisar("mdf:accesibilidad");
  }

  var guardadoIdioma = leer(CLAVE_IDIOMA);
  if (IDIOMAS.indexOf(guardadoIdioma) >= 0) estado.idioma = guardadoIdioma;
  estado.accesible = leer(CLAVE_ACCESIBLE) === "1";
  // La clase se pone ya, antes de pintar, para que no parpadee el aspecto normal.
  global.document.documentElement.classList.toggle("accesible", estado.accesible);

  function iniciar() {
    var doc = global.document;
    pintarAccesibilidad();
    // El castellano es el texto original de las plantillas: solo hay que traducir si es otro.
    if (estado.idioma !== PREDETERMINADO) aplicar();
    else { var s = doc.getElementById("selector-idioma"); if (s) s.value = estado.idioma; }

    var boton = doc.getElementById("btn-accesibilidad");
    if (boton) boton.addEventListener("click", function () { fijarAccesible(!estado.accesible); });
    var selector = doc.getElementById("selector-idioma");
    if (selector) selector.addEventListener("change", function () { fijarIdioma(selector.value); });
  }

  if (global.document.readyState === "loading") global.document.addEventListener("DOMContentLoaded", iniciar);
  else iniciar();

  global.mdf = {
    t: t,
    idioma: function () { return estado.idioma; },
    accesible: function () { return estado.accesible; },
    fijarIdioma: fijarIdioma,
    fijarAccesible: fijarAccesible,
    aplicar: aplicar,
    IDIOMAS: IDIOMAS,
    DICCIONARIOS: DICCIONARIOS
  };
})(typeof window !== "undefined" ? window : this);
