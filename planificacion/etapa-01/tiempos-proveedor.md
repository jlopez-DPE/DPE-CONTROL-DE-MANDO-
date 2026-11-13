# Etapa 1 · Parte B · Tiempos de llegada por proveedor

Medido el 14/10/2026 con Q2, Q3 y Q5 de `consultas.sql` (DPE, solo lectura) y las llegadas copiadas en la base local del cierre. Se repite con `python planificacion/etapa-01/tiempos_proveedor.py consultar` y después `medir`.

## Método

- **Universo:** OC de DPE con fecha de cabecera desde el 01/09/2025: Q2 trajo 560 (contando las viejas con líneas re-fechadas); se apartan 0 anuladas y las intercompañía ({'D PLASTICOS EDISON': 2, 'OPTIMAR IMPORTACIONES SRL': 26}), y quedan **531**.
- **Inicio:** la fecha de la cabecera (`TsupOrdenesCompras.Fecha`). El re-guardado no la cambia (hallazgo 1), así que solo se corrige en las OC **fuera de secuencia**: las OC son correlativas por sucursal, y una cabecera 7 o más días lejos de la mediana de sus cuatro vecinas de número no tiene la fecha de su creación; toma la de las vecinas y sale de las métricas limpias.
- **Llegada:** la primera REC del WMS que cita la OC (`Metadata_Ordenes`, sin las canceladas); si no hay, la primera entrada de compra del SIC ligada a la OC (`TsupRecepcionMercanciasDetalle.OrdenID`), con fuente «SIC».
- **Entregas parciales:** cuenta la primera llegada; el número de entregas va aparte.
- **Días:** calendario y hábiles (lunes a viernes, sin feriados, B7).
- **Solo DPE.** Optimar quedó fuera por decisión del 13/10.

## Hallazgos

1. **Qué cambia al re-guardar (B2).** La fecha de la cabecera **no** cambia: la serie 101 va en orden de número y fecha, con una sola excepción. Lo que se mueve es `FechaInicio` de las líneas, que es justo lo que filtra el WMS: 38 OC (7%) tienen alguna línea con fecha posterior a la cabecera, una mediana de 7.0 días después. Por sucursal: {'101': 30, '202': 4, '203': 4}; por proveedor: {'PLASTIFAR SA': 26, 'MEGAPLAX , SRL': 3, 'GRUPO PPF SRL': 2, 'INDUSTRIAS NIGUA S A': 2, 'BURDIEZ Y COMPANIA SRL': 1, 'INDUSTRIAS LIN SRL': 1, 'COMERCIAL MIDA': 1, 'MEGA PLAX.S.R.L (2 )': 1}; estado hoy: {'Abierta': 22, 'Completa': 16}. `MODIFICADO` de la cabecera no sirve de señal: cambia en 374 OC por cualquier guardado (cerrarla, por ejemplo). La observación está vacía en 530 de 531: la pista de los espacios no aparece (0).

   Las diez con las líneas más corridas:

| OrdenID | Proveedor | Sucursal | Fecha | lineas_hasta | dias_lineas | Lineas | Estado |
|---|---|---|---|---|---|---|---|
| 10102156 | PLASTIFAR SA | 101 | 15/01/2026 | 25/02/2026 | 41 | 24 | Abierta |
| 10102276 | INDUSTRIAS NIGUA S A | 101 | 19/06/2026 | 17/07/2026 | 28 | 5 | Completa |
| 10102141 | PLASTIFAR SA | 101 | 17/12/2025 | 08/01/2026 | 22 | 18 | Abierta |
| 10102250 | PLASTIFAR SA | 101 | 22/05/2026 | 12/06/2026 | 21 | 4 | Abierta |
| 10102138 | PLASTIFAR SA | 101 | 10/12/2025 | 31/12/2025 | 21 | 17 | Abierta |
| 10102350 | GRUPO PPF SRL | 101 | 09/09/2026 | 29/09/2026 | 20 | 4 | Completa |
| 20300272 | MEGA PLAX.S.R.L (2 ) | 203 | 19/08/2026 | 08/09/2026 | 20 | 2 | Completa |
| 20300268 | JUAN B. RODRIGUEZ | 203 | 01/06/2026 | 18/06/2026 | 17 | 3 | Abierta |
| 10102232 | MEGAPLAX , SRL | 101 | 13/04/2026 | 28/04/2026 | 15 | 9 | Completa |
| 10102180 | PLASTIFAR SA | 101 | 19/02/2026 | 06/03/2026 | 15 | 15 | Abierta |

   **Fuera de secuencia:** 1 OC ({'203': 1}) tienen una fecha de cabecera que no corresponde a su número (más de 3 días por delante de las tres siguientes o por detrás de las tres anteriores). Se corrigen con la fecha de las vecinas y se apartan de las métricas:

| OrdenID | Proveedor | Sucursal | Fecha | vecinas | dias_adelante | modificado | Estado |
|---|---|---|---|---|---|---|---|
| 20300272 | MEGA PLAX.S.R.L (2 ) | 203 | 19/08/2026 | 08/06/2026 | 72 | 22/09/2026 | Completa |

2. **Llegadas:** 459 OC con llegada (204 por el WMS, 255 por el SIC) y 72 sin llegada todavía. 0 tenían la llegada antes del inicio y se apartaron. Quedan 459 medibles, 458 sin las fuera de secuencia. Con más de una entrega: 129.
3. **Desfase WMS–SIC (B3):** en 191 OC con las dos fuentes, la entrada del SIC va 0.0 días después de la REC (mediana) y 2.0 en el P90; el 60.7% cae el mismo día.
4. **Contaminación (B8):** el mismo universo medido de cuatro maneras. La segunda fila es lo que mediría quien tomara la fecha de línea, como hace el WMS: ahí está la contaminación del re-guardado.

| universo | OC | mediana | P75 | P90 | promedio |
|---|---|---|---|---|---|
| todas, fecha de cabecera tal cual | 459 | 1.0 | 5.0 | 11.0 | 3.9 |
| todas, fecha de línea (como la ve el WMS) | 459 | 0.0 | 4.0 | 9.0 | 3.3 |
| sin fuera de secuencia (las que se usan) | 458 | 1.0 | 5.0 | 11.0 | 3.9 |
| solo las de líneas movidas, fecha de cabecera | 37 | 5.0 | 10.0 | 21.0 | 7.5 |

5. **Más de 30 días (B6):** 4 OC de 458 llegaron con más de 30 días; por sucursal: {'101': 2, '203': 2}.
6. **`FechaEntrega` de la cabecera:** llena en 531 de 531 OC.
7. **Foto de OC abiertas viejas (Q5):** 164 OC abiertas con más de 25 días, línea por línea en `foto_oc_abiertas.csv`.

## Por sucursal

| Sucursal | OC | mediana | P25 | P75 | P90 | promedio | pct_WMS | mediana_habiles | mas_de_30 |
|---|---|---|---|---|---|---|---|---|---|
| 101 | 259 | 1.0 | 0.0 | 5.0 | 10.2 | 4.1 | 48.3 | 1.0 | 2 |
| 202 | 89 | 1.0 | 0.0 | 5.0 | 10.2 | 3.3 | 48.3 | 1.0 | 0 |
| 203 | 110 | 0.0 | 0.0 | 3.8 | 11.0 | 3.9 | 32.7 | 0.0 | 2 |

## Por proveedor (sin re-guardadas), ordenado por número de OC

Columnas en días calendario; `tendencia` = mediana de los últimos meses menos la de los primeros. Muestra insuficiente: menos de 5 OC.

| Proveedor | Sucursales | OC | mediana | P25 | P75 | P90 | promedio | desv | pct_WMS | mediana_habiles | mas_de_30 | parciales | tendencia | muestra |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PLASTIFAR SA | 101, 202, 203 | 210 | 1.0 | 0.0 | 4.8 | 10.0 | 3.9 | 8.8 | 41.9 | 1.0 | 2 | 101 | 2.0 | ok |
| COMERCIAL MIDA | 101, 202, 203 | 55 | 1.0 | 0.0 | 3.5 | 7.0 | 3.3 | 10.0 | 56.4 | 1.0 | 1 | 8 | 1.0 | ok |
| GRUPO PPF SRL | 101, 203 | 22 | 0.0 | 0.0 | 6.8 | 8.9 | 4.3 | 8.3 | 50.0 | 0.0 | 0 | 6 | 6.5 | ok |
| MEGA PLAX.S.R.L (2 ) | 101, 203 | 22 | 0.0 | 0.0 | 2.0 | 6.9 | 2.1 | 3.4 | 40.9 | 0.0 | 0 | 3 | 0.0 | ok |
| MEGAPLAX , SRL | 101, 202, 203 | 22 | 0.0 | 0.0 | 2.0 | 5.8 | 1.7 | 3.3 | 31.8 | 0.0 | 0 | 3 | 2.0 | ok |
| TERMO ENVASES | 101, 202, 203 | 17 | 0.0 | 0.0 | 1.0 | 3.8 | 4.9 | 16.6 | 35.3 | 0.0 | 1 | 1 | 0.0 | ok |
| INDUSTRIAS NIGUA S A | 101, 202, 203 | 16 | 6.0 | 0.8 | 8.5 | 26.5 | 8.4 | 9.7 | 75.0 | 4.0 | 0 | 3 | 6.0 | ok |
| BURDIEZ Y COMPANIA SRL | 101, 202, 203 | 15 | 1.0 | 0.0 | 6.0 | 10.8 | 4.2 | 6.7 | 53.3 | 1.0 | 0 | 0 | -5.0 | ok |
| JUAN B. RODRIGUEZ | 101, 202, 203 | 14 | 0.0 | 0.0 | 0.8 | 2.0 | 1.6 | 4.3 | 35.7 | 0.0 | 0 | 0 | 0.0 | ok |
| INDUSTRIAS LIN SRL | 101, 202, 203 | 13 | 5.0 | 2.0 | 8.0 | 11.8 | 5.2 | 4.2 | 30.8 | 3.0 | 0 | 2 | -6.0 | ok |
| FUNDAS RODRIGUEZ | 101, 202 | 11 | 7.0 | 0.0 | 12.5 | 15.0 | 7.4 | 7.1 | 54.5 | 5.0 | 0 | 1 | -12.0 | ok |
| GRUPO FORMOSA INDUSTRIAL S R L | 101, 203 | 10 | 7.5 | 3.0 | 13.2 | 16.0 | 8.7 | 7.5 | 70.0 | 5.5 | 0 | 1 | -0.5 | ok |
| PAPENOR SRL | 101 | 8 | 4.5 | 2.0 | 6.2 | 7.0 | 4.2 | 2.2 | 50.0 | 2.5 | 0 | 0 | -0.5 | ok |
| HILARIO RAMIREZ CRUZ | 202 | 7 | 0.0 | 0.0 | 4.0 | 9.6 | 2.9 | 4.6 | 14.3 | 0.0 | 0 | 0 | 4.0 | ok |
| STAR TEX SRL | 101, 202, 203 | 6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 16.7 | 0.0 | 0 | 0 | 0.0 | ok |
| CASA CRUZ ABREU SRL | 101 | 3 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 33.3 | 0.0 | 0 | 0 |  | insuficiente |
| R P HEALTH HI TECH DOMINICANA - BIOFACTORY | 101 | 3 | 1.0 | 0.5 | 3.0 | 4.2 | 2.0 | 2.2 | 33.3 | 1.0 | 0 | 0 | 4.5 | insuficiente |
| CHASE INTERNACIONAL S A | 101 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 | 0 |  | insuficiente |
| DESECHABLES G & G SRL | 203 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 | 0 |  | insuficiente |
| INDUSTRIA DE FIBRAS DOMINICANA SRL | 101 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0 | 0.0 | 0 | 0 |  | insuficiente |
| JURAFT COMERCIAL SRL | 101 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0 | 0.0 | 0 | 0 |  | insuficiente |

El detalle por proveedor × almacén, con todas las métricas de B4, está en `tiempos_proveedor.csv`.

## Recomendación para el aviso

- **Lo primero que hay que saber:** la OC **no anuncia** la llegada: la mitad de las OC llega el mismo día o al siguiente de crearse, y tres de cada cuatro antes de una semana. Compras la crea cuando el camión ya está por llegar. No se puede «avisar al almacén uno o dos días antes» con la fecha de la OC; lo que sí se puede es listar las OC abiertas recientes como llegadas probables.
- **Estadístico:** la ventana **P25–P75** del proveedor (días calendario desde el inicio), y la mediana como día más probable. El promedio no sirve: las OC eternas lo arrastran.
- **Sin muestra** (menos de 5 OC): la ventana general de la sucursal.
- **Llegadas esperadas del día** (corte 1.1): una OC abierta sin llegada «puede llegar hoy» mientras su edad no pase del P75 del proveedor; entre el P75 y el P90 va como «pendiente»; pasado el P90, «atrasada», y deja de mostrarse. Las OC con líneas movidas se cuentan por la fecha de la cabecera, no por la de la línea.
- **Dato de arranque:** `turnos/parametros/llegadas.json` guarda la ventana general y la de cada proveedor con muestra; lo leerá el servicio. Se recalcula corriendo este script.
