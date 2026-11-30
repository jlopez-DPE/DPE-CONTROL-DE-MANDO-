# Fase 0 · Tanda 2 — la prueba dentro del clon (pasos C7, C8 y C10: el Monitor y lo común)

**Qué cambió:** las últimas 15 funciones que usan las pantallas piden sesión: las del Monitor (trazabilidad, ABC, el
buscador del Kárdex, los PDF, los Excel y «mandar a contar» desde un reporte) y las dos listas que la página pide al
entrar (líneas y proveedores). Con esto **las 78 funciones que usan las pantallas piden sesión**. Para quien usa el WMS,
nada debe verse distinto. La hace quien entra al clon como Admin. **Son unos 5 minutos.**

Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## Parte 1 · La consola, sin sesión (2 minutos)

1. **F12** → pestaña **Console**.
2. En la lista que dice **top**, elige **userHtmlFrame**.
3. Pega el texto y aprieta Enter.
4. **Tarda cerca de dos minutos.** Mientras, sale `Promise {<pending>}`: está trabajando.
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
    ['getTrazabilidadJerarquica', [{}], 'la trazabilidad'],
    ['getDashboardCalidad', [{}], 'las fugas ABC'],
    ['buscarProductosSQL', ['zzzzzz'], 'el buscador del Kárdex'],
    ['enviarKardexPDF', [null, ''], 'mandar el Kárdex por correo'],
    ['enviarReportePDF', [null, ''], 'mandar un reporte por correo'],
    ['enviarSeguimientoPDF', [null, ''], 'mandar el seguimiento por correo'],
    ['exportarTablaExcel', [null], 'el Excel de un reporte'],
    ['exportarExcelSeguimientoInventario', [null], 'el Excel del inventario a subir'],
    ['exportarExcelSeguimientoDetalle', [null], 'el Excel del seguimiento'],
    ['exportarExcelDevolucionesRetro', [null], 'el Excel de devoluciones retrofechadas'],
    ['exportarExcelMovRetro', [null], 'el Excel de movimientos retrofechados'],
    ['exportarExcelNotasRetro', [null], 'el Excel de notas retrofechadas'],
    ['crearCiclicoDesdeConteosCierre', [[], '', ''], 'mandar a contar desde un reporte'],
    ['getFiltrosDisponibles', [], 'la lista de líneas y clases'],
    ['getProveedoresCache', [], 'la lista de proveedores'],
  ];
  const pruebas = [];
  ['formatMoney', 'formatMoney_', '_stripMoney', '_stripMoney_'].forEach((n) => pruebas.push([n, [], NO]));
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

**Qué debe salir:** 49 renglones con **OK** y el renglón **FIN · 49 pruebas · todas OK**. Todo va sin datos y sin correo
de destino: no crea, no cambia ni manda nada.

---

## Parte 2 · Cinco cosas que se ven (2 minutos)

1. **Conteo Cíclico:** la lista «Todas las Líneas» trae las líneas.
2. **Recepción** → **Recepción sin turno:** en «Buscar Proveedor» escribe parte de un nombre. Sale en la lista.
3. **Monitor Global** → **Trazabilidad** → **Filtrar:** salen operaciones.
4. **Monitor Global** → **Kardex Histórico:** escribe parte del nombre de un producto. Salen sugerencias.
5. **Monitor Global** → **Centro de Reportes:** genera cualquiera (por ejemplo, Stock) y sácalo a **Excel**. Baja el archivo.

---

## Parte 3 · Las cifras (1 minuto)

**Centro de mando** → abajo, **Mantenimiento** → **Cifras para el cotejo**. Pégalas en el chat.

Desde la versión 134 traen, dentro de `eco`, en qué se va el tiempo de comprobar la sesión (`pasos`). Con eso se decide
cómo recortarlo, sin tener que medir nada aparte.
