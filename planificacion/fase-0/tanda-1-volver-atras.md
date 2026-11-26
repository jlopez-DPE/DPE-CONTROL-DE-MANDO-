# Fase 0 · Tanda 1 — cómo volver atrás en el original

**Fecha:** 26/11/2026. **Estado:** borrador **en pausa**. Desde el mediodía del 26/11 nada sube al original hasta que
el Centro de Mando esté completo: el paquete no se arma todavía. Cuando toque, esto se confirma con las dos fotos del
original (Activadores y «Gestionar implementaciones») antes de subir.

La tanda 1 no cambia ninguna hoja ni ninguna columna. Volver atrás es solo volver al código de antes: no se pierde nada.

## Lo que hay que saber antes

El original corre dos códigos a la vez:

| Qué | Con qué código corre | Cuándo cambia |
|---|---|---|
| El WMS que abre la gente (el web app) | La **versión publicada** (hoy, la 140) | Cuando el dueño del WMS publica una versión nueva |
| Los disparadores (correos, vencimiento, copia a Drive) y el menú del libro | El **código del editor** | En el momento en que se sube el paquete, antes de publicar |

Un disparador corre con el código del editor cuando en Activadores, en la columna «Implementación», dice «Encabezado».
Si dice «Versión N», corre la versión publicada (pasa con los que se crean desde el web app: en el clon,
`mandoCargarPublicacion`). La foto de Activadores lo confirma para cada uno.

Por eso hay dos pasos para volver atrás, y cada uno lo hace quien puede. Y por eso el paquete se sube a una hora en que
no esté por correr ningún disparador.

## Paso A · El WMS que abre la gente (1 minuto; lo hace el dueño del WMS)

1. En el editor de Apps Script del original: **Implementar → Gestionar implementaciones**.
2. Elegir la implementación del web app (la de siempre) y apretar el lápiz.
3. En **Versión**, elegir la **140**. Apretar **Implementar**.
4. Recargar el WMS con Ctrl + Shift + R y entrar.

Con eso la gente vuelve a tener el WMS de antes, al instante.

## Paso B · Los disparadores y el menú (3 minutos; lo hago yo cuando él diga «vuélvelo atrás»)

1. Subo al editor la copia de la versión 140 que guardé antes de subir el paquete (la bajada fresca de ese día).
2. Bajo otra vez el proyecto y lo comparo con esa copia, archivo por archivo: deben quedar iguales.
3. Aviso. No hace falta publicar nada: el web app ya está en la 140 por el paso A.

## Cómo saber si hay que volver atrás

| Señal | Qué paso |
|---|---|
| Una pantalla no abre o un reporte da un error que antes no daba | A, y me avisa |
| Un correo de la mañana o de la tarde no salió, o la copia a Drive de la noche no se hizo | B |
| El cierre rechaza la copia del WMS | B |
| «Tu sesión venció. Vuelve a entrar.» en un reporte, con más de 6 horas de sesión | Ninguno: es lo esperado |

## Lo que queda guardado para poder volver

- La bajada fresca del original del día de la subida (la versión 140 tal como esté en el editor).
- La lista de los archivos que cambian y su comparación, archivo por archivo.
- El número de la versión publicada antes de subir (debe ser la 140: lo dirá la foto).
