// publicas.test.js — La prueba que recorre TODAS las funciones públicas del servidor (Fase 0, tanda 2; 30/11/2026).
//
// En Apps Script, toda función de nivel superior cuyo nombre no termina en «_» la puede llamar el navegador. Esta prueba
// las recorre todas y falla si aparece una que nadie clasificó: así nadie agrega después una función abierta sin que las
// pruebas lo digan.
//
// Mientras exista la lista del envoltorio (WMS_CON_TOKEN, en Global_JS.html), la cruza con el servidor, como pidió la
// dirección el 30/11/2026: «toda puerta con _sesion_ está en la lista; todo lo de la lista existe y pide sesión».
// Cuando se hagan los pasos C9 y C11 (el token lo pone siempre el envoltorio y la lista se borra), esta prueba cambia con
// ellos: las 35 de «a mano» pasan a la regla de las puertas y la lista deja de existir.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const PAGINAS = fs.readdirSync(WMS).filter((f) => f.endsWith('.html')).sort();
const VENCIDA = { message: 'Tu sesión venció. Vuelve a entrar.' };

/** Las funciones de nivel superior del servidor: nombre → {archivo, parametros, cuerpo}. */
function funcionesDelServidor() {
  const todas = {};
  const DEF = /^(?:async\s+)?function\s+([A-Za-z0-9_$]+)\s*\(([^)]*)\)/gm;
  SERVIDOR.forEach((archivo) => {
    const texto = fs.readFileSync(path.join(WMS, archivo), 'utf8');
    const marcas = [];
    let m;
    while ((m = DEF.exec(texto))) marcas.push({ pos: m.index, nombre: m[1], parametros: m[2].split(',').map((x) => x.trim()).filter(Boolean) });
    marcas.forEach((f, i) => {
      todas[f.nombre] = { archivo, parametros: f.parametros, cuerpo: texto.slice(f.pos, i + 1 < marcas.length ? marcas[i + 1].pos : texto.length) };
    });
  });
  return todas;
}
const FUNCIONES = funcionesDelServidor();
const PUBLICAS = Object.keys(FUNCIONES).filter((n) => !/_$/.test(n)).sort();

/** La lista del envoltorio: las funciones a las que el navegador les pone el token de primero. */
function listaDelEnvoltorio() {
  const m = /const WMS_CON_TOKEN = \{([\s\S]*?)\};/.exec(fs.readFileSync(path.join(WMS, 'Global_JS.html'), 'utf8'));
  assert.ok(m, 'Global_JS.html trae la lista WMS_CON_TOKEN');
  return Array.from(m[1].replace(/\/\/[^\n]*/g, '').matchAll(/([A-Za-z_$][\w$]*)\s*:/g), (x) => x[1]);
}
const LISTA = listaDelEnvoltorio();

// ── Cómo está clasificada cada función pública (congelado el 30/11/2026: 120) ─────────────────────────────────────────

// Las de antes de entrar: no pueden pedir sesión porque son las que la dan, la comprueban o la cierran.
const ANTES = ['doGet', 'include', 'verificarCredenciales', 'accesoVerificarSesion', 'accesoCerrarSesion', 'accesoSolicitarCodigo', 'accesoRestablecerClave'];
// Las que busca un disparador por su nombre (bloque D: guardia _esDisparoReal_).
const DISPARADORES = ['exportarInstantaneaADrive', 'mandoCargarPublicacion', 'triggerRefreshDashboardBI', 'triggerRefreshDashboardCache', 'triggerReporteCalidadMensual',
  'triggerReporteCalidadSemanal', 'triggerReporteMatutino', 'triggerReporteSeguimientoMensual', 'triggerReporteSeguimientoSemanal', 'triggerReporteSemanalConteos',
  'triggerReporteVespertino', 'triggerVerificarVencimientoConteos', 'turnosPublicarProveedores', 'turnosRecoger'];
// Las del menú del libro (bloque D: guardia _esMenuDelLibro_). Cuatro son solo del clon (la cuarta, autopruebaMenu, desde el
// 01/12/2026). menuRelojMando: la regla de la dirección del 01/12, los relojes se instalan desde el libro.
// clonResponsablesDePrueba (02/12/2026): la función solo del clon de M2, bloque 1 (decisión de la dirección del 01/12).
const MENU = ['onOpen', 'ejecutarSetupDesdeMenu', 'menuConfigurarConexionSIC', 'mostrarVersionWms', 'wrapperSincronizacionSQL', 'prepararClon', 'anonimizarUsuarios', 'olvidarOrigenDelClon',
  'autopruebaMenu', 'menuRelojMando', 'autopruebaVencerPRB3', 'clonResponsablesDePrueba', 'autopruebaPoliticaB', 'autopruebaDuenoPRB1'];
// Las que alguien corre a mano desde el editor (bloque D). verificarConexionSIC vive en Setup_Conexion.js, que no está en git.
const A_MANO = ['iaConfigurarKey_DESDE_EDITOR', 'instalarDisparadorExportacion', 'instalarTriggers', 'probarNuevoWebService', 'quitarDisparadorExportacion', 'turnosLimpiarPruebasBorrar',
  'turnosLimpiarPruebasVer', 'turnosProbarProveedores', 'turnosProbarRecogida', 'turnosSincronizarDisparador', 'verificarConexionSIC', 'verificarConteosCierre', 'verificarExportador'];
// Las que el navegador llama y ya pedían sesión antes del bloque C: su pantalla les manda el token «a mano» (C9 las pasa a la lista).
const A_MANO_CON_TOKEN = ['getDashboardBI', 'diferenciaDecidir', 'diferenciaDetalle', 'diferenciasListar', 'diferenciasResultado', 'expedienteActualizarAccion', 'expedienteGuardarCruce',
  'expedienteQuitarCruce', 'expedienteRegistrarAccion', 'iaSugerenciasReporte', 'mandoAdmin', 'mandoPortada', 'webApp_manualEquipo', 'webApp_manualImagen', 'webApp_manualInicio',
  'webApp_manualMarcar', 'getReporteSeguro', 'turnoAtender', 'turnoCancelar', 'turnoCatalogoProductos', 'turnoCrearREC', 'turnoFoto', 'turnoOCs', 'turnoRechazarSinOC', 'turnoRegistrarManual',
  'turnoSalida', 'turnoSoltar', 'turnosCola', 'turnosOcRevocar', 'turnosOcsImprimibles', 'usuariosAdmAccion', 'usuariosAdmGuardar', 'usuariosAdmHistorial', 'usuariosAdmInicio', 'usuariosAdmPuedo'];
// Cualquiera de las maneras de mirar la sesión que tiene el servidor (todas terminan en _sesionLeer_).
const MIRA_LA_SESION = /_sesion_\(|_sesionLeer_\(|_reporteSesionViva_\(|_tokenPuedeVerMoneda_\(|_tokenPuedeVerIA_\(|_tokenAlmacenes_\(|_mandoSesion_\(|_usuQuien_\(|_manualContexto_\(|_turnosSesion_\(|_expUsuarioToken_\(/;
const ES_PUERTA = /\b_sesion_\(\s*token\b/;

test('toda función pública está clasificada: si aparece una nueva, esta prueba la nombra', () => {
  const clasificadas = [].concat(ANTES, DISPARADORES, MENU, A_MANO, A_MANO_CON_TOKEN, LISTA);
  const repetidas = clasificadas.filter((n, i) => clasificadas.indexOf(n) !== i);
  assert.deepStrictEqual(repetidas, [], 'ninguna función está en dos clases');
  const nuevas = PUBLICAS.filter((n) => clasificadas.indexOf(n) < 0);
  assert.deepStrictEqual(nuevas, [], 'función pública sin clasificar: ponle sesión (y va a la lista del envoltorio), ponle guardia, o vuélvela privada con «_» al final');
  // Lo clasificado existe (salvo la de Setup_Conexion.js, un archivo que no viaja en git).
  const sobran = clasificadas.filter((n) => PUBLICAS.indexOf(n) < 0 && !(n === 'verificarConexionSIC' && SERVIDOR.indexOf('Setup_Conexion.js') < 0));
  assert.deepStrictEqual(sobran, [], 'clasificada pero ya no existe como pública: quítala de la clase');
  assert.strictEqual(PUBLICAS.indexOf('doPost'), -1, 'no hay doPost: la única entrada es doGet');
  // 121 desde el 01/12/2026: cargarModulo, la que entrega los módulos que se cargan al abrirlos (decisión de la dirección
  // del 30/11: pide sesión y solo sirve una lista fija). Va en la lista del envoltorio, como toda puerta.
  // 123 desde el 01/12/2026 por la tarde: dos del menú del libro, las dos con su guardia (autopruebaMenu, solo del clon, y
  // menuRelojMando). El reloj de la autoprueba y todo lo demás suyo es privado.
  // 124 desde el 01/12/2026 por la noche: autopruebaVencerPRB3, solo del clon y solo desde el menú del libro (la entrada
  // que desactiva a PRB3 un minuto para ver el reingreso; decisión de la dirección).
  // 127 desde el 02/12/2026 (M2, bloque 1, con el plan aprobado por la dirección el 01/12): las dos puertas de «Quién
  // responde» (mandoTablas y mandoTablaGuardar: piden sesión, solo contestan al Admin y van en la lista del envoltorio) y
  // clonResponsablesDePrueba, solo del clon y solo desde el menú del libro.
  // 128 en la rama del buzón, desde el 02/12/2026 por la tarde (M2, bloque 2, mismo plan): mandoAccion, la puerta del buzón (pide sesión, contesta a
  // los niveles 3 a 6 y al Admin, y va en la lista del envoltorio).
  // 128 desde el 03/12/2026 (rediseño R2 a R5, con el visto bueno de la dirección del 03/12 a las 3:05 p. m.): mandoGuia,
  // las cuatro portadas con el molde de la guía. Pide sesión y va en la lista del envoltorio, como toda puerta.
  // 129 desde el 07/12/2026: las dos juntas (el buzón se juntó después del rediseño, que también sumó una).
  // 133 desde el 08/12/2026 (M2, pieza 4.5, con el «a, a, b» de quien opera): las tres puertas de «Tanda y política»
  // (mandoPoliticas, mandoArranqueGuardar y mandoPolitica: piden sesión y van en la lista del envoltorio) y
  // autopruebaPoliticaB, solo del clon y solo desde el menú del libro (registra «b» como PRB2).
  // 134 desde el 09/12/2026 (M2, pieza 4.6, con el «a, a, a, a» de quien opera): autopruebaDuenoPRB1, solo del clon y solo
  // desde el menú del libro (PRB1 dueño de Inventario del 101 por un rato, para la prueba de 5 minutos de la 153).
  // 136 desde el 09/12/2026 (M2, pieza 4.7, con las cuatro recomendadas de quien opera): conteoPersonas y conteoAsignar,
  // las dos puertas de «Asignar» en Mis tareas (piden sesión, contestan a los niveles 2 a 5 y al Admin, y van en la lista
  // del envoltorio).
  // 138 desde el 09/12/2026 (M2, pieza 4.8, «a, a, a, a»): ciclicosDelDia y crearCiclicosDelDia, la caja de los cíclicos
  // del día en «Mis tareas» (validan la sesión, el nivel y el almacén en el servidor).
  assert.ok(PUBLICAS.length <= 138, 'el número de públicas no crece: son ' + PUBLICAS.length);
});

test('la lista del envoltorio, cruzada con el servidor: toda puerta con _sesion_ está en la lista', () => {
  const puertas = PUBLICAS.filter((n) => ES_PUERTA.test(FUNCIONES[n].cuerpo));
  assert.deepStrictEqual(puertas.filter((n) => LISTA.indexOf(n) < 0), [], 'puerta del servidor que el envoltorio no conoce: el navegador la llamaría sin token');
  assert.ok(puertas.length >= 43, 'son ' + puertas.length);
  assert.deepStrictEqual(LISTA.filter((n, i) => LISTA.indexOf(n) !== i), [], 'la lista no repite nombres');
});

test('la lista del envoltorio, cruzada con el servidor: todo lo de la lista existe, recibe el token de primero y pide sesión', () => {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'],
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101', 'ADMIN', true, '', '']]);
  LISTA.forEach((n) => {
    const f = FUNCIONES[n];
    assert.ok(f && PUBLICAS.indexOf(n) >= 0, n + ' está en la lista del envoltorio pero no existe como función pública del servidor');
    assert.strictEqual(f.parametros[0], 'token', n + ': su primer dato tiene que ser el token');
    assert.ok(ES_PUERTA.test(f.cuerpo), n + ' no pide la sesión con _sesion_(token…)');
    // Y de verdad no contesta sin sesión: ni sin token, ni con uno inventado.
    assert.throws(() => gas.ctx[n](), VENCIDA, n + ' contestó sin token');
    assert.throws(() => gas.ctx[n]('00000000-0000-4000-8000-000000000000'), VENCIDA, n + ' contestó con un token inventado');
    // Lo primero que hace es pedir la sesión: antes de esa línea no hay nada que lea ni escriba.
    const antes = f.cuerpo.slice(f.cuerpo.indexOf('{') + 1, f.cuerpo.search(ES_PUERTA));
    assert.ok(!/getWmsSheet_|SpreadsheetApp|MailApp|ejecutarConsultaSQL_|UrlFetchApp|DriveApp/.test(antes), n + ' hace algo antes de pedir la sesión');
  });
  assert.deepStrictEqual(gas.correos, [], 'y en todo eso no salió ningún correo');
});

test('las 35 que todavía reciben el token «a mano» desde su pantalla: todas lo reciben y todas miran la sesión', () => {
  assert.strictEqual(A_MANO_CON_TOKEN.length, 35);
  A_MANO_CON_TOKEN.forEach((n) => {
    const f = FUNCIONES[n];
    assert.ok(f, n + ' ya no existe');
    assert.ok(f.parametros.indexOf('token') >= 0, n + ' no recibe el token');
    assert.ok(MIRA_LA_SESION.test(f.cuerpo), n + ' no mira la sesión');
    assert.strictEqual(LISTA.indexOf(n), -1, n + ' está en la lista y además recibe el token a mano: le llegaría dos veces');
  });
});

test('ninguna página llama directo (sin el envoltorio) a una función que pide sesión', () => {
  const conSesion = LISTA.concat(A_MANO_CON_TOKEN);
  PAGINAS.forEach((pagina) => {
    const texto = fs.readFileSync(path.join(WMS, pagina), 'utf8');
    conSesion.forEach((n) => assert.ok(!new RegExp('google\\.script\\.run[^;]{0,400}\\.' + n + '\\(').test(texto), pagina + ' llama directo a ' + n));
  });
});

test('disparadores, menú y lo que se corre a mano: cuántas llevan ya su guardia (el resto es el bloque D)', () => {
  const conGuardia = [].concat(DISPARADORES, MENU, A_MANO).filter((n) => FUNCIONES[n] && /_esDisparoReal_\(|_esMenuDelLibro_\(/.test(FUNCIONES[n].cuerpo));
  // Desde la tanda 1 la llevan la copia a Drive y lo del menú que toca al SIC. El bloque D se la pone a las demás: cuando
  // se haga, aquí se exige a todas.
  ['exportarInstantaneaADrive', 'wrapperSincronizacionSQL', 'menuConfigurarConexionSIC', 'autopruebaMenu', 'menuRelojMando', 'autopruebaVencerPRB3', 'clonResponsablesDePrueba', 'autopruebaPoliticaB',
    'autopruebaDuenoPRB1']
    .forEach((n) => assert.ok(conGuardia.indexOf(n) >= 0, n + ' perdió su guardia'));
});
