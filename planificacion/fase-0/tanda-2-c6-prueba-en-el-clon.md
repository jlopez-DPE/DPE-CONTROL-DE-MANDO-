# Fase 0 · Tanda 2 — la prueba dentro del clon (paso C6: el conteo)

**Qué cambió:** las trece funciones de la pantalla del conteo piden sesión. El token lo pone el navegador solo. Para quien
cuenta, nada debe verse distinto. La hace quien entra al clon como Admin.

Se hace con la tarea **PRUEBA TANDA 2** de la ronda anterior (un cíclico con un producto). Si ya no está, crea otra igual:
«Conteo Cíclico» → «Manual» → «Buscar Productos» → marca uno → «Crear Tarea».

Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

**Aviso:** imprimir, mandar a recuento, cerrar con ajuste y «Enviar» mandan correos. En el clon van a tus alias.

---

## Parte 1 · La consola, sin sesión (2 minutos)

Prueba que las trece funciones del conteo no contestan sin sesión, y que su parte interna no existe para el navegador.
Todo va contra un conteo que no existe: no crea ni cambia nada.

1. **F12** → pestaña **Console**.
2. En la lista que dice **top**, elige **userHtmlFrame**.
3. Pega el texto y aprieta Enter.
4. **Tarda minuto y medio.** Mientras, sale `Promise {<pending>}`: está trabajando.
5. Espera el renglón **FIN** y pega en el chat todo lo que salió.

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
  const NO = /^no existe/, VENCIDA = /Tu sesión venció/;
  const falso = '00000000-0000-4000-8000-000000000000';
  const puertas = [
    ['obtenerDetalleConteo', ['NO-EXISTE'], 'el detalle de un conteo'],
    ['getEstadoLogistico', ['NO-EXISTE'], 'el estado logístico de un conteo'],
    ['getHeaderInfoRapido', ['NO-EXISTE'], 'el encabezado de un conteo'],
    ['guardarAvanceConteo', ['NO-EXISTE', []], 'guardar un renglón'],
    ['registrarImpresionConteo', ['NO-EXISTE', 'PRUEBA DE CONSOLA', ''], 'imprimir la hoja'],
    ['agregarProductoExtraConteo', ['NO-EXISTE', null], 'agregar un producto'],
    ['calcularDiferencias', ['NO-EXISTE'], 'el reporte de discrepancias'],
    ['guardarYFinalizar', ['NO-EXISTE', [], '', ''], 'finalizar'],
    ['cerrarConRecuento', ['NO-EXISTE', 'PRUEBA DE CONSOLA', '', []], 'mandar a recuento'],
    ['cerrarConAjuste', ['NO-EXISTE', 'PRUEBA DE CONSOLA', ''], 'cerrar con ajuste'],
    ['guardarReferenciaSIC', ['NO-EXISTE', 'PRUEBA'], 'guardar la referencia del SIC'],
    ['cancelarConteo', ['NO-EXISTE', 'PRUEBA DE CONSOLA', '1'], 'cancelar un conteo'],
    ['enviarHojaConteoManual', ['NO-EXISTE', ''], 'mandar el reporte por correo'],
  ];
  const pruebas = [];
  puertas.forEach(([n]) => pruebas.push([n + '_', [], NO]));
  puertas.forEach(([n, args, nota]) => {
    pruebas.push([n, [''].concat(args), VENCIDA, nota + ', sin sesión']);
    pruebas.push([n, [falso].concat(args), VENCIDA, nota + ', con una sesión inventada']);
  });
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

**Qué debe salir:** 39 renglones con **OK** y el renglón **FIN · 39 pruebas · todas OK**.

---

## Parte 2 · Un conteo, hasta dejarlo contando (5 minutos)

1. **Mis Tareas** → abre **PRUEBA TANDA 2**. Sale su producto.
2. **Agregar Item** → escribe parte del nombre de otro producto → **Agregar**. El botón pasa a «Agregado» y el producto
   sale en la tabla. Cierra esa ventana.
3. **Resumen** (el botón de imprimir): escribe un nombre de responsable. El estado pasa a **Conteo Iniciado**. Cierra la
   ventana de impresión.
4. Escribe `1` en cada renglón y sal de la casilla. Se guarda solo.
5. Pulsa **VOLVER** y abre otra vez la tarea: los `1` siguen ahí.

Deja la tarea abierta para la Parte 3.

---

## Parte 3 · La sesión vence a mitad del conteo (3 minutos)

1. Con la tarea abierta, en la consola (marco **userHtmlFrame**), pega esto. Cierra tu sesión en el servidor sin avisarle
   a la pantalla:

```js
google.script.run.accesoCerrarSesion(currentUser.token);
```

2. Espera 5 segundos.
3. Cambia un renglón a `2` y sal de la casilla.
4. **Debe salir el acceso con el título «Tu sesión venció»,** encima del conteo.
5. Escribe tu clave y pulsa **Entrar**. Debes quedar en el conteo, con el `2` puesto.
6. Pulsa **VOLVER** y abre otra vez la tarea: **el `2` se guardó.**

Deja la tarea abierta para la Parte 4.

---

## Parte 4 · Cuánto tarda guardar un renglón (2 minutos)

Con la tarea abierta, pega esto en la consola (marco **userHtmlFrame**). Guarda el primer renglón cinco veces, mide, y lo
deja como estaba. Tarda unos 25 segundos. Pega en el chat lo que salga.

```js
(async () => {
  if (typeof runGoogleScript !== 'function' || typeof currentTaskId === 'undefined' || !currentTaskId) {
    console.log('AQUÍ NO. Abre primero un conteo y, donde dice «top», elige «userHtmlFrame».'); return;
  }
  const renglon = (typeof currentExecItems !== 'undefined' && currentExecItems && currentExecItems[0]) || null;
  if (!renglon) { console.log('Este conteo no tiene renglones.'); return; }
  const casilla = document.querySelector('.master-input[data-id="' + renglon.detalleId + '"]');
  const antes = casilla ? casilla.value : '';
  const guardar = async (cantidad, total) => {
    const t = performance.now();
    let r;
    try { r = await runGoogleScript('guardarAvanceConteo', currentTaskId, [{ detalleId: renglon.detalleId, cantidad: cantidad, total: total }]); }
    catch (e) { r = { falla: String((e && e.message) || e).slice(0, 60) }; }
    return { ms: Math.round(performance.now() - t), r: r || {} };
  };
  const lineas = [];
  for (let i = 1; i <= 5; i++) {
    const g = await guardar(i, i), s = g.r.ms || {}, p = s.pasos || {};
    lineas.push('guardar ' + i + ': ida y vuelta ' + g.ms + ' ms · en el servidor: sesión ' + (s.sesion === undefined ? '?' : s.sesion) + ' ms + guardar ' + (s.trabajo === undefined ? '?' : s.trabajo) + ' ms' +
      (g.r.falla ? ' · FALLÓ: ' + g.r.falla : g.r.success === false ? ' · no guardó: ' + String(g.r.msg || '').slice(0, 50) : ''));
    if (Object.keys(p).length) lineas.push('   pasos (ms): ' + Object.keys(p).map((k) => k + ' ' + p[k]).join(' · '));
  }
  if (casilla) { casilla.value = antes; if (typeof calcTotal === 'function') calcTotal(renglon.detalleId); }
  lineas.push('FIN · el renglón quedó como estaba en pantalla · ' + new Date().toLocaleString('es-DO'));
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:** cinco renglones «guardar …», cada uno con su renglón de «pasos» (desde la versión 133), y el renglón
**FIN**. «sesión» es lo que agrega este cambio; «guardar» es lo que ya tardaba antes.

Los pasos, en orden. De la sesión: `cache` (leer la sesión guardada), `abrir` (el libro y la hoja de usuarios), `medidas`
(cuántas filas y columnas tiene), `leer` (los usuarios, sin la clave), `usuario` (armarlo), `renovar` (guardar la sesión
6 horas más). Del guardado: `bloqueo` (¿la lleva la mini app?), `encabezados` y `renglones` (las dos hojas de conteos,
enteras), `escribir` (las dos celdas).

---

## Parte 5 · Cerrar el conteo (8 minutos)

1. **Finalizar**. Como lo contado no cuadra con el SIC, sale el **Reporte de Discrepancias**.
2. Marca un producto y pulsa **Enviar a Recuento**. En **Mis Tareas**, columna «Recuentos», nace el recuento.
3. Abre el recuento → **Resumen** → escribe `1` → **Finalizar** → **Ajustar Todo**.
4. En **Mis Tareas**, columna «Finalizados», abre ese recuento → **Discrepancias**: sale el reporte.
5. **Ref. SIC** → escribe `PRUEBA-1`. Debe decir que la referencia se guardó.
6. **Enviar** → tu correo. Debe decir que el correo se envió.
7. **Solo si entras como el usuario 1:** abre cualquiera de las tareas de prueba → **Cancelar** → un motivo. Debe decir que
   se canceló. Con otro usuario ese botón no sale, y está bien.

---

## Parte 6 · Lo que queda por mirar (2 minutos)

**«Ejecuciones»** (editor de Apps Script del clon), desde la hora de esta subida:

- `turnosRecoger` y `mandoCargarPublicacion`, sin rojo.
- Rojos que no cuentan, porque son de la prueba: los de la consola de la Parte 1 (26, con los nombres de las trece
  funciones) y uno de `guardarAvanceConteo`, de la Parte 3.
- Cualquier otro rojo: la función y la hora.
