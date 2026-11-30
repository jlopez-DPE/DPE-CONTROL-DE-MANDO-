# Fase 0 · Tanda 2 — la prueba dentro del clon (bloque E: guardar rápido, el candado y la hoja de auditoría)

**Qué cambió (decisiones de la dirección del 26/11 y del 30/11/2026):**

- **Guardar un renglón de un conteo lee solo lo necesario.** Antes leía enteras las dos hojas de conteos para escribir
  dos celdas (unos 3 segundos en el servidor).
- **Si el guardado falla, la pantalla lo dice:** reintenta sola y, si no puede, el renglón queda marcado «Sin guardar».
- **`WMS_Auditoria`, una hoja nueva:** quién cambió qué, con el antes y el después. Una fila solo cuando el valor cambia.
- **Un candado** para que dos personas que guardan a la vez no se pisen. Si alguien espera más de 10 segundos, la
  pantalla dice «Otra persona está guardando. Intenta de nuevo.»
- **Al imprimir, las existencias se guardan por partes y se marcan completas al final.** Si quedan a medias, el conteo no
  se puede contar ni finalizar hasta reimprimirlo. Y si el SIC no contesta, no se imprime nada.
- **Agregar un producto a un conteo** también queda anotado en `WMS_Auditoria`.

La hace quien entra al clon como Admin. **Son unos 5 minutos.** Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

**Crea un conteo de prueba** (un cíclico de dos o tres productos, solo para esto): la consola le cambia una cantidad y
se la devuelve.

---

## 1 · Qué pegar en la consola (1 minuto)

1. Entra, ve a **Mis Tareas** y **abre el conteo de prueba**.
2. Pulsa **Agregar** y agrégale un producto más. **Debe salir** en la lista.
3. Pulsa **Imprimir** (y cierra la ventana de impresión). El conteo **debe quedar** en «Conteo Iniciado».
4. **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**.
5. Pega este texto. **Tarda medio minuto.**
6. Copia todo lo que salga, hasta el renglón **FIN**, y pégalo en el chat.

```js
(async () => {
  if (typeof google === 'undefined' || !google.script || !google.script.run || typeof currentUser === 'undefined') {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  if (!currentUser || !currentUser.token) { console.log('Entra primero al WMS como Admin y vuelve a pegar.'); return; }
  const casilla = document.querySelector('#exec-list .master-input:not([disabled])');
  if (typeof currentTaskId === 'undefined' || !currentTaskId || !casilla) {
    console.log('Abre primero el conteo de prueba, con sus casillas para escribir (si hace falta, pulsa Imprimir), y vuelve a pegar.'); return;
  }
  const llamar = (nombre, args) => new Promise((listo) => {
    if (typeof google.script.run[nombre] !== 'function') return listo({ no: true });
    const t0 = Date.now(), t = setTimeout(() => listo({ falla: 'sin respuesta en 60 s' }), 60000);
    try {
      google.script.run
        .withSuccessHandler((r) => { clearTimeout(t); listo({ r: r, ms: Date.now() - t0 }); })
        .withFailureHandler((e) => { clearTimeout(t); listo({ falla: 'rechazó: ' + String((e && e.message) || e).slice(0, 70), ms: Date.now() - t0 }); })[nombre](...(args || []));
    } catch (err) { clearTimeout(t); listo({ falla: 'no salió del navegador' }); }
  });
  const lineas = []; let mal = 0;
  const anota = (bien, texto) => { if (!bien) mal++; lineas.push((bien ? 'OK   ' : 'MAL  ') + texto); };
  // 1. Lo nuevo del servidor no existe para el navegador.
  for (const n of ['_conCandado_', '_auditar_', '_auditoriaHoja_', '_conteoEncabezado_', 'guardarAvanceConteo_']) {
    const x = await llamar(n, []);
    anota(!!x.no, n + ' → ' + (x.no ? 'no existe para el navegador' : 'EXISTE para el navegador'));
  }
  // 2. Guardar cinco veces el primer renglón: un valor de prueba y el suyo, alternados. Al final queda como está en pantalla.
  const tok = currentUser.token, id = casilla.dataset.id, suyo = parseFloat(casilla.value) || 0;
  const celda = document.getElementById('total-' + id);
  const totalSuyo = celda ? (parseFloat(String(celda.innerText).replace(/,/g, '')) || 0) : suyo;
  const tiempos = [];
  for (let i = 1; i <= 5; i++) {
    const deMas = i % 2;                            // 1, 3 y 5: una unidad de más; 2 y 4: lo suyo
    const x = await llamar('guardarAvanceConteo', [tok, currentTaskId, [{ detalleId: id, cantidad: suyo + deMas, total: totalSuyo + deMas }]]);
    const r = x.r || {}, ms = r.ms || {}, p = ms.pasos || {};
    if (r.success) tiempos.push(ms.trabajo);
    lineas.push('     guardar ' + i + ': ' + (r.success ? 'guardó' : (x.falla || 'NO guardó')) + ' · ida y vuelta ' + (x.ms === undefined ? '?' : x.ms) + ' ms · en el servidor: sesión ' +
      ms.sesion + ' ms + guardar ' + ms.trabajo + ' ms · pasos: ' + Object.keys(p).map((k) => k + ' ' + p[k]).join(', ') + ' · filas de auditoría: ' + (r.cambios === undefined ? '?' : r.cambios));
  }
  const fin = await llamar('guardarAvanceConteo', [tok, currentTaskId, [{ detalleId: id, cantidad: suyo, total: totalSuyo }]]);
  anota(tiempos.length === 5 && !!(fin.r && fin.r.success), 'los cinco guardados pasaron y el renglón quedó como está en pantalla');
  const orden = tiempos.slice().sort((a, b) => a - b);
  if (orden.length) lineas.push('     guardar, en el servidor: mediana ' + orden[Math.floor(orden.length / 2)] + ' ms (antes de este cambio: unos 3300 ms)');
  // 3. Lo que ahora se rechaza, sin escribir nada.
  const rechaza = async (texto, args, patron) => {
    const x = await llamar('guardarAvanceConteo', args);
    const msg = x.r && x.r.success === false ? String(x.r.msg || '') : '';
    const bien = !!msg && patron.test(msg);
    anota(bien, texto + ' → ' + (bien ? 'lo rechazó' : (x.r && x.r.success ? 'LO GUARDÓ' : 'no contestó como se esperaba')));
  };
  await rechaza('un renglón que no es de este conteo', [tok, currentTaskId, [{ detalleId: 'renglon-que-no-existe', cantidad: 1, total: 1 }]], /ya no está en este conteo|no es de este conteo/);
  await rechaza('una cantidad que no es un número', [tok, currentTaskId, [{ detalleId: id, cantidad: '=1+1', total: 1 }]], /tiene que ser un número/);
  await rechaza('un conteo que no existe', [tok, 'CONTEO-QUE-NO-EXISTE', [{ detalleId: id, cantidad: 1, total: 1 }]], /no existe/);
  // 4. Lo que tardó el servidor en aligerar la página al servirla (un dato que pidió la dirección; no es una prueba).
  lineas.push('     aligerar la página al servirla: ' + (typeof WMS_ALIGERAR_MS === 'number' && !isNaN(WMS_ALIGERAR_MS) ? WMS_ALIGERAR_MS + ' ms' : 'sin dato'));
  lineas.push('FIN · ' + (mal ? mal + ' MAL' : 'todo OK') + ' · ' + new Date().toLocaleString('es-DO'));
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:**

- Cinco renglones **OK … no existe para el navegador**.
- Cinco renglones «guardar …: guardó», cada uno con sus pasos y **filas de auditoría: 1**.
- **OK los cinco guardados pasaron…** y, debajo, la mediana de guardar en el servidor. **Debe ser bastante menos de
  3300 ms.**
- Tres renglones **OK … lo rechazó**.
- Un renglón «aligerar la página al servirla: … ms» (es un dato, no una prueba) y **FIN · todo OK**.

---

## 2 · Qué mirar (4 minutos)

1. **El aviso de «Sin guardar».** Con el conteo de prueba abierto:
   - **Apaga el wifi** de la PC (o desconecta el cable).
   - Escribe una cantidad en un renglón y sal de la casilla.
   - **Debe salir** debajo de la casilla, en ámbar, **«Guardando otra vez…»**. A los 20 segundos pasa a rojo: **«Sin
     guardar · tocar para reintentar»**.
   - Pulsa **Finalizar**. **Debe decir** «Hay 1 renglón sin guardar…» y no finalizar.
   - **Enciende el wifi**, espera 10 segundos y **toca el aviso rojo**. **Debe irse** el rojo: el renglón quedó guardado.
2. **La hoja de auditoría.** Abre el libro de Google Sheets del clon:
   - Hay una pestaña nueva al final: **`WMS_Auditoria`**, con un candado en la pestaña.
   - **Deben estar,** todas con tu número de usuario: la del producto que agregaste (`agregar_producto`), la de imprimir
     (`imprimir`: de «Abierto» a «Conteo Iniciado»), las seis de la consola (`cantidad`, con el antes y el después) y la
     del renglón que guardaste al final.
3. **Lo de siempre sigue igual.** En el conteo de prueba pulsa **Finalizar** (si hay diferencias, **Cerrar con ajuste**).
   - Debe cerrar como siempre.
   - En `WMS_Auditoria` aparece una fila más: `finalizar` o `ajuste`, con el estado de antes y el de después.

**Qué me dices:** la consola pegada, y «bien» o el número del paso que no salió como dice aquí.
