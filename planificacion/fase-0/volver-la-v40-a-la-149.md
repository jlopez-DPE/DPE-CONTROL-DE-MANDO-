# Volver la V40 del clon a la 149 (media página, 2 minutos)

**Cuándo:** si la 150 no abre, si el Centro de mando no pinta las portadas, o si un botón deja mandar algo que no
debía.

**Qué pasa al volver:**
- Las portadas quedan como en la 149: sin «Lo que espera por ti» y sin botones en la ventana del caso.
- Lo que ya se mandó se queda en `WMS_Mando_Buzon`, y el cierre lo sigue contestando. El cierre no se toca.
- La carga de cada vuelta corre lo subido y sigue llenando una columna nueva de `WMS_Alertas` (`M2Segunda`). No pasa
  nada: la 149 no la lee.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **149**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como en la 149, con «Actualizado …» arriba a la derecha y sin «Lo que espera por ti».

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que ellos también vuelvan a lo de la 149 hay que subir otra vez lo de la 149: eso lo hago yo.

## Si quieres volver a la 150

Los mismos pasos, y en el paso 5 eliges la **150**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
