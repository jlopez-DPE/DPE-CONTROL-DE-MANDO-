# Centro de mando · M1 «Ver»: las portadas contra el cierre

**Fecha:** 25/11/2026. **Revisión cotejada:** la de las 16:26 (ejecución 4092): 319 casos, 303 abiertos y 16 que esperan
una decisión de política. **Hecho dentro del clon, con las hojas de verdad** (`WMS_Alertas` y `WMS_KPI_Diario`): las
cifras las sacó el Admin con «Cifras para el cotejo» a las 4:35 p. m. y se cotejaron a las 4:36, antes de la vuelta
siguiente del cierre. Es el tercer cotejo del día: los dos primeros (11:26, 121 cifras; 15:56, 140 cifras) se
hicieron en esta PC, con hojas de mentira. Se repitió dentro del clon a las 5:07 p. m., ya con las portadas armadas
(revisión de las 16:56, ejecución 4093): otra vez 140 de 140.

**Resultado: 140 cifras comparadas, las 140 cuadran.**

## Qué se comparó

Cada cifra que enseña una portada, contra el cierre **de la misma revisión**.

- **En la portada:** lo que arma el servidor del WMS (`Controller_Mando.js`) con lo que hay en sus hojas, después de cargar
  el archivo que dejó el cierre. Las portadas 3 y 5 van para los tres edificios. Las cifras las saca el propio WMS: el
  botón «Cifras para el cotejo» de «Mantenimiento» (solo el Admin), sin casos ni productos.
- **En el cierre**, según la cifra:
  - `base`: una cuenta directa sobre `aud.vw_caso`, hecha aparte del programa que publica el archivo;
  - `archivo`: `centro_mando.json`, contado caso por caso (lo que no es una cuenta simple en la base: «vence hoy», el
    movimiento de los últimos días, las celdas de Repartir);
  - `línea base`: `mando_linea_base.json`, los indicadores de conteo, fijos al 23/11/2026 hasta M4.

Los RD$ se comparan con tolerancia de 50 centavos (la portada suma montos ya redondeados a dos decimales).

## Cómo repetirlo

**Dentro del WMS (las hojas de verdad):** en «Mantenimiento», «Cifras para el cotejo» y «Copiar»; ese texto se guarda en
un archivo (`cifras.json`) y:

```
cierre_semanal\.venv\Scripts\python cierre_semanal\cotejo_mando.py --cifras cifras.json
```

**En esta PC (hojas de mentira, el mismo servidor):**

```
node pruebas_wms/manual/mando_local.js --cifras cifras.json
cierre_semanal\.venv\Scripts\python cierre_semanal\cotejo_mando.py --cifras cifras.json
```

- Las cifras se sacan después de que el WMS cargó la revisión (a los cinco minutos de una vuelta del cierre) y se
  cotejan antes de la vuelta siguiente.
- Si las cifras, el archivo y la base no son de la misma ejecución, el cotejo no compara y lo dice.
- `cifras.json` lleva cuentas y sumas, sin casos ni productos. Aun así, no se guarda en el repositorio.

## Lo que este cotejo no cubre

- Los textos de cada caso («qué pasó», el producto, el documento) no se cotejan aquí: los cubre `banco_mando.py`.
- La línea base no se vuelve a calcular: se compara contra su archivo. De dónde salió cada número está en
  `datos_por_vista.md`.
- Qué hace la portada cuando el archivo llega roto o el dato tiene más de una hora no es de este cotejo: se probó dentro
  del clon con el corte del 26/11/2026 y pasó (está en `plan.md`, «Cómo quedó M1»). Las cifras de esas dos pegadas
  (12:04 y 12:36 p. m.) traían las mismas cuentas, porque el clon enseñó siempre la revisión de las 11:25 a. m.

## La tabla

| Portada | Cifra | En la portada | En el cierre | De dónde sale | ¿Cuadra? |
|---|---|---:|---:|---|---|
| Admin · Repartir | Casos abiertos | 303 | 303 | base | sí |
| Admin · Repartir | Sin dueño | 303 | 303 | base | sí |
| Admin · Repartir | Del día a día | 95 | 95 | base | sí |
| Admin · Repartir | Rezago | 208 | 208 | base | sí |
| Admin · Repartir | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| Admin · Repartir | Esperan a la Directiva | 16 | 16 | base | sí |
| Admin · Repartir | Sin almacén | 1 | 1 | base | sí |
| Admin · Repartir | Celdas con casos (área por almacén) | 17 | 17 | archivo | sí |
| Admin · Repartir | Casos del 101 y 102 | 143 | 143 | base | sí |
| Admin · Repartir | Rezago del 101 y 102 | 86 | 86 | base | sí |
| Admin · Repartir | Casos del 202 | 68 | 68 | base | sí |
| Admin · Repartir | Rezago del 202 | 47 | 47 | base | sí |
| Admin · Repartir | Casos del 203 | 91 | 91 | base | sí |
| Admin · Repartir | Rezago del 203 | 74 | 74 | base | sí |
| Admin · Repartir | Suma de las celdas del cuadro | 302 | 302 | base | sí |
| Admin · Repartir | Nacieron en 10 días hábiles | 247 | 247 | archivo | sí |
| Admin · Repartir | Se cerraron en esos días | 209 | 209 | archivo | sí |
| Admin · Repartir | De los nuevos, siguen abiertos | 85 | 85 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Por resolver (día a día) | 57 | 57 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Casos en la lista | 57 | 57 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Vencen hoy | 1 | 1 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Vencidos (sin el rezago) | 18 | 18 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Rezago | 86 | 86 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Rezago crítico | 47 | 47 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Esperan a la Directiva | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Críticos vencidos (sin el rezago) | 10 | 10 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Nacieron / se cerraron / siguen | 131 / 103 / 53 | 131 / 103 / 53 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Exactitud del primer conteo % | 91.80 | 91.80 | línea base | sí |
| 3 · Encargado de Almacén (101 y 102) | En tolerancia % | 58.10 | 58.10 | línea base | sí |
| 3 · Encargado de Almacén (101 y 102) | Merma neta % | 0.22 | 0.22 | línea base | sí |
| 3 · Encargado de Almacén (202) | Por resolver (día a día) | 21 | 21 | base | sí |
| 3 · Encargado de Almacén (202) | Casos en la lista | 21 | 21 | base | sí |
| 3 · Encargado de Almacén (202) | Vencen hoy | 0 | 0 | archivo | sí |
| 3 · Encargado de Almacén (202) | Vencidos (sin el rezago) | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (202) | Rezago | 47 | 47 | base | sí |
| 3 · Encargado de Almacén (202) | Rezago crítico | 26 | 26 | base | sí |
| 3 · Encargado de Almacén (202) | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| 3 · Encargado de Almacén (202) | Esperan a la Directiva | 16 | 16 | base | sí |
| 3 · Encargado de Almacén (202) | Críticos vencidos (sin el rezago) | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (202) | Nacieron / se cerraron / siguen | 42 / 31 / 20 | 42 / 31 / 20 | archivo | sí |
| 3 · Encargado de Almacén (202) | Exactitud del primer conteo % | 92.90 | 92.90 | línea base | sí |
| 3 · Encargado de Almacén (202) | En tolerancia % | 45.10 | 45.10 | línea base | sí |
| 3 · Encargado de Almacén (202) | Merma neta % | -6.31 | -6.31 | línea base | sí |
| 3 · Encargado de Almacén (203) | Por resolver (día a día) | 17 | 17 | base | sí |
| 3 · Encargado de Almacén (203) | Casos en la lista | 17 | 17 | base | sí |
| 3 · Encargado de Almacén (203) | Vencen hoy | 0 | 0 | archivo | sí |
| 3 · Encargado de Almacén (203) | Vencidos (sin el rezago) | 1 | 1 | base | sí |
| 3 · Encargado de Almacén (203) | Rezago | 74 | 74 | base | sí |
| 3 · Encargado de Almacén (203) | Rezago crítico | 34 | 34 | base | sí |
| 3 · Encargado de Almacén (203) | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| 3 · Encargado de Almacén (203) | Esperan a la Directiva | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (203) | Críticos vencidos (sin el rezago) | 1 | 1 | base | sí |
| 3 · Encargado de Almacén (203) | Nacieron / se cerraron / siguen | 74 / 75 / 12 | 74 / 75 / 12 | archivo | sí |
| 3 · Encargado de Almacén (203) | Exactitud del primer conteo % | 81.10 | 81.10 | línea base | sí |
| 3 · Encargado de Almacén (203) | En tolerancia % | 46.90 | 46.90 | línea base | sí |
| 3 · Encargado de Almacén (203) | Merma neta % | -7.91 | -7.91 | línea base | sí |
| 4 · Coordinador | Vencidos (sin el rezago) | 19 | 19 | base | sí |
| 4 · Coordinador | Críticos vencidos (sin el rezago) | 11 | 11 | base | sí |
| 4 · Coordinador | Rezago | 207 | 207 | base | sí |
| 4 · Coordinador | Rezago crítico | 107 | 107 | base | sí |
| 4 · Coordinador | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| 4 · Coordinador | Vencidos del 101 y 102 | 18 | 18 | base | sí |
| 4 · Coordinador | Casos en la lista del 101 y 102 | 18 | 18 | base | sí |
| 4 · Coordinador | Críticos vencidos del 101 y 102 | 10 | 10 | base | sí |
| 4 · Coordinador | Rezago del 101 y 102 | 86 | 86 | base | sí |
| 4 · Coordinador | Vencidos del 202 | 0 | 0 | base | sí |
| 4 · Coordinador | Casos en la lista del 202 | 0 | 0 | base | sí |
| 4 · Coordinador | Críticos vencidos del 202 | 0 | 0 | base | sí |
| 4 · Coordinador | Rezago del 202 | 47 | 47 | base | sí |
| 4 · Coordinador | Vencidos del 203 | 1 | 1 | base | sí |
| 4 · Coordinador | Casos en la lista del 203 | 1 | 1 | base | sí |
| 4 · Coordinador | Críticos vencidos del 203 | 1 | 1 | base | sí |
| 4 · Coordinador | Rezago del 203 | 74 | 74 | base | sí |
| 4 · Coordinador | Artículos con diferencia 3 veces o más | 89 | 89 | línea base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Pérdida abierta RD$ | 11,081 | 11,081 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Pérdida abierta, casos | 9 | 9 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por cerrar RD$ | 8,951,495 | 8,951,495 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por cerrar, casos | 107 | 107 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Críticos vencidos (sin el rezago) | 10 | 10 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Rezago crítico | 47 | 47 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por resolver (día a día) | 57 | 57 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Vencidos (sin el rezago) | 18 | 18 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Rezago | 86 | 86 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Esperando a la Directiva, casos | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Esperando a la Directiva RD$ | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Merma neta % | 0.22 | 0.22 | línea base | sí |
| 5 · Encargado de Sucursal (202) | Pérdida abierta RD$ | 1,007,147 | 1,007,147 | base | sí |
| 5 · Encargado de Sucursal (202) | Pérdida abierta, casos | 25 | 25 | base | sí |
| 5 · Encargado de Sucursal (202) | Por cerrar RD$ | 118,511 | 118,511 | base | sí |
| 5 · Encargado de Sucursal (202) | Por cerrar, casos | 17 | 17 | base | sí |
| 5 · Encargado de Sucursal (202) | Críticos vencidos (sin el rezago) | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (202) | Rezago crítico | 26 | 26 | base | sí |
| 5 · Encargado de Sucursal (202) | Por resolver (día a día) | 21 | 21 | base | sí |
| 5 · Encargado de Sucursal (202) | Vencidos (sin el rezago) | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (202) | Rezago | 47 | 47 | base | sí |
| 5 · Encargado de Sucursal (202) | Esperando a la Directiva, casos | 16 | 16 | base | sí |
| 5 · Encargado de Sucursal (202) | Esperando a la Directiva RD$ | 3,305,786 | 3,305,786 | base | sí |
| 5 · Encargado de Sucursal (202) | Merma neta % | -6.31 | -6.31 | línea base | sí |
| 5 · Encargado de Sucursal (203) | Pérdida abierta RD$ | 30,196 | 30,196 | base | sí |
| 5 · Encargado de Sucursal (203) | Pérdida abierta, casos | 37 | 37 | base | sí |
| 5 · Encargado de Sucursal (203) | Por cerrar RD$ | 1,787,024 | 1,787,024 | base | sí |
| 5 · Encargado de Sucursal (203) | Por cerrar, casos | 23 | 23 | base | sí |
| 5 · Encargado de Sucursal (203) | Críticos vencidos (sin el rezago) | 1 | 1 | base | sí |
| 5 · Encargado de Sucursal (203) | Rezago crítico | 34 | 34 | base | sí |
| 5 · Encargado de Sucursal (203) | Por resolver (día a día) | 17 | 17 | base | sí |
| 5 · Encargado de Sucursal (203) | Vencidos (sin el rezago) | 1 | 1 | base | sí |
| 5 · Encargado de Sucursal (203) | Rezago | 74 | 74 | base | sí |
| 5 · Encargado de Sucursal (203) | Esperando a la Directiva, casos | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (203) | Esperando a la Directiva RD$ | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (203) | Merma neta % | -7.91 | -7.91 | línea base | sí |
| 6 · Directiva | Pérdida abierta RD$ | 1,048,424 | 1,048,424 | base | sí |
| 6 · Directiva | Pérdida abierta, casos | 71 | 71 | base | sí |
| 6 · Directiva | Por cerrar RD$ | 10,898,985 | 10,898,985 | base | sí |
| 6 · Directiva | Por cerrar, casos | 148 | 148 | base | sí |
| 6 · Directiva | Merma neta de 12 meses RD$ | -2,618,402 | -2,618,402 | línea base | sí |
| 6 · Directiva | Faltantes RD$ | -4,703,267 | -4,703,267 | línea base | sí |
| 6 · Directiva | Sobrantes RD$ | 2,084,865 | 2,084,865 | línea base | sí |
| 6 · Directiva | Decisiones de política que esperan | 1 | 1 | archivo | sí |
| 6 · Directiva | Casos dentro de esas decisiones | 16 | 16 | base | sí |
| 6 · Directiva | RD$ de esas decisiones | 3,305,786 | 3,305,786 | base | sí |
| 6 · Directiva | Críticos vencidos de las tres sucursales (sin el rezago) | 11 | 11 | base | sí |
| 6 · Directiva | Rezago de las tres sucursales | 207 | 207 | base | sí |
| 6 · Directiva | Rezago crítico | 107 | 107 | base | sí |
| 6 · Directiva | Tanda del rezago: total / ya cerrados | 0 / 0 | 0 / 0 | base | sí |
| 6 · Directiva | Pérdida abierta del 101 y 102 RD$ | 11,081 | 11,081 | base | sí |
| 6 · Directiva | Por cerrar del 101 y 102 RD$ | 8,951,495 | 8,951,495 | base | sí |
| 6 · Directiva | Críticos vencidos del 101 y 102 (sin el rezago) | 10 | 10 | base | sí |
| 6 · Directiva | Rezago del 101 y 102 | 86 | 86 | base | sí |
| 6 · Directiva | Merma neta del 101 y 102 % | 0.22 | 0.22 | línea base | sí |
| 6 · Directiva | Pérdida abierta del 202 RD$ | 1,007,147 | 1,007,147 | base | sí |
| 6 · Directiva | Por cerrar del 202 RD$ | 118,511 | 118,511 | base | sí |
| 6 · Directiva | Críticos vencidos del 202 (sin el rezago) | 0 | 0 | base | sí |
| 6 · Directiva | Rezago del 202 | 47 | 47 | base | sí |
| 6 · Directiva | Merma neta del 202 % | -6.31 | -6.31 | línea base | sí |
| 6 · Directiva | Pérdida abierta del 203 RD$ | 30,196 | 30,196 | base | sí |
| 6 · Directiva | Por cerrar del 203 RD$ | 1,787,024 | 1,787,024 | base | sí |
| 6 · Directiva | Críticos vencidos del 203 (sin el rezago) | 1 | 1 | base | sí |
| 6 · Directiva | Rezago del 203 | 74 | 74 | base | sí |
| 6 · Directiva | Merma neta del 203 % | -7.91 | -7.91 | línea base | sí |
