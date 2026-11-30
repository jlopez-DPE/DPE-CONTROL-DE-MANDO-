# Fase 0 · Tanda 2 — la prueba dentro del clon (bloque F: lo que sale del costo o del precio es monto)

**Qué cambió (decisiones de la dirección del 26/11 y del 30/11/2026):** todo lo que sale del costo o del precio cuenta
como un monto: el margen, el % contra el mínimo, la utilidad. **A quien no ve montos ya no le llega:**

- En el **Kárdex**: el % de margen de cada venta y su alerta. El Excel sale sin esas dos columnas.
- En **Auditoría de Facturación**: la venta neta, los dos márgenes y el estado (bajo costo, bajo mínimo).
- En **Exposición por clase**: el % de fuga y lo de cada mes.
- En **Devoluciones retrofechadas**: el neto de cada devolución.

A quien sí ve montos le llega todo igual que antes.

La hace quien entra al clon como Admin. **Son unos 3 minutos.** Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

Hace falta **un usuario de prueba que no vea montos** (uno de almacén).

---

## 1 · Qué pegar en la consola (dos veces, un minuto cada una)

1. Entra **como Admin**, ve al **Monitor → Kárdex**, busca un producto que tenga ventas este mes y pulsa **Buscar**.
2. **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**. Pega este texto. **Tarda hasta un minuto.**
3. Sal, entra **con el usuario de almacén**, busca **el mismo producto** en el Kárdex y pega el mismo texto.
4. Copia lo que salió las dos veces, hasta el renglón **FIN**, y pégalo en el chat.

```js
(async () => {
  if (typeof google === 'undefined' || !google.script || !google.script.run || typeof currentUser === 'undefined') {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  if (!currentUser || !currentUser.token) { console.log('Entra primero al WMS y vuelve a pegar.'); return; }
  const lineas = [currentUser.verMoneda === true ? 'Este usuario ve montos' : 'Este usuario NO ve montos'];
  // 1. El Kárdex que está en pantalla.
  if (typeof currentKardexData !== 'undefined' && currentKardexData && Array.isArray(currentKardexData.movimientos)) {
    const m = currentKardexData.movimientos;
    lineas.push('Kárdex · movimientos: ' + m.length + ' · con % de margen: ' + m.filter((x) => x.margenPct !== null && x.margenPct !== undefined).length +
      ' · con alerta de ventas: ' + m.filter((x) => x.auditVentas && x.auditVentas !== 'N/A').length + ' · marca «sin margen» del servidor: ' + (currentKardexData.sinMargen === true ? 'sí' : 'no'));
  } else lineas.push('Kárdex · no hay ninguno en pantalla: búscalo antes de pegar');
  // 2. Tres reportes, pedidos al servidor. Solo se cuentan columnas: no se imprime ningún dato.
  const pedir = (nombre, filtros) => new Promise((listo) => {
    const t = setTimeout(() => listo({ falla: 'sin respuesta en 90 s' }), 90000);
    try {
      google.script.run
        .withSuccessHandler((r) => { clearTimeout(t); listo({ r: r }); })
        .withFailureHandler((e) => { clearTimeout(t); listo({ falla: 'rechazó: ' + String((e && e.message) || e).slice(0, 60) }); })
        .getReporteSeguro(nombre, filtros, currentUser.token);
    } catch (err) { clearTimeout(t); listo({ falla: 'no salió del navegador' }); }
  });
  const hoy = new Date(), p2 = (n) => String(n).padStart(2, '0');
  const fin = hoy.getFullYear() + '-' + p2(hoy.getMonth() + 1) + '-' + p2(hoy.getDate()), ini = fin.slice(0, 8) + '01';
  const REPORTES = [
    ['Auditoría de Facturación', 'getReporteAuditoriaFacturacion', { fechaInicio: ini, fechaFin: fin },
      ['08_VENTA_NETA', '15_MARGEN_BRUTO%', '16_MARGEN_VS_MIN%', '17_ESTADO'], ['Bajo Costo (crítico)', 'Bajo Mínimo', 'Documentos Afectados', 'Sin Precio Lista']],
    ['Exposición por clase', 'getReporteExposicionClase', { anio: hoy.getFullYear() }, ['06_PCT_FUGA', '10_ENE'], ['Top Clase']],
    ['Devoluciones retrofechadas', 'getReporteDevolucionesRetro', { fechaInicio: ini, fechaFin: fin }, ['7_NETO_DOC'], []],
  ];
  for (const [titulo, nombre, filtros, columnas, tarjetas] of REPORTES) {
    const x = await pedir(nombre, filtros);
    if (!x.r) { lineas.push(titulo + ' · ' + (x.falla || 'no contestó')); continue; }
    const filas = Array.isArray(x.r.data) ? x.r.data : [], k = x.r.kpis || {};
    lineas.push(titulo + ' · filas: ' + filas.length + ' · columnas de monto que llegan: ' +
      columnas.filter((c) => filas.some((f) => f && Object.prototype.hasOwnProperty.call(f, c))).length + ' de ' + columnas.length +
      ' · tarjetas con candado: ' + tarjetas.filter((c) => k[c] === '🔒').length + ' de ' + tarjetas.length);
  }
  lineas.push('FIN · ' + new Date().toLocaleString('es-DO'));
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:**

| | Como Admin | Con el usuario de almacén |
|---|---|---|
| Primer renglón | `Este usuario ve montos` | `Este usuario NO ve montos` |
| Kárdex | con % de margen y con alerta en varios movimientos; marca: `no` | los mismos movimientos; **con % de margen: 0**; **con alerta de ventas: 0**; marca: `sí` |
| Cada reporte que traiga filas | columnas de monto que llegan: **todas**; tarjetas con candado: **0** | columnas de monto que llegan: **0**; tarjetas con candado: **todas** |

Un reporte con `filas: 0` no dice nada: ese mes no tuvo datos.

---

## 2 · Qué mirar (1 minuto)

Con el usuario de almacén, en ese mismo Kárdex:

1. **En la tabla** no hay ninguna etiqueta con porcentaje al lado de las ventas, ni renglones en rojo o naranja por margen.
2. Pulsa **Excel**. En el archivo **no están** las columnas `Audit_Ventas` ni `Margen%`. Las demás, sí.

**Qué me dices:** lo que salió en la consola las dos veces, y «bien» o el número del paso que no salió como dice aquí.
