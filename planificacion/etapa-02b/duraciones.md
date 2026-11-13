# Etapa 2 · Corte 1.1 · Cuánto dura una recepción

Calculado el 15/10/2026 con la extracción `20261015T093002` de la instantánea del WMS. Se repite con `python planificacion/etapa-02b/duraciones.py`; deja los parámetros en `turnos/parametros/duraciones.json`.

**Dato de arranque.** Las horas salen de `WMS_Logistica_Historial`, donde Logística **teclea a mano** la hora de llegada y de salida del camión, a veces al final del día. No son la atención del turno (que empieza cuando el encargado pulsa «Atender» y termina al crear la REC): incluyen la espera y la descarga. Sirven para arrancar el estimador; la recalibración con turnos completos las reemplaza.

## Limpieza

| Paso | Cantidad |
|---|---|
| Guardados en el historial | 434 |
| REC distintas (último guardado con las dos horas) | 328 |
| Descartadas: horas vacías o ilegibles | 121 |
| Descartadas: salida antes o igual que la llegada | 24 |
| Descartadas: más de 8 horas | 2 |
| Descartadas: REC sin líneas en la instantánea | 0 |
| **Quedan** | **181** |

## Medidas generales (minutos)

| n | Mediana | P25 | P75 | P90 | Promedio |
|---|---|---|---|---|---|
| 181 | 111.0 | 44.0 | 200.0 | 313.0 | 136.8 |

### Por almacén

| almacen | n | mediana | P75 | promedio |
|---|---|---|---|---|
| 101 | 139 | 111.0 | 200.0 | 137.3 |
| 202 | 14 | 194.0 | 240.8 | 194.1 |
| 203 | 28 | 85.0 | 135.2 | 105.7 |

### Por proveedor (ordenado por número de casos; la muestra alcanza desde 5)

| proveedor | n | mediana | P75 | lineas_mediana | muestra |
|---|---|---|---|---|---|
| PLASTIFAR SA | 109 | 133.0 | 257.0 | 3.0 | ok |
| COMERCIAL MIDA | 18 | 89.5 | 142.5 | 2.0 | ok |
| GRUPO PPF SRL | 12 | 42.0 | 62.2 | 2.0 | ok |
| INDUSTRIAS NIGUA S A | 7 | 96.0 | 145.5 | 2.0 | ok |
| MEGAPLAX , SRL | 6 | 76.0 | 116.5 | 5.0 | ok |
| BURDIEZ Y COMPANIA SRL | 4 | 35.0 | 45.8 | 2.0 | insuficiente |
| GRUPO FORMOSA INDUSTRIAL S R L | 4 | 77.5 | 112.5 | 1.0 | insuficiente |
| JUAN B. RODRIGUEZ | 4 | 15.0 | 20.2 | 1.5 | insuficiente |
| MEGA PLAX.S.R.L (2 ) | 4 | 38.0 | 45.8 | 1.0 | insuficiente |
| FUNDAS RODRIGUEZ | 3 | 121.0 | 154.5 | 1.0 | insuficiente |
| PAPENOR SRL | 3 | 200.0 | 218.0 | 1.0 | insuficiente |
| TERMO ENVASES | 3 | 131.0 | 155.5 | 1.0 | insuficiente |
| INDUSTRIA DE FIBRAS DOMINICANA SRL | 1 | 45.0 | 45.0 | 6.0 | insuficiente |
| INDUSTRIAS LIN SRL | 1 | 240.0 | 240.0 | 7.0 | insuficiente |
| R P HEALTH HI TECH DOMINICANA | 1 | 126.0 | 126.0 | 1.0 | insuficiente |
| STAR TEX SRL | 1 | 16.0 | 16.0 | 3.0 | insuficiente |

### Por tamaño

Por número de líneas de la REC:

| tramo | n | mediana | P75 |
|---|---|---|---|
| 1 línea | 58 | 85.0 | 167.0 |
| 2–3 | 58 | 95.5 | 178.8 |
| 4–6 | 37 | 120.0 | 300.0 |
| 7–10 | 18 | 156.5 | 236.2 |
| 11 o más | 10 | 139.5 | 304.5 |

Por unidades (recibidas según Logística; si no, esperadas):

| tramo_unidades | n | mediana | P75 |
|---|---|---|---|
| ≤50 | 23 | 30.0 | 63.0 |
| 51–150 | 26 | 61.5 | 114.0 |
| 151–400 | 80 | 106.0 | 163.8 |
| 401–1000 | 49 | 200.0 | 285.0 |
| >1000 | 3 | 330.0 | 347.0 |

Recta por mínimos cuadrados: **minutos = 104.6 + 9.0 × líneas** (R² = 0.07). Correlación minutos–unidades: 0.51.

## ¿Qué explica mejor la duración: el proveedor o el tamaño?

Parte de la varianza que explica cada agrupación (dentro de la muestra):

- proveedor (η²): 0.19
- tramo de líneas (η²): 0.07
- recta por líneas (R²): 0.07
- almacén (η²): 0.03

Error medio fuera de muestra (dejando cada caso afuera y prediciéndolo con el resto), en minutos:

- mediana general: 85.1
- mediana por proveedor (≥5, si no general): 83.0
- mediana por tramo de líneas: 84.4
- recta minutos = a + b × líneas: 85.7

El proveedor explica más dentro de la muestra porque hay muchos proveedores con pocos casos (cada uno «explica» sus propias filas); el error fuera de muestra es la comparación justa.

## Recomendación

- **Modelo: mediana general.** Es el que menos se equivoca fuera de la muestra, o el más simple cuando la diferencia no llega a 5 minutos.
- **Cómo lo usa el estimador:** la duración de un camión = la del modelo; si el proveedor tiene 5 o más casos y su mediana se aparta más de 15 minutos de la del modelo, se usa la del proveedor. Sin proveedor ni tamaño, la mediana general (111.0 min).
- **Redondeo** a 5 minutos en la hora que ve el chofer.
- **Recalibración:** cuando haya turnos completos (llegada, inicio y fin de atención, salida), `recalibrar.py` recalcula estos parámetros con esas horas exactas, por almacén, y reemplaza este archivo cuando un almacén junta 20 turnos completos. Propuesta: los lunes a las 06:00, con el modelo anterior como respaldo.
