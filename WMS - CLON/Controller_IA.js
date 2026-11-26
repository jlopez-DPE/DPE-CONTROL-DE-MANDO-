/**
 * Controller_IA.js — Capa de Inteligencia Artificial OPCIONAL (WMS DPE Unified)
 * ════════════════════════════════════════════════════════════════════════════
 * Genera "Sugerencias IA" (análisis ejecutivo) sobre los reportes del Monitor.
 * Modelo por defecto: NVIDIA Nemotron Super 49B (capa gratuita build.nvidia.com).
 *
 * PRINCIPIOS DE DISEÑO (mismo patrón probado en P13 Salud y P10 Límite de Crédito):
 *  1) SERVER-SIDE: la API key vive SOLO en ScriptProperties (NVIDIA_API_KEY),
 *     jamás en el cliente. Las llamadas son servidor → NVIDIA.
 *  2) GATE POR ROL: solo usuarios con permiso (ADMIN/GERENCIA/FINANZAS/COMPRAS,
 *     o columna VerIA) — se resuelve con el token de sesión, NO se confía del cliente.
 *  3) PRIVACIDAD POR CONSTRUCCIÓN (como Crédito):
 *       · A la IA solo viaja un DIGESTO por WHITELIST (KPIs + muestra top-N).
 *       · Los MONTOS viajan en BANDAS, nunca la cifra exacta.
 *       · Los USUARIOS viajan TOKENIZADOS (Usuario-1…); la leyenda queda local
 *         y se re-vincula en la respuesta para el usuario autorizado.
 *       · Los códigos/IDs internos se descartan (inútiles para la IA).
 *       · BARRERA `_iaVerificarPayload_`: aborta si aparece una clave prohibida
 *         (nombre, cédula, teléfono, correo, dirección, rnc) — defensa en profundidad.
 *  4) FALLBACK: si no hay key/permiso/cuota, el reporte sigue funcionando igual.
 *     La IA es una capa, no una dependencia.
 * ════════════════════════════════════════════════════════════════════════════
 */

// ─────────────────────────────────────────────────────────────────────────────
// CONFIG (constantes locales; el WMS no usa un CONFIG global)
// ─────────────────────────────────────────────────────────────────────────────
var IA_ENDPOINT      = 'https://integrate.api.nvidia.com/v1/chat/completions';
var IA_MODELO_DEF    = 'nvidia/llama-3.3-nemotron-super-49b-v1.5';
var IA_MODELOS       = [
  'nvidia/llama-3.3-nemotron-super-49b-v1.5',
  'meta/llama-3.3-70b-instruct',
  'deepseek-ai/deepseek-r1'
];
var IA_TEMPERATURA   = 0.4;
var IA_MAX_TOKENS    = 2600;      // holgado: el razonamiento consume tokens antes de la respuesta
var IA_PENS_DEF      = 'on';      // Nemotron: 'on' razona (mejor calidad) | 'off' responde directo
var IA_MAX_FILAS     = 45;        // muestra máxima de filas que viaja a la IA
var IA_DISCLAIMER    = 'Sugerencia generada por IA sobre datos AGREGADOS y ANONIMIZADOS: la IA vio fichas en lugar de productos, clases, almacenes, empresas, proveedores, usuarios y documentos, y montos en bandas; lo que ves ya está traducido. Es orientativa; validar con el criterio operativo/gerencial.';

// Claves en PropertiesService (la key NUNCA sale del servidor)
var IA_PROP_API_KEY  = 'NVIDIA_API_KEY';
var IA_PROP_MODELO   = 'IA_MODELO';
var IA_PROP_ACTIVA   = 'IA_ACTIVA';       // 'SI' | 'NO' — interruptor global
var IA_PROP_PENS     = 'IA_PENSAMIENTO';  // 'on' | 'off'

function _iaProps_()       { return PropertiesService.getScriptProperties(); }
function _iaApiKey_()      { return (_iaProps_().getProperty(IA_PROP_API_KEY) || '').trim(); }
function _iaConfigurada_() { return !!_iaApiKey_(); }
function _iaModelo_()      { return _iaProps_().getProperty(IA_PROP_MODELO) || IA_MODELO_DEF; }
function _iaActiva_()      { return _iaConfigurada_() && _iaProps_().getProperty(IA_PROP_ACTIVA) !== 'NO'; }
function _iaPensamiento_() { return _iaProps_().getProperty(IA_PROP_PENS) || IA_PENS_DEF; }

/**
 * Helper de configuración — ejecutar UNA VEZ desde el editor de Apps Script
 * (Ejecutar → iaConfigurarKey_DESDE_EDITOR) o pegar el valor en
 * Configuración del proyecto → Propiedades del script → NVIDIA_API_KEY.
 * NO se expone al cliente: la key jamás viaja por la red del navegador.
 */
function iaConfigurarKey_DESDE_EDITOR() {
  var KEY = 'PEGA_AQUI_TU_NVIDIA_API_KEY';   // ← reemplazar, ejecutar, y BORRAR el valor
  if (!KEY || KEY.indexOf('PEGA_AQUI') === 0) {
    Logger.log('⚠️  Edita la constante KEY con tu API key de NVIDIA antes de ejecutar.');
    return;
  }
  _iaProps_().setProperty(IA_PROP_API_KEY, String(KEY).trim());
  Logger.log('✅ NVIDIA_API_KEY guardada en ScriptProperties. Borra el valor del código por seguridad.');
}

// ─────────────────────────────────────────────────────────────────────────────
// PRIVACIDAD — bandas de monto, tokenización y barrera anti-fugas
// ─────────────────────────────────────────────────────────────────────────────

/** Convierte un monto RD$ a su BANDA (nunca viaja la cifra exacta hacia la IA). */
function _iaBandaMonto_(valor) {
  var v = parseFloat(valor);
  if (isNaN(v)) return 'sin dato';
  var signo = v < 0 ? 'pérdida ' : '';
  var a = Math.abs(v);
  var etiqueta;
  if (a === 0)               etiqueta = 'RD$0';
  else if (a < 10000)        etiqueta = 'menos de RD$10 mil';
  else if (a < 25000)        etiqueta = 'RD$10-25 mil';
  else if (a < 50000)        etiqueta = 'RD$25-50 mil';
  else if (a < 100000)       etiqueta = 'RD$50-100 mil';
  else if (a < 250000)       etiqueta = 'RD$100-250 mil';
  else if (a < 500000)       etiqueta = 'RD$250-500 mil';
  else if (a < 1000000)      etiqueta = 'RD$500 mil-1 millón';
  else if (a < 2000000)      etiqueta = 'RD$1-2 millones';
  else if (a < 5000000)      etiqueta = 'RD$2-5 millones';
  else                       etiqueta = 'más de RD$5 millones';
  return signo + etiqueta;
}

// Clasificadores de columnas (sobre la clave SIN el prefijo numérico)
function _iaEsMoneyKey_(k) { return /IMPACTO|COSTO|PRECIO|SUBTOTAL|VALOR|EXPOSI|PERDIDA|BRUTA|NET[AO]?_?RD|RIESGO|MONTO|INVERSION|DEBITO|CREDITO|RD\$|AJ_ERP|_RD($|_)/i.test(k); }
function _iaEsIdKey_(k)    { return /^(COD|CODIGO|ID|DOC|DOCUMENTO|REFERENCIA|REF|SERIE|NCF|ENTRY|ENTRY_IDS|MOV|MOVID|FACTURA|PLACA|ARTICULO)$/i.test(k) || /_IDS?$/i.test(k); }
function _iaEsUserKey_(k)  { return /USUARIO|USER|OWNER|VENDEDOR|CAJERO|EMPLEAD|RESPONSABLE|REGISTRA/i.test(k); }

/** Claves que JAMÁS pueden viajar a la IA (defensa en profundidad). */
var _IA_PROHIBIDAS = ['nombrecliente','cliente','cedula','rnc','telefono','celular','correo','email','direccion','contacto'];

/**
 * BARRERA: aborta si el digesto contiene una clave prohibida (recursivo).
 * El digesto se construye por whitelist, así que esto es la SEGUNDA barrera.
 */
function _iaVerificarPayload_(obj, ruta) {
  ruta = ruta || 'raíz';
  if (obj && typeof obj === 'object' && !Array.isArray(obj)) {
    for (var k in obj) {
      if (!Object.prototype.hasOwnProperty.call(obj, k)) continue;
      var kl = String(k).toLowerCase().replace(/[_\s]/g, '');
      for (var i = 0; i < _IA_PROHIBIDAS.length; i++) {
        if (kl.indexOf(_IA_PROHIBIDAS[i]) >= 0) {
          throw new Error("Barrera IA: clave prohibida '" + k + "' en " + ruta);
        }
      }
      _iaVerificarPayload_(obj[k], ruta + '.' + k);
    }
  } else if (Array.isArray(obj)) {
    for (var j = 0; j < obj.length; j++) _iaVerificarPayload_(obj[j], ruta + '[' + j + ']');
  }
}

/**
 * Construye el DIGESTO ANÓNIMO de un reporte (whitelist por construcción).
 * Devuelve { digesto, leyenda } — leyenda = { 'Usuario-1': 'JPEREZ', ... } local.
 *  - Montos → banda.  - Usuarios → token.  - IDs internos → descartados.
 *  - Con Controller_IA_Privacidad.gs: productos, clases, líneas, almacenes, empresas,
 *    proveedores y documentos → fichas; lo que escribió el personal → solo su lectura.
 *    Sin ese archivo, las dimensiones viajan tal cual.
 */
function _iaDigestoReporte_(tipo, titulo, kpis, data, opciones) {
  var leyenda = {};              // token → valor real (solo local)
  var userMap = {};             // valor real → token (para consistencia)
  var nextUser = 1;
  var masc = typeof _iaMascara_ === 'function'
    ? _iaMascara_({ leyenda: leyenda, conDinero: !opciones || opciones.conDinero !== false }) : null;

  function tokenUsuario(v) {
    if (masc) return masc.ficha('Usuario', v);
    var real = String(v == null ? '' : v).trim();
    if (!real) return '';
    if (!userMap[real]) { var t = 'Usuario-' + (nextUser++); userMap[real] = t; leyenda[t] = real; }
    return userMap[real];
  }

  var filas = Array.isArray(data) ? data.slice(0, IA_MAX_FILAS) : [];
  if (masc) { masc.registrar(filas); masc.registrar(kpis || {}); }

  // KPIs: montos → banda; el resto tal cual (recuentos, %, etc.). 🔒 = restringido.
  var indicadores = {};
  if (kpis && typeof kpis === 'object') {
    Object.keys(kpis).forEach(function(k) {
      var v = kpis[k];
      var nombre = masc ? masc.clave(k) : k;
      if (v === '🔒' || v === null || v === undefined) { indicadores[nombre] = 'restringido'; return; }
      if (_iaEsMoneyKey_(k) && !isNaN(parseFloat(v))) { if (!masc || !opciones || opciones.conDinero !== false) indicadores[nombre] = _iaBandaMonto_(v); return; }
      indicadores[nombre] = masc ? masc.escalar(v) : v;
    });
  }

  // Muestra de filas: whitelist por clasificación de columnas.
  var muestra = [];
  filas.forEach(function(row) {
    if (!row || typeof row !== 'object') return;
    var limpia = {};
    Object.keys(row).forEach(function(rawKey) {
      var key = String(rawKey).replace(/^\d+_/, '');   // quita prefijo numérico de orden
      var val = row[rawKey];
      if (_iaEsIdKey_(key)) return;                       // descartar IDs internos
      if (_iaEsUserKey_(key)) { var t = tokenUsuario(val); if (t) limpia[masc ? masc.clave(key) : key] = t; return; }
      if (masc) { var p = masc.par(key, val); if (p) limpia[p[0]] = p[1]; return; }
      if (_iaEsMoneyKey_(key) && !isNaN(parseFloat(val))) { limpia[key] = _iaBandaMonto_(val); return; }
      limpia[key] = val;                                 // dimensión/medida no identificable
    });
    if (Object.keys(limpia).length) muestra.push(limpia);
  });

  var digesto = {
    reporte: masc ? masc.texto(String(titulo || tipo || 'Reporte')) : String(titulo || tipo || 'Reporte'),
    tipo: String(tipo || ''),
    filas_totales: Array.isArray(data) ? data.length : 0,
    filas_en_muestra: muestra.length,
    indicadores: indicadores,
    muestra: muestra
  };
  _iaVerificarPayload_(digesto);    // barrera: aborta si algo identificable se filtró
  return { digesto: digesto, leyenda: leyenda };
}

/**
 * Re-vincula fichas (Usuario-N, Doc-N, Proveedor-N…) al valor real en la respuesta, para el
 * usuario autorizado. Un solo pase y con el número completo: reemplazar ficha por ficha
 * convertía «Usuario-10» en el usuario 1 seguido de un 0. Tolera el guion que algunos
 * modelos escriben como no separable (‑) o raya (–), el espacio y el acento que la ficha no
 * lleva («Almacén-1», «Línea-2»).
 */
function _iaReVincular_(texto, leyenda) {
  var out = String(texto || '');
  if (!leyenda) return out;
  var porClave = {};
  Object.keys(leyenda).forEach(function(tok) { porClave[tok.toUpperCase()] = leyenda[tok]; });
  return out.replace(/(^|[^A-Za-zÁÉÍÓÚáéíóúÑñ])([A-Za-zÁÉÍÓÚáéíóúÑñ]+)(?:[\-‐‑–]| )(\d+)(?!\d)/g, function(m, previo, tipo, n) {
    var llave = (tipo.normalize('NFD').replace(/[̀-ͯ]/g, '') + '-' + n).toUpperCase();
    var real = porClave[llave];
    return real === undefined ? m : previo + real;
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// LLAMADA AL MODELO (servidor → NVIDIA), con limpieza de razonamiento y 1 reintento
// ─────────────────────────────────────────────────────────────────────────────

/** Texto útil del mensaje Nemotron, tolerando bloques <think>…</think> y reasoning_content. */
function _iaExtraerTexto_(msg) {
  var crudo = String((msg && msg.content) || '');
  var t = crudo.replace(/<think>[\s\S]*?<\/think>/gi, '').trim();
  if (t) return t;
  var idx = crudo.lastIndexOf('</think>');
  if (idx !== -1) { t = crudo.substring(idx + 8).replace(/<\/?think>/gi, '').trim(); if (t) return t; }
  t = String((msg && msg.reasoning_content) || '').replace(/<\/?think>/gi, '').trim();
  if (t) return t;
  return crudo.replace(/<\/?think>/gi, '').trim();
}

function _iaLlamar_(system, userMsg, pensamientoOverride, maxTokensOverride) {
  var key = _iaApiKey_();
  if (!key) return { ok: false, error: 'IA no configurada (falta NVIDIA_API_KEY).' };
  var payload = {
    model: _iaModelo_(),
    messages: [
      { role: 'system', content: 'detailed thinking ' + (pensamientoOverride || _iaPensamiento_()) },
      { role: 'system', content: system },
      { role: 'user',   content: userMsg }
    ],
    temperature: IA_TEMPERATURA,
    max_tokens: maxTokensOverride || IA_MAX_TOKENS,
    stream: false
  };
  var espera = 1500;
  var ultimo = '';
  for (var intento = 1; intento <= 2; intento++) {
    try {
      var resp = UrlFetchApp.fetch(IA_ENDPOINT, {
        method: 'post',
        contentType: 'application/json',
        headers: { 'Authorization': 'Bearer ' + key },
        payload: JSON.stringify(payload),
        muteHttpExceptions: true
      });
      var code = resp.getResponseCode();
      if (code === 401 || code === 403) return { ok: false, error: 'API key de NVIDIA inválida o sin acceso.' };
      if (code === 429 || code >= 500) { ultimo = 'HTTP ' + code; if (intento < 2) { Utilities.sleep(espera); continue; } return { ok: false, error: 'Servicio de IA saturado (' + ultimo + '). Intenta en un minuto.' }; }
      if (code < 200 || code >= 300) return { ok: false, error: 'Servicio de IA no disponible (HTTP ' + code + ').' };
      var json = JSON.parse(resp.getContentText());
      var msg = (json && json.choices && json.choices[0] && json.choices[0].message) ? json.choices[0].message : {};
      var texto = _iaExtraerTexto_(msg);
      if (!texto) return { ok: false, error: 'La IA no devolvió respuesta (intenta de nuevo).' };
      return { ok: true, texto: texto };
    } catch (e) {
      ultimo = String(e);
      if (intento < 2) { Utilities.sleep(espera); continue; }
      return { ok: false, error: 'No se pudo contactar la IA: ' + ultimo };
    }
  }
  return { ok: false, error: 'No se pudo contactar la IA (' + ultimo + ').' };
}

// ─────────────────────────────────────────────────────────────────────────────
// API PÚBLICA (llamada desde el cliente con el token de sesión)
// ─────────────────────────────────────────────────────────────────────────────

/** Estado de la IA para la UI (no expone la key). Gatea por permiso de IA del token. */
function iaEstadoWMS_(token) {
  return JSON.parse(JSON.stringify({
    success: true,
    configurada: _iaConfigurada_(),
    activa: _iaActiva_(),
    modelo: _iaModelo_(),
    puedeUsar: _tokenPuedeVerIA_(token),                 // permiso por rol (server-side)
    disponible: _iaActiva_() && _tokenPuedeVerIA_(token)
  }));
}

/**
 * FUNCIÓN PRINCIPAL — Sugerencias IA sobre el reporte actual.
 * @param {string} token   token de sesión (currentUser.token)
 * @param {string} tipo    tipo de reporte (currentReportType)
 * @param {string} titulo  título legible (currentReportTitle)
 * @param {Object} kpis    KPIs del reporte (currentReportKPIs)
 * @param {Array}  data    filas del reporte (currentReportData)
 * @param {Object} extra   resultado completo cuando el reporte no vive en filas (Expediente)
 * @return {Object} { success, texto, modelo, disclaimer } | { success:false, error }
 */
function iaSugerenciasReporte(token, tipo, titulo, kpis, data, extra) {
  try {
    // 1) GATE por rol (server-side, no se confía del cliente)
    if (!_tokenPuedeVerIA_(token)) {
      return JSON.parse(JSON.stringify({ success: false, error: 'No tienes permiso para usar Sugerencias IA.' }));
    }
    // 1b) La Auditoría de documentos no sale: trae nombres de clientes y de proveedores, productos y textos de los
    //     documentos en columnas que el digesto genérico no reconoce como tales y dejaría pasar. Hasta que tenga su
    //     propio digesto (solo cuentas), se queda en el WMS.
    if (tipo === 'audit_docs') {
      return JSON.parse(JSON.stringify({ success: false, error: 'Este reporte no se analiza con IA: lleva nombres de clientes y de proveedores y textos de los documentos, y esos no salen del WMS.' }));
    }
    // 2) Disponibilidad. El Expediente no trae filas: su contenido llega en `extra`.
    if (!_iaConfigurada_()) return JSON.parse(JSON.stringify({ success: false, error: 'La IA no está configurada. Un administrador debe añadir la API key de NVIDIA (NVIDIA_API_KEY) en Configuración del proyecto.' }));
    if (!_iaActiva_())      return JSON.parse(JSON.stringify({ success: false, error: 'La IA está desactivada (IA_ACTIVA = NO).' }));
    var hayDatos = (data && data.length) || (tipo === 'expediente' && extra && extra.ficha);
    if (!hayDatos) return JSON.parse(JSON.stringify({ success: false, error: 'Genera primero un reporte con datos.' }));

    // 3) DIGESTO anónimo. Cartera, Expediente y Auditoría de Recepciones arman el suyo, ya
    //    maquillado y con su propio prompt (Controller_IA_Privacidad.gs); el resto va por el
    //    genérico (whitelist + bandas + fichas). Sin permiso de moneda, los montos no viajan.
    var propio = typeof _iaDigestoPropio_ === 'function'
      ? _iaDigestoPropio_(tipo, kpis, data || [], extra, { conDinero: _tokenPuedeVerMoneda_(token) }) : null;
    var dg = propio || _iaDigestoReporte_(tipo, titulo, kpis, data, { conDinero: _tokenPuedeVerMoneda_(token) });
    // 3b) Segunda barrera, sobre VALORES: si queda un enlace, un NCF, un documento, un monto
    //     exacto, un almacén, la empresa o un producto, clase o proveedor de la leyenda, no sale.
    if (typeof _iaVerificarValores_ === 'function') _iaVerificarValores_(dg.digesto, dg.leyenda);

    // 4) Prompt ejecutivo
    var system = 'Eres un analista de operaciones de almacén e inventario para una distribuidora. Recibes un DIGESTO ' +
      'ANÓNIMO de un reporte: productos, clases, líneas, almacenes, empresas, proveedores, usuarios y documentos van como ' +
      'fichas (Producto-1, Clase-2, Linea-3, Almacen-4, Empresa-5, Proveedor-6, Usuario-7, Doc-8) y los montos en BANDAS. ' +
      'Usa las fichas tal cual, sin adivinar qué hay detrás; el sistema las traduce para el usuario. Escribe en español, ' +
      'tono ejecutivo, claro y accionable. No inventes cifras exactas: razona sobre las bandas y patrones del digesto. ' +
      'No pidas más datos.';
    var user = 'DIGESTO DEL REPORTE (JSON):\n' + JSON.stringify(dg.digesto) +
      '\n\nEntrega un análisis breve en viñetas Markdown con estas secciones:\n' +
      '1) 🔎 Hallazgos clave (2-4 puntos: concentraciones, anomalías, riesgos).\n' +
      '2) ⚠️ Señales de auditoría / control interno a vigilar.\n' +
      '3) ✅ Acciones recomendadas (2-4, priorizadas y concretas).\n' +
      'Máximo ~14 líneas. Si un producto, un almacén, un usuario o un documento concentra el problema, nómbralo por su ficha tal cual.';
    if (propio) { system = propio.system; user = propio.user; }

    // 5) Llamada
    var res = _iaLlamar_(system, user);
    if (!res.ok) return JSON.parse(JSON.stringify({ success: false, error: res.error }));

    // 6) Re-vincular tokens al valor real (el usuario autorizado sí puede verlos)
    var texto = _iaReVincular_(res.texto, dg.leyenda);

    return JSON.parse(JSON.stringify({
      success: true,
      texto: texto,
      modelo: _iaModelo_(),
      disclaimer: IA_DISCLAIMER
    }));
  } catch (e) {
    return JSON.parse(JSON.stringify({ success: false, error: 'Error IA: ' + (e && e.message ? e.message : e) }));
  }
}
