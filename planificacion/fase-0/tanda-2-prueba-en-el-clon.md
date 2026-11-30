# Fase 0 · Tanda 2 — la prueba dentro del clon (bloques B y C1 a C5)

**Fecha:** 30/11/2026. El clon tiene desde ese día a las 9:30 a. m. (implementación V40, versión 130; versión 131 desde
las 9:46 a. m., con un arreglo) el bloque B (451 funciones internas, privadas) y los pasos C1 a C5 (el token lo pone el navegador; Mis tareas, Cíclico, Recepción y
Logística piden sesión). La hace quien entra al clon como Admin.

Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## Parte 1 · La consola, sin sesión (3 minutos)

Prueba dos cosas: que una muestra de las funciones internas ya no existe para el navegador, y que las quince funciones de
Mis tareas, Cíclico, Recepción y Logística no contestan sin sesión. No crea ni cambia nada.

1. **F12** → pestaña **Console**.
2. En la lista que dice **top**, elige **userHtmlFrame**.
3. Pega el texto y aprieta Enter.
4. Espera el renglón **FIN** y pega en el chat todo lo que salió.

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
  const internas = ['getWmsSheet', 'cleanID', 'limpiarID', 'formatDateISO', 'getPermisosUsuario', 'crearTareaConteo', 'getDatosArticulosBatch',
    'notificarCreacionTarea', 'crearTareaInventarioGeneral', 'getDashboardKPIs', 'iaEstadoWMS', 'turnosEnHorario'];
  const pruebas = [];
  internas.forEach((n) => { pruebas.push([n, [], NO]); pruebas.push([n + '_', [], NO]); });
  const falso = '00000000-0000-4000-8000-000000000000';
  const puertas = [
    ['obtenerMisConteos', ['admin', '', 'todo'], 'Mis tareas'],
    ['crearTareaCiclico', ['PRUEBA DE CONSOLA', [], '', ''], 'crear un cíclico'],
    ['crearInventarioPorClase', ['', '', '', ''], 'crear un cíclico por clase'],
    ['crearInventarioGeneral', ['', '', ''], 'crear un inventario general'],
    ['buscarProductosAvanzadoEx', [{ texto: 'zzz', limite: 1 }], 'buscar productos'],
    ['buscarProductosAvanzado', [{ texto: 'zzz', limite: 1 }], 'buscar productos (lista)'],
    ['getOrdenesPendientes', ['0', ''], 'órdenes pendientes'],
    ['getSucursalesVirtuales', [], 'sucursales'],
    ['getProductosProveedor', ['0'], 'productos de un proveedor'],
    ['crearTareaRecepcion', [[], 'PRUEBA DE CONSOLA', '', ''], 'crear una recepción'],
    ['enviarReporteTransito', ['', ''], 'mandar el reporte de tránsito'],
    ['getRecepcionesPendientesLogistica', ['admin', ''], 'recepciones de Logística'],
    ['obtenerDetalleCierreLogistico', ['NO-EXISTE'], 'detalle del cierre de Logística'],
    ['guardarLogisticaAlmacen', ['NO-EXISTE', {}, [], [], [], ''], 'guardar en Logística'],
    ['cerrarConciliacionCompras', ['NO-EXISTE', [], ''], 'cerrar la conciliación de Compras'],
  ];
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

**Qué debe salir:** 54 renglones con **OK** y el renglón **FIN · 54 pruebas · todas OK**.

**Tarda unos dos minutos.** Al pegar sale `Promise {<pending>}`: está trabajando. Son 30 llamadas al servidor, una tras
otra, de unos 3 segundos cada una. El resultado aparece solo.

---

## Parte 2 · El recorrido por pantalla (15 minutos)

El bloque B cambió el nombre de 451 funciones por dentro, en casi todos los archivos. Nada debe verse distinto.

| # | Pantalla | Qué hacer | Admin | Almacén |
|---|---|---|---|---|
| 1 | Dashboard | Abrirlo | | |
| 2 | Recepción → «Recepción sin turno» | En «Buscar Proveedor» escribir SUCURSAL: deben salir cinco (101 a 301). Después elegir un proveedor, «Cargar OCs» y ver sus órdenes | | |
| 3 | Conteo cíclico | Buscar productos | | |
| 4 | Mis tareas | Ver la lista | | |
| 5 | Ejecución de un conteo | Entrar a un conteo abierto y ver sus productos | | |
| 6 | Logística | Abrir la lista y entrar a una recepción | | |
| 7 | Monitor · Kárdex | Buscar un producto y ver su Kárdex | | |
| 8 | Centro de Reportes | Los 31 | | |
| 9 | Expediente de producto | Investigar un producto | | |
| 10 | Control de ajuste | Abrirlo con un ajuste | | |
| 11 | Usuarios y roles | Abrir la lista | | — |
| 12 | Manual | Abrir una lección | | |
| 13 | Centro de mando | Abrir la portada | | |

---

## Parte 3 · Lo nuevo: el usuario sale de la sesión (5 minutos)

1. **Crea un cíclico de prueba** con un solo producto, en tu almacén. Debe aparecer en «Mis tareas», a tu nombre.
   Después lo puedes cancelar.
2. **Con el usuario de almacén:** «Mis tareas» debe enseñar solo lo de su almacén.

---

## Parte 4 · La sesión vencida no saca a nadie (3 minutos)

1. Entra a «Mis tareas».
2. En la consola (marco **userHtmlFrame**), pega esto. Cierra tu sesión en el servidor sin avisarle a la pantalla:

```js
google.script.run.accesoCerrarSesion(currentUser.token);
```

3. Cambia el almacén en la lista de la izquierda, o vuelve a entrar a «Mis tareas».
4. **Debe salir el acceso con el título «Tu sesión venció»,** con tu usuario ya puesto.
5. Escribe tu clave y entra. **Debe volver a «Mis tareas» con la lista cargada,** sin pasar por el inicio.

---

## Parte 5 · Lo que queda por mirar (3 minutos)

1. **Centro de mando → Mantenimiento → «Cifras para el cotejo»:** pégalas en el chat. Traen cuánto tarda una llamada.
2. **«Ejecuciones»** (editor de Apps Script del clon): desde las 9:30 a. m. no debe haber ninguna en rojo. Los
   disparadores de turnos corren cada minuto con el código nuevo.
