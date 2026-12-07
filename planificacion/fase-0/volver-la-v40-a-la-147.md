# Volver la V40 del clon a la 147 (media página, 2 minutos)

**Cuándo:** si la 148 no abre o se ve mal.

**Qué pasa al volver:**
- La página es la misma. La 148 no cambia nada que se vea.
- Lo único que se pierde es que la puerta del buzón deje entrar «tomarlo» y «devolver con plazo nuevo»:
  - La 147 las rechaza con «No conozco esa acción».
  - Lo que ya está en `WMS_Mando_Buzon` se queda donde está, y el cierre lo sigue contestando.
- La escalera sigue corriendo en el cierre. El cierre no se toca y no se pierde nada.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **147**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** el Centro de mando como siempre, con «Actualizado …» arriba a la derecha.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Para que la puerta deje de conocer las dos acciones nuevas hay que subir otra vez lo de la 147: eso lo hago yo.

## Si quieres volver a la 148

Los mismos pasos, y en el paso 5 eliges la **148**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
