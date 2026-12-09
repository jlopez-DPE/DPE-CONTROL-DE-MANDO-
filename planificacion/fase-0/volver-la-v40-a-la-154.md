# Volver la V40 del clon a la 154 (media página, 2 minutos)

**Cuándo:** si la 155 no abre, si «Mis tareas» no pinta las columnas, o si el botón «Crear los cíclicos de hoy» crea
tareas de más.

**Qué pasa al volver:**
- Se va la caja «Los cíclicos de hoy» de «Mis tareas».
- Las tareas que ya se crearon se quedan como cualquier cíclico: se cuentan, se asignan y se cierran igual.
- El cierre sigue armando la lista del día; la 154 no la lee. No hace falta tocar el cierre.

## Los pasos

1. Abre **el libro del clon** (la hoja de cálculo) → menú **Extensiones** → **Apps Script**.
2. Arriba a la derecha: **Implementar** → **Gestionar implementaciones**.
3. En la lista de la izquierda, elige la que se llama **V40**.
4. Arriba, el **lápiz** (Editar).
5. En **Versión**, abre la lista y elige la **154**.
6. **Implementar**. Espera a que diga que se actualizó y cierra la ventana.
7. En el WMS del clon: **Ctrl + Shift + R** y entra.

**Debe salir:** «Mis tareas» como en la 154, sin la caja de arriba.

**El reloj de la autoprueba y el del Centro de mando corren el código subido** («Encabezado»), no la versión
publicada. Con la 155 subida, el reloj del Centro de mando sigue guardando la lista del día en su hoja; no molesta. Para
dejarlos iguales a la 154 hay que subir otra vez lo de la 154: eso lo hago yo.

## Si quieres volver a la 155

Los mismos pasos, y en el paso 5 eliges la **155**.

## Lo que no hay que hacer

- No borres ninguna implementación ni ninguna versión.
- No toques la implementación del WMS original: solo la **V40** del clon.
- No hace falta avisarme antes; sí después, para que lo anote.
