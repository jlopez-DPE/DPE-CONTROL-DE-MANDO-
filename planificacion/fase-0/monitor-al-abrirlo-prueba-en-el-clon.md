# El Monitor se carga al abrirlo — la prueba dentro del clon

**Qué cambió (decisión de la dirección del 30/11/2026):**

- **El Monitor ya no viaja con la página.** Era la mitad de su peso. La página principal baja de 1,016 KB a 504 KB.
- **Se pide al servidor la primera vez que alguien lo abre.** Sale «Cargando…» un momento y después el Monitor de siempre.
- **La función que lo entrega pide sesión y solo sirve una lista fija:** hoy, el Monitor. M2, M3 y M4 nacen igual.
- Si no carga, la pantalla lo dice y ofrece «Intentar de nuevo».

La hace quien entra al clon como Admin. **Son unos 5 minutos.** Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## 1 · Qué pegar en la consola (1 minuto)

1. Entra como Admin. **No abras el Monitor todavía.**
2. **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**.
3. Pega este texto. **Tarda unos segundos.**
4. Copia todo lo que salga, hasta el renglón **FIN**, y pégalo en el chat.

```js
(async () => {
  if (typeof google === 'undefined' || !google.script || !google.script.run || typeof currentUser === 'undefined') {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  if (!currentUser || !currentUser.token) { console.log('Entra primero al WMS como Admin y vuelve a pegar.'); return; }
  const lineas = []; let mal = 0;
  const anota = (bien, texto) => { if (!bien) mal++; lineas.push((bien ? 'OK   ' : 'MAL  ') + texto); };
  const llamar = (args) => new Promise((listo) => {
    const t = setTimeout(() => listo({ falla: 'sin respuesta en 60 s' }), 60000);
    try {
      google.script.run
        .withSuccessHandler((r) => { clearTimeout(t); listo({ r: r }); })
        .withFailureHandler((e) => { clearTimeout(t); listo({ falla: String((e && e.message) || e).slice(0, 60) }); })
        .cargarModulo(...args);
    } catch (err) { clearTimeout(t); listo({ falla: 'no salió del navegador' }); }
  });
  const sitio = () => document.getElementById('view-monitor');
  // 1. Antes de abrirlo: en la página solo está su sitio.
  const yaEstaba = typeof switchTab === 'function';
  if (yaEstaba) lineas.push('     (el Monitor ya estaba abierto: recarga con Ctrl + Shift + R y pega esto ANTES de abrirlo, para ver la primera carga)');
  else anota(!!sitio() && sitio().dataset.modulo === 'monitor' && sitio().children.length === 0, 'antes de abrirlo, la página trae solo el sitio del Monitor, vacío');
  lineas.push('     la página principal pesa unos ' + Math.round(document.documentElement.outerHTML.length / 1024) + ' KB');
  // 2. El servidor no lo entrega sin sesión, ni entrega nada que no esté en su lista.
  const sin = await llamar([]);
  anota(!!sin.falla && /sesi/i.test(sin.falla), 'sin sesión → ' + (sin.falla ? 'lo rechazó' : 'LO ENTREGÓ'));
  for (const nombre of ['Index', 'Main', 'View_Monitor', 'constructor']) {
    const x = await llamar([currentUser.token, nombre]);
    anota(!!x.falla && /no existe/i.test(x.falla), 'con sesión, pedir «' + nombre + '» → ' + (x.falla ? 'lo rechazó' : 'ENTREGÓ ALGO'));
  }
  // 3. Abrirlo: cuánto tarda y si llega entero.
  const t0 = Date.now();
  const cargo = await nav('monitor');
  const ms = Date.now() - t0;
  anota(typeof switchTab === 'function' && document.querySelectorAll('#view-monitor .tab-btn').length >= 3, 'al abrirlo llega entero: sus pestañas y su código');
  lineas.push('     ' + (yaEstaba ? 'ya estaba cargado' : 'la primera carga tardó ' + ms + ' ms') + ' · años en su filtro: ' + document.querySelectorAll('#filtro-anio option').length);
  anota(!sitio().hasAttribute('data-modulo'), 'el sitio quedó ocupado por el Monitor');
  // 4. Abrirlo otra vez no lo vuelve a pedir.
  const t1 = Date.now();
  await nav('monitor');
  anota(Date.now() - t1 < 300, 'abrirlo otra vez es inmediato: no se pide de nuevo (' + (Date.now() - t1) + ' ms)');
  lineas.push('FIN · ' + (mal ? mal + ' MAL' : 'todo OK') + ' · ' + new Date().toLocaleString('es-DO'));
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:**

- **OK antes de abrirlo, la página trae solo el sitio del Monitor, vacío.**
- Un renglón con lo que pesa la página principal: **cerca de 500 KB** (antes, unos 1,000).
- **OK sin sesión → lo rechazó,** y cuatro renglones **OK … lo rechazó.**
- **OK al abrirlo llega entero,** y debajo cuánto tardó la primera carga.
- **OK el sitio quedó ocupado** y **OK abrirlo otra vez es inmediato.**
- **FIN · todo OK.**

---

## 2 · Qué mirar (4 minutos)

1. **Recarga** con Ctrl + Shift + R, entra y pulsa **Monitor** en el menú.
   - Debe salir **«Cargando…»** un momento y después el Monitor de siempre.
2. **Usa el Monitor como siempre:**
   - En **Kárdex**, busca un producto y pulsa **Buscar**. Debe salir su historia.
   - En **Reportes**, genera uno cualquiera. Debe salir como antes, y su **Excel** también.
3. **Desde el Dashboard,** pulsa el botón que lleva al Monitor. Debe abrirlo ya cargado, o cargarlo si es la primera vez.
4. **Ve a otra pantalla y vuelve al Monitor.** Lo que tenías en pantalla sigue ahí, y no vuelve a salir «Cargando…».

**Qué me dices:** la consola pegada, y «bien» o el número del paso que no salió como dice aquí.
