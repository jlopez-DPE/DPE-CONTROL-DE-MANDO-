# Instalar «Control de Ajuste de inventario» (antes «Cartera Reincidente») y los demás módulos en el WMS original

Un reporte nuevo en el Centro de Reportes. Lee los ajustes del ERP en las dos
empresas por el mismo middleware que ya usa el WMS, sobre el rango que se
elija, y dice de lo que ya se ajustó cuál se está tapando en vez de
resolverse. **No necesita nada más**: ni servidor, ni archivos externos, ni
configuración nueva — usa las mismas Script Properties de conexión al SIC.

---

## 0. Dos módulos, independientes

| Módulo | Qué añade | Archivo |
|---|---|---|
| ⚖️ **Control de Ajuste de inventario** (antes Cartera Reincidente) | Un reporte nuevo en el Centro de Reportes | `Controller_Cartera.gs` |
| 🧭 **Saldos negativos y descuadres** | Kardex en negativo, saldo guardado que no cuadra con su kardex y desde cuándo | `Controller_Saldos.gs` |
| 🔎 **Expediente de producto** | El motor de investigación sobre un artículo: qué le pasó y por qué, con veredicto | `Controller_Expediente.gs` |
| 📦 **Capa de sobreventa** | Tres columnas (EXISTÍA, QUEDÓ, SOBREVENTA) y dos KPIs en la Auditoría de Packing que ya existe | `Controller_Sobreventa.gs` |
| 🛡️ **Auditoría Entradas ERP** | La misma opción del menú, ahora recepción del WMS contra la compra del ERP renglón a renglón, con la factura al lado | `Controller_AuditoriaRecepciones.gs` |
| 🔒 **Privacidad de la IA** | Nada de la empresa llega a la IA tal cual: productos, clases, almacenes, proveedores y documentos van como fichas, y la respuesta vuelve traducida (ver «`Controller_IA.gs`» en la sección 2) | `Controller_IA_Privacidad.gs` |

Se instalan por separado. La capa de sobreventa se explica al final.

## 1. Un archivo nuevo

Crear en el proyecto de Apps Script **`Controller_Cartera.gs`** con el
contenido de `Controller_Cartera.js`. Trae el reporte, el cálculo, el
clasificador de motivos y sus auxiliares.

## 2. Unas líneas en archivos existentes

### `Controller_Reportes.gs` — dar de alta el reporte

Buscar `_REPORTES_PERMITIDOS` (cerca de la línea 2772) y añadir las claves
al final de la lista:

```js
  'getReporteAuditMovimientos':1, 'getReporteDevolucionesRetro':1, 'getReporteNotasRetro':1,
  'getReporteCarteraReincidente':1
};
```

Sin esto el dispatcher lo rechaza: «Reporte no permitido».

Y en `_stripMoney`, junto a la línea de `ajustesERP`, una más para que la
evolución de la Cartera no le muestre dinero a quien no tiene permiso:

```js
if (res.evolucion) { stripArr(res.evolucion.anios); stripArr(res.evolucion.meses); }
```

### `View_Monitor.html` — la opción del selector

Dentro de `<optgroup label="── Conteos WMS ──">`, debajo de
`seg_conteos`:

```html
<option value="cartera">⚖️ Control de Ajuste de inventario</option>
```

### `JS_Monitor.html` — dos cosas

**a)** En el `switch(type)` de `generarReporte`, junto a los demás `case`:

```js
case 'cartera':         funcName = 'getReporteCarteraReincidente'; title = '⚖️ Control de Ajuste de inventario'; break;
```

**b)** En `REPORT_COL_DEFS`, las definiciones de columnas: copiar los bloques
el bloque `cartera: [...]` de este proyecto.

**c)** Solo para la Cartera — su vista propia. En el `if / else if` que elige
renderizador (justo antes del `else { renderReportTable(...) }`), añadir:

```js
} else if (type === 'cartera') {
    renderTablaCartera(currentReportData, res.kpis || {}, res.resumen || {}, res.nota || '', res.evolucion || null);
```

Y copiar el bloque completo `// --- RENDERIZADO CONTROL DE AJUSTE DE INVENTARIO`
de este proyecto (desde `let carteraData` hasta el final de `_carteraRender`),
pegándolo junto a los demás renderizadores. Si el WMS ya tenía el bloque de la
Cartera, **se reemplaza entero**. Es autocontenido: pinta sus tarjetas, el
Pareto, la evolución, el árbol Línea → Clase → Subclase → Producto (con
conmutador a lista) y el detalle desplegable. Sin él, el reporte se muestra
igual, pero como tabla plana, sin Pareto y sin árbol.

> Los nombres internos no cambian: el tipo sigue siendo `cartera` y la función
> `getReporteCarteraReincidente`. Así el permiso en `_REPORTES_PERMITIDOS` y la
> IA siguen funcionando sin tocarlos.

### `Controller_IA.gs` — solo si el WMS ya tiene la capa de IA

La capa de IA nunca manda el reporte a NVIDIA: manda un **digesto** y traduce
la respuesta al volver. Con este cambio, **nada de la empresa viaja tal cual**:
productos, clases, líneas, almacenes, empresas, proveedores, clientes, usuarios
y documentos van como fichas, y lo que escribió el personal no viaja.

La capa que traía el WMS (la copia de `Desktop\WMS` del 09/09/2026 y el clon
son iguales) solo ponía los montos en bandas, los usuarios como fichas y
descartaba columnas por su nombre exacto (DOC, FACTURA, CODIGO…). Todo lo demás
salía tal cual. Sonda del 16/09/2026 con datos reales:

| Reporte | Qué salía hacia la IA antes |
|---|---|
| Todos | Descripción del producto, clase, línea y almacén en cada fila; «Optimar / D Plásticos Edison» en el prompt |
| Auditoría de Recepciones | Además, 7 nombres de proveedor, 25 NCF, 50 enlaces de Drive a facturas escaneadas, 35 IDs de recepción y 148 números de orden, entrada y factura |
| Expediente de producto | Sin ajustes en la ventana, la IA no corría («Genera primero un reporte con datos»). Con ajustes, las observaciones del ERP iban crudas, con números de movimiento y de factura |
| Cartera Reincidente | Además, «Toma física RD$» con la cifra exacta y los motivos escritos por el personal, con el nombre de una colaboradora y un cliente entre paréntesis |

**a) Un archivo nuevo: `Controller_IA_Privacidad.gs`**, con el contenido de
`Controller_IA_Privacidad.js`. Trae tres piezas:

- `_iaMascara`: cambia cada dato de la empresa por una **ficha**, en las
  columnas y dentro de los textos del motor: `Producto-N`, `Art-N` (código),
  `Clase-N`, `Linea-N`, `Almacen-N`, `Empresa-N` (Empresa-1 es DPE y Empresa-2
  es OPT), `Proveedor-N`, `Cliente-N`, `Usuario-N`, `Vehiculo-N`, `Doc-N`,
  `Conteo-N`, `NCF-N`. Lo que escribió el personal (observaciones, motivos,
  citas) se cambia por su **lectura**: qué declara (cruce, error, provisional…),
  con el lector del Expediente o las familias de la Cartera. Quita enlaces,
  correos, teléfonos y cédulas. Pone los montos en bandas, o los quita sin
  permiso de moneda. Si algo escrito por el personal se colara en un texto,
  omite lo que sigue a «cliente», «colaborador», «a nombre de», «validado
  por», «colmado», «farmacia»… y cambia por su ficha a las personas de la hoja
  `WMS_Usuarios`, sin las cuentas de área.
- `_iaVerificarValores`: segunda barrera, sobre **valores**. Aborta antes de
  llamar a NVIDIA si queda un enlace, un correo, un NCF, un ID de conteo, un
  número de documento, un monto exacto, un almacén, el nombre de la empresa o
  un producto, clase, línea, proveedor, cliente o usuario de la leyenda. El
  mensaje dice qué y dónde, nunca el valor.
- `_iaDigestoPropio`: Cartera, Expediente y Auditoría de Recepciones arman su
  propio digesto y su propio prompt. Los demás reportes (Saldos incluido) van
  por el digesto genérico, que usa la misma máscara.

Los digestos propios viven en su módulo, al final del archivo:
`_carteraDigestoIA` / `_carteraPromptIA` en `Controller_Cartera.gs`,
`_expDigestoIA` / `_expPromptIA` en `Controller_Expediente.gs` y
`_recepDigestoIA` / `_recepPromptIA` en `Controller_AuditoriaRecepciones.gs`.
Se instalan con el módulo; si la Cartera ya estaba instalada, copiar de nuevo
esas dos funciones.

**b) Cambios en `Controller_IA.gs`.**

1. Reemplazar `_iaReVincular` y `_iaDigestoReporte` enteros por los de
   `Controller_IA.js` del clon. `_iaReVincular` traduce en un solo pase: la
   versión anterior convertía «Usuario-10» en el usuario 1 seguido de un 0, y
   ahora tolera «Almacén-1» o «Línea-2» con acento. `_iaDigestoReporte` pasa
   cada fila por la máscara y recibe `opciones` como quinto parámetro.

2. En `iaSugerenciasReporte`: la firma recibe `extra` al final
   (`function iaSugerenciasReporte(token, tipo, titulo, kpis, data, extra)`).
   La validación de datos pasa a:

```js
    var hayDatos = (data && data.length) || (tipo === 'expediente' && extra && extra.ficha);
    if (!hayDatos) return JSON.parse(JSON.stringify({ success: false, error: 'Genera primero un reporte con datos.' }));
```

   El paso 3 (el digesto) pasa a:

```js
    var propio = typeof _iaDigestoPropio === 'function'
      ? _iaDigestoPropio(tipo, kpis, data || [], extra, { conDinero: _tokenPuedeVerMoneda(token) }) : null;
    var dg = propio || _iaDigestoReporte(tipo, titulo, kpis, data, { conDinero: _tokenPuedeVerMoneda(token) });
    if (typeof _iaVerificarValores === 'function') _iaVerificarValores(dg.digesto, dg.leyenda);
```

   Justo después de armar `system` y `user` del prompt genérico:
   `if (propio) { system = propio.system; user = propio.user; }`. El bloque
   `if (tipo === 'cartera' && typeof _carteraDigestoIA === 'function') {…}` que
   se había añadido con la Cartera **se borra**: ahora lo hace `_iaDigestoPropio`.

3. El prompt genérico ya no nombra a la empresa y explica las fichas. Copiar
   `system` y la última línea de `user` del clon.

4. `IA_DISCLAIMER`:
   `'Sugerencia generada por IA sobre datos AGREGADOS y ANONIMIZADOS: la IA vio fichas en lugar de productos, clases, almacenes, empresas, proveedores, usuarios y documentos, y montos en bandas; lo que ves ya está traducido. Es orientativa; validar con el criterio operativo/gerencial.'`

**c) `JS_Monitor.html`, en `pedirSugerenciasIA`.** El Expediente no vive en
filas: va completo y el servidor lo maquilla. Cambiar la validación de datos
por:

```js
        const extraIA = currentReportType === 'expediente' && expedienteRes && expedienteRes.ficha ? expedienteRes : null;
        if ((!currentReportData || currentReportData.length === 0) && !extraIA) return alert('Genera primero un reporte con datos.');
```

y agregar `extraIA` como último argumento de
`runGoogleScript('iaSugerenciasReporte', …, currentReportData, extraIA)`.

**Qué viaja y qué no**

| Viaja tal cual | Viaja como ficha o lectura | No viaja |
|---|---|---|
| Cantidades, fechas, días, porcentajes | Producto, código, clase, línea (`Producto-N`, `Art-N`, `Clase-N`, `Linea-N`) | Enlaces a facturas y fotos (solo «sí» o «no») |
| Unidad de medida (fardo, cajas) | Almacenes y empresas (`Almacen-N`, `Empresa-N`) | Correos, teléfonos, cédulas |
| Estados, causas, pruebas y veredictos del motor | Proveedores, clientes, usuarios (`Proveedor-N`, `Cliente-N`, `Usuario-N`) | Montos exactos (bandas, y ni eso sin permiso de moneda) |
| | Documentos, NCF, conteos (`Doc-N`, `NCF-N`, `Conteo-N`) | El nombre de la empresa en el prompt |
| | Lo que escribió el personal, como su lectura («declara_cruce», «Cruce entre productos ×2») | El texto que escribió el personal |

La respuesta vuelve traducida: NVIDIA vio «anular el envío Doc-1 y recontar
Art-1 (Producto-1) en el Almacen-1», y el usuario lee «anular el envío
10102268 y recontar 001009020011 (SERVILLETAS AGUILA 10X400 - FARDOS) en el 101».

**Cómo se probó.** `banco_privacidad_ia.js` corre `iaSugerenciasReporte` de
punta a punta con datos reales de los cuatro reportes (16 casos de Expediente,
recepciones de enero a agosto, Cartera, Saldos 101 y 203) y busca en lo que
sale 372 productos, 23 clases, 3 líneas, 176 marcas, 22 proveedores, los
almacenes, la empresa y el comienzo de 1,050 observaciones del personal:
cero fugas en 140 pruebas.

**Lo que no se puede prometer.** Un número de almacén suelto en un texto sin
nada que diga que es almacén se deja pasar, porque puede ser una cantidad
(«el ERP entró 202 más»). Y la máscara de texto es la segunda línea de
defensa: la primera es que el texto del personal no viaja.


## 3. Mostrar los avisos (recomendado, sirve para todos los reportes)

El backend devuelve `avisos` y el Monitor no los pintaba: se perdían los
mensajes de dato descartado y de rango invertido.

En **`View_Monitor.html`**, justo ANTES de
`<div ... id="reporte-result-container">`:

```html
<div id="reporte-avisos" class="hidden shrink-0"></div>
```

Tiene que ser **hermano** del contenedor, no hijo: cada renderizador hace
`container.innerHTML = ...` y lo borraría.

En **`JS_Monitor.html`**, después de `renderKPIs(res.kpis);`:

```js
renderAvisos(res.avisos);
```

Y copiar la función `renderAvisos` de este proyecto (está justo encima de
`renderReportTable`).

---

## Qué hace ⚖️ Control de Ajuste de inventario

Antes se llamó «Cartera Reincidente». Victor lo renombró el 2026-09-17 porque
el nombre se leía como cartera de clientes.

Sobre el rango elegido, y filtrable por sucursal, lee del ERP los ajustes de
las clases 8, 9, 17, 18, 19 y 23 en **las dos empresas** y deja una fila por
artículo **ajustado, desde un solo ajuste**. Hasta el 2026-09-17 el piso era
de 3 ajustes, y eso escondía el cruce más común: un artículo con tres salidas
compensado por UNA entrada en el de al lado. Con el piso en uno, del 01/01 al
16/09/2026 entran 481 artículos (177 con 3 o más, 220 con dos, 84 con uno), y
aparecen cruces como la bandeja PC-751 transparente, con un solo ajuste de −17,
contra la de base negra con +16.

La cifra que justificó el reporte: en dic-2025 a sep-2026, 180 artículos
reincidentes concentraron el 58% de los renglones de ajuste y el **90% del
dinero**. Un ajuste cierra la diferencia en el libro; no cierra la causa.

### Qué clase lleva dinero a dónde

| Clase | Cuenta como ajuste | Entra en la pérdida y el Pareto |
|---|---|---|
| 17 / 18 manuales, 19 averías | sí | **sí** |
| 8 / 9 tomas físicas | **sí** | **no** — su dinero no entra en las tarjetas |
| 23 decimales | no | no |

Las tomas físicas son 28 documentos en cuatro años con el 46% de todo el
dinero ajustado: un inventario general descarga el día del conteo meses de
deriva acumulada, y meterlo en la pérdida del período miente sobre *cuándo*
se perdió. Que el artículo salga con diferencia en el general sí es señal de
que se repite, así que cuenta como ajuste. Su dinero se ve solo en el detalle
de cada artículo («Toma física (aparte)»); la tarjeta de toma física se quitó
el 2026-09-17.

Los decimales son redondeo (RD$ 5,023 en cuatro años) y quedan fuera de todo
— salvo el vigilante: una línea de clase 23 que mueva una unidad entera o
RD$ 500 dispara un aviso con el documento. En cuatro años habría saltado tres
veces, dos de ellas dos fardos enteros de pañales entrados «por decimales».

### Las dos enfermedades que se ven iguales

**Índice de compensación** = 1 − |suma de ajustes| ÷ suma de |ajustes|

| Cerca de… | Qué pasa | Qué se hace |
|---|---|---|
| **1** (Ruido) | El saldo vuelve solo. La mercancía nunca se movió, se confundió. | Etiqueta y ubicación |
| **0** (Sangría) | Va en una sola dirección: se pierde, o migra a otro código. | Conteo ciego y auditoría |

Sin este índice los dos casos salen idénticos en la tabla y reciben la misma
acción, que para uno de los dos es la equivocada.

### El gemelo espejo

Dentro de la familia (los seis primeros dígitos del código) se busca el
artículo cuyo neto es el opuesto, y solo se declara si la magnitud coincide
dentro del 25%. Sin esa tolerancia cualquier par de signos contrarios
«coincide» y la tabla se llena de hallazgos falsos.

Con gemelo confirmado la mercancía **no se perdió**: está en el código de al
lado. Por eso el gemelo manda sobre la pérdida y esos casos van a amarilla, no
a roja. Se invierte con `GEMELO_SOBRE_PERDIDA = false`.

### Lo que se ve

Tres tarjetas que cuadran entre sí, cada una con la frase que explica su
número (las frases no llevan montos, para quien no tiene permiso de moneda):

| Tarjeta | Qué es |
|---|---|
| Pérdida real del período | El neto de todos los artículos ajustados: manuales y averías |
| Ajustes positivos (+) | Lo que entró por ajuste: sobrantes que se subieron al sistema |
| Ajustes negativos (−) | Lo que salió por ajuste o avería: faltantes que se bajaron |

Positivos más negativos da la pérdida real. Del 01/01 al 16/09/2026:
RD$ 2,068,346 − RD$ 2,789,836 = −RD$ 721,490. Antes estaban «Movimiento sin
pérdida» (el bruto de los amarillos, una cifra grande y positiva que escondía
la pérdida), «Toma física RD$» y «Ataca primero»; se quitaron el 2026-09-17.
Las claves llevan «RD$» al final para que `_stripMoney` las oculte; el Monitor
muestra el rótulo sin ese sufijo.

Debajo, el Pareto: los diez de mayor pérdida con su % individual y acumulado.
Y la tabla de nueve columnas: artículo, clase, ajustes, **neto en unidades**,
cada cuántos días, impacto, criticidad, posible causa y acción —la acción como
etiqueta corta («Conciliar docs», «Separar productos», «Rastrear tránsito»,
«Ligar al conteo», «Conteo ciego», «Vigilar»)—. El Excel exportado lleva
línea, clase, subclase, neto en unidades y el texto completo de la acción.
Clic en una fila abre el detalle: qué está pasando en texto, qué hacer, los
ajustes uno por uno con su fecha, la subclase y las métricas secundarias.

### La causa se construye con los datos de la fila, o se dice que no hay

| Causa | Qué la prueba |
|---|---|
| Se confunde con su gemelo | El neto opuesto está en el hermano de familia |
| Corrección que se deshizo | Dos ajustes se anulan en ≤3 días, misma magnitud |
| El saldo regresa solo | Compensación > 75% |
| Se corrige a mano | 3 ajustes o más, y ≥60% digitados en vez de salir de una toma física. Con uno o dos ajustes no hay hábito |
| **No determinada** | Ninguna de las cuatro. Se dice; no se rellena. |

La cantidad fraccionaria **no** es causa: el 68% de los reincidentes se ajusta
en fracciones, pero el 46% de los no reincidentes también. Va en el detalle
como señal secundaria con esa tasa base al lado, solo para los artículos de 3
ajustes o más; la base son los de uno o dos.

> **«Se corrige a mano» no significa «no contaron».** La clase del movimiento
> dice cómo ENTRÓ el ajuste al sistema, no si alguien contó: las clases 8 y 9
> las postea el propio proceso de toma física, las demás las teclea una
> persona — que puede haber contado igual. De hecho **38 de 415 ajustes
> manuales citan un conteo en su motivo**. Por eso la fila cuenta cuántos lo
> citan y el detalle marca cada renglón con su origen; el problema real es de
> trazabilidad, no de disciplina: el ajuste no queda ligado al documento del
> conteo que lo respalda.

### El árbol Línea → Clase → Subclase → Producto

La vista por defecto. Las líneas nacen abiertas y las clases cerradas: la
primera pantalla es el resumen por clase —artículos, ajustes, impacto, el
semáforo en miniatura y la causa dominante— y se abre la clase que interese;
sus subclases nacen abiertas. La Línea solo tiene tres valores (es la marca);
la Clase agrupa el problema; la Subclase separa lo que dentro de una clase se
confunde (pañales CENTURION, CINTURIN, UNDERPAD; wipes de 40 y de 60 GSM). El
botón «Lista» devuelve la tabla plana.

La subclase sale de `TinvClasesSub`, cuya llave es **doble**: `ClaseID` +
`ClaseSubID`. Con `ClaseSubID` sola, la subclase 1 de cada clase se mezcla con
todas las demás. Medido el 2026-09-17: el 100% de los 1,643 artículos de cada
empresa tiene subclase válida.

Los productos se ordenan por el **valor absoluto del neto en unidades**, el
mayor arriba: un sobrante y un faltante del mismo tamaño quedan uno al lado del
otro y el cruce se ve sin buscarlo. En la fila de la subclase se suma el neto
de sus artículos (en la clase o la línea no, porque mezclaría cajas con
fardos). Los grupos siguen ordenados por impacto en dinero.

### La evolución: cómo va, por mes y por año

Debajo del Pareto. Para cada período, con cada nivel por su nombre (antes la
columna «Ajustes» contaba renglones y se leía como documentos o productos):

| Columna | Qué cuenta |
|---|---|
| Docs. de ajuste | Documentos de ajuste distintos |
| Productos ajustados | Códigos de artículo distintos; Δ los compara con el mes anterior |
| Productos (+) / (−) | De esos, cuántos cerraron el período con neto positivo o negativo en unidades. **No suman los productos ajustados**: el que subió y bajó por igual cierra en cero y no entra en ninguna de las dos |
| % real | Renglones que son problema real, sobre los renglones con motivo |
| RD$ neto real | El neto de lo real |
| Causa predominante | La familia de motivo que más se repite entre lo real |
| Producto más afectado (unidades) | El de mayor neto absoluto, en la unidad de medida del artículo: «−17 fardos», «−100 cajas» |

Se quitaron «RD$ bruto» y «RD$ neto» el 2026-09-17. Conmutador «Por mes / Por
año»; por año, cada métrica contra el mismo tramo del año anterior.

### La unidad de medida, y los documentos que no son mercancía

La unidad sale del catálogo (`TinvMedidas`, por `MedidaID`) y se escribe en
plural y en minúscula: «fardos», «cajas», «unidades». Viene en singular, en
mayúscula y a veces con un salto de línea pegado («PAQUETES
»), así que pasa
por `_carteraUnidad`. Se muestra junto al neto de cada artículo, en el detalle y
en el producto más afectado de la evolución; en la fila de una subclase solo
aparece si todos sus artículos miden igual.

`CARTERA_EXCLUIDOS` descarta documentos que el ERP registró como ajuste pero no
son movimiento de mercancía, con su **empresa y su fecha** (los números de
documento se repiten entre años). El reporte lo dice en los avisos. El primero
lo pidió Victor el 2026-09-18:

| Documento | Qué era | Efecto |
|---|---|---|
| 10102793 · DPE · 08/05/2026 | Reversión de los documentos 10104626 y 10104628 «como parte del proceso de actualización de precios»: 73 artículos con una unidad cada uno | Su entrada fue una compra (clase 2, fuera del reporte) y su salida un ajuste, así que solo se veía la mitad negativa: RD$ 188,695 y 70 productos de más en mayo |

Del 01/01 al 16/09/2026, descartarlo baja la pérdida real de −RD$ 721,490 a
−RD$ 532,795 y deja mayo en 24 productos ajustados en vez de 94.

Lo que hay detrás son dos cosas nuevas en `Controller_Cartera.gs`:

- **`CARTERA_MOTIVOS`**: 23 familias de motivo derivadas del vocabulario real
  de 1,897 documentos (2023–2026), en orden de desempate y tolerantes a la
  ortografía del almacén («cruse», «provicional»). Espejo exacto de
  `clasificar_motivos.py`; verificado renglón por renglón.
- **`CARTERA_MOTIVO_REAL`**: qué familias son ruido. Es la decisión de
  Victor, no un criterio del módulo: averías, decimales, promociones,
  devoluciones y traslados tienen clase propia en el ERP; error de factura,
  cambio a cliente y corrección de un ajuste anterior no dicen nada del
  inventario. Todo lo demás es real — incluidas las entradas provisionales,
  que resultaron ser RD$ 2.95M nunca reversados.

Solo entran renglones **con motivo escrito**. Las tomas físicas (clases 8 y
9) van en blanco el 100% de las veces y se cuentan aparte, para que nadie lea
el total como si fuera todo.

### Lo que dice quien ajustó

Al abrir un artículo aparece el motivo que se escribió en el ERP al hacer
cada ajuste, ya limpio. Es la pieza que la IA más aprovecha, y la que a un
gerente le dice en una línea si el ajuste fue un cruce, un provisional o un
decomiso.

### La criticidad

Gana la primera regla que aplica:

1. 🟡 Tiene gemelo espejo → etiquetado y segregación
2. 🔴 Pérdida por encima del umbral → auditoría y conteo ciego
3. 🟡 Compensación > 75% → etiquetado y segregación
4. ⚪ 3 ajustes o más, y 60% o más manuales → contar antes de corregir
5. 🔵 El resto → vigilancia

El **umbral de pérdida alta** no está escrito en el código: es el corte de
Pareto al 80% de la ventana que se consultó. Un número fijo sirve para un rango
y miente en el siguiente.

### Dos cosas que conviene saber antes de presentarlo

**El 101 y el 102 se consultan juntos** aunque se elija uno. Son el mismo
almacén con libros separados por empresa; pedir uno solo devuelve media
historia y no avisa. El reporte lo dice en los avisos cuando pasa.

**«Ajustes sin causa registrada» no mide indisciplina.** Las clases 8 y 9 —las
que nacen de un conteo— van sin observación el 100% de las veces porque el ERP
no pide motivo ahí; los manuales sí la traen casi siempre. El KPI viene con el
desglose al lado a propósito: sin él, el número acusa a quien no es.

> Este reporte es el espejo de `informe_cartera.py`, que produce el mismo
> cálculo en Excel (`Control_de_Ajuste_de_inventario_<desde>_a_<hasta>.xlsx`, hojas
> Resumen y Detalle). Verificado fila por fila del 01/01 al 16/09/2026: mismos
> 472 artículos, mismos ajustes, neto en unidades, unidad de medida, impacto,
> acción, gemelo, línea, clase y subclase, y la misma nota. El Excel no tiene la evolución por
> mes y año. Si un día se cambia uno, hay que cambiar el otro.
>
> Al compararlos aparecieron dos bordes de coma flotante en el gemelo, que se
> corrigieron en los dos: en empate de magnitud gana el de más dinero movido
> (dos vasos de −1.05 exactos), y «dentro del 25%» incluye el 25% (+4 contra
> −3). Con eso, del 01/01 al 16/09/2026 quedan 166 amarillas y 287 en vigilancia.

---

---

## Capa de sobreventa en la Auditoría de Packing

Un packing dice qué se pidió, qué se montó y qué se facturó. No dice si el
almacén **tenía** eso cuando se generó. La capa reconstruye la existencia que
el SIC mostraba ese día y marca **SOBREVENTA** cuando lo despachado (montado
o facturado, lo mayor) superó lo disponible (existencia al inicio del día +
entradas de ese día). Viene del módulo `Existencias.js` del proyecto de
auditoría; misma definición, verificado artículo por artículo, con una
diferencia: **el 101 y el 102 se miran juntos**. Son el mismo edificio con dos
libros, y la mercancía comprada por Optimar se traslada al 101 el día de la
factura, no el día del packing. Mirar solo el 101 marcaba como sobreventa el
pañal PULL XL del packing 10102431 (03/09/2026): el 101 tenía 0.4 fardos, el
102 tenía 44 desde el día anterior, y se despacharon 8. Los traslados
internos 101↔102 (clases 27–30) no cuentan como entradas del día cuando se
miran juntos. El 202 y el 203 van solos.

Columnas: **EXISTÍA** (en el edificio, al inicio del día del packing; el
tooltip dice cuánto había en cada libro), **QUEDÓ** (existía + entradas del
día − despachado en esa línea; coincide con el «balance final» del reporte de
movimientos del SIC cuando ese despacho fue lo único del día) y
**SOBREVENTA** (QUEDÓ < 0).

### Instalación

1. Crear **`Controller_Sobreventa.gs`** con el contenido de `Controller_Sobreventa.js`.
2. En `Controller_Reportes.gs`, dentro de `getReportePackingList`, sustituir el
   `return { kpis: {...}, data: data };` final por:

```js
var kpis = { "En Ruta": kpiEnRuta, "Alertas Audit": kpiAlertas, "Descartados": kpiDescartados };
var sobre = (typeof _sobreventaEnriquecer === 'function') ? _sobreventaEnriquecer(data, fIni, fFin, suc, config) : null;
if (sobre) { kpis['Packings con sobreventa'] = sobre.packings; kpis['Líneas sobrevendidas'] = sobre.lineas; }
return { kpis: kpis, data: data, avisos: sobre ? sobre.avisos : [] };
```

3. En `JS_Monitor.html`, en `renderTablaPacking`: las tres columnas nuevas
   (`DISP` con etiqueta EXISTÍA, `DIF` con etiqueta QUEDÓ, `SOBREVENTA`) en el
   arreglo `columns`, la insignia roja en la cabecera del packing y el pintado
   de las celdas (`col.disp`, `col.quedo`, `col.badgeSobre`) — copiar el
   bloque de este proyecto. Y en `REPORT_COL_DEFS.packing` las ocho claves
   nuevas (`EXIST_GEN`, `EXIST_PROPIO`, `EXIST_PAR`, `ALM_PAR`, `ENTR_DIA`,
   `DISP`, `DIF`, `SOBREVENTA`).

Si el `.gs` no está, el `typeof` lo detecta y el reporte de packing sale igual
que antes. Si el Web Service falla o el rango pasa de 120 días, las columnas
salen «sin dato» y el reporte avisa; el resto es válido. Los packings se
leen de las dos bases: los de Optimar (IDs 102xxxxx, desde agosto de 2026)
viven en `dbSICOptimar` y el reporte de packing ya los mostraba; ahora también
se reconstruyen.

### El mismo cálculo, fuera del WMS

`sql/auditoria_packing.sql` hace todo esto en un solo script de SQL Server, para
correrlo en SSMS sin pasar por el WMS: el reporte y la capa de sobreventa, con
`@FechaInicio`, `@FechaFin` y `@Sucursal` arriba. Solo lee; las tablas
temporales viven en tempdb. Verificado contra el WMS renglón por renglón en tres
escenarios (15 días del 101, 30 días del 101 y una semana de todas las
sucursales: 860, 1,619 y 670 renglones, misma cifra en cada columna y las mismas
líneas con sobreventa).

### Por qué se calcula así

La consulta original reconstruía desde cero sumando todo el kardex del
artículo desde 2020: **6–7 segundos por packing**; un rango de 30 días son
cien packings y `UrlFetch` corta al minuto. Aquí van **tres consultas
ligeras** —artículos del packing con su master y factor; existencia actual de
esos masters; movimientos desde el inicio del rango agregados por día, sin
anulados— y la resta se hace en Apps Script: existencia al generar =
existencia actual − lo movido desde el día del packing. **30 días, todas las
sucursales: ~7 segundos.**

Tres detalles que no son cosméticos: el filtro de artículos va sobre
`d.ArticuloID` crudo (indexable) a través de la CTE `Familia`, porque filtrar
sobre `COALESCE(dep.MasterID, d.ArticuloID)` tardaba 32 s donde esto tarda 1;
los joins de estado comparan `TRY_CAST(DocumentoID AS bigint)` contra la
clave numérica, porque al revés el índice no se usa (8 s contra 3 s); y los
pares (almacén del packing → almacenes de su grupo, 101↔102) entran como
tabla `VALUES`, porque con un `CROSS APPLY` el optimizador perdió la
estimación y la consulta de movimientos tardó 303 s donde así tarda 2.

### Lo que hay que saber antes de creerle

La cifra es **la existencia que el ERP mostraba ese día**: su saldo corriente
menos lo movido después. Cuando el saldo corriente del ERP no cuadra con la
suma de su propio kardex —pasa, y pasa en vivo: 3 de 63 artículos en la
prueba, por décimas— esta cifra sigue al ERP. Es la correcta para la
pregunta: la sobreventa se decide con lo que el sistema decía tener, no con lo
que un recuento teórico dice que debió tener. Ese descuadre entre saldo y
kardex es, precisamente, territorio de la Cartera Reincidente.


---

## 🔎 Expediente de producto — el motor de investigación en el WMS

La Cartera dice **qué** artículos se ajustan una y otra vez. El Expediente
responde, para un artículo, **qué le pasó y por qué**: trae los ajustes de su
familia en las dos bases, lee las observaciones con 26 reglas sacadas del
corpus real, corre las cuatro pruebas de control (pares que no cierran, pares
que se anulan, provisionales sin reversar, ajustes sin origen), propone causas
con su confianza y su contraevidencia, intenta refutar la principal con cinco
pruebas y redacta con la fuerza que el veredicto autoriza. Es el port fiel de
`investigar_producto.py` del motor local (lectura, ajustes, hipotesis,
verificador, redactor); el banco `banco_expediente.js` lo compara con Python:
1,288 de 1,288 observaciones leídas igual y seis casos con las mismas
hipótesis y veredictos.

La diferencia del conteo sale del propio WMS: el **último** conteo del
artículo en el almacén pedido, cerrado o en curso (ver «Ampliación del
21/09/2026» abajo). Al generar, el Monitor la pregunta junto con las otras
líneas del mismo conteo (Enter = la del WMS); desde la fila abierta de la
Cartera el botón «Investigar este artículo» no pregunta. Si el código es
dependiente, se investiga su master y la diferencia se convierte con el factor.

### Instalación

1. Crear **`Controller_Expediente.gs`** con el contenido de `Controller_Expediente.js`.
2. En `Controller_Reportes.gs`: añadir `'getReporteExpediente':1` a
   `_REPORTES_PERMITIDOS` y, en `_stripMoney`, después de la línea de
   `res.evolucion`:

```js
if (res.pruebas) Object.keys(res.pruebas).forEach(function(k){ stripArr(res.pruebas[k]); });
stripObj(res.ficha); stripObj(res.senales); stripArr(res.conteos_wms); stripObj(res.residuo);
if (res.transaccional) { ['traslados','devoluciones','packing','ventas','recepciones','rutas'].forEach(function(k){ stripArr(res.transaccional[k]); }); stripObj(res.transaccional.resumen); }
if (res.cruces) { stripArr(res.cruces.evaluados); stripArr(res.cruces.candidatos); }
```

3. En `View_Monitor.html`, en el grupo «Conteos WMS» del selector:
   `<option value="expediente">🔎 Expediente de producto (qué le pasó y por qué)</option>`.
4. En `JS_Monitor.html`: el bloque `// --- RENDERIZADO EXPEDIENTE DE PRODUCTO ---`
   completo (copiar de este proyecto), el `case 'expediente'` del switch, la
   rama `renderTablaExpediente(res)` del despacho, el bloque que pide la
   diferencia antes del «UI Reset» de `generarReporteVisual`, la entrada
   `expediente` de `REPORT_COL_DEFS`, y el botón «Investigar este artículo» en
   `detalleHtml` de la Cartera (opcional).

Filtros que usa: el **código del artículo** (campo de artículo, con o sin
ceros a la izquierda), **Inicio** = mirar movimientos desde (por defecto el 1
de enero del año del conteo), **Fin** = fecha del conteo / hasta, y la
**sucursal** (101 y 102 van juntos). Tiempo: 1–2 segundos por artículo, con
familias de hasta 160 códigos.

### Lo que no se negocia (viene de hallazgos falsos reales)

- Todo se une por `MovimientoID`; la observación va por `TransaccionID` con
  guarda de fecha de ±2 días (hay números de documento repetidos entre años).
- Un ajuste solo explica una diferencia si apunta en sentido contrario.
- Un ajuste sin origen documentado es un indicio, nunca una causa sola.
- «Diferencia no explicada» es una respuesta válida y no se confirma.
- El verificador nunca sube una confianza. REFUTADA y NO VERIFICABLE no
  nombran la causa; una CONFIRMADA en «Bajo» se escribe como «es compatible con».
- El vocabulario vetado por la gerencia (robo, hurto, reclasificar, puro, mal
  asignado, y «pérdida» sin veredicto) se revisa sobre el texto generado;
  si aparece, la redacción se retiene y el reporte lo avisa.


### Ampliación: cerco transaccional, auditabilidad, cruces y cierre

Todo vive en el mismo `Controller_Expediente.gs`; no hay archivo nuevo. Las dos
hojas que usa se crean solas la primera vez que alguien escribe en ellas.

| Pieza | Qué hace | De dónde viene |
|---|---|---|
| Traslados | Entre almacenes (5/10/13) por DocumentoID. Entre empresas (27-30) se concilia en los dos sentidos con `_expConciliarInter`: renglón a renglón, uno a uno, de un día antes a 3 después; después se revisan código cambiado, anulación en la misma empresa, recibido tarde hasta 31 días y las entradas que sobran (duplicada, sin salida o sacada por la otra empresa con otra clase). | Mismo núcleo que el panel de auditoría (`_conciliarInter`) |
| Recepciones | Lo que Logística confirmó contra la compra del ERP, acotado al grupo del artículo, hasta 30 días después del conteo. Cuatro causas: «Recepción con brecha», «Recepción sin entrada en el ERP», «Entrada sin recepción en el WMS» (tope Medio) y «Compra registrada antes de llegar» (el kardex tenía la compra antes de que el WMS la recibiera y el conteo cayó en medio). Si `Controller_AuditoriaRecepciones.gs` no está instalado, la fuente queda vacía. | Auditoría de recepciones (`_recepConciliar`, `_recepFilas`) |
| Tránsito de ruta | La clase 26 casi siempre va en cero (13,249 de 13,316 renglones de DPE en 2026). Cuando trae cantidad, descuenta del kardex y de la existencia guardada. Por envío y código: lo descontado de más es tránsito + facturado − cargado. Causa «Tránsito de ruta sin cerrar» para envíos abiertos o cerrados sin reverso; no se propone si el envío abierto es de hasta 2 días antes del conteo (puede estar en la calle) ni con menos de una unidad del master (residuo decimal). Remedio: anular o cerrar el envío en el ERP. | Nueva (`_expSqlRuta`, `_expRuta`). Caso real: envío 10102268 del 28/07/2026, 15 fardos de servilletas AGUILA sin cargar ni facturar, recuento de +15.9 |
| Devoluciones | Factura de origen, devolución y reingreso: sin reingreso, reingreso descuadrado, sin factura, devuelta de más, registrada en otra sucursal. | Panel de auditoría (`_buildBlockDevol_`) |
| Packing | Cargado sin factura o con factura anulada; sobreventa con la existencia del edificio. Un pedido cargado y sin facturar cuyo cliente recibió el mismo código y la misma cantidad en otro pedido facturado a ±1 día se lee «PEDIDO DUPLICADO» y no propone despacho sin factura: es el mismo camión contado dos veces (`_expSqlGemelos`, segunda consulta y solo con los candidatos). | Auditoría de Packing y capa de sobreventa |
| Ventas con merma | Bajo costo, bajo mínimo o sin cobro. Contexto de dinero, no causa de cantidad. | Auditoría de Facturación |
| Lectura aproximada | Una letra de diferencia o palabra cortada al final. Nunca propone robo ni prueba de sistema. | Calibrada sobre 1,288 observaciones: 10 lecturas nuevas, todas correctas |
| Auditabilidad | Sexta prueba. Un ajuste sin observación o con plantilla no se puede comprobar y debilita la hipótesis que sostiene. | 60% de los documentos manuales 2023-2026, 34% del dinero manual |
| Cruces fuera de familia | Hoja `WMS_Cruces_Frecuentes`. Si la diferencia no cierra en la familia, se busca la diferencia opuesta del socio en un conteo de ±3 días; si el socio no se contó, un ajuste que le hicieron en sentido contrario entre el inicio de la ventana y 3 días después del conteo. Antes de usarlo se lee su observación: si declara cruce, tope Medio; si no dice nada, Bajo; si explica otra causa o cita otro documento, no se usa y la matriz lo dice. | Nueva |
| Cierre | CONFIRMADA emite la acción obligatoria; DEBILITADA la recomienda; sin causa, recuento ciego. Se registra en `WMS_Expediente_Acciones` con responsable, plazo y estado. | Nueva |

Reglas de prioridad y tope, medidas contra el ERP:

- A igual confianza va primero la causa directa: cerco, después ajustes,
  después cruce fuera de familia, y al final lo que solo se infiere.
- «Devolución sin inspección» no pasa de Bajo y solo mira 30 días antes del
  conteo. Sin ese tope, sumar devoluciones de meses igualaba cualquier
  diferencia: los wipes salían con esa causa, confirmada y obligatoria.
- «Despacho sin factura» no pasa de Medio: si la mercancía volvió al
  almacén sin facturarse no hay faltante.
- Un traslado que salió hace menos de 5 días está en tránsito, no perdido.
- Una causa del cerco que va en sentido contrario a la diferencia queda de
  última a igual confianza (prioridad 9): no puede ser la principal.
- La sección «Saldo del sistema» ya no repite las fotos del saldo guardado
  (eran los mismos conteos de la tabla «Conteos del WMS»): la columna «Desde
  cuándo» cita la última foto que cuadraba y la primera que ya no, con su
  documento (`desde_texto`; `desde` conserva las fechas ISO para la paridad).
- Una línea de packing que no despachó nada no es sobreventa (corregido
  también en `Controller_Sobreventa.gs`: una línea, ver el archivo).

Tiempo: once consultas por expediente, entre 0.3 y 1.4 segundos cada una.
Las notas de crédito sin unidades no mueven inventario y el ERP no las liga a
un artículo: no entran.

### Ampliación del 21/09/2026: familia por subclase, cruce dentro del conteo y el último conteo

Caso que lo pidió: conteo del 202 (San Cristóbal). Cinta 90X72 +5.98 cajas y
cinta 2X70 −7.01; PVC #14 +9 y PVC #16 −7. El Expediente decía «diferencia no
explicada» en los cuatro: agrupaba por los seis primeros dígitos del código
(001011 / 002015, 1611 / 1615), solo buscaba la causa en ajustes y documentos
(el 202 no tiene ajustes en 2026 ni toma física en el ERP desde el 23/06/2023)
y nunca ponía lado a lado las diferencias del mismo conteo. Todo sigue en
`Controller_Expediente.gs`, más una línea en `_stripMoney` y el render.

| Pieza | Qué hace |
|---|---|
| Familia | Prefijo de seis dígitos **más** la subclase del catálogo (`TinvClasesSub`, llave ClaseID + ClaseSubID). Una subclase de más de 60 artículos es un rubro y no entra (FUNDAS PLASTICAS 423, BANDEJAS DOBLES 157); el reporte lo avisa. Los hermanos que entran por la subclase llevan la etiqueta de familia del artículo, así la prueba de pares los junta. |
| Cruce dentro del conteo | Con las otras líneas del mismo conteo —tecleadas como `código=diferencia` o las de la cadena del conteo del WMS (conteo raíz + recuentos, lo último de cada código)— busca las de la familia **o de la matriz de cruces**, misma unidad, signo contrario. Lo que cubren se reparte con las líneas del mismo signo en proporción a su tamaño. Hipótesis «Cruce dentro del conteo» (origen cruce, prioridad 0) con confianza por la parte cubierta. |
| Diferencia real | Lo que queda después del cruce (el residuo) se investiga aparte con el mismo motor: sus propias hipótesis, veredicto y acción. Tarjetas «Diferencia real (residuo)» y «RD$ del residuo». |
| El último conteo | Cerrado **o en curso** (se investiga antes de ajustar); fuera los cancelados; un renglón sin cantidad física no se contó (antes se leía como cero y la diferencia era toda la existencia: 126 renglones en el export del 28/08); orden por fecha **y hora**; un recuento reemplaza lo que su conteo padre encontró de ese código; si el último cuadró, no hay diferencia y el aviso nombra el anterior con diferencia para investigarlo con «Usar». En una recepción el teórico es el saldo sin la mercancía que llega: su diferencia es una auditoría de la existencia y no se juzga contra el kardex. |
| Fracción imposible | Si el físico trae fracción y el artículo no se movió en fracciones en el último año (5 movimientos o más), avisa: 6.333 rollos para paletizar no existen. |
| Cuánto hace que se contó | Última toma física del almacén y del artículo en el ERP, último conteo del WMS y último movimiento. Avisa si el conteo usado es anterior al último movimiento (esos movimientos quedan fuera de la ventana) y si el almacén lleva más de un año sin toma física. |

En la bandeja JR del 203 la regla vieja tomaba la recepción de las 14:46
(−5) e ignoraba el recuento de las 14:54 del mismo día, que cuadró.

### Pedidos duplicados en el packing (22/09/2026)

El envío 10102048 del 12/06 llevaba nueve pedidos que se rehicieron esa misma
tarde (17:08–17:26) en el envío 10102051; esos fueron los que se facturaron el
15/06, y los primeros quedaron cargados y sin factura para siempre. La mercancía
salió una sola vez, pero el cerco la contaba dos: la servilleta ANGEL salía con
«despacho sin factura» por 21 fardos frente a un conteo de −4, y los wipes con
la misma causa. Desde esta versión, un pedido sin factura cuyo cliente recibió
lo mismo en otro pedido facturado a ±1 día se lee «PEDIDO DUPLICADO», con el
pedido y la factura que sí lo cobraron, y no propone causa. En 2026, de 16
pedidos del 101 cargados sin factura, 10 son duplicados; los otros 6 siguen
saliendo como despacho sin factura (el banco trae uno de cada tipo).

Dos cosas que conviene recordar del ERP:
- El kardex solo conoce la factura (clase 6) y el tránsito de ruta (clase 26):
  buscar un envío en el kardex casi siempre devuelve nada.
- El estado «Tránsito» de un pedido no significa que esté en la calle: 3,830 de
  los 4,360 pedidos del 101 de 2026 están así, incluidos los ya facturados. Lo
  que separa un despacho pendiente de uno cerrado es si tiene factura.

Instalación de esta ampliación, además de reemplazar `Controller_Expediente.gs`:

- `_stripMoney`: `stripObj(res.residuo);` en la línea del Expediente (ver el
  bloque de arriba).
- `JS_Monitor.html`: el bloque de render del Expediente completo (sección «Cruce
  dentro del conteo y diferencia real», cabecera con la toma física, tarjetas
  nuevas, conteos con hora, en curso y reemplazados) y el texto del `prompt`.
- `Controller_IA_Privacidad.gs` (si el WMS tiene la capa de IA): los códigos de
  artículo cortos (1611) se registran y se cambian por su ficha dentro de los
  textos; antes solo se reconocían los de 12 dígitos que empiezan por 00.

Paridad: `src/cruces_conteo.py` es el espejo en Python (lo usa
`investigar_producto.py` con `--otras` o `--conteo planilla.xlsx`);
`banco_cruces.js` los compara: 101 de 101.

### La investigación por ventana y el rediseño (13/11/2026)

Nació de la bandeja 2D del 101: sobraba un fardo y el Expediente culpaba a una
recepción de agosto. Mirando **cuándo** apareció la diferencia, la respuesta
estaba en una semana: el último conteo que cuadró fue el del 22/10 y el
primero que ya tenía el +1, el del 29/10; entre esos dos hubo una compra que
cuadró, ventas que cuadraron y una recepción cuyo conteo dio +1. La doble
facturación del 04/11 existía, pero estaba corregida y era posterior.

Lo que hace ahora (`_expInvestigacion`, en el mismo `Controller_Expediente.gs`):

1. **La línea de conteos** del producto en el almacén (CIC, REC y RCT del
   WMS, en orden de hora) y la **ventana**: el último conteo que cuadró antes
   de la diferencia y el primero que ya la tenía.
2. **Lo que se movió en esa ventana**, cada movimiento con su veredicto:
   *Probable* (la compra que entró distinto de lo que el WMS recibió en el
   sentido de la diferencia, o cuyo conteo de recepción dio de más/de menos;
   la venta facturada dos veces sin corregir), *Revisar* (un ajuste en el
   mismo sentido) o *Descartado* (cuadra, va en el otro sentido, o es el ajuste
   que cerró el conteo con que empieza la ventana).
3. **La doble facturación del producto** en el año: el mismo cliente, los
   mismos renglones el mismo día; si salió dos veces del inventario y si se
   corrigió con devolución. Fuera de la ventana o corregida, va a «Revisado y
   descartado».
4. **Antecedentes** (recepciones del mismo proveedor que dieron de más o de
   menos, ajustes anteriores en el mismo sentido) y **lo que corresponde**,
   con quién lo hace (Compras, Inventario).
5. **En el SIC**: si la diferencia del último conteo ya está ajustada o si el
   WMS la cerró con ajuste y el ajuste no llegó.

La respuesta se dice en una frase con tres palabras posibles: **Causa
confirmada** (un solo movimiento probable y con cifras que lo prueban), **Causa
probable** o **Sin explicar**. Sin montos: el dinero solo en las tarjetas y con
el candado de siempre.

El resultado trae `investigacion` y unas tarjetas nuevas en `kpis`
(Diferencia, Apareció, En el SIC y las de RD$); las de antes viajan en
`kpis_tecnicos` y `resumen_tecnico`, sin las de dinero (el candado de
`_stripMoney` solo mira `kpis`; no hay que tocarlo).

**El dibujo.** Arriba, debajo de la ficha: la respuesta, las tarjetas, la línea
de conteos (tocar un conteo dice qué decía el sistema y qué se contó), lo que
se movió (lo probable primero; lo descartado se junta en «Y N más que
cuadran»), lo revisado y descartado, los antecedentes y lo que corresponde.
Todo lo de antes (hipótesis, pruebas, cerco, cruces, saldo, movimientos,
conteos, el cierre con su registro) queda plegado en **«Ver el detalle
técnico»**. Un resultado sin `investigacion` se dibuja como antes.

Instalación: reemplazar `Controller_Expediente.gs` y, en `JS_Monitor.html`, el
bloque `// --- RENDERIZADO EXPEDIENTE DE PRODUCTO ---` completo (hasta el
comentario del Control de Ajuste). Nada más.

Bancos: `pruebas_wms/banco_expediente.js` corre el controlador contra el SIC
por el puente y los conteos de la instantánea del WMS (la bandeja 2D tiene sus
comprobaciones propias); `pruebas_wms/banco_render_expediente.js` ejecuta el
dibujo con un `document` de mentira por todos sus caminos (49 comprobaciones;
con `--datos` usa además el resultado real).


---

## 📒 Kardex de producto: el 524 de Cloudflare (09/10/2026)

El Kardex del Monitor (`getReporteKardex`, `Controller_Monitor.gs`) devolvía
«[WS-HTTP-524] Error en servidor API»: Cloudflare corta a los 100 s y el ERP
no había respondido. Medido contra el ERP con los dos artículos de más
movimiento del 203:

| Consulta | Antes | Después |
|---|---|---|
| Saldo inicial | más de 110 s (timeout) | **1 s** |
| Movimientos, 30 días | 25–34 s | **0.5–1.2 s** |
| Movimientos, el año (1,860 renglones) | 273 s | **1.0 s** |

Dos causas, las dos de la misma familia (ver «SQL del SIC: COALESCE y CAST
anulan índices»):

1. Las cinco uniones que buscan el estado del documento comparaban
   `mb.DocumentoID = CAST(f.FacturaID AS VARCHAR(50))`: convertir la clave
   `int` a texto anula su índice y cada tabla se recorre entera. Ahora se
   convierte la referencia, no la clave: `TRY_CAST(mb.DocumentoID AS bigint)
   = f.FacturaID`. Una referencia que no es número queda NULL, no cruza y el
   estado sigue siendo `'V'`, igual que antes.
2. La auditoría de ventas unía `u.Referencia = CAST(vd.DocumentoID AS
   VARCHAR(50))`. `TvenFacturasDetalle.DocumentoID` **ya es VARCHAR(15)** y
   tiene índice (`TvenFacturasDetalle_DocumentoID_idx`): el CAST sobre la
   columna lo apagaba y la tabla se recorría una vez por movimiento. Ahora
   `u.Referencia = vd.DocumentoID`, sin conversión. Sin esta unión la consulta
   tardaba 0.5 s: todo el costo era ella.

El resultado es idéntico fila por fila (`MovimientoID`, cantidades,
`AuditVentas`, `MargenPct`, `AuditTraslado`) en los cuatro casos medidos. Los
bancos de medida quedaron en el scratchpad (`kardex_tiempos*.py`).

Instalación: `Controller_Monitor.gs` completo (solo cambia `getReporteKardex`).

## 🧭 Saldos negativos y descuadres del ERP

El ERP guarda la existencia de cada artículo por almacén y, aparte, lleva su
kardex. Deberían decir lo mismo. El reporte separa tres cosas que se ven igual
con un número negativo:

| Qué | Qué quiere decir | Qué hacer |
|---|---|---|
| Kardex en negativo | El edificio cerró días con más salidas que entradas registradas: se facturó o trasladó antes de registrar la entrada. | Registrar la entrada o anular la salida; revisar por qué se facturó sin existencia. |
| Saldo guardado descuadrado | La existencia guardada no cuadra con la suma de su kardex. Un conteo contra ese teórico encuentra una diferencia que no es física. | Recalcular la existencia con TI; no taparlo con un ajuste manual. |
| Negativo solo en lo guardado | El ERP guarda un negativo que sus documentos no sostienen. | Es un descuadre, no un faltante. |

**Desde cuándo.** El ERP no guarda historia de la existencia, pero hay fotos
de ella: el teórico de cada toma física del ERP y el Stock_Snapshot de cada
conteo del WMS. Cada foto se compara con el kardex de ese día. El descuadre
apareció entre la última foto que cuadraba y la primera que ya no. En el 101 y
el 102 las fotos del WMS que no cuadran con el libro ni con el edificio no se
usan.

**El 101 y el 102 son un edificio** para los negativos; los descuadres se
miden por libro.

**Por qué existe.** La bandeja de aluminio mediana JR del 203 salía «existía
−24» el 18/06/2026. Ese día el kardex empezó en 0 y cerró en 5 cajas, y el
conteo de recepción del WMS lo confirma. El −24 era el descuadre de hoy
empujado hacia atrás. Desde esta versión el Expediente reconstruye la
existencia con el kardex y muestra la sección «Saldo del sistema».

### Instalación

1. Crear **`Controller_Saldos.gs`** con el contenido de `Controller_Saldos.js`.
2. En `_REPORTES_PERMITIDOS`: `'getReporteSaldos':1`.
3. En `View_Monitor.html`, grupo Inventario:
   `<option value="saldos">🧭 Saldos negativos y descuadres del ERP</option>`.
4. En `JS_Monitor.html`: el bloque `// --- RENDERIZADO SALDOS NEGATIVOS Y DESCUADRES ---`,
   el `case 'saldos'`, la rama `renderTablaSaldos(...)` del despacho, la
   entrada `saldos` de `REPORT_COL_DEFS`, y en el render del Expediente la
   sección «6b. Saldo del sistema» y la columna «Entradas del día» del packing.

El Expediente usa el archivo si está (`typeof _saldosAuditarArticulo`); si no,
reconstruye como antes. Tiempo: una consulta por artículo de 1 s; el listado,
de 3 a 6 s por edificio.


---

## 🛡️ Auditoría Entradas ERP: recepciones del WMS contra el ERP

Mismo reporte y misma opción del menú. Cambia lo que compara: lo que Logística
confirmó recibido contra lo que la entrada de compra del ERP metió al
inventario, renglón a renglón y en unidades del master. Cuando no cuadra, la
fila trae la factura tecleada en el WMS, la factura y el NCF del ERP y el enlace
a la factura escaneada, para auditar contra el documento físico del proveedor.

| Estado | Qué quiere decir |
|---|---|
| CONCILIADO | Logística y el ERP dicen lo mismo |
| BRECHA | El ERP entró más o menos de lo que Logística confirmó |
| EN WMS SIN ERP | Logística confirmó y ninguna entrada de compra trae el artículo |
| SIN REGISTRO WMS | El ERP entró y ninguna recepción del WMS lo registra |
| CANCELADA CON ENTRADA ERP | La recepción está cancelada en el WMS y el ERP sí entró |
| PENDIENTE DE COMPRAS | Compras no ha cerrado la recepción y es de hace 7 días o menos |
| SIN CONFIRMAR EN WMS | Logística no ha confirmado lo recibido |
| RECIBIDO EN CERO | Logística confirmó 0 y no hay entrada |

Cómo se une cada recepción con su entrada:
1. El número tecleado por Compras vale si existe, es del mismo edificio y lo
   respalda la orden, la factura o la fecha (±3 días).
2. Renglón a renglón y uno a uno: exacto con lo tecleado, la suma de varias
   entradas tecleadas, exacto con una entrada de la misma orden que nadie citó
   (de 3 días antes a 30 después), exacto por artículo y cantidad en esa
   ventana, y al final brecha con lo tecleado o con la orden.
3. «Sin registro WMS» solo para almacenes que ya reciben en el WMS y desde su
   primera recepción. El 102 no recibe en el WMS: sus entradas se cuentan en
   «Entradas ERP fuera del WMS».

La marca «kardex N días antes»: la compra mueve el kardex en la fecha de la
factura, no en la de la recepción. Cuando el ERP registra la entrada antes de
que el WMS la reciba, esos días el sistema muestra mercancía que no ha llegado
(la 10104713 de las servilletas: factura y kardex del 14/07, recibida el 20/07).
Columnas `23_FECHA_KARDEX` y `24_DIAS_ERP_ANTES_DEL_WMS` (positivo = el ERP la
registró antes), KPI «Registradas en el ERP antes de recibirse». Medido de enero
a agosto: 85 recepciones, mediana 3 días, máximo 34.

Lo que corrige del reporte anterior: sumaba cualquier movimiento de entrada con
el mismo número de documento (ajustes y traslados incluidos), en OPT leía otra
recepción porque ahí la compra se liga por la referencia `RECEPCION: id`,
comparaba el dependiente del ERP contra el master del WMS y empezaba por el ERP,
así que una recepción del WMS nunca registrada no aparecía.

Medido del 01/01 al 28/08/2026: 284 recepciones y 553 entradas; 837 renglones
conciliados, 29 brechas, 69 en WMS sin ERP, 411 en ERP sin WMS, 39 números de
entrada inválidos y 20 facturas tecleadas que no son la del ERP.

### Instalación

1. Crear **`Controller_AuditoriaRecepciones.gs`** con el contenido de `Controller_AuditoriaRecepciones.js`.
2. En `Controller_Reportes.gs`, reemplazar el cuerpo de `getReporteAuditoriaERP` por:
   `try { return getReporteAuditoriaRecepciones(filtros); } catch (e) { throw new Error("Error Auditoría ERP: " + e.message); }`
3. En `JS_Monitor.html`: la función `renderTablaAuditoriaERP` completa, la entrada
   `audit_erp` de `REPORT_COL_DEFS` (columnas 13 a 24) y el título del `case 'audit_erp'`.
   En `View_Monitor.html`, el texto de la opción: «🛡️ Auditoría de Recepciones
   (WMS vs ERP, antes «Entradas ERP»)». El valor `audit_erp` no cambia.
4. En `PDF_Template_Reporte.html`: la entrada `audit_erp` del mapa de columnas.
5. En `Controller_Automation.gs`, caso `AUDIT_ENTRADAS` y `generarHtmlAuditEntradas`:
   filtra por la sucursal del destinatario, alerta los estados nuevos y lee
   columnas que existen (las claves V16.7 ya no existían y el correo salía con
   «undefined»).

No usa dinero: `_stripMoney` no toca ninguna columna. Tiempo: dos consultas,
de 1 a 3 segundos para ocho meses.

---

### La entrada que entró en otro almacén (28/09/2026)

La auditoría buscaba el movimiento del kardex **solo en el almacén de la
recepción** (`dt.AlmacenID = rm.SucursalID`). Cuando la compra entra en otro
libro, concluía «La entrada no movió inventario», que es falso y manda a buscar
mercancía que sí entró.

El caso: la entrada **10104799** (PLASTIFAR, factura 90539236) dice sucursal
**101** y su compra movió el kardex en el **202**, con fecha 18/08 aunque la
cabecera diga 22/09. Una de las cuatro tapas se vendió después desde el 101: ese
libro quedó en **−1** y el 202 tiene la unidad.

Desde esta versión el movimiento se busca en cualquier almacén y el renglón dice
dónde entró: «Ojo: la entrada movió inventario en el almacén 202, no en el 101».
La conciliación no cambia —sigue comparando contra el almacén de la recepción—;
lo que cambia es que ya no afirma algo falso.

En `Controller_AuditoriaRecepciones.gs`: `_recepSqlLineas` devuelve `Alm` en los
dos bloques (en el D agregado con `MAX`, porque ese bloque agrupa) y ya no filtra
el almacén en el bloque M; `_recepConciliar` separa `mov` (mismo almacén) de
`mov_otro` y `otros_alm`, y cada renglón lleva `movio_en` y `movido_otro`.

**Medido en 2026: una sola entrada en todo el año**, esa. No es un patrón, es un
caso —y por eso costaba entenderlo mirando el kardex del 101.

## 🔀 Seguimiento de traslados (28/09/2026)

Módulo nuevo. Qué salió de un almacén y no ha entrado en el otro, con los dos
circuitos en la misma tabla: **entre almacenes** de la misma empresa (clases 5,
10, 13) y **entre empresas**, DPE ↔ OPT (clases 27, 28, 29, 30).

### Cada fila es un documento y un código

Un traslado de doce artículos puede tener once perfectos y uno que entró con el
código de al lado; sumando el documento eso se cancela y nadie lo ve. De las 145
salidas entre empresas de 2026, 14 parecían «sin recibir» y todas habían llegado:
detrás había clases equivocadas, códigos cambiados y entradas duplicadas.

### Los estados

| Estado | Qué dice |
|---|---|
| `CUADRA` | salió y entró lo mismo |
| `CUADRA EN VARIAS ENTRADAS` | llegó en dos o más entradas |
| `CUADRA CON CLASE EQUIVOCADA` | llegó, pero la entrada usó otra clase |
| `RECIBIDO TARDE` | llegó fuera de la ventana normal |
| `EN TRÁNSITO` | salió hace poco y todavía puede estar en camino |
| `SIN RECIBIR` | salió y no hay entrada |
| `RECIBIDO INCOMPLETO` / `RECIBIDO DE MÁS` | entró menos o más de lo que salió |
| `CÓDIGO CAMBIADO` | entró con otro código; dice cuál y con qué documento |
| `ENTRADA DUPLICADA` | otro documento ya había entrado lo mismo |
| `ENTRADA SIN SALIDA` | entró sin que ninguna salida lo justifique |
| `SALIDA CON OTRA CLASE` | la otra empresa lo sacó, pero no con un traslado |
| `CORREGIDO EN LA MISMA EMPRESA` | la entró la misma empresa que la sacó |

### De dónde salen las reglas

El pareo entre empresas es **`_expConciliarInter` del Expediente**: la misma
función, no una copia. Si mejora allá, mejora aquí. Lo propio del módulo es el
recorrido de los traslados internos —que se parean por documento y código, sin
ambigüedad— y cómo se nombra cada estado. El banco comprueba esa paridad:
para cinco códigos, los 92 documentos que reporta el investigador salen en el
módulo **con el mismo estado**.

### Dos cosas que costó aprender

1. **La consulta no filtra por almacén.** Pidiendo solo el 101, la salida del 101
   al 203 llega sin su entrada y 47 renglones salían «sin recibir» habiendo
   llegado. El almacén filtra después, sobre el traslado ya pareado.
2. **La lectura de una entrada es del documento, no del renglón.** Si una sola de
   sus doce líneas la explica una salida de otra clase, `_expConciliarInter` marca
   el documento entero; el módulo decide renglón por renglón y no repite lo que
   ya salió en la fila de su salida. Sin esto, 828 renglones se convertían en 850.

No usa dinero: `_stripMoney` no toca ninguna columna. El rango máximo es de 180
días y el cálculo tarda **24 ms** sobre seis meses (una consulta, 1,136 filas).

### Instalación

1. Crear **`Controller_Traslados.gs`** con el contenido de `Controller_Traslados.js`.
   Necesita `Controller_Expediente.gs` instalado (usa `_expConciliarInter`).
2. En `Controller_Reportes.gs`, agregar `'getReporteTraslados':1` a `_REPORTES_PERMITIDOS`.
3. En `JS_Monitor.html`: el `case 'traslados'` del switch, la rama
   `else if (type === 'traslados')` del despacho, la función `renderTablaTraslados`
   completa y la entrada `traslados` de `REPORT_COL_DEFS`.
4. En `View_Monitor.html`, la opción del menú:
   `<option value="traslados">🔀 Seguimiento de traslados (almacenes y DPE↔OPT)</option>`.

## ✅ Conteos y cómo se cerró cada diferencia (29/09/2026)

Módulo nuevo. Los conteos cerrados de un rango, la diferencia que arrojó cada
renglón y —lo que no responde ningún otro reporte— **cómo se cerró esa
diferencia**. Porque se cierra de dos maneras y las dos cuentan:

* con un **ajuste en el ERP**, que corrige el libro;
* con **otro conteo posterior que cuadró**, que dice que la diferencia no
  existía: alguien contó mal, o la mercancía apareció.

Y una tercera posibilidad, que es la que importa: que no se cerrara de ninguna.

### Por qué no basta con mirar el ERP

La Reconciliación Conteo → ERP ya compara contra los ajustes, y por eso el
renglón que se resolvió contando otra vez le sale «pendiente de postear» para
siempre. Del año 2026, **1,407 filas** (producto × cadena de conteos, ver abajo)
arrojaron diferencia; **201** las cerró un recuento, sin que el ERP moviera nada.

### Los seis estados

| Estado | Qué dice |
|---|---|
| `AJUSTADO` | el ERP lo ajustó dentro de los 3 días hábiles |
| `AJUSTADO TARDE` | el ajuste cuadra, pero entró después del plazo |
| `AJUSTADO EN PARTE` | el ERP cubrió la mitad o más, y la fila dice cuánto queda (01/10/2026) |
| `RECONTADO Y CUADRÓ` | otro conteo lo volvió a contar y no había diferencia |
| `RECONTADO, SIGUE` | lo volvieron a contar, la diferencia volvió a salir y nada la cerró |
| `SIN CERRAR` | nadie lo ajustó ni lo volvió a contar |

Del año, desde el 01/10/2026 (ver «El cierre se decide por producto»): 1,407
filas; 349 a tiempo, 342 tarde, 7 en parte, 264 recontados y cuadraron, 210
reincidentes y 235 sin cerrar.

### Cómo se reconoce el ajuste

Del **mismo master**, en el **mismo edificio** (el 101 y el 102 son uno), con
fecha **posterior al cierre** del conteo, y que **cuadre en cantidad y en signo**:
contar de menos se corrige sacando. Que exista otro ajuste del mismo código no
prueba nada — en nueve meses casi siempre hay alguno. El margen es de medio punto
o el 2%, el mayor de los dos, porque el ERP redondea y el WMS no. Se miran las
clases 8, 9, 17 y 18, y hasta 60 días después del rango, para el ajuste que
llegó tarde.

### Cómo se reconoce el recuento

Otro conteo del mismo código y almacén, cerrado después de este y con el renglón
contado. Si cuadró, la diferencia se cerró; si volvió a salir, es reincidencia y
se dice con la cifra nueva. Los conteos abiertos y los cancelados no cierran nada.

### Una fila por producto y cadena (30/09/2026)

Un recuento (`ConteoPadreID`) es el **mismo asunto** que su padre, no otro. La
primera versión hacía una fila por renglón: el padre con −10 decía «lo
recontaron y sigue» y el hijo con −5 era otra fila del mismo producto. Sobre el
año eran **2,382 filas; colapsadas por cadena son 1,407**: 975 repeticiones.

La regla: la fila es la del **último conteo de la cadena que arrojó
diferencia**, y trae la trayectoria completa (`−10 → −5`) con su evolución:

| Evolución | Qué dice | En el año |
|---|---|---|
| `CUADRÓ` | un recuento posterior de la cadena no vio diferencia | 165 |
| `BAJÓ` | el recuento la redujo, pero sigue | 142 |
| `IGUAL` | el recuento vio lo mismo | 340 |
| `SUBIÓ` | el recuento salió peor | 80 |
| `CAMBIÓ DE SIGNO` | de menos a más o al revés (típico de recepciones: la mercancía que llega entra o no en el conteo) | 86 |
| `APARECIÓ` | el padre cuadró y el recuento encontró diferencia | 4 |
| *(único conteo)* | no hubo recuento | 590 |

Si la cadena cuadró, la fila cierra como `RECONTADO Y CUADRÓ` con el recuento
que cuadró (como antes); si no, lo que se cierra es la **última** diferencia.
Un conteo posterior que **no es de la cadena** tiene su propia fila. Desde el
01/10/2026, si cierra o vuelve a medir la diferencia, la fila anterior lo dice:
ver «El cierre se decide por producto».

Dos consecuencias que conviene saber:

* **El dinero abierto baja de RD$ 25.2 M a RD$ 6.7 M** (101: 3.1 M · 203: 2.5 M ·
  202: 1.1 M). El padre (−10) y el hijo (−5) se sumaban como dos problemas
  cuando son uno; y ocho de los nueve «físicos dudosos» desaparecen porque el
  recuento ya había corregido el dedazo.
* **La fila se fecha por su conteo.** Una cadena que empieza en marzo y termina
  en abril sale en abril, con «desde …» apuntando al conteo de marzo. En marzo
  no aparece.

Un ajuste del ERP que cuadra con un paso **anterior** de la cadena se menciona
en la lectura («Antes, el ERP había ajustado el −10 de … con …»), porque sin
eso «nadie lo ajustó» sería falso. La ventana de esos previos se cierra **antes**
del día del siguiente conteo: si el hijo todavía vio la diferencia, el ajuste de
ese día es del hijo. Sin esa regla, el mismo asiento salía como previo del padre
y como cierre del hijo (0 casos ahora; 2 previos reales en el año).

Columnas nuevas: `20_EVOLUCION`, `21_TRAYECTORIA`, `22_VECES`,
`23_CONTEO_RAIZ`; KPI nuevos: «Recontados en cadena», «Subió / Bajó / Cuadró en
el recuento». Las fichas ganan un tercer grupo, **En el recuento**, con
`ÚNICO CONTEO` como rótulo del que no tiene cadena.

### El cierre se decide por producto, y el ajuste en parte (01/10/2026)

**Lo que se vio.** El 001016010004 (ENV DELI TRASP 24 ONZ, cajas) en el 101:
una recepción del 26/08 dio **+5** (su recuento quedó «Cerrado con Ajuste»),
otra del 01/09 dio **+6**, y el ERP ajustó **+5** el 30/09 con el 10102970. El
reporte decía que el +5 del 26/08 estaba «ajustado tarde» y que el +6 del 01/09
seguía «sin cerrar». Victor ya había ajustado el producto.

**Por qué.** La diferencia de un conteo es contra el teórico del sistema. Si
nadie corrigió el teórico, el conteo siguiente vuelve a medir el mismo
sobrante —el +6 ya trae el +5 adentro—, y el ajuste que llega después hay que
compararlo con esa última medición. El reporte buscaba un ajuste que cuadrara
con cada fila por separado: el +5 cuadró con la vieja y la vigente quedó
abierta.

**La regla, sin cambiar el formato.** Cada fila sigue siendo un producto en una
cadena de conteos, como antes: mismas filas, misma trayectoria, mismas
columnas. Lo que cambió es cómo se cierra **lo que antes salía abierto**:

* Una diferencia sigue viva hasta que algo la cierra: un ajuste que la cubre o
  un conteo que cuadra. Todo conteo del mismo producto y almacén antes de eso
  es el mismo **asunto**. Cada cadena pertenece entera al asunto donde empezó.
* El asunto se cierra con su **última medición**: el ajuste se busca contra
  ella, también en varios asientos del mismo signo que juntos cuadren.
* Si el ajuste cubre **la mitad o más**, la fila sale `AJUSTADO EN PARTE` y
  dice cuánto queda («queda +1», columna `24_QUEDA`). Menos de la mitad no
  prueba nada, pero la fila lo dice («El ERP ajustó … pero este conteo dio …:
  el ajuste no lo cubre») en vez de «nadie lo ajustó».
* Las filas que antes salían `RECONTADO, SIGUE` toman el cierre del asunto: si
  el producto se ajustó o un conteo posterior cuadró, lo dicen («El conteo X
  del 01/09 lo volvió a medir (+6) y el ERP lo ajustó con …»).
* **Lo que antes salía cerrado se queda exactamente como estaba.** Hay casos en
  que la regla nueva diría otra cosa y la fila vieja tiene razón: en el 203 un
  recuento se tecleó **186 donde iba 1.86** (y 140 donde iba 1.4); el ajuste de
  +1.86 cerró la diferencia real.
* El dinero abierto se cuenta **una vez por producto**, en la fila abierta más
  reciente (`25_VIGENTE` = SÍ). Antes el +5 y el +6 sumaban once cajas.

El 001016010004 queda: la fila del 26/08 `AJUSTADO TARDE` con el 10102970,
como antes; la del 01/09 `AJUSTADO EN PARTE`, «El ERP ajustó +5 de +6 con el
10102970 el 30/09: quedan +1 sin ajustar». Esa caja no la explica ningún
documento. Ojo con la observación del 10102970: cita la bonificación de la
recepción #10104525 y el conteo REC-20260306-0824-150, de marzo; el reporte lo
liga por cantidad y signo.

**Lo que cambia en el año** (mismas 1,407 filas; contra el reporte de antes,
con los mismos datos del WMS):

| Estado | Antes | Ahora |
|---|---|---|
| `AJUSTADO` | 349 | 349 |
| `AJUSTADO TARDE` | 164 | 342 |
| `AJUSTADO EN PARTE` | — | 7 |
| `RECONTADO Y CUADRÓ` | 201 | 264 |
| `RECONTADO, SIGUE` | 453 | 210 |
| `SIN CERRAR` | 240 | 235 |
| RD$ sin cerrar | 6.7 M | **1.6 M** |

Ninguna fila que antes salía cerrada cambió, salvo tres por ajustes que el ERP
registró del 29/09 en adelante. Lo que se movió: 175 «recontado, sigue» que el
producto ya tenía ajustado, 66 que un conteo posterior cuadró y 7 ajustados en
parte. El dinero baja sobre todo porque la misma diferencia se contaba una vez
por cada conteo que la volvía a ver.

**El costo.** Para saber si una diferencia de agosto se cerró antes del conteo
de septiembre hay que mirar el ERP de agosto aunque se pida septiembre: la
consulta de ajustes empieza en el primer conteo de la historia de cada producto
con diferencia en el rango y termina 60 días después del último, y trae solo
los masters de esos productos. Sobre el año, ~75 ms de cálculo.

### El hueco que deja ver

De los renglones que vienen de conteos que el WMS marcó **«Cerrado con
Ajuste»**, **120 no tenían ningún ajuste en el ERP ni fueron recontados**. Es donde el WMS dice que el asunto se resolvió
y el libro no lo sabe: la misma brecha que apareció al simular ocho semanas de
cierre, ahora contada renglón por renglón.

### El dinero, y los dedazos

`RD$ sin cerrar` suma **en valor absoluto** lo que sigue abierto (sin cerrar y
reincidente): un renglón de más y otro de menos no se cancelan, porque son dos
problemas, no cero. En el año son **RD$ 25.2 millones**, repartidos entre el 101
(12.3 M), el 203 (7.5 M) y el 202 (5.4 M).

Antes decía RD$ 230 millones. La diferencia eran **nueve renglones con el físico
mal tecleado** —100,000 contra un teórico de 182; 1,000,000 contra cero— que
solos valían RD$ 205 M. Se marcan `FISICO DUDOSO` y se cuentan aparte cuando el
físico cumple **las dos** condiciones: multiplica al teórico por 50 **y** pasa de
mil unidades. Con solo la proporción, un teórico de 0.0001 —residuo de decimales,
que abunda— convertía 83 renglones normales de 95 en «dudosos».

### Las fichas de filtro

Encima de la tabla, dos grupos de fichas con la cuenta de cada uno:

* **Cómo se cerró** — los seis estados, en orden;
* **En el recuento** — la evolución dentro de la cadena, y `ÚNICO CONTEO`;
* **Estado del conteo** — `Cerrado`, `Cerrado con Ajuste`, `Finalizado`.

Sin nada marcado se ven todos. Dentro de un grupo, marcar dos **suma**; entre
grupos, **se cruzan**. Filtra el navegador, no el servidor: los datos ya
están en la página y volver a preguntarle al ERP por lo mismo sería tiempo
regalado. Lo que queda a la vista es lo que **se exporta y lo que lee la IA**
(`currentReportData` sigue al filtro), y el contador pasa a decir «N de M».

Las tarjetas **no** cambian al filtrar, a propósito: son el resumen del período
pedido, y la cuenta de cada ficha ya dice cuántos renglones se están mirando.

El hallazgo de los 120 se reproduce en dos clics: `SIN CERRAR` + `Cerrado con
Ajuste`.

### Dos cosas que costó aprender

1. **El calendario estaba corrido cuatro días.** `new Date((d + 4) * 86400000)`
   le suma cuatro días a la fecha en vez de usar el jueves del epoch como índice,
   así que el fin de semana caía en miércoles y jueves: de lunes a miércoles
   contaba 1 día hábil en vez de 2. Con eso, 63 ajustes salían «tarde» siendo
   puntuales. El banco ahora pincha fechas reales de 2026 (lunes 2, viernes 6,
   sábado 7 y lunes 9 de marzo).
2. **Redondear antes de decidir, no después.** Seis filas mostraban una
   diferencia de `0.001` —el mismo umbral que el reporte llama residuo— porque el
   filtro miraba el float crudo (`-0.0010000000000000009`) y la columna el
   redondeado. Lo que se lee y lo que se descarta tienen que ser la misma cifra.
3. **La hoja viva devuelve `Date`; la instantánea exportada, texto.** Grabado
   contra la instantánea el reporte daba 2,382 renglones, y en el WMS salía
   **vacío**: `String(fecha)` da `"Thu Sep 24 2026 17:00:00 GMT-0400"` y
   `substring(0,10)` da `"Thu Sep 24"`, que comparado contra un rango
   `YYYY-MM-DD` queda siempre fuera. Se normaliza con `_ccMomento` (la misma
   regla de `_expMomento` del Expediente, escrita aquí para no depender de otro
   controlador) y el banco corre ahora la batería completa **dos veces**, con
   celdas de texto y con celdas `Date`, exigiendo el mismo resultado.
4. **Un cero tiene que decir cuál de los tres ceros es.** Del 21 al 30 de
   septiembre el reporte salía vacío y parecía roto: en realidad solo había
   cerrado **un** conteo en esa ventana y había cuadrado, y los otros dos del
   rango seguían abiertos. Ahora el resultado trae `conteos`
   (`cerrados_en_rango`, `abiertos_en_rango`, `ultimo_cierre`, `ultimo_conteo`)
   y avisa cuál es el caso: «Ningún conteo cerró entre el X y el Y; el último
   que cerró fue Z, el …», «El único conteo que cerró en el rango no arrojó
   diferencia: cuadró», o «N conteos del rango siguen abiertos: un conteo sin
   cerrar todavía no tiene cifra final y no entra aquí» —este último se muestra
   aunque haya filas—.

Y una que no es del módulo: el proyecto del clon tiene **37 implementaciones**,
cada una congelada en su versión. Un `clasp push` no cambia lo que sirve una
implementación versionada. Si un reporte corregido sigue saliendo mal, mirar la
versión antes que el código: **si las tarjetas salen en cero y no solo la tabla
vacía, respondió otro código**, porque los KPI los arma el servidor.

Sobre el año entero, una consulta al ERP y **69 ms** de cálculo. El rango máximo
es de 400 días. Cada fila abre el Expediente del artículo en el almacén donde se
contó. `_stripMoney` cubre `12_RD$` y los dos KPIs de dinero: quien no tiene
permiso ve el rótulo y un candado.

### Mandar a contar lo que quedó abierto (08/10/2026)

Lo pidió quien opera: un botón que asigne a un conteo cíclico todos los
productos **sin cerrar**, y poder marcar a mano los que quiera contar.

En el reporte, cada fila trae una casilla y arriba de la tabla hay una barra
«Mandar a contar»:

* **Marcar los sin cerrar** — todos los productos del período en `SIN CERRAR`,
  se vean o no en el filtro. Cuenta productos por almacén, no filas: el mismo
  producto con dos cadenas va una sola vez.
* **Marcar lo visible** — lo que pasa el filtro de las fichas, sea cual sea. Con
  `RECONTADO, SIGUE` marcado, por ejemplo, manda a contar los reincidentes.
* **Limpiar**, y **Crear conteo cíclico con N producto(s)**.

Lo marcado sobrevive a las fichas (marcar, filtrar, seguir marcando) y se
borra al generar el reporte otra vez. Marcar una casilla no vuelve a pintar la
tabla —devolvería el scroll arriba—: sincroniza las otras filas del mismo
producto y el contador.

Al crear se pide un nombre (de oficio «Seguimiento de conteo · sin cerrar ·
dd/mm/aaaa») y se confirma con el reparto por almacén. El servidor
(`crearCiclicoDesdeConteosCierre(items, usuarioId, nombre)`, en el mismo
controlador):

1. deja un producto por almacén;
2. deja fuera lo que ya está en un conteo **abierto** (`Abierto` o `Conteo
   Iniciado`) en ese almacén, y devuelve cuáles y en qué conteo —contarlo dos
   veces a la vez no cierra nada—; un conteo cancelado no estorba;
3. crea **un conteo cíclico por almacén**, porque el conteo del WMS es por
   almacén: cabecera en `Abierto`, prioridad `Media`, renglones ciegos
   (esperado 0), con las mismas columnas que `crearTareaCiclico`. El ID es
   `CIC-aaaammdd-HHmmss-<almacén>`: con segundos y almacén, dos conteos del
   mismo minuto no chocan (los de `crearTareaCiclico` sí chocan). Con más de un
   almacén, el nombre lleva «· alm 101» al final.
4. manda el correo al almacén como lo hacen los demás creadores; si el correo
   falla, el conteo igual existe y se dice que existe.

Se llama con `runGoogleScript` directo, como `crearTareaCiclico`: **no** pasa
por `getReporteSeguro` ni por `_REPORTES_PERMITIDOS`, que son para leer. Quien
puede abrir el Monitor puede crear el conteo, igual que en la vista de
Conteo Cíclico.

Dos bancos: `banco_ccierre_ciclico.js` corre la función sobre hojas en memoria
(dos almacenes, repetidos, uno en conteo abierto, cancelado, correo caído, lo
que no se puede), y `banco_render_ccierre.js` ejecuta el render con DOM de
mentira (casillas, los dos botones, filtrar sin perder lo marcado, una casilla
a mano sin repintar, qué se manda al servidor, cancelar, el servidor que dice
que no y el que revienta).

### Instalación

1. Crear **`Controller_ConteosCierre.gs`** con el contenido de
   `Controller_ConteosCierre.js`. El reporte no depende de ningún otro
   controlador; crear el conteo usa lo que el WMS ya tiene en
   `Controller_Inventario` y `Config` (`getWmsSheet`, `getDatosArticulosBatch`,
   `notificarCreacionTarea`, `formatDateISO`, `cleanID`, `SCRIPT_TIMEZONE`).
2. En `Controller_Reportes.gs`, agregar `'getReporteConteosCierre':1` a
   `_REPORTES_PERMITIDOS`.
3. En `JS_Monitor.html`: el `case 'conteos_cierre'` del switch, la rama
   `else if (type === 'conteos_cierre')` del despacho, el bloque completo
   desde `// --- RENDERIZADO CONTEOS Y CÓMO SE CERRÓ CADA DIFERENCIA ---`
   hasta antes de `// --- RENDERIZADO SALDOS NEGATIVOS Y DESCUADRES ---`
   (`ccierreExpediente`, las fichas, lo de mandar a contar y
   `renderTablaConteosCierre`), y la entrada `conteos_cierre` de
   `REPORT_COL_DEFS`.
4. En `View_Monitor.html`, la opción del menú, en el grupo «Conteos WMS»:
   `<option value="conteos_cierre">✅ Conteos y cómo se cerró cada diferencia</option>`.

## 📤 Exportador de instantáneas (23/09/2026)

Para el cierre semanal automático. El WMS arma una copia fiel de sus hojas y la
deja en Drive; el motor la lee desde la máquina local. Es el mismo camino que ya
funcionó para el tablero: en vez de que el motor entre a buscar, el que tiene
los permisos empuja. **El dominio tiene desactivado el acceso «cualquier
persona» para aplicaciones web**, así que una Web App con token no se puede
desplegar hoy.

Qué resuelve: hoy la extracción depende de que alguien baje un `.xlsx`. En la
simulación de ocho semanas, las cuatro últimas no tenían export y R00 las
habría bloqueado enteras.

Por qué no basta el export a mano, aunque alguien lo baje: al pasar por Excel,
los números se reserializan y `246.6001100000002` se convierte en
`246.60011000000023`. Comparando dos exports, **844 renglones de conteo salían
«cambiados» sin que nadie los hubiera tocado**. La instantánea sale del propio
Sheets con `getValues()`, con un patrón de fecha fijo y los códigos con sus
ceros.

Lo que nunca sale: la contraseña de `WMS_Usuarios` y la hoja
`WMS_Dashboard_Cache`. **El módulo no escribe en ninguna hoja del WMS**: lo
único que escribe es el archivo en Drive. Si algún día alguien le agrega una
escritura, deja de ser un exportador.

### Instalación

1. Crear **`Controller_Exportador.gs`** con el contenido de `Controller_Exportador.js`.
2. Crear una carpeta en Drive para las instantáneas y copiar su ID de la URL.
3. **Configuración del proyecto → Propiedades del script**: agregar
   `EXPORT_FOLDER_ID` con ese ID.
4. Ejecutar `verificarExportador()` desde el editor: dice qué falta y qué hojas
   se exportarían.
5. Ejecutar `exportarInstantaneaADrive()` una vez a mano y comprobar el archivo.
6. Ejecutar `instalarDisparadorExportacion()`: deja el disparador diario a las
   19:00, que es la hora de la foto del cierre. Es idempotente y
   `quitarDisparadorExportacion()` lo retira.

En la máquina del motor hace falta **Google Drive para escritorio** con esa
carpeta sincronizada. Del lado local, la lee
`cierre_semanal/extraer_wms.py --fuente instantanea`, que comprueba el total de
filas que la instantánea declara: si llegó a medias, R00 lo dice.

`exportarHoja(nombre, desde, cantidad)` devuelve una hoja por partes, con el
mismo formato. Existe para el día en que el dominio permita llamar al WMS
directo: ese día solo cambia por dónde entra el dato, no el formato.

### Pasar del clon al WMS real (01/10/2026) — HECHO el 02/10/2026

Cómo quedó, para quien tenga que repetirlo o revisarlo:

* El código del clon se subió al original como **versión 124** («V10- Reportes
  de auditoria y expediente»). La implementación que usa el personal se editó
  **desde el editor** (Implementar → Administrar implementaciones → lápiz →
  versión → Implementar). **No con `clasp deploy -i`:** la aplicación corre
  «como quien la implementa», y `clasp` cambia esa cuenta sin pedir la
  autorización; el link estuvo 13 minutos en «Acceso denegado» por eso.
* Exportador: propiedad `EXPORT_FOLDER_ID` = la carpeta `WMS
  instantaneas/produccion` del Drive de la cuenta que implementa producción. El
  activador se crea desde el menú **Activadores** (función
  `exportarInstantaneaADrive`, temporizador diario, de 19:00 a 20:00): el
  proyecto original declara sus permisos a mano y no incluye el de crear
  activadores, así que `instalarDisparadorExportacion()` falla ahí.
* La base del cierre lee el libro real desde las 12:48 (`.env`:
  `WMS_INSTANTANEAS`; `cargar.py --cambiar-libro-wms --confirmar`).

Lo que sigue es el procedimiento tal como se escribió el día anterior.

Hasta hoy la base del cierre lee el libro del **clon**, y el clon dejó de
moverse el 21/09: R04 (recepciones) y R12 (conteos sin reflejo en el ERP) no ven
nada posterior. `reglas.py` lo avisa en cada corrida («AVISO WMS: el libro del
WMS no registra un conteo desde el 2026-09-21…»).

**Instalar esta versión del exportador, no una copia anterior.** Hasta el
01/10 leía una sola página de 5,000 renglones por hoja: el detalle de conteos
del clon ya tiene 4,511 y el del WMS real tiene más, así que la instantánea
habría llegado cortada y el motor la habría rechazado entera. Ahora lee la hoja
completa por páginas (`_expoLeerTodo`); el banco de extracción lo prueba con
12,345 renglones.

**En el WMS de producción** (quien tenga permiso de editar su proyecto de Apps
Script; el disparador corre con la cuenta de quien lo instala):

1. Crear `Controller_Exportador.gs` con el contenido de `Controller_Exportador.js`.
   Usa `SCRIPT_TIMEZONE` de `Config.gs`; si el WMS original no la tiene,
   agregar `const SCRIPT_TIMEZONE = Session.getScriptTimeZone();`.
2. Crear una carpeta **nueva** en Drive para el WMS real —por ejemplo «WMS
   instantaneas PRODUCCION»—, en el Drive de esa cuenta o compartida con ella
   como editora, y sincronizada en la PC del motor. **No la del clon**: el
   exportador conserva las últimas 14 instantáneas de la carpeta sin mirar de
   qué libro son, y los dos libros se borrarían el uno al otro.
3. Propiedades del script: `EXPORT_FOLDER_ID` con el ID de esa carpeta.
4. `verificarExportador()`: debe decir la carpeta, el **libro con su ID** y las
   hojas con cuántos renglones tiene cada una.
5. `exportarInstantaneaADrive()` una vez a mano.
6. `instalarDisparadorExportacion()`: todos los días entre las 19:00 y las
   20:00 (Apps Script no da el minuto exacto; el clon exporta a las 19:57).

**En la PC del motor:**

7. En `.env`: `WMS_INSTANTANEAS=G:\Mi unidad\WMS instantaneas PRODUCCION` (la
   ruta local de la carpeta sincronizada).
8. `python cierre_semanal/cargar.py --cambiar-libro-wms` — solo compara. Hay
   que ver: ningún `REPARO` (columnas que el motor no reconoce); casi el 100 %
   de los renglones de conteo «en los dos libros» (el clon es una copia); lo
   que está «solo en la base» (pruebas hechas en el clon) pocas y explicables;
   y «lo nuevo va del 21/09 a hoy».
9. `python cierre_semanal/cargar.py --cambiar-libro-wms --confirmar --por "nombre"`.
   Fija el libro nuevo (`ctl.parametro wms.libro_id`, firmado) y retira lo que
   solo existía en el clon (deja de ser vigente; no se borra). Se niega si la
   instantánea trae reparos o si menos del 90 % de lo que la base tiene está en
   el libro nuevo.
10. `python cierre_semanal/cargar.py --diario` y `python cierre_semanal/reglas.py`.
    El aviso desaparece, R04 juzga las compras que tenía pendientes y R12 ve de
    golpe todos los conteos posteriores al 21/09: son hallazgos nuevos, no
    heredados.
11. En el clon, `quitarDisparadorExportacion()`. Con carpetas separadas no
    estorba, pero ya no hace falta.

Desde ese momento la base **solo carga instantáneas de su libro**: si en la
carpeta aparece una de otro libro, la corrida diaria la avisa y no la carga. El
n8n que dispara la corrida diaria tiene que correr **después de las 20:00**,
cuando la instantánea ya está en Drive.

### El orden del cerco (25/09/2026)

Las seis tablas del cerco (traslados, tránsito de ruta, recepciones,
devoluciones, packing y ventas con merma) van **de la más reciente a la más
vieja**. Antes se ordenaban poniendo primero lo que tenía problema, y dentro de
cada grupo quedaba el orden en que vino la consulta: en la pantalla eso se veía
como fechas revueltas —una recepción de julio encima de una de agosto—.

Lo que protegía el orden viejo sigue protegido, pero por otro lado: **cuando la
lista pasa del tope visible (30 filas, 40 en packing y ventas), todo lo que hay
que revisar entra igual** y el resto se completa con lo más reciente. El
subtítulo avisa cuando eso pasa: «se ven 30 de 48, de la más reciente a la más
vieja; las que hay que revisar están todas». Una brecha de marzo no queda
escondida detrás de treinta filas nuevas que cuadran.

En `JS_Monitor.html`: la función `cercoOrden(lista, fecha, problema, tope)` y su
`masFilas(r)`, más las seis llamadas. La fecha de cada tabla es la que se ve en
su columna: `fecha_envio` en traslados y packing, `dia` en ruta, `fecha` en
recepciones, devoluciones y ventas.

### El conteo de la recepción (25/09/2026)

Una tarea de recepción del WMS lleva **dos cosas que es fácil confundir**:

- **lo de la puerta** — lo esperado de la orden contra lo que Logística tecleó
  al recibir. Eso ya estaba en las columnas ERP y WMS.
- **el conteo** — el teórico del sistema contra lo que se contó en el piso. **Esta
  es la que termina en un ajuste**, y la que suma el resumen consolidado que se
  ve al cerrar la recepción.

Son **dos columnas**, para que cada una se lea de un vistazo:

- **«Conteo · este código»**: la diferencia del renglón, y debajo `teórico → físico`.
- **«Conteo · la recepción»**: cómo cerró la tarea entera, con las averías si las hubo.

**Sin montos**: el dinero del ajuste no va en estas columnas.

| Veredicto | Qué significa |
|---|---|
| `CUADRÓ` | todo lo contado coincide con el teórico |
| `CON DIFERENCIAS` | «2 de 9 con diferencia» |
| `SIN CONTAR` | la recepción está cerrada y nadie contó nada |
| `ABIERTO` | la tarea sigue abierta o en conteo |

Ejemplo real (recepción `REC-20260420-1103-260` del 20/04): el ENV DELI salió
**+6** (teórico 53 → físico 59) y en la misma tarea los vasos foam salieron
**−446** y **−494**: 7 de 12 renglones con diferencia. Mirando solo la puerta, ese
mismo renglón decía −5, que es otra cosa: la entrada 10104599 que nadie
verificó.

Por qué también la tarea entera: una recepción donde el conteo se fue −446 en otro
código es una recepción que se cerró mal, y eso cambia cuánto creerle a la línea
de este. Las averías se cuentan aparte: no son diferencia de conteo, y una
recepción puede cuadrar con avería.

**Un renglón sin contar no es un cero**, es que nadie lo contó; por eso
`SIN CONTAR` existe como veredicto propio y la diferencia queda vacía.

En `Controller_AuditoriaRecepciones.gs`, `_recepLeerWMS` lee cuatro columnas más
del detalle: `Stock_Snapshot` (teórico), `Total_Convertido` (físico),
`Diferencia`, `Costo_Snapshot`, y si el renglón se contó. En
`Controller_Expediente.gs`: `_expConteoRecepcion(t)` y su llamada dentro de
`_expRecepciones` **antes** de recortar los renglones al grupo (dos líneas más
abajo las líneas ya no están completas), los campos `conteo_*` de cada fila y
`resumen.recepciones_con_conteo_descuadrado`. En `JS_Monitor.html`: las dos
columnas, las funciones `conteoArt(x)` y `conteoRc(x)`, el chip del resumen y la
recepción con el conteo descuadrado como fila que no se esconde al recortar.

---

## 🧬 Auditoría de documentos del SIC (11/11/2026)

Un reporte más del grupo «Auditoría» de la pestaña Reportes. Responde tres
preguntas sobre los documentos del SIC: **cuáles están duplicados**, **cuáles se
anularon o se borraron**, y **cuáles se rehicieron** (iguales o con cambios).
Cada fila es **un caso**, no un documento: dos pedidos iguales son un caso.

### Qué muestra

| Alerta | Qué es | Cuándo salta |
|---|---|---|
| D1 | Pedido duplicado y facturado dos veces | Dos pedidos vivos del mismo cliente, mismo contenido, mismo día, los dos con factura |
| D3 | Factura duplicada | Dos facturas vivas del mismo cliente, mismo contenido, mismo día |
| D4 | Transacción de inventario duplicada | Misma clase y mismo contenido a 30 días o menos |
| D5 | Recepción con el comprobante repetido | El mismo NCF del mismo proveedor en dos recepciones (mira un año atrás) |
| D7 | Devolución repetida | Dos devoluciones iguales de la misma factura (mira un año atrás) |
| A1 | Pedido cancelado con orden de despacho | Cancelado que ya tenía orden de despacho |
| A3 | Documento borrado | El rastro dice que se creó y la fila ya no existe (facturas, devoluciones, envíos) |
| R1 | Pedido cancelado y rehecho igual | Cancelado con uno vivo idéntico del mismo cliente a ±3 días |
| R2 | Pedido cancelado y rehecho con cambios | Lo mismo, con el 60 % o más de los artículos en común y no idéntico |
| R2C | Pedido cancelado y rehecho a otro cliente | Cancelado (3 renglones o más) con uno vivo idéntico de otro cliente a ±1 día |
| R4 | Reverso que no cuadra | Una transacción y su contraria con los mismos artículos y otra cantidad, a 7 días o menos |
| M1 | Recepción reescrita | Modificada un día o más después de creada. El rango es el de la **modificación** |

**Niveles**, los mismos de los reportes de conteo: `CRÍTICO` (sin corregir y de
RD$ 10,000 o más; un documento borrado; una recepción reescrita sin autorización
cerca, por otro usuario o a más de 7 días), `OBSERVACIÓN` (sin corregir o por
confirmar, de menos de RD$ 10,000), `SIN EFECTO` (un duplicado que no movió nada:
se anula; desde el 13/11/2026), `CORREGIDO` (el duplicado ya se deshizo),
`INFORMATIVO` (explicado, no era un problema: salió en una sola factura, es una
factura repartida en dos recepciones, un traslado que se repite, un pedido
rehecho igual) y `BAJO` (menos de RD$ 200).

**Solo los cuatro primeros llegan al usuario.** Los explicados y los de poco monto
tuvieron su filtro («Explicados») unas horas y el usuario lo quitó: «no me
aporta absolutamente nada». Se siguen clasificando, para no confundirlos con lo
que hay que atender, pero el servidor no los devuelve: ni lista, ni filtro, ni
Excel. «¿Cómo se lee?» dice cuántos quedaron fuera. En el año: llegan 231 casos
(172 por atender y 59 corregidos) y quedan fuera 125.

**Un caso que se corrige deja de salir en la lista y tiene su filtro.** Por
defecto se ve solo lo que hay que atender (`CRÍTICO` y `OBSERVACIÓN`). Si hay
corregidos aparece el filtro «Corregidos»; con todo por atender no aparece
ningún filtro. El reporte se calcula en vivo: en
cuanto la corrección está en el SIC, el caso cambia de sitio.

**Cuándo un caso está corregido.** «Tiene devolución» no es «se corrigió»:
medido en 2026, el 44 % de las devoluciones y el 70 % de las notas de crédito
cubren menos del 95 % de su factura. La regla:

- Un pedido o una factura duplicados están corregidos cuando quedan **menos de
  dos cobros en pie**: una factura se anuló, o su devolución o su nota de
  crédito la cubre desde el 95 % de su monto (`ADOC.PARTE_CORREGIDA`). De
  devolución y nota de crédito de una misma factura se toma la mayor, no la
  suma: a veces la nota es la cara contable de la misma devolución.
- Con una corrección por menos, el caso sigue abierto y lo dice: estado
  `CORREGIDO EN PARTE`, y su trazabilidad termina en «La corrección no cubre el
  duplicado». En el año, uno de los que antes pasaban por corregidos era de
  estos.
- Una transacción de inventario duplicada está corregida cuando existe su
  contraria con el mismo contenido (`YA REVERSADA`).

### La pantalla (rediseñada el 11/11/2026)

La primera versión ponía todo en la tabla —usuarios, documentos, separación,
códigos y un párrafo de lectura por fila— y abrumaba. Ahora:

- **La lista sirve para encontrar el caso.** Cinco datos por fila: el nivel (un
  punto de color), qué pasó, con quién, el monto y la fecha. Sin encabezado, sin
  códigos.
- **La historia se cuenta al tocarlo**, en una ventana: la trazabilidad del caso
  como línea de tiempo, con los documentos del caso mezclados en orden de hora,
  y al final una frase de «Qué revisar». Con los botones «Ver un documento» se
  ve la historia de uno solo y lo que trae (salen también cuando el caso tiene
  un solo documento).
- **Cada paso dice de qué clase es:** lo anotó el SIC (verde), lo dedujo el
  reporte (azul: «idéntico», «no es igual»), se canceló o se reescribió (gris),
  está mal o sigue sin corregir (rojo), o **el SIC no lo guarda** (punteado:
  quién borró, qué traía antes una recepción). Así la ventana no aparenta saber
  más de lo que se sabe. La hora de una cancelación es la del último cambio del
  pedido y lo dice.
- **Tres tarjetas** en vez de nueve: críticos, por revisar y el dinero duplicado
  sin corregir (lo corregido no suma). El resto son los botones de grupo.
- **El filtro de situación**, a la derecha: «Por atender» y «Corregidos», cada
  uno con su cuenta. Solo aparece si hay corregidos.
- **Los textos largos** (cómo se lee, los umbrales, el resumen de pedidos
  cancelados, lo que no se lista) están detrás de «¿Cómo se lee?».
- Un comprobante que se repite en decenas de recepciones se resume: las tres
  primeras, las dos últimas y cuántas hay en medio.

El Excel conserva todo el detalle: las 18 columnas de siempre y una más,
`19_AJUSTES`, con cuántos ajustes de inventario tuvieron los productos del caso.

**Los productos y sus ajustes (12/11/2026, pedido del usuario).** «Me gustaría
ver otra línea de trazabilidad que apunte si se han hecho ajustes de algunos de
los productos que se encuentran ahí», y «cuando yo le dé al doc, que aparezca
información de los productos que contiene y las cantidades». Un duplicado saca
del libro mercancía que sigue en el almacén; si después alguien la «encuentra»
con un ajuste, el error de facturación quedó tapado en el inventario. Lo que se
hizo:

- **Al tocar un documento** de la ventana salen, debajo de sus pasos, sus
  productos con la cantidad y la unidad de medida («40 cajas», «1 fardo»). Ocho
  a la vista y «Ver los N productos». El producto que tuvo un ajuste lleva una
  flecha (entró, salió o las dos cosas).
- **Debajo de la línea del caso va otra:** «Ajustes de inventario de estos
  productos». Cada paso es un ajuste: su clase y su número, el día, cada
  producto con la cantidad y su signo, quién lo hizo y su observación. Cinco a
  la vista y «Ver los N ajustes completos». Si no hay ninguno lo dice en un
  renglón («Sin ajustes de estos productos · Desde el … hasta hoy»). Con un
  documento elegido, solo los ajustes de los productos de ese documento.
- **«Misma cantidad»** marca el ajuste que es exactamente por lo que trae un
  documento del caso. Es una pista, no una prueba.
- **En la lista**, el caso cuyos productos tuvieron ajustes lleva unas flechas
  moradas junto a «qué pasó».

Las reglas (las decidió el usuario sobre una maqueta: «sí, míralo hasta la
fecha, sin averías»):

- Ajuste es: ajuste positivo (clase 17), ajuste negativo (18) y toma física (8 y
  9). **Sin averías (19) ni decimales (23).** `ADOC.AJUSTE`.
- Se miran **desde el día del primer documento del caso hasta hoy**, sin tope.
- El 101 y el 102 se miran juntos, cada uno en su libro (el 102 está en la base
  de Optimar); el 202 y el 203, cada uno por su lado. `ADOC.EDIFICIO`.
- Un código hijo y su padre son el mismo producto (`TinvArticulosDependientes`):
  se comparan en unidades del padre. En esa tabla un código puede venir dos
  veces (9 de 664): vale la primera fila; y un padre puede ser hijo de otro (4):
  se sube hasta tres veces.
- En los casos de inventario (transacción duplicada, reverso que no cuadra), las
  transacciones del propio caso no salen como ajuste. La llave es número,
  sucursal y clase: el número se repite entre clases.
- Ninguna de las dos listas lleva montos. Quién hizo el ajuste va como «u12»; su
  nombre viaja en `personas`, como los demás.
- De una toma física el SIC no guarda quién la hizo (no tiene transacción ni
  rastro), y la ventana lo dice. Los ajustes manuales siempre traen quién y
  observación (medido: 449 de 449 en 2026).
- La fecha del ajuste es la del kardex (`TinvMovimientosDetalle.MODIFICADO`), que
  viene sin hora.

Medido el 12/11/2026 (01/01–12/11, las dos empresas): de 220 casos, 209 tienen
productos (los 11 documentos borrados no: el SIC no guarda qué traían); **109
tienen algún ajuste de sus productos** (363 ajustes, 584 renglones) y **17, uno
por la misma cantidad**. La mitad de los documentos trae 2 productos o menos; el
mayor, 68. Cuesta 10 consultas más y unos 3 s. Los ajustes de un año son pocos
(1,271 renglones en D' Plásticos Edison, 6 en Optimar): se piden de una vez por
libro, filtrados por los artículos de los casos y sus familias, y el WMS los
reparte. **Paridad con una cuenta aparte en Python** sobre el SIC (bajando todos
los ajustes, sin filtrar por artículo): 209 casos comparados, los mismos 584
renglones y las mismas 101 marcas de «misma cantidad»; ninguna diferencia.

Si el kardex no responde, el reporte sale igual, con los productos, y lo avisa
arriba. `resumen.cuentas.conAjustes` y `conAjusteIgual` dicen cuántos casos
tienen ajustes.

**Lo que hizo cada documento (13/11/2026, pedido del usuario).** «Lo que
realmente debemos medir es qué documento duplicado realmente movió el
inventario o afectó al cliente; los que no, se pueden mostrar, pero no en un
estado tan crítico.» Y después, sobre una maqueta: «cobrado dos veces, siempre
crítico» y lo sin efecto «en Por atender, en gris».

Por qué. El SIC guarda una factura por partes y sin una sola transacción:
encabezado, renglones, forma de pago y comprobante fiscal primero; después el
kardex, el cargo al cliente y el enlace con el pedido; al final cierra el
comprobante. A veces se corta a la mitad y queda una factura «Completa» que no
sacó el inventario ni se le cargó al cliente, con su comprobante sin cerrar (la
101010039472 del 05/11, rehecha 71 minutos después como 101010039474). El
reporte la contaba como un cobro doble de RD$ 68,000.

Qué se mira de cada documento de un duplicado (D1, D3, D4, D5, D7):

| Documento | Inventario | Cliente o proveedor | Cobro |
|---|---|---|---|
| Factura | `TinvMovimientos`, Documento = sucursal + número | `TcliMovimientosCuentas.DocumentoID` (sin índice: se busca por la fecha y ahí por el documento) | detalle de la cuenta con `ReferenciaID` = sucursal + número en un «RECIBO DE INGRESO» |
| Devolución / nota de crédito de esas facturas | entrada al kardex | crédito al cliente | — |
| Devolución duplicada (D7) | entrada al kardex | crédito al cliente | — |
| Transacción (D4) | llegó al kardex con su clase | — | — |
| Recepción (D5) | entró al kardex | `TsupMovimientosCuentas` («RECEPCION DE MERCANCIA») | — |

Y si el comprobante fiscal de la factura quedó sin cerrar
(`TconDocumentosFiscales.ClaseGastoID` vacío: «a medio guardar»).

Con eso, cada caso tiene un efecto y su nivel:

| Efecto | Etiqueta | Nivel | Lo que corresponde |
|---|---|---|---|
| Cobrado dos veces | «Cobrado N veces» | **CRÍTICO siempre**, aunque valga poco | Devolución (o nota de crédito) de una y devolverle al cliente lo pagado de más |
| La corrección creó un efecto | «La corrección no corresponde» | **CRÍTICO siempre** | Con Contabilidad: reversar la corrección y anular la factura |
| Cargado dos veces, sin cobrar | «Cargado N veces, sin cobrar» | por monto | Devolución o nota de crédito antes de que lo pague |
| Cargado dos veces al proveedor | «Cargado N veces al proveedor» | por monto | Confirmar con Compras antes de pagar |
| Devolución acreditada dos veces | «Acreditado N veces al cliente» | por monto | Confirmar con ventas; reversar la que sobra |
| Solo el inventario dos veces | «Inventario N veces» | por monto | Devolución; si es de contado, revisar la caja |
| No movió nada | «Sin efecto: anular» | **SIN EFECTO** (gris, nunca crítico) | Anular; nunca devolución ni nota de crédito |

Lo corregido sigue igual. Una recepción con el comprobante repetido y contenidos
distintos enseña su tabla pero no se juzga (puede ser una factura repartida).

- **La pantalla.** La fila lleva la etiqueta del efecto junto al título; lo sin
  efecto, punto y título en gris, dentro de «Por atender». La ventana trae la
  tabla «Lo que hizo cada documento» (una fila por documento y por cada
  corrección, una columna por efecto, «N veces» en rojo en lo que sigue
  duplicado, «no correspondía» en la corrección que creó un efecto) y, abajo,
  «Lo que corresponde» en lugar de «Qué revisar».
- **La tarjeta de dinero** se llama «Cobrado o cargado de más RD$» y suma solo
  lo abierto que le tocó el dinero a un cliente o a un proveedor; lo que solo
  movió inventario o no movió nada no suma.
- **El Excel** tiene una columna más, `20_EFECTO`, con la etiqueta; «Lo que
  corresponde» va en `17_QUE_REVISAR` y lo que hizo cada documento se agrega a
  `13_LECTURA`.
- **El servidor** devuelve `efectos[caso] = { tipo, etiqueta, cols, filas, doble,
  nota }`, sin montos (`_stripMoney` no lo toca), y en `resumen.cuentas`:
  `sinEfecto`, `cobradoDosVeces` y `correccionesQueNoCorresponden`.
- **Si el SIC no responde** a esta consulta, los niveles son los de siempre, la
  tarjeta suma como antes y se avisa arriba.

Medido el 13/11/2026 (01/01–13/11, las dos empresas): de 222 casos, 91 tienen
efecto leído: 19 cobrados dos veces, 5 cargados sin cobrar, 6 solo inventario,
2 devoluciones acreditadas dos veces, 3 sin efecto, 1 corrección que no
corresponde (la del 14/05 en el 203), 1 corregido en parte, 2 recepciones sin
juzgar y 52 corregidos. Críticos: 77 (antes 65); por revisar: 90 (antes 102);
sin efecto: 3. Es una consulta por empresa: 1.6 a 4 s. Escrita con columnas
calculadas (`CASE WHEN EXISTS`) tardaba 14.5 s: el servidor elegía otro plan; va
como filtros unidos. **Paridad con una cuenta aparte en Python** sobre el SIC
(otras consultas, documento por documento): 91 casos, la misma lectura en todos.

**El cliente genérico (12/11/2026, pedido del usuario).** «Las facturas de
cliente genérico no se pueden tomar como duplicadas, a menos que no tengan casi
ninguna diferencia de tiempo.» Por el genérico pasa todo el que compra sin
cuenta: dos facturas suyas iguales el mismo día son, casi siempre, dos personas
que compraron lo mismo. La regla:

- De un cliente genérico, dos facturas (o dos pedidos) iguales solo son un caso
  si entre una y la siguiente hay **un minuto o menos** (`ADOC.SEG_GENERICO`).
  Tres iguales, dos seguidas y otra en la tarde: el caso son las dos seguidas.
- Se le reconoce **por el nombre** («GENERICO» en `TcliClientes`,
  `ADOC.NOMBRE_GENERICO`) y, por si alguno no lo dice, por cantidad (más de 300
  pedidos o 500 facturas en un año). Antes era solo por cantidad y se le dejaba
  fuera del todo: en D' Plásticos Edison hay seis genéricos y los cuatro chicos
  (206, 134, 129 y 5 facturas al año) pasaban como clientes normales, con sus
  facturas iguales como duplicadas.
- Medido en el año: los genéricos tienen 413 grupos de facturas iguales el mismo
  día; 284 con más de una hora entre ellas y solo 11 con un minuto o menos. Con
  la regla quedan 3 casos (39, 44 y 58 segundos), y salieron 14 que eran ventas
  distintas. La mayoría de los que sí son casi simultáneos vale menos de RD$ 200
  y no cuenta.
- En el SQL, `LAG` y `LEAD` dan los segundos al documento igual anterior y al
  siguiente, y de un genérico solo viajan los que tienen otro a un minuto o
  menos; el WMS vuelve a partir el grupo en tandas con los renglones ya
  confirmados.

**Fuera a propósito:** los ajustes por decimales (clase 23). Los traslados entre
empresas que se repiten son de los explicados.

**Lo que el SIC no deja ver, y el reporte lo dice:** quién canceló o borró, y
qué traía una recepción antes de reescribirse. «Creado» sale del rastro
(`TsysRows`); «fecha» y «dueño», del documento, cuando el programa no dejó
rastro.

### Cómo se calcula

El WMS no puede bajar un año de documentos para compararlos. El SQL resume cada
documento en una **firma** (renglones, unidades y `CHECKSUM_AGG` de artículo y
cantidad) y devuelve solo los que comparten firma con otro; de esos se traen los
renglones y el WMS confirma que son iguales de verdad.

Medido contra el SIC el 11/11/2026: del 01/01 al 11/11, las dos empresas, **49
consultas, 18.7 s de SQL, 654 KB de filas**; la consulta más lenta, 4 s. Una
semana: 30 consultas y 5 s. Con los productos y los ajustes (12/11/2026): 59
consultas, 19–21 s y 898 KB; lo que llega a la pantalla pesa 449 KB. Dos consultas necesitaron cuidado, y está escrito en el código:

- El reemplazo de los cancelados lleva `OPTION (HASH JOIN)`: sin él, un rango de
  un mes tardaba 23 s y uno de un año 2 s.
- El programa abierto antes de un documento borrado se busca aparte, uno por
  documento: como subconsulta tardaba 11 s; así, 0.1 s cada uno.

**Paridad con la referencia en Python** (el cuaderno de casos del paso 0, D'
Plásticos Edison, 01/01–11/11/2026, corridos el mismo día): D1 17 (11 corregidos,
4 probables, 2 a confirmar), D3 69 (40, 5, 9, 15), D4 9 de RD$ 500 o más (4
traslados, 4 reversadas, 1 a confirmar), D5 10 (9 y 1), D7 2, R2 30, R2C 14, R4 6,
M1 38, A3 10, 123 cancelados que nacieron cancelados, 43 con orden de despacho.
Iguales en los dos lados. El WMS ve además tres recepciones creadas en 2025 y
reescritas en 2026, y Optimar.

### Instalación

**Un archivo nuevo:** `Controller_AuditoriaDocumentos.gs`.

**En `Controller_Reportes.gs`, tres cambios:**

1. En `_REPORTES_PERMITIDOS`, una línea más (y la coma en la anterior):

```js
  'getReporteAuditoriaDocumentos':1
```

2 y 3. En `_stripMoney`, antes del `return res;`:

```js
  if (res.personas) delete res.personas;
  if (res.trazas) Object.keys(res.trazas).forEach(function(k){ stripArr(res.trazas[k]); });
```

Las filas y los pasos llevan a los usuarios del SIC como «u12»; sus nombres
viajan en `personas` y solo le llegan a quien ve moneda (ADMIN, GERENCIA,
FINANZAS, COMPRAS o la columna `VerMoneda`). El dinero va en `09_MONTO_RD` y
`16_CAMBIO_RD` de la fila y en `CAMBIO_RD` del paso, que `_stripMoney` reconoce
por su nombre; ningún texto lleva montos. `trazas` trae los pasos de cada caso,
por la llave de la columna `18_CASO`. `productos`, `ajustes` y `articulos` (lo
que trae cada documento y los ajustes de inventario de esos productos) no llevan
dinero y `_stripMoney` no los toca: **no hay cambios nuevos en este archivo.**

**En `View_Monitor.html`**, en el grupo «── Auditoría ──» del selector:

```html
<option value="audit_docs">🧬 Auditoría de documentos (duplicados, anulados y rehechos)</option>
```

**En `JS_Monitor.html`, tres cambios:**

1. En el `switch(type)` de `generarReporteVisual`:

```js
case 'audit_docs':      funcName = 'getReporteAuditoriaDocumentos';   title = '🧬 Auditoría de documentos — duplicados, anulados y rehechos'; break;
```

2. En la cadena de `if (type === …)` que elige el render:

```js
} else if (type === 'audit_docs') {
    renderTablaAuditoriaDocumentos(currentReportData, res);
```

3. El bloque `// --- RENDERIZADO AUDITORÍA DE DOCUMENTOS DEL SIC ---` entero
   (`renderTablaAuditoriaDocumentos`, `adocGrupo`, `adocSituacion`,
   `adocAyuda`, `adocAbrir`, `adocDoc`, `adocMas`, `adocCerrar`, `adocCuando`,
   `adocCantidad`, `adocPintar` y `adocVentana`). La ventana cuelga de `document.body` con el id
   `adoc-ventana` y se cierra con la equis, con Escape o tocando fuera.

**En `Controller_IA.gs`, un corte** al principio de `iaSugerenciasReporte`,
después de la comprobación del permiso:

```js
    if (tipo === 'audit_docs') {
      return JSON.parse(JSON.stringify({ success: false, error: 'Este reporte no se analiza con IA: lleva nombres de clientes y de proveedores y textos de los documentos, y esos no salen del WMS.' }));
    }
```

Este reporte **no se manda a «Sugerencias IA»**. El digesto genérico decide por
el nombre de la columna qué es un cliente, un producto o un texto del personal, y
no reconoce «CON_QUIEN», «CONTENIDO» ni «DETALLE»: los dejaría pasar. Si se
quiere la IA aquí, se le hace su propio digesto, solo con cuentas, como el de
Control de Ajuste o el del Expediente. El botón sigue ahí y responde con ese
mensaje.

**No usa hojas del WMS ni Script Properties nuevas:** solo lee el SIC por el
mismo servicio de los demás reportes. Si Optimar no responde, audita D'
Plásticos Edison y lo avisa arriba.

### Bancos (carpeta `pruebas_wms/`)

- `banco_auditoria_documentos.js`: corre el controlador en Node contra el SIC de
  verdad por un puente de solo lectura (`puente_sic.py`), con el mismo SQL que
  manda el WMS. Mide cada consulta y comprueba 75 cosas (ningún texto ni paso con
  montos ni nombres, lo que recibe quien no ve moneda, tarjetas contra filas, y
  de la trazabilidad: que cada caso tenga la suya, en orden, con las
  conclusiones al final y sin pasar de 12 pasos; y de lo corregido: que tenga su
  nivel, que no pida revisar nada y que no sume en la tarjeta de dinero; y de
  los productos y los ajustes: que todo caso menos el borrado traiga los suyos,
  con nombre y unidad, que ningún ajuste sea anterior a su caso ni lleve montos
  o nombres, y que solo se pidan las clases 8, 9, 17 y 18; y de lo que hizo cada
  documento: que todo duplicado abierto lo traiga, que cobrado dos veces sea
  crítico y lo sin efecto gris, que la etiqueta y lo que corresponde vayan con el
  efecto, y que la consulta no lea montos). Es en vivo: necesita el `.env`.
- `banco_render_auditoria_documentos.js`: ejecuta el bloque de render del Monitor
  con un `document` de mentira por todos sus caminos —la lista, los grupos, el
  filtro de situación, la ayuda, y la ventana: abrirla, ver un solo documento,
  cerrarla con la equis, con Escape y tocando fuera; los productos de un
  documento, la línea de ajustes, las listas largas y las cantidades; el nivel
  gris, la etiqueta del efecto y la tabla «Lo que hizo cada documento»— y
  comprueba que el reporte no sale hacia la IA (130 comprobaciones; 145 con datos
  reales).
  No lee el SIC.
- `auditoria_documentos.test.js`: la regla de «corregido», con un SIC de mentira
  y 52 escenarios: la factura duplicada que está por atender y, ya con su
  devolución completa, deja de estarlo; la devolución parcial que no corrige; el
  95 % justo; la factura anulada; el reverso de inventario; lo que no era un
  problema o vale poco, que no llega; el cliente genérico (20 segundos sí, 5
  minutos no, el minuto justo, las tandas); y los productos y sus ajustes (el
  ajuste posterior sale y el anterior no, averías y decimales no cuentan, el 101
  con el 102, el código hijo con su padre, la toma física sin autor, las
  transacciones del propio caso, y el kardex caído); y lo que hizo cada documento
  (cobrado dos veces crítico aunque valga RD$ 150, cargado sin cobrar por monto,
  la factura a medio guardar sin efecto, la devolución que no correspondía, el
  contado, la transacción que no llegó al kardex, y el SIC caído). Corre con las
  demás pruebas de Node del WMS (`node --test "pruebas_wms/*.test.js"`: 131).

---

## 🚨 Auditoría Packing List: carga, choferes, facturación y conteo (17/11/2026)

El reporte de packing ya no abre con la tabla de líneas. Abre con cuatro tarjetas
y cuatro vistas, y lo que se quedó sin cargar se puede marcar y mandar a contar.

### Qué mide

Una **línea** es un producto dentro de un pedido. Solo se juzgan los packing
cerrados (`Completado`); los abiertos y los anulados no entran en los porcentajes.

| Tarjeta | Qué es |
|---|---|
| No cargado | líneas de las que no se cargó nada, sobre las líneas de packing cerrados |
| Packing completos | packing cerrados sin ninguna línea incompleta |
| Facturado a tiempo | pedidos facturados en 2 días hábiles o menos, con la mediana |
| Verificados con conteo | productos que se quedaron y ya se contaron después; cuántos con diferencia |

- **«No cargó» es cargar cero.** Lo cargado a medias va aparte, con su filtro.
  Cargado es lo mayor entre lo confirmado y lo facturado.
- **Existencia ese día:** la de la capa de sobreventa (existía + entradas del día,
  el 101 y el 102 juntos). «Había» es que alcanzaba para lo pedido en la línea.
- **Conteo:** el último conteo cerrado del producto (su master o un dependiente) en
  el mismo edificio, posterior al primer packing del período en que se quedó. Los
  conteos de recepción no cuentan. Una diferencia es de una unidad o más.
- **Días hábiles:** sin sábados, domingos ni los feriados de `CARGA_FERIADOS`
  (los de 2026, copiados del calendario del cierre; falta cargar 2027).

### Las vistas

- **Productos:** una fila por producto y almacén, con casilla. «Mandar a contar»
  crea un conteo cíclico a ciegas por almacén con `crearCiclicoDesdeConteosCierre`
  (el de «Conteos y cómo se cerró»), que deja fuera lo que ya está en un conteo
  abierto. Al tocar la fila sale cada packing en que se quedó, con su pregunta.
- **Packing list:** una fila por packing. Al tocarla sale la tabla de siempre
  (pedido, factura, cantidades, existía, quedó, sobreventa, auditoría) en una
  ventana, con la carga de cada línea.
- **Choferes:** packing, cuántos completos, líneas, % no cargado y las últimas
  semanas. Con menos de 5 packing dice «muestra chica». Al tocar uno salen sus packing.
- **Facturación:** el reparto en días hábiles y dos listas: fuera de plazo y
  cargado sin factura. Un pedido sin factura que no cargó nada no se lista.

### Qué se instala

No hay archivo nuevo. Cambian tres:

1. **`Controller_Reportes.js`**, solo `getReportePackingList`:
   - el bloque devuelve `env.SucursalID AS Alm`;
   - la consulta va sin CTE (el bloque como subconsulta en el `FROM`) y devuelve
     además `Alm`, `FechaPedido` y `FechaFactura`;
   - cada fila lleva cuatro columnas más: `ALM`, `ESTADO_RUTA`, `F_PEDIDO`, `F_FACTURA`;
   - detrás de la capa de sobreventa se llama a `_packingCarga(data, config)`,
     dentro de un `try`: si falla, el reporte sale igual y lo dice en un aviso.
2. **`Controller_Sobreventa.js`**: al final, el bloque «CAPA DE CARGA»
   (`_packingCarga` y sus ayudantes `_carga…`). Agrega a cada fila `REPETIDA`,
   `CARGA`, `EXIST`, `DIAS_HAB`, `PLAZO`, `MASTER`, `MASTER_NOMBRE`, `UMB`,
   `CONTADO`, `CONTEO`, `CONTEO_FECHA` y `CONTEO_DIF`, y cinco tarjetas. Usa, si
   están, `getDatosArticulosBatch` y `_ccLeerWMS`; sin ellos dice «SIN DATO».
   No escribe nada.
3. **`JS_Monitor.html`**:
   - el bloque `// --- RENDERIZADO PACKING LIST (V17 …) ---` entero, hasta el del
     Stock físico (funciones `pk…` y `renderTablaPacking`);
   - doce columnas más en `REPORT_COL_DEFS.packing`, para el Excel.

Las columnas de siempre no cambian de nombre ni de valor: el correo automático
de alertas de packing (`Controller_Automation.js`) sigue igual. Ningún nombre de
columna nuevo cae en `_stripMoney`, y los que identifican algo (`ALM`, `MASTER`,
`MASTER_NOMBRE`, `CONTEO`) usan el vocabulario que la barrera de la IA ya enmascara.
Si el servidor no trae la capa, la pantalla dibuja la tabla de antes.

### Cómo se prueba

- `node pruebas_wms/banco_packing.js [desde] [hasta] [--cache] [--json salida.json]`:
  corre el reporte de verdad contra el SIC (puente de solo lectura) y los conteos
  de la última instantánea del WMS. 48 comprobaciones: el vocabulario de cada
  columna, las tarjetas contra las filas, «no cargó» igual a lo que el reporte ya
  llamaba DESCARTADO, los días hábiles (fin de semana y el feriado del 09/11),
  `_stripMoney`, el mismo conteo con celdas `Date` que con texto, y el reporte sin
  el lector de conteos. Es en vivo: necesita el `.env`. Seis consultas, 5 s.
- `node pruebas_wms/banco_render_packing.js [--datos salida.json]`: ejecuta el
  bloque de dibujo con un `document` de mentira por todos sus caminos —tarjetas,
  las cuatro vistas, cada filtro, marcar, mandar a contar (creado, con omitidos,
  rechazado, sin sesión, cancelado), las dos ventanas, la ayuda, «ver todos», sin
  datos y un servidor sin la capa—. 110 comprobaciones; 124 con datos reales.

---

## 🔐 Acceso del WMS, paso 1: la pantalla (18/11/2026)

La pantalla de acceso cambia de diseño. **Se entra igual que antes:** usuario y
clave, validados por `verificarCredenciales`. No cambia la hoja de usuarios, ni
los permisos, ni ninguna función del servidor.

### Qué se ve

- **En computadora,** la pantalla va partida: a la izquierda un panel oscuro con
  la marca, el nombre «Plataforma Operativa WMS» y sus cuatro partes (Recepción,
  Conteos, Logística y despacho, Monitor y auditoría); a la derecha la tarjeta
  «Iniciar sesión». Cabe entera en una laptop de 1366 × 768.
- **En celular y tableta,** el panel se recoge en una franja con la marca y queda
  la tarjeta.
- **La clave se puede ver** con «Mostrar» y vuelve a ocultarse al cerrar sesión.
- **El botón dice «Entrando…»** y no se puede pulsar dos veces mientras el
  servidor contesta.
- **Si el servidor o la red fallan, se dice** («No se pudo conectar. Intenta de
  nuevo.»). Antes la pantalla se quedaba esperando para siempre.
- **Antes de entrar no se muestra ninguna cifra del negocio.**

### Qué se instala

No hay archivo nuevo. Cambian dos:

1. **`Modal_Login.html`**, entero. Conserva los id que busca el cliente
   (`modalLogin`, `user`, `pass`, `loginError`) y agrega `loginBtn`, `loginVer` y
   la función `loginVerClave`.
2. **`Global_JS.html`**:
   - en `doLogin`, el estado del botón, el `withFailureHandler` y quitar el error
     anterior al volver a intentar;
   - en `logout`, una línea que deja la clave oculta otra vez.

El título de la página (`WMS DPE Unified v10.1`) no cambia: es el que se
comprueba al publicar.

### Cómo se prueba

- `node --test pruebas_wms/login.test.js`: pruebas que ejecutan el cliente
  de verdad con un navegador de mentira. Cuidan que la pantalla conserve sus id y
  no traiga dependencias nuevas, que entrar siga llamando
  `verificarCredenciales(usuario, clave)`, el botón «Entrando…», la clave mala,
  el fallo de red, la entrada buena, «Mostrar» y el cierre de sesión. Corre con
  las demás pruebas de Node del WMS (`node --test "pruebas_wms/*.test.js"`).

### Lo que sigue

El paso 1 no arregla la seguridad del acceso: la contraseña sigue en texto en la
hoja de usuarios, los mensajes dicen si un usuario existe y no hay límite de
intentos. Eso lo hacen los pasos 2 y 3, abajo.

---

## 🔐 Acceso del WMS, pasos 2 y 3: la clave, la sesión, el código por correo y el alta por correo (18/11/2026)

Sigue el modelo del acceso de la Plataforma Comercial. **Al instalarlo, nadie nota
nada:** cada quien entra con el usuario y la clave que ya tiene. Lo demás se
enciende después, con interruptores.

**En el original desde el 19/11/2026 (versión 136), con todo apagado:** es el paso 1
de «El orden para encenderlo». El código por correo y el alta por correo siguen
apagados; ningún interruptor se ha tocado allá. Volver atrás: publicar la versión
135 (sirve mientras no se cierre el texto de las claves).

### Qué cambia

- **La clave deja de vivir en texto.** Se guarda su huella (HMAC-SHA256 con 500
  vueltas, una sal por usuario y un secreto del proyecto). La clave que hoy está
  escrita en la columna `Password` se convierte sola la primera vez que su dueño
  entra con ella. El texto no se borra todavía (ver «Los interruptores»).
- **Un solo mensaje cuando algo falla:** «Usuario o clave incorrectos.» Ya no
  dice si el usuario existe, si está inactivo o si la clave es la mala.
- **Espera por intentos.** Cinco fallos no cuestan; desde el sexto hay que
  esperar 1, 2, 4… hasta 60 minutos. La hoja solo se escribe cuando empieza una
  espera (columna `BloqueoHasta`), no en cada fallo.
  **Para quitarle la espera a alguien, se borra su celda `BloqueoHasta`.**
- **Refrescar la página ya no saca al usuario.** El token se guarda en la pestaña
  (se va al cerrarla) y al cargar se le pregunta al servidor si la sesión sigue
  viva. «Cerrar sesión» ahora también la cierra en el servidor. La sesión dura lo
  mismo que antes: 6 horas.
- **Se entra con el usuario o con el correo.**
- **Código por correo para crear o recuperar la clave** (apagado al instalar).
  Seis dígitos, vale 15 minutos, cinco intentos, y en la hoja solo queda su
  huella. **Nadie escribe claves ajenas.** El correo no trae enlaces.
- **Alta por correo** (apagada al instalar). Quien llega nuevo no tiene usuario,
  solo su correo. Lo escribe en «Crea tu clave», el WMS lo busca en las **fichas
  de empleado del SIC** (Recursos Humanos, las dos empresas) y le manda el código.
  Al usar el código nace su usuario con el nombre y el almacén de su ficha.

### El correo: de quién es

- **El correo es de una sola persona.** Cada usuario tiene su **correo de acceso**
  (columna `CorreoAcceso`). El correo de avisos (`EmailNotificacion`) puede seguir
  compartido entre varios usuarios, como hoy.
- **Quien escribe un correo recibe su código.** Si ese correo de avisos lo tienen
  varios usuarios, el código va al que esté ligado a la ficha de ese correo; si
  no, al que se llame como la ficha; si no, al primero de la hoja. **Al usar el
  código, el correo queda como el correo de acceso de ese usuario** y desde
  entonces lo identifica también para entrar. Los otros siguen entrando con su
  usuario.
- **Un nombre parecido nunca da el usuario de otro.** El nombre solo desempata
  entre usuarios que ya tienen ese mismo correo. (En una empresa familiar hay
  hermanos con los dos apellidos iguales.)

### El alta por correo, paso a paso

1. La persona abre «¿Primera vez o se te olvidó la clave?» y escribe su correo.
2. El WMS lee del SIC las fichas de empleado **activas que tienen correo** (una
   consulta fija por empresa, por el mismo servicio de los reportes; lo que la
   persona escribe **nunca entra en el SQL**; la lista se guarda diez minutos). De
   la ficha solo se piden cuatro columnas: número de empleado, sucursal, nombre y
   correo. La tabla trae cédula y salario, y no se tocan.
3. Si el correo es de una ficha y esa persona todavía no tiene usuario, se le
   envía el código. **El usuario no nace todavía.**
4. Al escribir el código y su clave, nace su usuario:

   | Dato | Valor |
   |---|---|
   | `UsuarioID` | la empresa y el número de empleado: `DPE30`, `OPT12` |
   | `NombreCompleto` | el de la ficha |
   | `Almacenes` | el de la ficha; el 101 y el 102 son el mismo edificio: quien es de uno recibe los dos |
   | `Rol` | `ALMACEN` (sin montos) |
   | `PermisosVista` | `recepcion,conteo` (o lo que diga `ACCESO_ALTA_VISTAS`) |
   | `CorreoAcceso` | su correo |
   | `EmailNotificacion` | vacío: **no empieza a recibir los avisos del almacén** |
   | `EmpleadoSIC` | su ficha: `DPE-30` |
   | `Password` | vacío; la clave queda como huella |

   Un administrador le sube el rol, las pantallas o los avisos después, en la hoja.
5. **Quien fue desactivado no vuelve a entrar creándose otro usuario:** si su fila
   está inactiva (por su correo de acceso o por su ficha), no sale código.

**El usuario del ERP todavía no se puede tomar.** En el SIC los usuarios no están
ligados a su ficha (en DPE, 25 de 36 usuarios activos apuntan a la ficha 1), así
que del correo se llega al empleado y no a su usuario. Por eso el usuario nuevo se
llama por su número de empleado y guarda su ficha en `EmpleadoSIC`. Cuando en el
SIC cada usuario apunte a su propia ficha, se podrá agregar el usuario del ERP sin
cambiar nada de esto.

### Qué se instala

No hay archivo nuevo. Cambian cuatro:

1. **`Auth.js`**: la parte de arriba, hasta `_calcularVerMoneda`, es nueva
   (`verificarCredenciales` conserva nombre, argumentos y respuesta; se agregan
   `accesoVerificarSesion`, `accesoCerrarSesion`, `accesoSolicitarCodigo` y
   `accesoRestablecerClave`; lo demás termina en `_` y no se puede llamar desde
   el navegador). De `_calcularVerMoneda` hacia abajo no cambia nada.
2. **`Modal_Login.html`**, entero: el panel «Crea tu clave» y la etiqueta
   «Usuario o correo».
3. **`Global_JS.html`**: `accesoToken`, `accesoRetomar`, `accesoEntrar` (lo que
   antes hacía `doLogin` al entrar, ahora en una función que usan tres caminos) y
   dos líneas en `logout`.
4. **`Controller_Exportador.js`**: las columnas del acceso y la hoja
   `WMS_Log_Accesos` quedan fuera de la instantánea de Drive.

### Qué aparece en el libro (solo, al primer uso)

- **Ocho columnas al final de `WMS_Usuarios`:** `ClaveSalV1`, `ClaveHashV1`,
  `CodigoHash`, `CodigoExpira`, `CodigoIntentos`, `BloqueoHasta`, `CorreoAcceso`
  y `EmpleadoSIC`. No se mueve ninguna de las que había. Las seis primeras no
  salen en la instantánea de Drive; `CorreoAcceso` y `EmpleadoSIC` sí (no son
  secretos: dicen quién es quién).
- **La hoja `WMS_Log_Accesos`:** fecha, evento, usuario y detalle (quién entró,
  a quién se le convirtió la clave, quién quedó en espera, a quién se le envió un
  código, qué usuario se creó y de qué ficha). Nunca la clave, el código ni el
  token, ni lo que alguien escribió en la pantalla.
- **La Script Property `CLAVE_PEPPER`:** el secreto del proyecto. Se crea sola.
  **No se borra ni se cambia:** sin ella ninguna huella guardada sirve y todos
  tendrían que crear su clave otra vez con el código. No se copia a ningún lado.

### Los interruptores (Script Properties; todas opcionales)

| Propiedad | Al instalar | Para qué |
|---|---|---|
| `ACCESO_CODIGO_ACTIVO` | (vacía = NO) | `SI` enciende el código por correo y hace visible el enlace «¿Primera vez o se te olvidó la clave?». Mientras esté apagado no sale ningún correo. |
| `ACCESO_ALTA_ACTIVA` | (vacía = NO) | `SI` enciende el alta por correo: quien tiene su correo en su ficha de empleado puede crearse el usuario. Necesita también `ACCESO_CODIGO_ACTIVO`. Apagada, el WMS no consulta las fichas del SIC. |
| `ACCESO_ALTA_VISTAS` | (vacía) | Las pantallas con las que nace un usuario creado por correo. Vacía: `recepcion,conteo`. Los de almacén de hoy tienen `recepcion,ciclico,conteo,monitor,logistica`. |
| `ACCESO_CORREO_PRUEBA` | (vacía) | Un correo: **todos** los códigos van a esa dirección, con el usuario o la ficha en el asunto. Para probar en el clon sin escribirle al personal. |
| `ACCESO_ACEPTAR_TEXTO` | (vacía = SI) | `NO` deja de aceptar la clave en texto de quien todavía no se convirtió: tendrá que crear su clave con el código. |
| `ACCESO_BORRAR_TEXTO` | (vacía = NO) | `SI` quita el texto de `Password` cada vez que se guarda una huella. En la celda queda un valor al azar (`sin-texto-…`), no un vacío. |

### El orden para encenderlo

1. **Instalar con todo apagado.** Se entra como siempre; las claves se van
   convirtiendo solas. **Con vuelta atrás completa:** publicar la versión anterior
   deja todo como estaba, porque el texto sigue en la hoja.
2. **Probar el código** con `ACCESO_CODIGO_ACTIVO = SI` y `ACCESO_CORREO_PRUEBA`
   con un correo propio. Antes de este paso se aprueba el texto del correo.
3. **Probar el alta** con `ACCESO_ALTA_ACTIVA = SI`, todavía con el correo de
   prueba: escribir el correo de un empleado que no tenga usuario y ver que nace
   con su nombre y su almacén.
4. **Abrir al personal:** quitar `ACCESO_CORREO_PRUEBA`.
5. **Cerrar el texto,** cuando la mayoría ya entró al menos una vez:
   `ACCESO_BORRAR_TEXTO = SI` y, al final, `ACCESO_ACEPTAR_TEXTO = NO`.
   **Desde aquí ya no se vuelve a una versión anterior a esta:** la versión vieja
   compara contra el texto de la hoja, y ese texto ya no está.

### Cuidados

- **Quién puede darse de alta:** cualquier empleado **activo** en el SIC cuya
  ficha tenga un correo bien escrito y un almacén conocido (101, 102, 202 o 203).
  Al 18/11/2026 son 33 personas. A los demás (26 fichas activas sin correo o con
  el correo sin arroba) hay que escribirles el correo en su ficha, en el SIC.
- **Para que alguien deje de poder entrar** hay que desactivarlo en el WMS
  (`Activo`) o en su ficha del SIC. Si solo se desactiva una fila vieja que no
  está ligada a su ficha (`EmpleadoSIC` vacío), podría darse de alta de nuevo con
  el correo de su ficha, con el rol mínimo: conviene ligar la fila antes
  (escribir su ficha en `EmpleadoSIC`, por ejemplo `DPE-30`).
- **Duplicados.** Quien ya tiene usuario con un correo y en su ficha tiene otro
  puede acabar con dos usuarios si escribe el de la ficha. La bitácora lo avisa
  («OJO: se llama parecido al usuario …»). Se arregla ligando el usuario viejo a
  la ficha (`EmpleadoSIC`) y desactivando el nuevo.
- **Hay correos personales** en las fichas (Gmail, Hotmail): el código va a esa
  dirección, que es la que la persona dio en la empresa.
- **El clon tiene su propio secreto.** Si se vuelve a copiar `WMS_Usuarios` del
  original al clon, las huellas copiadas no sirven en el clon: se entra con la
  clave en texto (si la fila no trae huella) o se crea una con el código.
- **Lo que no cambia todavía** (pasos 4 y 5): la sesión no vence por inactividad
  ni tiene latido, y la mayoría de las funciones del servidor no piden el token.

### Si a alguien no le llega el código

La pantalla contesta siempre lo mismo («Si tu correo está registrado, te llegará
un código») para no decir quién existe; debajo trae la pista «¿No llega? Mira en
"no deseado" o avisa a tu encargado». **El motivo de verdad queda en la hoja
`WMS_Log_Accesos`,** en el último renglón de esa hora:

| Evento | Detalle | Qué hacer |
|---|---|---|
| `CODIGO_ENVIADO` | a su correo / a la dirección de prueba | Salió. Mirar «no deseado», o a qué dirección apunta `ACCESO_CORREO_PRUEBA`. El correo lo envía la cuenta que publica el WMS. |
| `CODIGO_ENVIADO` | … ese correo lo tienen los usuarios … : al usar el código queda para el … | Salió, y dice a cuál de los usuarios le quedará el correo. |
| `ALTA_PEDIDA` | ficha DPE-30: código enviado … para crear su usuario | Salió, para alguien que todavía no tiene usuario. |
| `USUARIO_CREADO` | desde la ficha … · almacén … · rol … | Nació el usuario. Si dice «OJO: se llama parecido al usuario …», revisar si es un duplicado. |
| `CODIGO_SIN_ENVIAR` | ese correo no está en WMS_Usuarios ni en ninguna ficha de empleado activa del SIC | Escribir su correo en su ficha de empleado, en el SIC (o está mal escrito). |
| `CODIGO_SIN_ENVIAR` | no se pudieron consultar las fichas de empleado del SIC (…) | El SIC no contestó; el detalle dice qué empresa y por qué. Al minuto se vuelve a preguntar. |
| `CODIGO_SIN_ENVIAR` | ese correo está en más de una ficha de empleado del SIC | Dos personas distintas con el mismo correo en sus fichas: corregirlo en el SIC. |
| `CODIGO_SIN_ENVIAR` | la ficha … no dice un almacén conocido | Corregir la sucursal de la ficha en el SIC. |
| `CODIGO_SIN_ENVIAR` | el usuario está inactivo / el usuario de la ficha … está inactivo | Activarlo en la hoja, si corresponde. |
| `CODIGO_SIN_ENVIAR` | no se reconoció el usuario o el correo que se escribió | Está mal escrito, o no está en la hoja y el alta por correo está apagada. |
| `CODIGO_SIN_ENVIAR` | sin un correo válido | Ese usuario no tiene correo: escribir su `CorreoAcceso` (una sola dirección). |
| `CODIGO_SIN_ENVIAR` | tope del día … / tope del WMS | Esperar: son 3 por persona y 20 por hora en total. |
| `CODIGO_SIN_ENVIAR` | queda poca cuota de correo | La cuenta agotó sus correos del día; mañana vuelve. |
| `CODIGO_ERROR` / `ALTA_ERROR` | (el error) | Falló el envío o la creación del usuario; el detalle dice por qué. |

Si no hay ningún renglón, el pedido no llegó al servidor o el código está apagado
(`ACCESO_CODIGO_ACTIVO` debe decir `SI`). Lo que la persona escribió no se anota
nunca: podría ser su clave, por error.

### Cómo se prueba

- `node --test pruebas_wms/acceso.test.js`: 69 pruebas que corren el `Auth.js`
  de verdad con un Apps Script de mentira, una hoja de usuarios inventada (nunca
  la real) y fichas de empleado inventadas. Cuidan la huella y la conversión, el
  mensaje único, la espera, la sesión, el código con sus topes, el alta por correo
  (que el usuario nace al usar el código y no antes, con lo de su ficha; que la
  consulta al SIC es fija; que un desactivado no vuelve; que un nombre parecido no
  da el usuario de otro), que un tropiezo de la hoja no deje a nadie fuera, y que
  ni la instantánea de Drive ni la bitácora lleven secretos.
- `node --test pruebas_wms/login.test.js`: 27 pruebas del cliente (la pantalla,
  entrar, retomar la sesión al refrescar, el panel «Crea tu clave»).
- Con las demás pruebas de Node del WMS (`node --test "pruebas_wms/*.test.js"`): 227.
- La consulta de las fichas se corrió contra el SIC de verdad tal como la manda
  el WMS (desde la base de DPE, nombrando la de cada empresa): 18 fichas en DPE y
  15 en Optimar, en menos de un segundo cada una.
- **Lo que las pruebas no ven** y hay que mirar en el clon: que entrar siga
  funcionando con una clave de verdad, que aparezcan las columnas y la huella en
  la fila de quien entró, que refrescar no saque al usuario, cuánto tarda entrar
  (la huella son 500 vueltas de HMAC), y **que el servicio del SIC deje leer la
  tabla de fichas de empleado** (los reportes nunca la habían consultado). Si no
  deja, la bitácora lo dice.

---

## 📖 Manual de uso del WMS (18/11/2026)

El mismo manual de la Plataforma Comercial, puesto en el WMS: una pestaña «Manual»
para todos, con lecciones cortas, fotos de las pantallas reales con números rojos,
casos prácticos, una prueba final y el avance de cada persona. **Está en el clon
(V40 @115) y, desde el 19/11/2026, en el original (versión 136), junto con el
acceso nuevo.**

### Qué se ve

- En el menú, bajo «Ayuda», el botón **Manual**. Lo ve todo el que entra.
- Cada quien ve las lecciones de las pantallas que su usuario puede abrir
  (su columna `PermisosVista`). Lo que no ve tampoco le cuenta para su avance.

| Lección | La ve quien tiene |
|---|---|
| Cómo usar este manual · El WMS en 1 minuto · Conoce la pantalla · Entrar y salir | todos |
| Mis tareas · Contar una tarea · Cuando no cuadra | `conteo` |
| Recibir mercancía | `recepcion` |
| Crear un conteo | `ciclico` |
| Cerrar la recepción (la parte de Almacén) | `logistica` |
| El cierre de Compras | `logistica` y rol COMPRAS o ADMIN |
| Los reportes | `monitor` |
| Casos prácticos · Prueba final | todos (cada quien, los de sus pantallas) |

- Al final de cada lección, **✓ Ya lo aprendí**. Los casos y la prueba guardan el
  puntaje; la prueba se aprueba con 80 %.
- **Los casos y las preguntas son por pantalla**: hay 13 casos y 18 preguntas, y a
  cada quien le salen los de las pantallas que tiene (a quien no cuenta no le
  preguntan por paquetes y fardos). Sin ninguna pantalla quedan 2 casos y 5 preguntas.
- Quien tiene rol `ADMIN` ve además **el avance del equipo**, del que menos lleva
  al que más.
- Las fotos usan personas, proveedores, órdenes, placas y facturas inventados, y
  cantidades y costos de mentira. Los productos son del catálogo, con su línea y su
  clase de verdad.

### Lo que falta

- **Dashboard (Panel BI).** No tiene lección: sus nueve cuadros enseñan ventas y
  dinero, y una foto pide inventar todo eso. Falta decidir cómo se enseña.
- **Una lección por reporte.** «Los reportes» enseña a generar uno; no explica cada
  reporte (Expediente de producto, Control de Ajuste, Auditoría de documentos,
  Packing List…).
- **Los turnos de llegada**, cuando lleguen al original.

### Qué se instala

| Archivo | Qué es |
|---|---|
| `Controller_Manual.js` | El servidor: `webApp_manualInicio`, `webApp_manualMarcar`, `webApp_manualImagen`, `webApp_manualEquipo`. Solo lee y escribe su hoja; no consulta el SIC. |
| `View_Manual.html` | Las lecciones (texto fijo), los casos, las preguntas y el motor: índice, búsqueda, fotos, avance. |
| `ManImg_<foto>.html` (14) | Las fotos (WebP dentro del archivo). Se piden una por una, cuando se van a ver. |
| `Manual_Capturas.html` | Dónde va cada número en cada foto. |
| `Index.html` | Dos renglones: el botón del menú y `<?!= include('View_Manual'); ?>`. |
| `Controller_Exportador.js` | Un renglón: `WMS_Capacitacion` queda fuera de la instantánea de Drive. |

Pesa unos 700 KB entre todo. No trae nada de internet ni agrega librerías.

**No depende del acceso nuevo (pasos 2 y 3)**, salvo una lección. El manual reconoce
a la persona por el token de sesión que da `Auth.js` (`wms_tok_…`), y ese token ya
existe en el original (versión 135): `verificarCredenciales` lo entrega y el
navegador lo guarda en `currentUser.token`. En el original, el renglón de
`Controller_Exportador.js` es agregar `'WMS_Capacitacion': true` a
`EXPORT_HOJAS_FUERA` (allá esa lista todavía no tiene `WMS_Log_Accesos`).

**La lección «Entrar y salir» describe el acceso nuevo** (la pantalla nueva, la
espera por intentos, la sesión que sigue al actualizar, «Crea tu clave»). Si el
manual sube al original **antes** que el acceso, esa lección se quita: su
`<section data-sec="entrar">` en `View_Manual.html`, su renglón en
`MANUAL_LECCIONES`, la pregunta «Si fallas la clave varias veces seguidas…» y la
foto `ManImg_entrar.html` con su entrada en `Manual_Capturas.html` (la prueba avisa
si algo queda a medias). Si suben juntos, no se toca nada.

El simulador de las fotos entra con `accesoEntrar`, que es del acceso nuevo; es una
herramienta de esta PC y no se sube.

### Qué aparece en el libro (sola, al primer uso)

La hoja **`WMS_Capacitacion`**: una fila por persona y lección
(`Llave`, `UsuarioID`, `Leccion`, `Estado`, `Puntaje`, `Intentos`, `Fecha`).
La llave es el usuario, no el correo (hay correos que comparten dos personas).
El manual no lee nunca la columna de la clave de `WMS_Usuarios`.

### La recepción del manual es la de siempre

En el clon, la pantalla de Recepción tiene pestañas (cola de llegadas, recepción sin
turno, diferencias) que el original no tiene. La lección y sus fotos enseñan la
pantalla de siempre, **como se ve hoy en el original**: para la foto se quitan las
pestañas. Quien pruebe en el clon la encuentra dentro de «Recepción sin turno».
Mis Tareas, contar, Conteo Cíclico y Logística & Cierre se ven igual en los dos
(lo que el clon les agrega solo aparece en recepciones del servicio o con turno).

### Las fotos no se hacen a mano

Las saca un capturador: arma el WMS de verdad en esta PC con un servidor de mentira
y datos inventados, lo abre en un Edge sin ventana, mide en la pantalla dónde cae
cada cosa y escribe la foto y sus marcas. **Si una pantalla cambia, se vuelve a
correr y los números quedan otra vez en su sitio.**

```
node pruebas_wms/manual/capturas.js            # todas las fotos
node pruebas_wms/manual/capturas.js conteo     # solo esa
```

- `pruebas_wms/manual/pantallas.js`: la lista de fotos. Cada una dice quién entra,
  qué contesta el servidor de mentira y qué marcas lleva: qué se señala, el texto,
  en qué esquina va el número (para que no tape lo que señala) y un margen para las
  cosas pequeñas.
- `pruebas_wms/manual/simulador.js`: el WMS con sus inclusiones resueltas y el
  servidor de mentira. `edge.js`: el Edge sin ventana (no instala nada).
- Una pantalla que falla no bota las que sí salieron: se anota y se sigue.

Para agregar una lección: su `<section data-sec="…" data-leccion>` en
`View_Manual.html`, su renglón en `MANUAL_LECCIONES` de `Controller_Manual.js`
(mismo id, mismo orden, misma pantalla y mismos roles) y, si lleva foto, su entrada
en `pantallas.js` y correr el capturador. Los casos y las preguntas llevan `si`
(la pantalla) y, si hace falta, `roles`. La prueba avisa si algo no coincide.

### Cómo se prueba

- `node --test pruebas_wms/manual.test.js`: 21 pruebas. Corren el servidor de
  verdad con un Apps Script de mentira y usuarios inventados (nunca la hoja real).
  Cuidan: las lecciones por pantalla y por rol; que ver otra vez no deshaga lo
  aprendido y que quede el mejor puntaje; que sin sesión no se entregue nada (se
  entra con el `verificarCredenciales` de verdad y al salir el manual deja de
  contestar); que solo salgan fotos de la lista y ningún otro archivo; que nunca se
  lea la clave; que el equipo lo vea solo quien administra; que la vista y el
  servidor tengan las mismas lecciones; que cada foto tenga su archivo y sus marcas
  quepan; que a cada quien le toquen sus casos y sus preguntas; y que la respuesta
  buena no caiga siempre en el mismo lugar.
- `node pruebas_wms/manual/vista_local.js && node pruebas_wms/manual/revisar.js`:
  abre el manual dentro del WMS en un Edge sin ventana con tres roles (almacén,
  administrador, compras) y lo usa: carga cada foto, marca una lección, responde
  los casos y la prueba, vuelve a abrir, busca, mira el equipo y lo ve en tamaño de
  celular, y lo imprime en PDF. 36 comprobaciones y capturas en `pruebas_wms/manual/salida/capturas`.
- Con las demás pruebas de Node del WMS (`node --test "pruebas_wms/*.test.js"`): 252.
- **Lo que las pruebas no ven** y hay que mirar en el clon: que el avance se guarde
  en la hoja `WMS_Capacitacion` de verdad, que las fotos lleguen (cada una es una
  llamada al servidor) y cuánto tarda en abrir.

## 🩹 Dashboard por permisos y PDF del manual (23/11/2026)

Dos errores reportados en el original (versión 136). Se arreglan en cuatro archivos que ya existen; no hay archivo nuevo
ni hoja nueva. **En el original desde el 23/11/2026, versión 137** («V10.13- Dashboard por permisos y PDF del manual»;
volver atrás: publicar la 136). En el clon desde el mismo día: V40 @116.

### El PDF del manual salía en blanco

- **Causa.** La hoja de impresión del WMS (`Global_CSS.html`, `@media print`) esconde todas las pantallas menos la de
  contar (`.view-section:not(#view-ejecucion)…`), para imprimir las hojas de conteo. El manual es una pantalla más, así
  que «Imprimir o guardar PDF» sacaba una hoja vacía. Además, las fotos se cargan al acercarse a la vista: las de abajo
  no estaban.
- **Arreglo, solo en `View_Manual.html`.** El botón carga primero todas las fotos de las lecciones de esa persona (con
  un tope de 60 segundos), marca el cuerpo con `mn-imprimiendo` y entonces imprime. La regla de impresión del manual,
  con esa marca, enseña su pantalla, esconde las demás y deja de cortar la página a la altura de la pantalla. Al
  terminar, la marca se quita: las hojas de conteo se imprimen como siempre. `Global_CSS.html` no se toca.

### El Dashboard, por permisos

- **Cada quien entra a una pantalla que tiene en `PermisosVista`** y el botón del Dashboard obedece ese permiso
  (`Global_JS.html`, `accesoEntrar`). Antes todos caían en el Dashboard y su botón se veía siempre: en producción, los 6
  usuarios de almacén y 1 de Compras no lo tienen en sus pantallas y aun así lo abrían, sin montos. Orden de entrada:
  Dashboard, Mis tareas, Recepción, Conteo cíclico, Logística, Monitor; sin ninguna, el Manual.
- **La respuesta del servidor ya no lleva fechas** (`Controller_Dashboard.js`, `getDashboardBI`).
  `google.script.run` no entrega una respuesta con un objeto `Date`: el navegador recibe `null` y el tablero se queda
  en «Consultando…». La hora de la copia guardada sale de la hoja y Sheets puede devolverla como fecha. Ahora la hora
  va en texto ISO y la respuesta pasa por `JSON.parse(JSON.stringify(…))`. Las ejecuciones de `getDashboardBI` del
  23/11 que se miraron terminaban bien (unos 3 s, leyendo la copia): el servidor contestaba; lo que fallaba era lo que llegaba.
  **Es la causa más probable, no la vi en producción** (entrar pide clave): si el tablero sigue vacío, «No llegaron los
  datos del tablero» lo dirá en la pantalla.
- **La copia local del tablero va por usuario y por permiso de montos** (`JS_Dashboard.html`). Antes era una sola para
  todo el navegador (`wms_bi_cache_v4`) durante una hora: en una PC compartida, quien no ve montos recibía la copia con
  montos del que entró antes, y quien sí los ve recibía una sin montos (tablero en $0 y gráficas vacías). Ahora es
  `wms_bi_cache_v5:<usuario>:<m|s>`; la vieja se borra al cargar y todas se borran al cerrar sesión.
- **Quien tiene el Dashboard pero no ve montos** ve candados en lugar de dinero: valor del inventario, compra
  sugerida (tarjeta y tabla), merma, ventas, impacto de ajustes, tránsito por proveedor y monto en riesgo de la
  facturación. Las cantidades (productos, agotados, cobertura, semáforo) sí las ve. Antes el servidor ya borraba los
  montos, pero la pantalla dibujaba «$0» y gráficas vacías.

### Cómo se prueba

- `node --test pruebas_wms/dashboard.test.js`: la respuesta sin fechas aunque la hoja las devuelva, y los montos
  fuera para quien no los ve. Contra el código de la versión 136, falla.
- `node --test pruebas_wms/login.test.js`: a qué pantalla entra cada quien según sus permisos y si ve el botón.
- `node pruebas_wms/manual/vista_local.js && node pruebas_wms/manual/revisar.js`: además de lo de siempre, imprime el
  manual en PDF; sin la marca sale una hoja vacía (así fallaba) y con el botón, el manual entero con sus fotos.
- Con datos reales (en el scratchpad de la sesión, no en el repositorio): el servidor del Dashboard corrido aquí contra
  el SIC y dibujado en un Edge sin ventana con cinco roles inventados.

## 🩹 Dashboard: un recálculo que falla ya no guarda ceros (23/11/2026, tarde)

Con la versión 137 el tablero llegó, pero en cero: «Última actualización: 23-nov 08:08», todo en $0 y la merma vacía.
Se arregla en `Controller_Dashboard.js` y `JS_Dashboard.html` (commit `b6e10c4`). **En el clon desde el 23/11/2026:
V40 @117. En el original desde el mismo día, versión 138** («V10.14- Dashboard sin ceros cuando el SIC no contesta»;
volver atrás: publicar la 137). En el original, `Controller_Dashboard.js` se parchó sobre el de producción: el del clon
difiere en 6 renglones de turnos.

### Qué pasó

- El tablero no consulta el SIC cada vez: lee la copia de la hoja `WMS_Dashboard_Cache`, que dura 12 horas. **No hay
  activador para esa copia** (el `triggerRefreshDashboardCache` de cada 6 horas es el del tablero viejo): la recalcula
  quien abre el Dashboard con la copia vencida.
- El 23/11 eso pasó a las 08:08:53 y el recálculo tardó **16 s**; los buenos tardan de 45 a 72 s (17/11 08:11, 18/11 09:57).
  A las 08:09:12 y 08:09:29 `getOrdenesPendientes`, que también consulta el SIC, falló dos veces. El SIC no estaba
  contestando. Cada consulta del tablero atrapa su error y sigue con una lista vacía, así que el recálculo guardó ceros
  como si fueran buenos, y el 🔄 no ayudaba: solo saltaba la copia del navegador y volvía a leer la misma de la hoja.
- Las ejecuciones de la aplicación web corren con la cuenta de otro usuario: su registro no se ve. La causa exacta del
  SIC (caído, lento o un error) no quedó escrita.
- Además, el 17/11 a las 08:11 cuatro personas recalcularon a la vez (47 a 72 s cada una).

### Qué cambia (`Controller_Dashboard.js` y `JS_Dashboard.html`)

- **Una sección que falla conserva su copia anterior, con su hora**, y la falla queda anotada en la fila `_meta` de la
  hoja. Cuenta como falla un error de la consulta y también **un inventario, unas ventas o una merma vacíos** (el SIC
  puede contestar vacío sin error). Si el inventario no llegó, nada de lo que vino del SIC en esa vuelta se guarda
  (tránsito y auditoría podían volver vacíos y pisar una copia buena). Una sección que revienta fuera de su consulta
  tampoco tumba a las demás.
- **Con fallas anotadas, la copia se reintenta a los 15 minutos**, no a las 12 horas.
- **El 🔄 (solo lo ve el Admin) recalcula de verdad** si el último intento tiene más de 10 minutos o si quedó algo sin
  actualizar; si no, dice «se actualizó hace menos de 10 minutos».
- **Un solo recálculo a la vez**: una marca en la caché por 6 minutos, puesta con el candado del script tomado un
  instante (el acceso también usa ese candado, así que no se queda con él mientras calcula). Quien llega mientras
  otro calcula recibe la copia que hay y el aviso «se está actualizando».
- **La pantalla lo dice.** Aviso amarillo «Sin actualizar: Inventario, Ventas» (el motivo al pasar el ratón) y, en la
  línea de la hora, de cuándo es lo que se ve: «lo marcado es del 22-nov 12:28» o «lo marcado no tiene datos». Sin
  inventario, las tarjetas muestran guiones, no $0. Con fallas no se guarda copia en el navegador.
- **El motivo que llega a la pantalla es corto** («el SIC no devolvió datos», «respondió con error 500», «tardó
  demasiado»): nunca el texto del servidor, que puede traer detalles de la conexión. El texto completo va al registro.
- **La copia del navegador pasa a `wms_bi_cache_v6`** y las `v5` se borran: las de ese día podían traer el tablero en cero.

### Después de subirlo

La copia en cero de las 08:08 sigue en la hoja hasta que venza (20:08) o hasta que el Admin toque el 🔄: como el
último intento tiene más de 10 minutos, recalcula.

### Cómo se prueba

- `node --test pruebas_wms/dashboard.test.js` (12): el SIC con error y vacío, sin copia anterior, una sección que
  revienta, el reintento a los 15 minutos, el 🔄 (más y menos de 10 minutos, y con fallas), otro recalculando y sin
  permiso de montos. Contra el código de la versión 137 fallan 10.
- En el scratchpad de la sesión: el tablero dibujado en Edge sin ventana con cuatro respuestas (copia anterior con
  fallas, sin copia, recalculando y normal): el aviso, la línea de la hora, guiones sin inventario y cuándo se guarda la
  copia del navegador.

## ⚡ Dashboard: el inventario en una sola consulta (23/11/2026, noche)

Con la versión 138, el 🔄 del 23/11 a las 14:45 tardó **198 s** (el SIC estaba lento; ese día otras pantallas que lo
consultan tardaron de 30 a 42 s). El inventario hacía **tres consultas** (totales, top 15 de todos y críticos por
almacén) y cada una volvía a calcular lo mismo: el inventario con seis meses de facturas. Con el SIC lento, eso se
acerca al límite de 6 minutos de Apps Script.

- **Ahora es una** (`Controller_Dashboard.js`, `_biInventario`): `GROUP BY GROUPING SETS ((Semaforo, AlmacenID),
  (AlmacenID, MasterID))` recorre el inventario una vez y devuelve los totales por semáforo y almacén (renglones `K`,
  las mismas cuentas de antes) y un renglón por almacén y producto en Agotado, Crítico o Bajo (renglones `C`). Con los `C`
  el servidor arma el top 12 de cada almacén y el top 15 de todos con las cuentas de las dos consultas que reemplaza:
  stock y valor se suman, venta diaria, costo y semáforo toman el mayor, cobertura = stock / venta (9999 sin venta),
  compra sugerida para 15 días solo en Crítico o Agotado, y `ROUND` de SQL Server (la mitad se aleja del cero).
- **El orden de los empates queda fijo** (por código). Hay muchos empates: los agotados en cero. Las consultas de antes
  no fijaban ese orden.
- Solo cambia `Controller_Dashboard.js`; la pantalla no se toca.
- **En el original desde el 23/11/2026, versión 139** («V10.15- Dashboard: inventario en una sola consulta»; volver
  atrás: publicar la 138), parchado sobre el `Controller_Dashboard.js` de producción. En el clon desde el mismo día: V40 @118.

### Cómo se probó

- **Contra el SIC de verdad** (por el puente de solo lectura, en el scratchpad): las tres consultas de antes, la nueva y
  otra vez las de antes. Las dos viejas, iguales entre sí (el inventario no se movió); la nueva, igual en totales,
  semáforo, los cinco almacenes y el top 15 de todos, en el mismo orden. Solo difiere el orden de empates dentro del
  top 12 de cada almacén. SQL: 2.9 a 4.1 s las tres contra 1.2 a 1.5 s la una, con el SIC rápido.
- `node --test pruebas_wms/dashboard.test.js` (18): una sola consulta al SIC, los totales, el top que suma un producto en
  sus almacenes, cobertura 9999 y redondeo, el orden con empates y los topes de 15 y 12, y la falla de la consulta única.

## 👥 Usuarios y roles: la pestaña para administrar usuarios (23/11/2026)

Plan y maqueta aprobados el 23/11 (`planificacion/usuarios-roles/`). **En el clon desde el 23/11/2026: V40 @118** (commit
`eced0ee`; con ella subió también el inventario en una sola consulta). **En el original desde el mismo día, versión 140**
(«V10.16- Usuarios y roles»; volver atrás: publicar la 139). Ahí `Auth.js`, `Global_JS.html` e `Index.html` de producción
eran iguales a los del clon de antes de la pestaña: se copiaron los nuevos. `ADMIN_USUARIOS` no está puesta: valen 1 y 2.

### Qué hace

- **Solo la usan los números de la propiedad `ADMIN_USUARIOS`** (si no existe: `1,2`, el dueño del WMS y quien lo opera), y solo si
  además están activos y son ADMIN. El servidor lo revisa en cada llamada con la sesión; el navegador solo muestra el
  botón «Usuarios y roles» (sección «Usuarios» del menú). Los demás ADMIN no lo ven.
- **Lista corta** con contadores (todos, por rol, inactivos, bloqueados) y buscador. **Al tocar un usuario**, su ventana:
  nombre, correo de acceso, rol (los cinco fijos), almacenes, pantallas, montos e IA («según el rol», sí o no), acceso
  e historial. **Al guardar** muestra antes lo que va a cambiar y pide confirmar.
- **Acceso:** «Quitar bloqueo»; «Pedir clave nueva» (anula la clave y la persona crea otra con «¿Primera vez o se te
  olvidó la clave?» escribiendo su número; solo si tiene correo y el código por correo está encendido); «Desactivar» y
  «Reactivar». Nunca se ve ni se escribe una clave.
- **Usuario nuevo:** número (letras o números, sin repetir), nombre, correo, rol, almacenes y pantallas. Nace sin clave.
- **Nadie se deja fuera:** no se puede quitar el rol ADMIN, desactivar ni anular la clave a uno mismo, ni dejar el WMS
  sin ADMIN activo.
- **Arregla al guardar** los almacenes pegados (`101102` → `101,102`) y quita pantallas que no existen (`compras`).
- **Bitácora:** hoja nueva `WMS_Usuarios_Cambios` (fecha, quién, a quién, qué, antes, después); nace sola al primer
  cambio. Nunca una clave, una huella ni un código.
- Los cambios de permisos valen cuando la persona vuelve a entrar (la sesión dura hasta 6 horas); desactivar la saca
  al recargar.

### Qué se instala

- **Nuevos:** `Controller_Usuarios.js`, `View_Usuarios.html`, `JS_Usuarios.html`.
- **Cambios:** `Index.html` (el botón y el `include('View_Usuarios')`), `Global_JS.html` (mostrar el botón si
  `usuariosAdmPuedo` dice que sí; esconderlo al salir) y `Auth.js` (abajo).
- **`Auth.js`, un arreglo que va aparte de la pestaña:** el relleno al azar que queda en la columna de la clave cuando una
  clave se anula (`sin-texto-…`, también con `ACCESO_BORRAR_TEXTO`) **servía como clave**: quien abre la hoja lo ve y
  podía entrar escribiéndolo. Ahora nunca es una clave válida.
- **Columnas** `VerMoneda` y `VerIA` en `WMS_Usuarios`: solo se agregan la primera vez que alguien elige «Sí» o «No».
- **Propiedad del script (opcional):** `ADMIN_USUARIOS = 1,2`.

### Cómo se prueba

- `node --test pruebas_wms/usuarios.test.js` (15): quién entra (1 y 2, la propiedad, activo y ADMIN), que nada de la
  clave salga en una respuesta, guardar y su bitácora, datos malos, el choque con un cambio ajeno, no dejarse fuera,
  usuario nuevo (y que el relleno no sirve de clave), quitar el bloqueo, pedir clave nueva de punta a punta con el
  código por correo, desactivar (la sesión deja de valer) y el historial.
- La pantalla en Edge sin ventana con los datos del servidor de verdad (en el scratchpad, `ui_usuarios.js`, 34
  comprobaciones): el botón solo para el 2, la lista, filtros y buscador, la ventana, el rol que propone pantallas, la
  confirmación, lo que se manda (sin claves), uno mismo, quitar bloqueo, sin correo, rol desconocido, usuario nuevo,
  Escape y el celular.
- Suite completa (282), bancos 130/49/114 y el recorrido del manual (36).

## 🧭 Centro de mando, M1 «Ver» (25/11/2026)

Plan, maqueta y choques con la Fase 0 en `planificacion/centro-de-mando/`. **En el clon desde el 25/11/2026: V40 @126**
(la @126, del 26/11, solo saca de la copia las dos hojas del módulo de turnos, `WMS_Diferencias` y `WMS_OC_Enlaces`; lo de M1 llegó hasta la @125)
(commits `4f7fb86`, `5daa6c0`, `4026f43`, `472220b`, `a5e0203`, `8ce916e` y `6f78b7e`; la @120 fue la primera subida, la
@121 lleva las decisiones de esa tarde, la @122 agrega las cifras para el cotejo, la @123 es un retoque de estilo, la
@124 deja las portadas armadas con cada carga y la @125 mide una llamada vacía; con
ellas subió también la línea del exportador del 24/11, `c4e2f1f`). **Al original no va todavía:** sube después de la
primera tanda de la Fase 0 y solo con «súbelo al original». Mientras el original se sirva sin cuenta, no se publican
pérdidas caso por caso.

### Qué hace

- **El cierre publica** en cada revisión un archivo, `centro_mando.json`, en una carpeta de Drive
  (`cierre_semanal/DICCIONARIO_DATOS.md`, sección 18). El cierre no escribe en las hojas del WMS.
- **El WMS lo carga** con un disparador propio, cada 5 minutos, y lo guarda en dos hojas. Si el archivo llega roto o
  de otra versión, se queda con lo último bueno y lo anota. Si el dato tiene más de una hora, cada portada lo avisa.
- **Cinco portadas, solo para mirar:** 3 Encargado de Almacén, 4 Coordinador, 5 Encargado de Sucursal, 6 Directiva y
  Admin · Repartir. No hay botones de acción: dueños, firmas y subida de vencidos llegan en M2.
- **«Críticos vencidos» no cuenta el rezago** (meta 0). El rezago va aparte en cada portada, con cuántos son críticos
  y el avance de su tanda. La tanda arranca el día que el cierre tenga fecha de arranque (`mando.fecha_arranque`).
- **Quién ve qué lo decide el servidor en cada llamada:** la sesión, que el usuario siga activo, sus almacenes y su
  nivel (releídos de la hoja). Sin nivel no hay botón ni portada. A los niveles 1 a 3 no les llega ningún monto ni
  los topes de firma. Los usuarios 1 y 2 (Admin) abren las cinco en lectura.
- **«Mantenimiento»** (solo el Admin, abajo y cerrada): el estado del cargador, «Cargar ahora», instalar o quitar el
  disparador, la señal del disparador y cuánto tardó en abrir la portada. No toca ningún caso.
- **Las portadas quedan armadas con cada carga** (caché del script; la llave cambia en cada carga): abrir una no vuelve
  a leer las hojas de casos e indicadores. La hoja de usuarios sí se lee en cada llamada. «Mantenimiento» dice si la
  portada «ya estaba armada» o «se armó de las hojas».
- **«Cifras para el cotejo»** (en «Mantenimiento»): las cuentas de las cinco portadas como las tiene el WMS, sin
  casos ni productos, en un cuadro para copiarlas. Llevan además cuánto tardó cada apertura y cómo está el cargador. Se comparan con el cierre de la misma revisión:
  `cierre_semanal\.venv\Scripts\python cierre_semanal\cotejo_mando.py --cifras <archivo con ese texto>`.
- **«Usuarios y roles»** tiene el campo «Nivel» (1 a 6 o vacío), con su bitácora.
- **El menú** tiene el título «Análisis», con Dashboard y Centro de mando. Los niveles 3 a 6 entran por su portada.
- **M1 no consulta el SIC** y no escribe nada más que sus dos hojas, su estado y el nivel.

### Qué se instala

- **Nuevos:** `Controller_Mando.js`, `View_Mando.html`, `JS_Mando.html`.
- **Cambios en lo que ya existía** (línea por línea en `planificacion/centro-de-mando/choques_fase0.md`, secciones B
  y F): `Auth.js` y `Controller_Usuarios.js` (el nivel), `View_Usuarios.html` y `JS_Usuarios.html` (el campo),
  `Index.html` (el título, el botón y el `include`), `Global_JS.html` (mostrar el botón, entrar por la portada y
  limpiar al salir) y `Controller_Exportador.js` (las dos hojas nuevas fuera de la copia que va al cierre).
- `Global_JS.html` y `Controller_Exportador.js` son los dos archivos de riesgo alto con la Fase 0: en el original se
  parte de la versión que haya ese día, no de la del clon.
- **El cierre y el WMS van juntos:** el archivo es de formato 2 y el WMS no carga otro. Si un día cambia el formato,
  se sube el WMS y se cambia el cierre en la misma tanda.

### Qué aparece en el libro (solo, al primer uso)

- **`WMS_Alertas`** (un renglón por caso) y **`WMS_KPI_Diario`** (la foto de los indicadores): nacen con la primera
  carga. No vuelven al cierre: están fuera del exportador.
- **Columna «Nivel»**, al final de `WMS_Usuarios`: nace la primera vez que se guarda un nivel.
- **Propiedades del script** (las escribe el cargador): `MANDO_ESTADO` (la última revisión cargada) y `MANDO_DISPARO`
  (cuándo corrió el disparador y qué dijo su señal). Opcional: `MANDO_FOLDER_ID`, si la carpeta del archivo no es la
  subcarpeta `centro_mando` de la carpeta de las copias (`EXPORT_FOLDER_ID`).

### La carpeta de Drive

- Es la subcarpeta `centro_mando` de la carpeta de las copias de ese WMS. La escribe la cuenta de la laptop del
  cierre y la lee la cuenta que ejecuta el WMS. Nadie más, y sin enlace para compartir.
- El cierre escribe ahí porque `MANDO_SALIDA` (en su `.env`) apunta a esa carpeta. Admite varias, separadas por `;`.

### Después de subirlo (en el clon)

1. Entrar como Admin (usuario 1 o 2) → «Análisis» → «Centro de mando». La primera vez dice «Todavía no ha llegado
   ninguna revisión del cierre».
2. Abajo, abrir «Mantenimiento»: «Cargar ahora» y luego «Instalar el disparador».
3. A los cinco minutos, «Mantenimiento» debe decir «Disparador: instalado · corrió a las…» y «Señal del disparador:
   correcta». Ahí mismo dice cuánto tardó en abrir la portada. En el clon (25/11/2026, 319 casos) son 3.5 a 3.9
   segundos, con 0.7 a 0.8 en el servidor: la meta de 3 no se alcanza, y lo que falta no es del Centro de mando sino de
   la llamada al WMS.
4. Poner el nivel de cada persona en «Usuarios y roles». Hasta entonces solo los usuarios 1 y 2 ven el Centro de mando.
5. Para el cotejo con el cierre: justo después de una vuelta del cierre (a los 5 minutos ya cargó), «Cifras para el
   cotejo», «Copiar», y pasarle el texto a quien mantiene el WMS.

### El día que suba al original (los pasos del dueño del WMS)

1. Crear la subcarpeta `centro_mando` dentro de la carpeta de las copias del original (o dar su número en
   `MANDO_FOLDER_ID`). Que solo la vean la cuenta de la laptop del cierre y la que ejecuta el WMS; sin enlace.
2. Avisar para agregar esa carpeta a `MANDO_SALIDA` en el `.env` del cierre: desde la vuelta siguiente llega el archivo.
3. **Crear el disparador en el editor de Apps Script.** El original declara sus permisos a mano y no trae el de crear
   disparadores desde el código: el botón «Instalar el disparador» lo dice y no hace nada.
   - Menú de la izquierda: Activadores → «Añadir activador».
   - Función: `mandoCargarPublicacion`. Implementación: Principal. Fuente del evento: Según tiempo.
   - Tipo: Temporizador de minutos. Intervalo: Cada 5 minutos. Guardar.
4. Entrar al WMS como Admin → «Centro de mando» → abrir «Mantenimiento» y pulsar «Cargar ahora» (la primera carga).
5. A los diez minutos, mirar en «Mantenimiento»:
   - «Disparador: … corrió a las…» (ahí dirá «no se puede mirar desde aquí»: es normal, no puede listarlos).
   - «Señal del disparador: correcta».
   - Si sigue en «todavía no ha corrido», el cargador no reconoció a su disparador: se borra el activador y se avisa.
     Los datos se pueden seguir cargando a mano con «Cargar ahora».
6. Poner los niveles en «Usuarios y roles». La limpieza de los demás ADMIN la hace el dueño del WMS.

Por qué la «señal»: sin permiso para listar disparadores, el cargador reconoce al suyo por cómo llega el aviso de
Apps Script (un valor que el navegador no puede mandar). En el clon las dos maneras funcionan, y en cada disparo se
anota qué dijo esa segunda: por eso se puede comprobar aquí antes de llevarla al original.

### Cómo se prueba

- `node --test pruebas_wms/mando.test.js` (28): el cargador (archivo bueno, igual, nuevo, roto, de otra versión, más
  viejo), que solo cargue su disparador y qué dice su señal, un proyecto sin permiso de disparadores, sin sesión, sin
  nivel, cada nivel con su portada, el Admin con las cinco, otro almacén, el nivel 3 sin un solo monto ni tope en
  toda la respuesta, los críticos vencidos sin el rezago, la tanda, lo cargado con otro formato, el dato de más de
  una hora, las cifras para el cotejo, las portadas ya armadas (y que lo guardado no abre ninguna puerta), el exportador
  y el nivel con su bitácora.
- `node pruebas_wms/manual/mando_local.js` (130): las portadas en un Edge sin ventana, con el servidor de verdad y el
  archivo del cierre, a 1440 y a 390 px; «Mantenimiento» cerrada, abierta y con el WMS recién subido; la tanda.
  Con `--fotos <carpeta>` guarda una foto por portada.
- El cotejo de las cifras contra el cierre de la misma revisión (140): `planificacion/centro-de-mando/cotejo_m1.md`.
- Suite completa (310), `mando_local.js` con 130 comprobaciones y bancos 130/49/114.
