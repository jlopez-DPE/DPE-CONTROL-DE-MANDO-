# Centro de mando · M1 «Ver»: las portadas contra el cierre

**Fecha:** 25/11/2026. **Revisión cotejada:** la de las 11:26 (ejecución 3905): 327 casos, 311 abiertos y 16 que esperan
una decisión de política.

**Resultado: 121 cifras comparadas, las 121 cuadran.**

## Qué se comparó

Cada cifra que enseña una portada, contra el cierre **de la misma revisión**.

- **En la portada:** lo que arma el servidor del WMS (`Controller_Mando.js`) después de cargar el archivo que dejó el cierre.
  Las portadas 3 y 5 se abrieron para los tres edificios (las abre el Admin, en lectura).
- **En el cierre**, según la cifra:
  - `base`: una cuenta directa sobre `aud.vw_caso`, hecha aparte del programa que publica el archivo;
  - `archivo`: `centro_mando.json`, contado caso por caso (lo que no es una cuenta simple en la base: «vence hoy», el
    movimiento de los últimos días, las celdas de Repartir);
  - `línea base`: `mando_linea_base.json`, los indicadores de conteo, fijos al 23/11/2026 hasta M4.

Los RD$ se comparan con tolerancia de 50 centavos (la portada suma montos ya redondeados a dos decimales).

## Cómo repetirlo

```
node pruebas_wms/manual/mando_local.js --cifras cifras.json
cierre_semanal\.venv\Scripts\python cierre_semanal\cotejo_mando.py --cifras cifras.json
```

- Se corren los dos seguidos, entre una vuelta del cierre y la siguiente.
- Si las cifras, el archivo y la base no son de la misma ejecución, el cotejo no compara y lo dice.
- `cifras.json` lleva cuentas y sumas, sin casos ni productos. Aun así, no se guarda en el repositorio.

## Lo que este cotejo no cubre

- Se hizo en esta PC: el servidor del WMS corre de verdad, pero sobre hojas de mentira (`pruebas_wms/gas_falso.js`).
  **Falta repetirlo dentro del clon**, con `WMS_Alertas` y `WMS_KPI_Diario` de verdad. M1 está en el clon desde el
  25/11/2026 (versión 120); las dos hojas nacen con la primera carga, que se pide desde la portada del Admin.
- Los textos de cada caso («qué pasó», el producto, el documento) no se cotejan aquí: los cubre `banco_mando.py`.
- La línea base no se vuelve a calcular: se compara contra su archivo. De dónde salió cada número está en
  `datos_por_vista.md`.

## La tabla

| Portada | Cifra | En la portada | En el cierre | De dónde sale | ¿Cuadra? |
|---|---|---:|---:|---|---|
| Admin · Repartir | Casos abiertos | 311 | 311 | base | sí |
| Admin · Repartir | Sin dueño | 311 | 311 | base | sí |
| Admin · Repartir | Del día a día | 104 | 104 | base | sí |
| Admin · Repartir | Rezago | 207 | 207 | base | sí |
| Admin · Repartir | Esperan a la Directiva | 16 | 16 | base | sí |
| Admin · Repartir | Sin almacén | 1 | 1 | base | sí |
| Admin · Repartir | Celdas con casos (área por almacén) | 17 | 17 | archivo | sí |
| Admin · Repartir | Casos del 101 y 102 | 149 | 149 | base | sí |
| Admin · Repartir | Rezago del 101 y 102 | 86 | 86 | base | sí |
| Admin · Repartir | Casos del 202 | 67 | 67 | base | sí |
| Admin · Repartir | Rezago del 202 | 47 | 47 | base | sí |
| Admin · Repartir | Casos del 203 | 94 | 94 | base | sí |
| Admin · Repartir | Rezago del 203 | 73 | 73 | base | sí |
| Admin · Repartir | Suma de las celdas del cuadro | 310 | 310 | base | sí |
| Admin · Repartir | Nacieron en 10 días hábiles | 247 | 247 | archivo | sí |
| Admin · Repartir | Se cerraron en esos días | 209 | 209 | archivo | sí |
| Admin · Repartir | De los nuevos, siguen abiertos | 89 | 89 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Por resolver (día a día) | 63 | 63 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Casos en la lista | 63 | 63 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Vencen hoy | 6 | 6 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Vencidos (sin el rezago) | 13 | 13 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Rezago | 86 | 86 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Esperan a la Directiva | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Críticos vencidos (con el rezago) | 55 | 55 | base | sí |
| 3 · Encargado de Almacén (101 y 102) | Nacieron / se cerraron / siguen | 131 / 103 / 55 | 131 / 103 / 55 | archivo | sí |
| 3 · Encargado de Almacén (101 y 102) | Exactitud del primer conteo % | 91.80 | 91.80 | línea base | sí |
| 3 · Encargado de Almacén (101 y 102) | En tolerancia % | 58.10 | 58.10 | línea base | sí |
| 3 · Encargado de Almacén (101 y 102) | Merma neta % | 0.22 | 0.22 | línea base | sí |
| 3 · Encargado de Almacén (202) | Por resolver (día a día) | 20 | 20 | base | sí |
| 3 · Encargado de Almacén (202) | Casos en la lista | 20 | 20 | base | sí |
| 3 · Encargado de Almacén (202) | Vencen hoy | 0 | 0 | archivo | sí |
| 3 · Encargado de Almacén (202) | Vencidos (sin el rezago) | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (202) | Rezago | 47 | 47 | base | sí |
| 3 · Encargado de Almacén (202) | Esperan a la Directiva | 16 | 16 | base | sí |
| 3 · Encargado de Almacén (202) | Críticos vencidos (con el rezago) | 26 | 26 | base | sí |
| 3 · Encargado de Almacén (202) | Nacieron / se cerraron / siguen | 42 / 31 / 20 | 42 / 31 / 20 | archivo | sí |
| 3 · Encargado de Almacén (202) | Exactitud del primer conteo % | 92.90 | 92.90 | línea base | sí |
| 3 · Encargado de Almacén (202) | En tolerancia % | 45.10 | 45.10 | línea base | sí |
| 3 · Encargado de Almacén (202) | Merma neta % | -6.31 | -6.31 | línea base | sí |
| 3 · Encargado de Almacén (203) | Por resolver (día a día) | 21 | 21 | base | sí |
| 3 · Encargado de Almacén (203) | Casos en la lista | 21 | 21 | base | sí |
| 3 · Encargado de Almacén (203) | Vencen hoy | 0 | 0 | archivo | sí |
| 3 · Encargado de Almacén (203) | Vencidos (sin el rezago) | 2 | 2 | base | sí |
| 3 · Encargado de Almacén (203) | Rezago | 73 | 73 | base | sí |
| 3 · Encargado de Almacén (203) | Esperan a la Directiva | 0 | 0 | base | sí |
| 3 · Encargado de Almacén (203) | Críticos vencidos (con el rezago) | 35 | 35 | base | sí |
| 3 · Encargado de Almacén (203) | Nacieron / se cerraron / siguen | 74 / 75 / 14 | 74 / 75 / 14 | archivo | sí |
| 3 · Encargado de Almacén (203) | Exactitud del primer conteo % | 81.10 | 81.10 | línea base | sí |
| 3 · Encargado de Almacén (203) | En tolerancia % | 46.90 | 46.90 | línea base | sí |
| 3 · Encargado de Almacén (203) | Merma neta % | -7.91 | -7.91 | línea base | sí |
| 4 · Coordinador | Vencidos (sin el rezago) | 15 | 15 | base | sí |
| 4 · Coordinador | Críticos vencidos (con el rezago) | 116 | 116 | base | sí |
| 4 · Coordinador | Rezago | 206 | 206 | base | sí |
| 4 · Coordinador | Vencidos del 101 y 102 | 13 | 13 | base | sí |
| 4 · Coordinador | Casos en la lista del 101 y 102 | 13 | 13 | base | sí |
| 4 · Coordinador | Críticos vencidos del 101 y 102 | 55 | 55 | base | sí |
| 4 · Coordinador | Rezago del 101 y 102 | 86 | 86 | base | sí |
| 4 · Coordinador | Vencidos del 202 | 0 | 0 | base | sí |
| 4 · Coordinador | Casos en la lista del 202 | 0 | 0 | base | sí |
| 4 · Coordinador | Críticos vencidos del 202 | 26 | 26 | base | sí |
| 4 · Coordinador | Rezago del 202 | 47 | 47 | base | sí |
| 4 · Coordinador | Vencidos del 203 | 2 | 2 | base | sí |
| 4 · Coordinador | Casos en la lista del 203 | 2 | 2 | base | sí |
| 4 · Coordinador | Críticos vencidos del 203 | 35 | 35 | base | sí |
| 4 · Coordinador | Rezago del 203 | 73 | 73 | base | sí |
| 4 · Coordinador | Artículos con diferencia 3 veces o más | 89 | 89 | línea base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Pérdida abierta RD$ | 11,081 | 11,081 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Pérdida abierta, casos | 9 | 9 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por cerrar RD$ | 8,951,495 | 8,951,495 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por cerrar, casos | 107 | 107 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Críticos vencidos (con el rezago) | 55 | 55 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Por resolver (día a día) | 63 | 63 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Vencidos (sin el rezago) | 13 | 13 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Rezago | 86 | 86 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Esperando a la Directiva, casos | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Esperando a la Directiva RD$ | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (101 y 102) | Merma neta % | 0.22 | 0.22 | línea base | sí |
| 5 · Encargado de Sucursal (202) | Pérdida abierta RD$ | 1,160,341 | 1,160,341 | base | sí |
| 5 · Encargado de Sucursal (202) | Pérdida abierta, casos | 25 | 25 | base | sí |
| 5 · Encargado de Sucursal (202) | Por cerrar RD$ | 111,515 | 111,515 | base | sí |
| 5 · Encargado de Sucursal (202) | Por cerrar, casos | 16 | 16 | base | sí |
| 5 · Encargado de Sucursal (202) | Críticos vencidos (con el rezago) | 26 | 26 | base | sí |
| 5 · Encargado de Sucursal (202) | Por resolver (día a día) | 20 | 20 | base | sí |
| 5 · Encargado de Sucursal (202) | Vencidos (sin el rezago) | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (202) | Rezago | 47 | 47 | base | sí |
| 5 · Encargado de Sucursal (202) | Esperando a la Directiva, casos | 16 | 16 | base | sí |
| 5 · Encargado de Sucursal (202) | Esperando a la Directiva RD$ | 3,305,786 | 3,305,786 | base | sí |
| 5 · Encargado de Sucursal (202) | Merma neta % | -6.31 | -6.31 | línea base | sí |
| 5 · Encargado de Sucursal (203) | Pérdida abierta RD$ | 30,196 | 30,196 | base | sí |
| 5 · Encargado de Sucursal (203) | Pérdida abierta, casos | 37 | 37 | base | sí |
| 5 · Encargado de Sucursal (203) | Por cerrar RD$ | 1,787,024 | 1,787,024 | base | sí |
| 5 · Encargado de Sucursal (203) | Por cerrar, casos | 23 | 23 | base | sí |
| 5 · Encargado de Sucursal (203) | Críticos vencidos (con el rezago) | 35 | 35 | base | sí |
| 5 · Encargado de Sucursal (203) | Por resolver (día a día) | 21 | 21 | base | sí |
| 5 · Encargado de Sucursal (203) | Vencidos (sin el rezago) | 2 | 2 | base | sí |
| 5 · Encargado de Sucursal (203) | Rezago | 73 | 73 | base | sí |
| 5 · Encargado de Sucursal (203) | Esperando a la Directiva, casos | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (203) | Esperando a la Directiva RD$ | 0 | 0 | base | sí |
| 5 · Encargado de Sucursal (203) | Merma neta % | -7.91 | -7.91 | línea base | sí |
| 6 · Directiva | Pérdida abierta RD$ | 1,201,619 | 1,201,619 | base | sí |
| 6 · Directiva | Pérdida abierta, casos | 71 | 71 | base | sí |
| 6 · Directiva | Por cerrar RD$ | 10,891,989 | 10,891,989 | base | sí |
| 6 · Directiva | Por cerrar, casos | 147 | 147 | base | sí |
| 6 · Directiva | Merma neta de 12 meses RD$ | -2,618,402 | -2,618,402 | línea base | sí |
| 6 · Directiva | Faltantes RD$ | -4,703,267 | -4,703,267 | línea base | sí |
| 6 · Directiva | Sobrantes RD$ | 2,084,865 | 2,084,865 | línea base | sí |
| 6 · Directiva | Decisiones de política que esperan | 1 | 1 | archivo | sí |
| 6 · Directiva | Casos dentro de esas decisiones | 16 | 16 | base | sí |
| 6 · Directiva | RD$ de esas decisiones | 3,305,786 | 3,305,786 | base | sí |
| 6 · Directiva | Pérdida abierta del 101 y 102 RD$ | 11,081 | 11,081 | base | sí |
| 6 · Directiva | Por cerrar del 101 y 102 RD$ | 8,951,495 | 8,951,495 | base | sí |
| 6 · Directiva | Críticos vencidos del 101 y 102 | 55 | 55 | base | sí |
| 6 · Directiva | Merma neta del 101 y 102 % | 0.22 | 0.22 | línea base | sí |
| 6 · Directiva | Pérdida abierta del 202 RD$ | 1,160,341 | 1,160,341 | base | sí |
| 6 · Directiva | Por cerrar del 202 RD$ | 111,515 | 111,515 | base | sí |
| 6 · Directiva | Críticos vencidos del 202 | 26 | 26 | base | sí |
| 6 · Directiva | Merma neta del 202 % | -6.31 | -6.31 | línea base | sí |
| 6 · Directiva | Pérdida abierta del 203 RD$ | 30,196 | 30,196 | base | sí |
| 6 · Directiva | Por cerrar del 203 RD$ | 1,787,024 | 1,787,024 | base | sí |
| 6 · Directiva | Críticos vencidos del 203 | 35 | 35 | base | sí |
| 6 · Directiva | Merma neta del 203 % | -7.91 | -7.91 | línea base | sí |
