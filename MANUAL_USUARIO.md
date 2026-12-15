# Manual de usuario de Mar de Fondo

Mar de Fondo permite explorar entrevistas de memoria oral, buscar fragmentos y gestionar vídeos en proyectos. Este manual utiliza los nombres de la interfaz en castellano. Algunas opciones dependen de la configuración del servicio y de los datos disponibles.

## Acceso, inicio de sesión y registro

La demostración pública puede consultarse sin iniciar sesión. Para trabajar con tus propios proyectos y subidas:

1. Pulsa **Acceso** en la parte superior.
2. Escribe tu correo en **Cuenta** y tu **Contraseña**.
3. Pulsa **Iniciar sesión**. Llegarás a **Proyectos**.

Si todavía no tienes cuenta, pulsa **Crear cuenta**, escribe tu correo y una contraseña de al menos 10 caracteres, repítela y pulsa **Crear cuenta**. Si el registro web está desactivado, pide una cuenta a la persona administradora. Si aparece «Email o contraseña incorrectos», comprueba ambos datos.

**Recuperación de contraseña:** aunque aparece **He olvidado mi contraseña**, la recuperación todavía no está implementada. Si no puedes entrar, contacta con la persona administradora.

Para salir, usa **Cerrar sesión** en la barra lateral. **Cambiar de cuenta** también cierra la sesión; después puedes entrar con otra cuenta.

## Navegación y proyectos

Al entrar, **Proyectos** muestra tus proyectos privados y la fila pública **demo**. La tabla indica, entre otros datos, el número de vídeos y el tamaño. Pulsa el nombre de un proyecto para abrir su **Explorador**. La demo es compartida y los proyectos propios son privados de la cuenta.

En un proyecto encontrarás las pestañas **Explorador**, **Resultados** y **Vídeos**. Para cambiar de proyecto, pulsa **‹ Proyectos** y elige otro. La barra lateral da acceso a **Proyectos**, **Subidas** y **Claves de API**; puede ocultarse o mostrarse con el botón situado junto a ella.

Para crear un proyecto:

1. En **Proyectos**, abre **+ Crear proyecto**.
2. Escribe el **Nombre del proyecto** y pulsa **Crear**.
3. Abre el nuevo proyecto desde la tabla. El nombre no puede estar vacío ni repetirse en tu cuenta.

También puedes crear o elegir un proyecto desde **Subidas**, usando **Nuevo proyecto** o **Proyecto activo** y el botón **Abrir**. Si estás viendo la demo, el panel de subidas trabaja con el proyecto propio que indica, no con la demo. Para borrar un proyecto vacío, selecciónalo en **Subidas** y pulsa **Borrar el proyecto**; solo aparece si tienes más de un proyecto y el seleccionado no contiene entrevistas.

El menú de opciones de un proyecto muestra **Compartir con**, permisos e **Invitar**, pero están deshabilitados: compartir proyectos y añadir colaboradores todavía no están disponibles.

En la cabecera puedes usar **Idioma** para elegir Castellano, Galego o English, y **Accesibilidad** para activar o desactivar texto más grande y alto contraste.

## Explorador y búsquedas

1. Abre el proyecto deseado y entra en **Explorador**.
2. Escribe en la caja un tema, lugar o pregunta en gallego o castellano.
3. Ajusta, si quieres, **Tolerancia semántica** y **Umbral de confianza**. Pulsa **Buscar en el archivo**.
4. En **Resultados**, revisa los fragmentos encontrados. La primera búsqueda puede tardar unos segundos.

La tolerancia va de 0 a 1: en **0** se exigen las palabras de contenido de la consulta de forma literal; en **1** se buscan fragmentos por significado, aunque utilicen otras palabras. Los valores intermedios combinan ambos criterios.

El **Umbral de confianza** permite establecer la similitud mínima exigida a los fragmentos encontrados. Va de 0 a 1, con incrementos de 0,05:

- **0:** filtro desactivado (valor por defecto).
- **Valores bajos:** permiten recuperar más fragmentos.
- **Valores altos:** exigen una mayor similitud con la consulta y pueden dejar la búsqueda sin resultados.

La tolerancia semántica y el umbral de confianza son controles independientes y pueden combinarse. El primero determina el criterio de búsqueda y el segundo establece la similitud mínima exigida.

El umbral no representa una probabilidad de acierto. Puedes modificarlo tanto en el **Explorador** como en **Resultados**. Pulsa **Buscar** para aplicar los cambios. El valor seleccionado se conserva al abrir una entrevista desde los resultados y regresar a ellos.

En **Sugerencias de búsquedas**, pulsa una sugerencia para colocarla en la caja y después busca. Se obtienen del contenido del proyecto; si no hay suficiente contenido, se muestra un aviso en su lugar. También puedes pulsar un tema de **¿Por dónde quieres empezar?** cuando se muestre.

En **Resultados**, abre **Opciones de búsqueda** para elegir en **Buscar en**: **Temas e historias**, **Solo temas (segmentos continuos)** o **Solo historias (pueden tener varios tramos)**. En **Palabras que deben aparecer literalmente** puedes escribir términos separados por comas; restringen los resultados por título, resumen o transcripción, sin distinguir mayúsculas ni acentos. Pulsa **Buscar** para aplicar los cambios.

La búsqueda por significado ofrece fragmentos próximos, pero no garantiza que respondan a la pregunta. Que no aparezcan resultados tampoco demuestra que no exista información: prueba otras palabras, aumenta la tolerancia, reduce el umbral de confianza o elimina filtros literales.

La búsqueda en directo depende de que esté configurada y disponible. En la demostración pública, si no está disponible y el umbral de confianza está desactivado, se puede mostrar una búsqueda guardada: el aviso lo indica y lo escrito no cambia esos resultados. Si el umbral está activo, no se muestran resultados de demostración en sustitución de una consulta que no se ha podido realizar. Sin consulta también puede mostrarse una búsqueda guardada de ejemplo.

## Resultados y reproducción de fragmentos

Cada resultado muestra título, persona, tiempos y extracto. Si aparece **Ver el texto completo del corte**, ábrelo para leer más. **Ver corte desde** abre la entrevista en ese fragmento; **Entrevista completa** abre la entrevista sin limitarla al corte.

Para ver los fragmentos seguidos:

1. Pulsa **Reproducir fragmentos**. El reproductor pasa de un tramo a otro y evita repetir partes solapadas.
2. Usa **Corte anterior** y **Corte siguiente** para desplazarte, **Minimizar** para reducir el reproductor o **Cerrar reproductor** para cerrarlo.
3. **Abrir esta entrevista en el corte** lleva a la entrevista correspondiente. En **Ver cómo se encadenan** puedes consultar el orden y los intervalos.

En una búsqueda en directo con fragmentos reproducibles puede aparecer una portada con la consulta, el número de fragmentos y vídeos y la duración total. La secuencia intenta comenzar automáticamente; si el navegador lo impide, pulsa **Reproducir**. **Ver la lista de resultados** permite volver a la lista. Esta recopilación se construye automáticamente: no hay un editor para crear o guardar una composición manual.

Si falta un vídeo, sus cortes siguen en la lista, pero se omiten de la reproducción. Si no hay fragmentos reproducibles, **Reproducir fragmentos** está desactivado.

## Vídeos

En la pestaña **Vídeos** se muestran las entrevistas del proyecto o de la demo seleccionados.

1. Para buscar una persona, escribe en **Persona**. Si están disponibles, elige también **Tema** o **Lugar**.
2. Pulsa **Filtrar**. El contador indica cuántas entrevistas coinciden; **Quitar filtros** recupera la lista.
3. En **Ordenar**, elige **A-Z** o **Más recientes**.
4. Pulsa el nombre o **Abrir entrevista** para consultar una ficha.

Los filtros de tema y lugar solo aparecen cuando hay datos para ellos. La etiqueta **Vídeo no disponible** indica que se puede consultar la información, pero no reproducir el archivo.

En un proyecto propio, si hay vídeos que puedes borrar, marca las casillas de sus fichas y pulsa **Eliminar vídeo de este proyecto**; confirma la operación. La demo no se gestiona de esta manera. La eliminación de una entrevista borra también sus datos y archivos generados, por lo que conviene comprobar la selección antes de confirmar.

## Entrevistas, capítulos y transcripción

Abre una entrevista desde **Vídeos** o desde un resultado. Si el vídeo está disponible, utiliza los controles del reproductor para reproducirlo, pausarlo o desplazarte.

En **En esta entrevista**, pulsa un capítulo para ir a su inicio y continuar viendo la entrevista. Si se muestran **Cortes de esta búsqueda**, al pulsar uno se reproduce hasta su final. Al abrir un corte pueden aparecer **Seguir viendo la entrevista completa**, **Repetir el corte** y **Volver al corte**.

En **Transcripción**, lee las intervenciones y pulsa una marca de tiempo para ir a ese momento del vídeo. Contrasta con el audio los tramos marcados **Transcripción poco fiable**. Si no hay capítulos propios, pueden mostrarse solo cortes de la búsqueda guardada; si no hay transcripción completa, el texto de esos cortes no representa toda la entrevista. Si falta el vídeo, aún puedes leer los datos disponibles, pero no saltar ni reproducir. En **Contexto y uso** pueden aparecer datos de procedencia; los créditos, la fecha y las condiciones de uso están pendientes de incorporar.

## Subidas y archivos

### Preparación y subida

Para subir entrevistas necesitas una cuenta, un proyecto propio y las claves de ElevenLabs y OpenRouter. En la barra lateral, entra en **Claves de API**, introduce ambas claves y pulsa **Guardar**. No vuelven a mostrarse completas; deja un campo vacío si no quieres cambiar esa clave. El procesamiento utiliza servicios externos y puede generar costes. La pantalla de créditos no muestra actualmente consumo ni límites registrados.

1. Entra en **Subidas** y comprueba el **Proyecto activo**; si lo cambias, pulsa **Abrir**.
2. En **Subir una entrevista**, selecciona un **Vídeo (MP4, MOV o MKV)**, escribe la **Persona entrevistada** y elige el **Idioma de la entrevista**: Gallego o Castellano.
3. Opcionalmente, selecciona una **Miniatura** JPEG, PNG o WebP.
4. Pulsa **Subir** y espera a que termine el envío. Si falla el envío y aparece **Reintentar subida**, úsalo para reintentarlo.

El límite de vídeo predeterminado es 2 GB; la miniatura admite hasta 5 MB. El servidor necesita espacio libre y estar configurado para aceptar y procesar subidas. Algunos archivos MOV o MKV pueden no reproducirse en todos los navegadores; MP4 compatible suele ser una opción más segura.

La lista **Entrevistas** muestra el estado y, si existe, el error. **Subido, en cola** significa que espera turno; después puede pasar por **Extrayendo el audio y transcribiendo** y **Transcrito, categorizando**, hasta **Listo**. La página se actualiza durante el procesamiento. Una entrevista lista puede abrirse desde su nombre y aparecer en el catálogo y las búsquedas del proyecto. Si aparece **Error**, lee el motivo y pulsa **Reintentar**; se conservan los pasos ya completados. Si permanece en cola, consulta con la persona administradora: el procesamiento automático puede estar desactivado.

### Gestionar entrevistas y miniaturas

En **Subidas**, usa **Buscar por nombre**, elige **Ordenar** y pulsa **Aplicar** para localizar entrevistas. Para mover o copiar entrevistas a otro proyecto de tu cuenta:

1. Si tienes más de un proyecto, marca las entrevistas disponibles en la lista.
2. En **Llevar las marcadas a**, elige el destino y pulsa **Mover** o **Copiar**.
3. Abre el proyecto de destino para comprobar el resultado. Solo se pueden seleccionar entrevistas listas o con error, no las que están procesándose.

Para borrar una entrevista, pulsa **Borrar** en su fila y confirma. Se eliminan el vídeo y los datos generados de esa entrevista.

Para cambiar su imagen, pulsa **Miniatura** en la fila:

- En **Subir una imagen**, selecciona un JPEG, PNG o WebP y pulsa **Guardar** o **Sustituir**.
- En **Capturar un fotograma del vídeo**, escribe el **Segundo del vídeo**, pulsa **Previsualizar fotograma** y después **Usar este fotograma**; también puedes **Descartar**. Si no hay fotograma en ese segundo, prueba otro. La captura depende de que el servicio esté preparado para ello.
- Para quitar la imagen, pulsa **Eliminar miniatura** y confirma. Sin miniatura se muestran las iniciales.

## Problemas frecuentes

- **No puedo registrarme o entrar:** comprueba el correo y la contraseña. Si el registro está cerrado o el panel no está configurado, contacta con la persona administradora. La recuperación de contraseña aún no funciona.
- **Veo resultados inesperados o siempre los mismos:** comprueba el proyecto y el aviso de búsqueda. Si se muestra una demostración guardada, puede que la búsqueda en directo no esté disponible. Si está activa, prueba otra consulta o ajusta la tolerancia, el umbral de confianza y los filtros.
- **Aparecen demasiados fragmentos poco relacionados con mi consulta:** prueba a aumentar progresivamente el umbral de confianza y vuelve a buscar.
- **No aparece ningún resultado:** prueba a reducir el umbral de confianza, utilizar otras palabras o eliminar los filtros literales. Comprueba también que el buscador en directo esté disponible.
- **No veo mis vídeos:** revisa que hayas abierto el proyecto correcto y quita los filtros. En **Subidas**, comprueba el estado de procesamiento.
- **Un vídeo no se reproduce:** puede faltar el archivo o no ser compatible con el navegador. Prueba otro navegador y contacta con la persona administradora si el aviso persiste.
- **La subida falla o queda en cola:** revisa formato, tamaño, claves y mensaje de error. Reintenta cuando sea posible; si continúa, consulta con la persona administradora sobre espacio y configuración del servicio.
- **Faltan capítulos o transcripción:** no todas las entrevistas tienen los mismos datos. La página indica si solo muestra cortes de ejemplo o si no hay transcripción disponible.
