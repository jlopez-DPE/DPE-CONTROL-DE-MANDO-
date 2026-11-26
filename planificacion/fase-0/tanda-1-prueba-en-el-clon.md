# Fase 0 · Tanda 1 — la prueba dentro del clon

**Fecha:** 26/11/2026. La hace quien entra al clon como Admin. Son tres partes y toman unos 25 minutos.

Antes de empezar: abre el clon y recárgalo con **Ctrl + Shift + R**. Así el navegador pide la versión nueva.

---

## Parte 1 · La consola, sin sesión (5 minutos)

Prueba que el navegador ya no puede llamar a las funciones que se cerraron. No abre ni cambia nada.

1. En el clon, aprieta **F12** y abre la pestaña **Console** (Consola).
2. Arriba de la consola hay una lista que dice **top**. Ábrela y elige **userHtmlFrame**.
3. Pega el texto de abajo y aprieta Enter. Si Chrome pide escribir «allow pasting», escríbelo y vuelve a pegar.
4. Espera el renglón **FIN** (menos de un minuto). Copia todo lo que salió y pégalo en el chat.

```js
(async () => {
  if (typeof google === 'undefined' || !google.script || !google.script.run) {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  const llamar = (nombre, args) => new Promise((listo) => {
    if (typeof google.script.run[nombre] !== 'function') return listo('no existe para el navegador');
    const t = setTimeout(() => listo('sin respuesta en 60 s'), 60000);
    try {
      google.script.run
        .withSuccessHandler((r) => { clearTimeout(t); listo('CONTESTÓ (' + (r === null || r === undefined ? 'vacío' : typeof r) + ')'); })
        .withFailureHandler((e) => { clearTimeout(t); listo('rechazó: ' + String((e && e.message) || e).slice(0, 70)); })[nombre](...(args || []));
    } catch (err) { clearTimeout(t); listo('no salió del navegador: ' + String(err.message || err).slice(0, 60)); }
  });
  const NO = /^no existe/, VENCIDA = /Tu sesión venció/, PROHIBIDO = /Reporte no permitido/, DISPARO = /Solo la corre su disparador/, MENU = /Solo desde el menú del libro/;
  const cerradas = ['ejecutarConsultaSQL', 'getDbConfig', 'exportarInstantanea', 'exportarHoja', 'getEmailsPorAlmacen', 'sincronizarMaestrosDesdeSQL',
    'configurarConexionSIC', 'getReporteKardex', 'getReporteAuditoriaDocumentos', 'getReporteKardexSemanal', 'getReporteKardexDetalle'];
  const pruebas = [];
  cerradas.forEach((n) => { pruebas.push([n, [], NO]); pruebas.push([n + '_', [], NO]); });
  const falso = '00000000-0000-4000-8000-000000000000';
  pruebas.push(['getReporteSeguro', ['getReporteAuditoriaDocumentos', {}, ''], VENCIDA, 'reporte sin sesión']);
  pruebas.push(['getReporteSeguro', ['getReporteKardexSemanal', {}, falso], VENCIDA, 'reporte con una sesión inventada']);
  pruebas.push(['getReporteSeguro', ['getReporteKardex', { sku: 'X', suc: '101', ini: '', fin: '' }, ''], VENCIDA, 'Kárdex sin sesión']);
  pruebas.push(['getReporteSeguro', ['ejecutarConsultaSQL_', {}, ''], PROHIBIDO, 'la consulta al SIC por la puerta de los reportes']);
  pruebas.push(['getReporteSeguro', ['getDbConfig', {}, ''], PROHIBIDO, 'la conexión por la puerta de los reportes']);
  pruebas.push(['exportarInstantaneaADrive', [], DISPARO, 'la copia a Drive, sin disparador']);
  pruebas.push(['exportarInstantaneaADrive', [{ triggerUid: 'inventado', authMode: 'FULL' }], DISPARO, 'la copia a Drive, con un disparador inventado']);
  pruebas.push(['wrapperSincronizacionSQL', [], MENU, 'sincronizar maestros, fuera del libro']);
  pruebas.push(['menuConfigurarConexionSIC', [], MENU, 'configurar la conexión, fuera del libro']);
  const lineas = []; let mal = 0;
  for (const [nombre, args, espera, nota] of pruebas) {
    const r = await llamar(nombre, args), bien = espera.test(r);
    if (!bien) mal++;
    lineas.push((bien ? 'OK   ' : 'MAL  ') + (nota || nombre) + ' → ' + r);
  }
  lineas.push('FIN · ' + pruebas.length + ' pruebas · ' + (mal ? mal + ' MAL' : 'todas OK') + ' · ' + new Date().toLocaleString('es-DO'));
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:** 31 renglones con **OK** y el renglón **FIN · 31 pruebas · todas OK**.
El texto no muestra datos: de cada llamada solo dice si existe, si contestó o cómo la rechazó.

---

## Parte 2 · El recorrido por pantalla (15 minutos)

Lo que cambió por dentro son las consultas al SIC, los correos por almacén, los reportes y la copia a Drive.
Nada debe verse distinto. En cada pantalla basta con abrirla y ver que trae sus datos.

Marca **OK** o escribe qué falló. «Otro rol» es un usuario de almacén que no ve montos, si tienes uno en el clon.

| # | Pantalla | Qué hacer | Admin | Otro rol |
|---|---|---|---|---|
| 1 | Dashboard | Abrirlo. Trae las cifras del día | | |
| 2 | Recepción | Abrir una orden de compra y ver sus renglones | | |
| 3 | Conteo cíclico | Abrir la lista de conteos | | |
| 4 | Mis tareas | Abrirla | | |
| 5 | Ejecución de un conteo | Entrar a un conteo abierto y ver sus productos. No hace falta cerrarlo | | |
| 6 | Logística · Almacén | Abrirla y ver su lista | | |
| 7 | Logística · Compras | Abrirla y ver su lista | | |
| 8 | Monitor · Kárdex | Buscar un producto y ver su Kárdex | | |
| 9 | Centro de Reportes | Los 31 de la lista de abajo | | |
| 10 | Expediente de producto | Investigar un producto | | |
| 11 | Control de ajuste | Abrirlo con un ajuste | | |
| 12 | Usuarios y roles | Abrir la lista (solo Admin) | | — |
| 13 | Manual | Abrir una lección | | |
| 14 | Centro de mando | Abrir la portada | | |

### Los 31 reportes

Abre cada uno con los filtros que la pantalla propone. Como Admin deben traer sus montos; con el otro rol, sin montos.

| # | Reporte | Admin | Otro rol |
|---|---|---|---|
| 1 | Stock Físico (ABCD) | | |
| 2 | Auditoría de Rutas (Packing) | | |
| 3 | Inventario Inmóvil | | |
| 4 | Rotación & Cobertura | | |
| 5 | Ajustes Operativos | | |
| 6 | Auditoría de Recepciones | | |
| 7 | ERI por Conteo | | |
| 8 | Merma por Clase | | |
| 9 | Inventario en Tránsito 101↔102 | | |
| 10 | Productos Obsoletos | | |
| 11 | Cierres WMS vs Ajustes ERP | | |
| 12 | Kardex Diario por Producto | | |
| 13 | Kardex Semanal | | |
| 14 | Kardex Detallado | | |
| 15 | Fuga ABC | | |
| 16 | Auditoría de Facturación (Margen) | | |
| 17 | Seguimiento y Validación de Conteos | | |
| 18 | Control de Ajuste de inventario | | |
| 19 | Expediente de producto | | |
| 20 | Saldos negativos y descuadres del ERP | | |
| 21 | Seguimiento de traslados | | |
| 22 | Conteos y cómo se cerró cada diferencia | | |
| 23 | Reconciliación Conteo → ERP | | |
| 24 | Exposición por Clase/Línea | | |
| 25 | Auditoría de Recepción por Proveedor | | |
| 26 | Averías de Inventario | | |
| 27 | Préstamos — Conciliación | | |
| 28 | Movimientos Retrofechados | | |
| 29 | Devoluciones Retrofechadas por Usuario | | |
| 30 | Notas de Crédito/Débito Retrofechadas | | |
| 31 | Auditoría de documentos | | |

**Lo único que alguien puede notar:** si la sesión tiene más de 6 horas, un reporte dice «Tu sesión venció. Vuelve a
entrar.» Antes salía sin montos y sin avisar.

---

## Parte 3 · Lo que queda por mirar (5 minutos)

1. **Centro de mando → Mantenimiento → «Cifras para el cotejo».** Copia el texto y pégalo en el chat. Trae la hora de la
   última pasada del cargador y el resultado de la prueba del disparador (`cargador.prueba`).
2. **El menú del libro del clon** (el Sheet, no el web app), menú «WMS Admin V15»:
   - «Sincronizar Maestros SQL»: debe preguntar si deseas descargar los catálogos. Puedes contestar que no.
   - «Configurar conexión SIC» (entrada nueva): debe preguntar si deseas guardar la conexión. Puedes contestar que no.
3. **Activadores del clon** (editor de Apps Script → el reloj de la izquierda). Dos cosas:
   - Dime qué funciones salen en la lista. Con eso sé cuáles disparadores se pueden probar en el clon y cuáles solo se
     verán en el original.
   - Aprieta **«Añadir activador»** y abre la lista «Selecciona la función que se ejecutará». ¿Sale alguna que termine
     en `_`, por ejemplo `exportarInstantanea_`? Dime sí o no y **cierra sin guardar**. Es para la tanda 2.

La copia a Drive de esta noche y el cargador del Centro de mando los reviso yo desde la laptop.
