# Volver la V40 del clon a la 150 (media página, 2 minutos)

**Cuándo:** si la 151 no abre, si el Centro de mando no pinta las portadas, o si la ventana de un caso no abre.

**Qué pasa al volver:**
- La ventana del caso queda como en la 150: sin «Comparación con el conteo anterior». Lo demás, igual.
- El cierre no se toca: sigue armando la comparación en cada revisión.
- La carga de cada vuelta corre lo subido y sigue llenando una columna nueva de `WMS_Alertas` (`M2Cmp`). No pasa
  nada: la 150 no la lee.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **150**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como en la 150, con «Lo que espera por ti» y sin la comparación en la ventana del
caso.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que ellos también vuelvan a lo de la 150 hay que subir otra vez lo de la 150: eso lo hago yo.

## Si quieres volver a la 151

Los mismos pasos, y en el paso 5 eliges la **151**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
