# Volver la V40 del clon a la 146 (media página, 2 minutos)

**Cuándo:** si la 147 no abre o se ve mal.

**Qué pasa al volver:**
- La página es la misma. La 147 no cambia nada que se vea.
- Lo que se pierde es solo el buzón:
  - Las acciones que ya están en `WMS_Mando_Buzon` se quedan donde están.
  - Las respuestas del cierre dejan de escribirse en esa hoja hasta que vuelva la 147.
- El cierre no se toca y no se pierde nada.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **146**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como siempre, con «Actualizado …» arriba a la derecha.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que dejen de correr el buzón hay que subir otra vez lo de la 146: eso lo hago yo.

## Si quieres volver a la 147

Los mismos pasos, y en el paso 5 eliges la **147**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
