# Motor de Investigación de Inventario

**Fases 1 y 4 entregadas.** Las fases 2 (endurecer la captura del WMS) y 3 (integración con SIC) esperan acceso.

Capa analítica sobre el WMS de conteos de DPE / Optimar.

No sustituye al WMS ni escribe nada en SIC. Lee el histórico de conteos, lo depura,
lo etiqueta y produce dos rankings de riesgo, una propuesta de priorización y un
conjunto de patrones con control estadístico.

---

## Para qué sirve

El sistema responde a una separación que el planteamiento original no hacía:

| | Señal | Acción |
|---|---|---|
| **Riesgo de inventario** | falla seguido **y el recuento lo confirma** | investigar |
| **Riesgo de medición** | falla seguido **y el recuento no lo reproduce** | corregir el proceso de conteo |

Mezclar ambos hace que se investigue lo que no hay que investigar. Sobre los datos
actuales, **solo el 40.4% de las diferencias detectadas se reproduce** al recontar.

---

## Uso

```bash
python main.py
```

Toma el export más reciente de `data/input/`. También acepta una ruta explícita:

```bash
python main.py "data/input/WMS_export_2026-09-15.xlsx"
```

### De dónde sale el export

Abre la hoja **APP - Registro Compras y Conteo Cíclicos** en Drive →
`Archivo` → `Descargar` → `Microsoft Excel (.xlsx)`, y déjalo en `data/input/`
con el nombre `WMS_export_AAAA-MM-DD.xlsx`.

### Qué produce

- `data/output/Tablero.html` — **empieza por aquí**: cuatro preguntas, en lenguaje llano
- `data/output/Investigacion_Inventario_<fecha>.xlsx` — 11 hojas, numeradas por orden de uso
- `data/expedientes.xlsx` — la cartera de casos (no se regenera, ver abajo)
- `data/almacen_analitico.db` — SQLite, consultable con `src/almacen.consultar()`

```python
from src import almacen
almacen.consultar("SELECT * FROM perfil_producto ORDER BY riesgo_inventario DESC LIMIT 20")
```

---

## Estructura

```
config.py              Todos los parámetros de negocio. Nada de umbrales en el código.
main.py                Pipeline de 9 pasos.
src/
  extract.py           Lectura del libro. Descarta la columna de contraseñas.
  quality.py           Banderas de calidad. Nada se borra, todo se marca.
  recuentos.py         Cadenas de recuento y etiquetado (la pieza central).
  perfil.py            Perfil por producto, normalizado por exposición.
  scoring.py           Los dos riesgos + priorización + Pareto.
  patrones.py          Subgrupos con z-test y corrección de Benjamini-Hochberg.
  expedientes.py       Cartera de casos y seguimiento de ajustes.
  tablero.py           El HTML legible.
  almacen.py           SQLite reconstruible.
  export.py            Excel, con nombres de columna en espanol.
```

---

## Decisiones de diseño

**El almacén analítico es desechable.** Se borra y se regenera en cada corrida.
No es el sistema de registro de nada: el conteo es del WMS, el movimiento es de
SIC. Por eso no hay respaldo ni migración que gestionar. La única excepción son los
expedientes, que sí persisten (ver abajo) y que pasarán a una hoja de Google
cuando llegue el panel de la Fase 4.

**Ninguna fila se elimina.** Cada línea lleva sus banderas y dos niveles de
aptitud: `apto_cantidad` y `apto_valor`. Una línea sin costo se puede analizar
en unidades aunque no se pueda valorar. Todo indicador declara su base.

**Todo se normaliza por exposición.** Discrepancias *por conteo*, nunca absolutas.
Si no, el ranking premia a los productos que más se cuentan, que son justamente
los que ya están vigilados.

**La tasa de confirmación va suavizada.** Un producto con una sola verificación
confirmada daría 100% y encabezaría cualquier ranking. Con `SUAVIZADO_K = 3` hace
falta evidencia real para separarse de la media global.

**Un patrón necesita significancia, no solo tamaño.** Cada subgrupo se compara
contra el resto con un z-test de dos proporciones y se corrige por comparaciones
múltiples. `MIN_N_SUBGRUPO` filtra antes: cinco conteos no son un patrón.

**La priorización incluye una cuota aleatoria** (`CUOTA_ALEATORIA = 0.20`). Es el
grupo de control. Sin ella el sistema solo aprende de lo que ya se mira, se
autoconfirma, y los productos donde probablemente está la pérdida real quedan
invisibles. La semilla es fija para que la propuesta sea reproducible y auditable.

---

## Decisiones de negocio pendientes

Están todas en `config.py` y ninguna bloquea la corrida:

1. **`TOLERANCIA_UNIDADES` / `TOLERANCIA_VALOR`.** Hoy en cero: una unidad de
   diferencia en un producto de RD$5 cuenta igual que en uno de RD$1,500. La hoja
   *ERI por tolerancia* muestra el efecto de cada nivel.
2. **Criterio de imputación 101 / 102** cuando el conteo conjunto arroja diferencia.
3. **`CUOTA_ALEATORIA`** — qué fracción de la capacidad diaria se destina al control.
4. **Quién cierra un expediente.** Si el mismo que investiga puede cerrar, no hay control.

---

## Límites conocidos

- **El código del WMS todavía no se auditó.** Falta confirmar cómo se calcula el
  ERI que publica su panel (36.8% frente al 28.5% medido aquí), y si el
  `Stock_Snapshot` del 101 suma el 102 en el software o lo compensan los contadores.
- **Sin SIC no hay movimientos.** Faltan las causas que dependen del kardex:
  traslado sin verificar, error de despacho, anulación incorrecta, error de sistema.
- **La cobertura del catálogo es del 34%.** 941 de 1,429 productos nunca se han
  contado. Ningún modelo predictivo puede hablar de ellos todavía.
- **Los conteos no son una muestra aleatoria.** Se disparan por recepción y por
  sospecha. La cuota aleatoria existe para empezar a corregirlo, pero el sesgo
  histórico sigue presente en todo lo calculado sobre el pasado.

---

## El repositorio y las reglas de trabajo (desde el 10/11/2026)

- **Dónde vive:** un repositorio **privado** de GitHub en la cuenta del usuario. Más adelante se transfiere a una organización de la empresa.
- **Qué nunca entra** (`.gitignore` y el gancho `.githooks/pre-commit`; en cada clon, una vez: `git config core.hooksPath .githooks`):
  - los `.env` (van `.env.ejemplo` y `turnos/.env.ejemplo`, solo con los nombres), `destinatarios.json` e `inventario_*.txt`;
  - las bases y los respaldos (`.db`, `.sqlite`, `.mdf`, `.ldf`, `.bak`), `data/`, `turnos/datos/` y los `logs/`;
  - los PDF y los CSV;
  - lo de más de 10 MB.
- **Al cerrar cada fase con los bancos en verde:**
  1. commit;
  2. etiqueta con el nombre de la fase (por ejemplo `etapa6-F2`);
  3. push de la rama principal y de la etiqueta.
- **La mudanza al servidor se hace desde una etiqueta,** nunca desde lo que haya en la carpeta de trabajo.
- **Las credenciales** (el token del bot, las claves, las contraseñas) viven solo en los `.env` y en las Script Properties. La autenticación con GitHub queda en el Git Credential Manager o en una llave SSH, nunca en el repositorio.

## Datos y seguridad

`data/` está en `.gitignore` y **no debe versionarse**: el export del WMS incluye
la pestaña de usuarios con contraseñas en texto plano. `extract.py` descarta esa
columna al leer, de modo que nunca llega al almacén analítico ni a los reportes.

---

## Expedientes (Fase 4)

`data/expedientes.xlsx` es el único archivo que **no se regenera**. Guarda lo que una
persona descubrió, y tiene que sobrevivir a todas las corridas siguientes.

**Contrato central del archivo:**

| Columnas | Quién escribe |
|---|---|
| `expediente_id`, riesgos, tasas, valores, `alerta_motor` | El motor, en cada corrida |
| `primera_deteccion`, `corridas_en_lista`, `dias_abierto`, `seguimiento` | El motor (ciclo de vida) |
| `estado`, `investigador`, `hechos_confirmados`, `indicios`, `hipotesis`, `causa_probable`, `nivel_confianza`, `accion_recomendada`, `accion_tomada`, `ajuste_realizado`, `numero_ajuste`, `fecha_resolucion`, `observaciones` | **Solo una persona. El motor nunca los toca.** |

Si el motor pisara una conclusión escrita a mano, el sistema dejaría de ser confiable y
nadie volvería a escribir nada en él. Antes de cada escritura se deja
`expedientes_respaldo.xlsx`.

La unidad es **producto × almacén**, no la línea de conteo: se investiga «este producto en
este almacén», y esa clave se mantiene estable entre corridas.

**Ciclo de vida automático:**
- Un producto que supera el umbral y no tiene expediente entra como `Detectada`.
- Uno que ya lo tiene solo actualiza sus campos de motor.
- Un expediente `Cerrada` cuyo producto vuelve a fallar pasa a `Reabierta` y suma
  `veces_reabierto`.
- Un expediente que deja de superar el umbral se conserva **si tiene trabajo humano
  encima**; si nadie lo tocó, se deja ir.

La cartera está topada (`MAX_EXPEDIENTES_POR_RIESGO`) porque un umbral suelto abría 222
casos: un equipo de auditoría atiende una cola, no un universo.

### Seguimiento de ajustes

La hoja *Sirvió el ajuste* responde la pregunta que da sentido al proyecto: tras ajustar un
producto, ¿el **siguiente** conteo de ese producto en ese almacén cuadró?

No se pregunta si «volvió a fallar alguna vez» — un producto contado ochenta veces falla
alguna vez por construcción, y la cifra saldría inflada. El siguiente conteo es la prueba
limpia. Resultado actual: **91.9% de los ajustes vuelve a dar diferencia en el siguiente
conteo**, con mediana de 19 días.

---

## Detectar la causa de una lista de productos

```bash
python analizar_lista.py 1003010011 2005020020
python analizar_lista.py mi_lista.txt      # un código por línea
python analizar_lista.py mi_lista.xlsx     # primera columna = códigos
```

Devuelve, por producto: **hechos comprobados**, **indicios**, **hipótesis ordenadas por
respaldo** con su nivel de confianza y su evidencia *en contra*, y la acción recomendada.

### Cómo decide

La confianza sale de la **fuerza** de la evidencia, no de cuántos datos la acompañan.
Que 2 de 33 recepciones no se exportaran es un indicio débil aunque venga rodeado de
otros hechos.

Y existe evidencia **en contra**: si el recuento dice que la diferencia no se reproduce,
eso no solo apoya «error de conteo» — debilita activamente cualquier causa que asuma que
la diferencia es real. Una causa puede bajar de nivel o quedar descartada.

### Qué alcanza hoy

| Causa | Estado |
|---|---|
| Error de conteo | ✅ vía cadena de recuentos |
| Error de recepción | ✅ vía exportación al ERP |
| Problema del sistema | ✅ vía existencia negativa |
| Pérdida física | ⚠️ candidata, no separable de despacho/traslado sin SIC |
| Error de conversión de empaque | ✅ implementada — **no dispara en estos datos** |
| Error de despacho · Traslado sin verificar · Anulación incorrecta | ❌ requieren el kardex de SIC |

Sobre los 273 productos con historial suficiente, **142 (52%) salen como «Diferencia no
explicada»**. No es un fallo del motor: es la mitad del catálogo esperando la Fase 3.

La prueba de conversión de empaque busca diferencias que caigan sobre múltiplos del
formato del producto (`10X100`, `40X25`). **No encuentra ninguna** — lo que argumenta en
contra de que las discrepancias vengan de contar cajas y registrar unidades. Se deja
implementada porque no cuesta nada y puede disparar con datos futuros.
