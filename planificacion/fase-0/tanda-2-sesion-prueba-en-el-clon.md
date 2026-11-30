# Fase 0 · Tanda 2 — la prueba dentro del clon (la sesión cada 30 segundos y el reingreso)

**Qué cambió (decisiones de la dirección del 30/11/2026):**

- La sesión ya no vuelve a la hoja de usuarios en cada llamada: **como mucho, cada 30 segundos por persona.** Lo que se
  guarda en «Usuarios y roles» vale al instante.
- Cuando la sesión vence con la pantalla abierta, el acceso sale con **el usuario fijo**. Lo que quedó a medias se repite
  **en orden, una sola vez.** Quien no sea esa persona entra por «No soy esa persona», que **recarga la página**.

La hace quien entra al clon como Admin. **Son unos 5 minutos.** Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

**Lo primero (versión 136, 30/11/2026, 1:59 p. m.):** al recargar debe salir la pantalla de acceso, como siempre. La
versión 135 no arrancaba (la pantalla se quedaba en el esqueleto, sin el acceso): si vuelve a pasar, no sigas y avisa.

---

## 1 · Qué pegar en la consola (1 minuto)

1. Entra y ve a **Mis Tareas**.
2. **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**.
3. Pega este texto. **Tarda medio minuto.**
4. Copia todo lo que salga, hasta el renglón **FIN**, y pégalo en el chat.

```js
(async () => {
  if (typeof google === 'undefined' || !google.script || !google.script.run || typeof currentUser === 'undefined') {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  if (!currentUser || !currentUser.token) { console.log('Entra primero al WMS como Admin y vuelve a pegar.'); return; }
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
  for (const n of ['_sesionLeer_', '_sesionInvalidar_', '_sesionGuardada_', '_accesoUrl_']) {
    const x = await llamar(n, []);
    anota(!!x.no, n + ' → ' + (x.no ? 'no existe para el navegador' : 'EXISTE para el navegador'));
  }
  const medidas = [];
  for (let i = 1; i <= 6; i++) {
    const x = await llamar('mandoAdmin', [currentUser.token, 'eco']);
    const e = x.r || null, pasos = e && e.pasos ? Object.keys(e.pasos) : [], releyo = pasos.indexOf('leer') >= 0;
    if (e) medidas.push({ releyo: releyo, ms: e.ms });
    lineas.push('     llamada ' + i + ': ida y vuelta ' + (x.ms === undefined ? '?' : x.ms) + ' ms · servidor ' + (e ? e.ms : '?') + ' ms · ' +
      (e ? (releyo ? 'releyó la hoja de usuarios' : 'con lo leído hace poco') : (x.falla || 'no contestó: ¿entraste como Admin?')) +
      (e && e.pasos ? ' · pasos: ' + pasos.map((k) => k + ' ' + e.pasos[k]).join(', ') : ''));
  }
  const sin = medidas.filter((m) => !m.releyo).map((m) => m.ms).sort((a, b) => a - b);
  anota(medidas.length === 6 && sin.length >= 4, 'de 6 llamadas seguidas, ' + sin.length + ' no volvieron a la hoja de usuarios' +
    (sin.length ? ' (en el servidor, mediana ' + sin[Math.floor(sin.length / 2)] + ' ms)' : ''));
  const tok = currentUser.token;
  await llamar('accesoCerrarSesion', [tok]);
  const despues = await llamar('mandoAdmin', [tok, 'eco']);
  anota(!despues.r && !despues.falla, 'con la sesión cerrada en el servidor, esa misma llamada ya no contesta');
  lineas.push('FIN · ' + (mal ? mal + ' MAL' : 'todo OK') + ' · ' + new Date().toLocaleString('es-DO'));
  lineas.push('Tu sesión quedó cerrada en el servidor (la pantalla no lo sabe). Sigue con el punto 2.');
  console.log(lineas.join('\n'));
})();
```

**Qué debe salir:**

- Cuatro renglones **OK … no existe para el navegador**.
- Seis renglones «llamada …». La primera puede decir «releyó la hoja de usuarios»; las demás, «con lo leído hace poco»,
  con muchos menos milisegundos en el servidor.
- **OK de 6 llamadas seguidas, 5 no volvieron a la hoja de usuarios** (pueden ser 4 o 6).
- **OK con la sesión cerrada…** y **FIN · todo OK**.

---

## 2 · Qué mirar (3 minutos)

El texto de la consola dejó tu sesión cerrada en el servidor, a propósito.

1. Pulsa **Mis Tareas** en el menú.
   - **Debe salir** el acceso con el título **«Tu sesión venció»**.
   - **Tu usuario ya está puesto y no se deja cambiar.**
   - Debajo hay un enlace: **«No soy esa persona: entrar con otro usuario»**.
2. Escribe tu clave y pulsa **Entrar**. **Debe quedar** Mis Tareas con su lista, sin pasar por el inicio.
3. En la consola (marco **userHtmlFrame**) pega esto, para cerrar la sesión otra vez:

```js
google.script.run.accesoCerrarSesion(currentUser.token);
```

4. Espera 5 segundos y pulsa otra vez **Mis Tareas**. Sale el acceso de «Tu sesión venció».
5. Ahora pulsa el enlace **«No soy esa persona: entrar con otro usuario»**.
   - **Debe recargarse la página entera** y salir el acceso de siempre, **«Iniciar sesión»**, con el usuario en blanco.
   - Entra normal: llegas a tu pantalla de inicio.

**Qué me dices:** la consola pegada, y «bien» o el número del paso que no salió como dice aquí. Si en el paso 5 la página
no se recarga o sale un error de Google, dime qué sale: la dirección para recargar la da Apps Script y es lo único de
esto que no se puede probar fuera del clon.
