// gas_falso.js — Apps Script de mentira para correr el código REAL del WMS en Node.
//
// Carga los .js de WMS - CLON en un contexto vm (como Apps Script: todo global, un archivo
// tras otro) con servicios falsos: una hoja en memoria que se comporta como Sheets en lo que
// importa aquí (convierte en número un texto que lo parece, salvo que empiece con apóstrofo),
// bloqueos, caché, propiedades, Drive, correo, disparadores y UrlFetchApp. UrlFetchApp delega
// en `gas.http(metodo, url, cabeceras, cuerpo)`, que la prueba define: un servicio falso en
// memoria, o httpReal() contra el servicio Python levantado en esta PC.
'use strict';
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');

// WMS_DIR: para correr las mismas pruebas sobre otra carpeta (el paquete del original, antes de subirlo).
const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const OFFSET_MS = -4 * 3600 * 1000;      // America/Santo_Domingo, sin horario de verano

// ── Sheets ───────────────────────────────────────────────────────────────────
function celda(v) {
  if (v === undefined || v === null) return '';
  if (typeof v === 'string') {
    if (v.charAt(0) === "'") return v.slice(1);                 // texto forzado
    if (/^-?\d+(\.\d+)?$/.test(v.trim()) && v.trim() !== '') return Number(v);   // Sheets lo vuelve número
  }
  return v;
}

class Rango {
  constructor(hoja, f, c, nf, nc) { Object.assign(this, { hoja, f, c, nf: nf || 1, nc: nc || 1 }); }
  getValues() {
    // Cuánto se lee de cada hoja (para probar que una función lee solo lo necesario): llamadas y celdas.
    this.hoja.lecturas = (this.hoja.lecturas || 0) + 1;
    this.hoja.celdasLeidas = (this.hoja.celdasLeidas || 0) + this.nf * this.nc;
    const out = [];
    for (let r = 0; r < this.nf; r++) {
      const fila = this.hoja.v[this.f - 1 + r] || [];
      const x = [];
      for (let k = 0; k < this.nc; k++) { const val = fila[this.c - 1 + k]; x.push(val === undefined ? '' : val); }
      out.push(x);
    }
    return out;
  }
  getDisplayValues() { return this.getValues().map((r) => r.map((v) => (Object.prototype.toString.call(v) === '[object Date]' ? v.toISOString() : String(v)))); }
  getValue() { return this.getValues()[0][0]; }
  setValues(vals) {
    // hoja.fallarEnLaEscritura = n: la escritura número n de esta hoja (contando desde ahora) falla, como una hoja que se cae a mitad.
    if (this.hoja.fallarEnLaEscritura && --this.hoja.fallarEnLaEscritura === 0) throw new Error('falló la hoja al escribir (prueba)');
    // Como Sheets: no se puede escribir más allá de las columnas que tiene la hoja (solo si la prueba le puso un ancho: maxCols).
    if (this.hoja.maxCols && this.c - 1 + Math.max(...vals.map((f) => f.length)) > this.hoja.maxCols) {
      throw new Error('Las coordenadas del intervalo están fuera de las dimensiones de la hoja.');
    }
    vals.forEach((fila, r) => fila.forEach((v, k) => {
      const i = this.f - 1 + r;
      while (this.hoja.v.length <= i) this.hoja.v.push([]);
      this.hoja.v[i][this.c - 1 + k] = celda(v);
    }));
    this.hoja.anotarEscritura(this.f, this.c, vals.length);
    return this;
  }
  setValue(v) { return this.setValues([[v]]); }
}

class Hoja {
  constructor(nombre, filas) { this.nombre = nombre; this.v = (filas || []).map((r) => r.map(celda)); }
  getName() { return this.nombre; }
  getLastRow() { let n = this.v.length; while (n > 0 && (this.v[n - 1] || []).every((x) => x === '' || x === undefined)) n--; return n; }
  getLastColumn() { return this.v.reduce((m, r) => Math.max(m, r.length), 0); }
  getMaxColumns() { return this.maxCols || Math.max(26, this.getLastColumn()); }
  insertColumnsAfter(_pos, cuantas) { if (this.maxCols) this.maxCols += cuantas; return this; }
  // Como Sheets: una hoja nueva tiene 1,000 filas; para escribir más abajo hay que hacerle sitio (solo si la prueba le puso un alto: maxRows).
  getMaxRows() { return this.maxRows || Math.max(1000, this.v.length); }
  insertRowsAfter(_pos, cuantas) { if (this.maxRows) this.maxRows += cuantas; return this; }
  getDataRange() { return new Rango(this, 1, 1, Math.max(1, this.getLastRow()), Math.max(1, this.getLastColumn())); }
  getRange(f, c, nf, nc) { return new Rango(this, f, c, nf, nc); }
  appendRow(vals) { const fila = this.getLastRow() + 1; this.v.splice(fila - 1, 0, vals.map(celda)); this.anotarEscritura(fila, 1, 1); return this; }
  // Como Sheets: borrar una fila sube las de abajo.
  deleteRow(fila) { this.v.splice(fila - 1, 1); this.anotarEscritura(fila, 1, 1); return this; }
  // Cada escritura queda anotada en gas.escrituras con si el candado del script estaba tomado en ese momento.
  anotarEscritura(fila, columna, filas) { if (this.gas) this.gas.escrituras.push({ hoja: this.nombre, fila, columna, filas, conCandado: this.gas.candado.tomado }); }
  // Como Sheets: proteger la hoja. Google no deja quitar de los editores ni al dueño ni a quien corre el guion.
  protect() {
    const hoja = this;
    hoja.proteccion = { descripcion: '', editores: ['dueno@prueba.test', 'quien-corre@prueba.test', 'otro-editor@prueba.test'], dominio: true };
    const p = {
      setDescription(d) { hoja.proteccion.descripcion = d; return p; },
      getEditors() { return hoja.proteccion.editores.slice(); },
      removeEditors(lista) {
        if (hoja.noSePuedeProteger) throw new Error('No tienes permiso para cambiar la protección');
        hoja.proteccion.editores = hoja.proteccion.editores.filter((e) => lista.indexOf(e) < 0 || e === 'dueno@prueba.test' || e === 'quien-corre@prueba.test');
        return p;
      },
      canDomainEdit() { return hoja.proteccion.dominio; },
      setDomainEdit(b) { hoja.proteccion.dominio = !!b; return p; },
    };
    return p;
  }
  getProtections() { return this.proteccion ? [this.proteccion] : []; }           // como Sheets: las protecciones de la hoja
  clearContents() { this.v = this.v.map((r) => r.map(() => '')); return this; }   // como Sheets: borra los valores, la hoja queda
  setFrozenRows() { return this; }
  objetos() { const enc = this.v[0]; return this.v.slice(1).map((r) => Object.fromEntries(enc.map((h, i) => [h, r[i] === undefined ? '' : r[i]]))); }
}

// ── Drive ────────────────────────────────────────────────────────────────────
class Blob {
  constructor(bytes, tipo, nombre) { this.bytes = Buffer.from(bytes || []); this.tipo = tipo || 'application/octet-stream'; this.nombre = nombre || ''; }
  getBytes() { return Array.from(this.bytes); }
  getContentType() { return this.tipo; }
  getName() { return this.nombre; }
  setName(n) { this.nombre = n; return this; }
  getDataAsString() { return this.bytes.toString('utf8'); }
}
const iterador = (lista) => { let i = 0; return { hasNext: () => i < lista.length, next: () => lista[i++] }; };

function crearDrive(gas) {
  const archivos = new Map(), carpetas = new Map();
  class Archivo {
    constructor(blob, carpeta) {
      this.id = 'f-' + crypto.randomUUID(); this.blob = blob; this.carpeta = carpeta;
      this.compartido = carpeta.compartido || 'heredado'; this.papelera = false; archivos.set(this.id, this);
      this.actualizado = gas.reloj();
    }
    getLastUpdated() { return new Date(this.actualizado); }
    getId() { return this.id; }
    getName() { return this.blob.getName(); }
    setName(n) { this.blob.setName(n); return this; }
    getUrl() { return 'https://drive.google.com/file/d/' + this.id + '/view'; }
    getBlob() { return new Blob(this.blob.bytes, this.blob.tipo, this.blob.nombre); }
    setSharing(acceso) { this.compartido = acceso; return this; }
    setContent(s) { this.blob = new Blob(Buffer.from(String(s), 'utf8'), this.blob.tipo, this.blob.nombre); this.actualizado = gas.reloj(); return this; }
    // Como Drive: solo el dueño tira un archivo a la papelera. `ajeno` es un archivo de otra cuenta (el pedido de la PC).
    setTrashed(b) { if (b && this.ajeno) throw new Error('Access denied: DriveApp.'); this.papelera = !!b; return this; }
    isTrashed() { return this.papelera; }
  }
  class Carpeta {
    constructor(nombre, padre) { this.id = 'd-' + crypto.randomUUID(); this.nombre = nombre; this.padre = padre; carpetas.set(this.id, this); }
    getId() { return this.id; }
    getName() { return this.nombre; }
    createFile(a, contenido, tipo) {
      const blob = (a instanceof Blob) ? a : new Blob(Buffer.from(String(contenido || ''), 'utf8'), tipo, a);
      return new Archivo(blob, this);
    }
    createFolder(n) { return new Carpeta(n, this); }
    archivos() { return [...archivos.values()].filter((f) => f.carpeta === this && !f.papelera); }
    getFiles() { return iterador(this.archivos()); }
    getFilesByName(n) { return iterador(this.archivos().filter((f) => f.getName() === n)); }
    getFoldersByName(n) { return iterador([...carpetas.values()].filter((c) => c.padre === this && c.nombre === n)); }
  }
  return {
    archivos, carpetas, Carpeta, Archivo,
    servicio: {
      Access: { PRIVATE: 'PRIVATE', ANYONE_WITH_LINK: 'ANYONE_WITH_LINK', DOMAIN_WITH_LINK: 'DOMAIN_WITH_LINK' },
      Permission: { NONE: 'NONE', VIEW: 'VIEW', EDIT: 'EDIT' },
      getFolderById(id) { const c = carpetas.get(id); if (!c) throw new Error('No existe la carpeta ' + id); return c; },
      getFileById(id) { const f = archivos.get(id); if (!f) throw new Error('No existe el archivo ' + id); return f; },
    },
  };
}

// ── Utilities.formatDate con patrones Java (lo que usa el WMS) ───────────────
function formatDate(fecha, _tz, patron) {
  const d = new Date(fecha.getTime() + OFFSET_MS);
  const p2 = (n) => String(n).padStart(2, '0');
  const t = {
    yyyy: String(d.getUTCFullYear()), MM: p2(d.getUTCMonth() + 1), dd: p2(d.getUTCDate()), HH: p2(d.getUTCHours()),
    mm: p2(d.getUTCMinutes()), ss: p2(d.getUTCSeconds()), SSS: String(d.getUTCMilliseconds()).padStart(3, '0'),
    u: String(d.getUTCDay() === 0 ? 7 : d.getUTCDay()),
  };
  return patron.replace(/yyyy|SSS|MM|dd|HH|mm|ss|u/g, (k) => t[k]);
}

// ── HTTP real, síncrono (como UrlFetchApp), contra el servicio Python ────────
const PEDIDO_SINCRONO = `
let datos = '';
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', async () => {
  const p = JSON.parse(datos);
  const r = await fetch(p.url, { method: p.metodo.toUpperCase(), headers: p.cabeceras, body: p.cuerpo || undefined, redirect: 'manual' });
  const b = Buffer.from(await r.arrayBuffer());
  process.stdout.write(JSON.stringify({ status: r.status, tipo: r.headers.get('content-type') || '', cuerpo: b.toString('base64') }));
});`;
function httpReal(metodo, url, cabeceras, cuerpo) {
  const salida = execFileSync(process.execPath, ['-e', PEDIDO_SINCRONO], { input: JSON.stringify({ metodo, url, cabeceras, cuerpo }) });
  const r = JSON.parse(salida.toString());
  return { status: r.status, tipo: r.tipo, cuerpo: Buffer.from(r.cuerpo, 'base64') };
}

// ── El entorno ──────────────────────────────────────────────────────────────
function crearGas(opciones) {
  opciones = opciones || {};
  const gas = { hojas: new Map(), props: new Map(), cache: new Map(), correos: [], disparadores: [], http: null, llamadasHttp: [], sql: null, log: [] };
  // La caché vence como en Apps Script cuando se guarda con segundos. `gas.reloj` es la hora que mira (la prueba puede adelantarla).
  gas.cacheVence = new Map();
  gas.reloj = () => Date.now();
  gas.cuotaCorreo = 100;
  gas.html = [];
  const cacheViva = (k) => {
    const vence = gas.cacheVence.get(k);
    if (vence !== undefined && vence <= gas.reloj()) { gas.cache.delete(k); gas.cacheVence.delete(k); }
    return gas.cache.has(k);
  };
  const drive = crearDrive(gas);
  gas.drive = drive;
  const libro = {
    getId: () => opciones.libroId || 'libro-de-prueba',
    getName: () => 'Libro de prueba',
    getSheetByName: (n) => gas.hojas.get(n) || null,
    insertSheet: (n) => { const h = new Hoja(n, []); h.gas = gas; gas.hojas.set(n, h); return h; },
    getSheets: () => [...gas.hojas.values()],
  };
  gas.hoja = (nombre, filas) => { const h = new Hoja(nombre, filas); h.gas = gas; gas.hojas.set(nombre, h); return h; };
  // El candado del script, uno para todo. gas.candado.ocupado = true: lo tiene «otra persona» y no se suelta (tryLock
  // devuelve false; waitLock falla). historia: tomar, asentar (flush), soltar, ocupado, en el orden en que pasaron.
  // gas.escrituras: cada escritura en una hoja, con si el candado estaba tomado.
  gas.candado = { tomado: false, ocupado: false, historia: [] };
  gas.escrituras = [];
  // gas.candado.alTomar: lo que «otra persona» alcanzó a hacer mientras esta llamada esperaba el candado (corre una vez, al tomarlo).
  const tomar = () => {
    gas.candado.tomado = true; gas.candado.historia.push('tomar');
    const antes = gas.candado.alTomar; gas.candado.alTomar = null;
    if (typeof antes === 'function') { gas.candado.tomado = false; antes(); gas.candado.tomado = true; }
    return true;
  };
  const candado = () => ({
    tryLock: () => { if (gas.candado.ocupado) { gas.candado.historia.push('ocupado'); return false; } return tomar(); },
    waitLock: () => { if (gas.candado.ocupado) { gas.candado.historia.push('ocupado'); throw new Error('No se pudo tomar el candado a tiempo'); } return tomar(); },
    releaseLock: () => { gas.candado.tomado = false; gas.candado.historia.push('soltar'); },
    hasLock: () => gas.candado.tomado,
  });

  const contexto = {
    console, Logger: { log: (...a) => gas.log.push(a.join(' ')) },
    SpreadsheetApp: { getActiveSpreadsheet: () => libro, flush: () => { gas.candado.historia.push('asentar'); }, ProtectionType: { SHEET: 'SHEET', RANGE: 'RANGE' } },
    LockService: { getScriptLock: candado, getDocumentLock: candado, getUserLock: candado },
    CacheService: { getScriptCache: () => ({
      get: (k) => (cacheViva(k) ? gas.cache.get(k) : null),
      // Como el de verdad: varias llaves en una sola llamada; devuelve un objeto solo con las que encontró.
      getAll: (llaves) => { const o = {}; (llaves || []).forEach((k) => { if (cacheViva(k)) o[k] = gas.cache.get(k); }); return o; },
      put: (k, v, segundos) => {
        if (segundos > 21600) throw new Error('CacheService: lo más que guarda son 21600 segundos');
        if (Buffer.byteLength(String(v), 'utf8') > 100000) throw new Error('Argument too large: value');   // como el de verdad: 100 KB por valor
        gas.cache.set(k, String(v));
        if (segundos) gas.cacheVence.set(k, gas.reloj() + segundos * 1000); else gas.cacheVence.delete(k);
      },
      // Como el de verdad: varias llaves de una vez, todas con los mismos segundos.
      putAll: (o, segundos) => { Object.keys(o || {}).forEach((k) => { gas.cache.set(k, String(o[k])); if (segundos) gas.cacheVence.set(k, gas.reloj() + segundos * 1000); else gas.cacheVence.delete(k); }); },
      remove: (k) => { gas.cache.delete(k); gas.cacheVence.delete(k); } }) },
    PropertiesService: { getScriptProperties: () => ({
      getProperty: (k) => (gas.props.has(k) ? gas.props.get(k) : null), setProperty: (k, v) => gas.props.set(k, String(v)),
      deleteProperty: (k) => gas.props.delete(k), getProperties: () => Object.fromEntries(gas.props) }) },
    Session: { getScriptTimeZone: () => 'America/Santo_Domingo', getActiveUser: () => ({ getEmail: () => '' }) },
    Utilities: {
      getUuid: () => crypto.randomUUID(),
      formatDate,
      base64Encode: (b) => Buffer.from(Array.isArray(b) ? b.map((x) => x & 255) : b).toString('base64'),
      base64Decode: (s) => Array.from(Buffer.from(s, 'base64')),
      newBlob: (d, t, n) => new Blob(typeof d === 'string' ? Buffer.from(d) : Buffer.from((d || []).map((x) => x & 255)), t, n),
      DigestAlgorithm: { SHA_256: 'sha256' },
      computeDigest: (alg, bytes) => Array.from(crypto.createHash(alg).update(Buffer.from(bytes.map((x) => x & 255))).digest()).map((x) => (x > 127 ? x - 256 : x)),
      // Como en Apps Script: valor y llave en texto o en bytes; devuelve bytes con signo.
      computeHmacSha256Signature: (valor, llave) => {
        const b = (x) => (typeof x === 'string' ? Buffer.from(x, 'utf8') : Buffer.from(Array.from(x).map((n) => n & 255)));
        return Array.from(crypto.createHmac('sha256', b(llave)).update(b(valor)).digest()).map((x) => (x > 127 ? x - 256 : x));
      },
      sleep: () => {},
    },
    UrlFetchApp: {
      fetch: (url, op) => {
        op = op || {};
        gas.llamadasHttp.push({ metodo: (op.method || 'get').toLowerCase(), url });
        if (!gas.http) throw new Error('UrlFetchApp sin servicio en la prueba');
        // Como UrlFetchApp: la opción contentType viaja como cabecera Content-Type.
        const cabeceras = Object.assign({}, op.headers || {}, op.contentType ? { 'Content-Type': op.contentType } : {});
        const r = gas.http((op.method || 'get').toLowerCase(), url, cabeceras, op.payload || null);
        return { getResponseCode: () => r.status, getContentText: () => r.cuerpo.toString('utf8'), getBlob: () => new Blob(r.cuerpo, r.tipo) };
      },
    },
    DriveApp: drive.servicio,
    // Como en Apps Script: entrega el .html del proyecto tal cual (y falla si no existe). `gas.html` anota cuáles se pidieron.
    HtmlService: { createHtmlOutputFromFile: (nombre) => {
      const archivo = path.join(opciones.origen || WMS, String(nombre) + '.html');
      if (!/^[A-Za-z0-9_]+$/.test(String(nombre)) || !fs.existsSync(archivo)) throw new Error('No se encontró ningún archivo HTML llamado ' + nombre + '.');
      gas.html.push(String(nombre));
      const texto = fs.readFileSync(archivo, 'utf8');
      return { getContent: () => texto };
    } },
    // Como el de verdad: un correo sin destinatario no sale, da error («Failed to send email: no recipient»).
    MailApp: { sendEmail: (o) => { if (o && typeof o === 'object' && !String(o.to == null ? '' : o.to).trim()) throw new Error('Failed to send email: no recipient'); return gas.correos.push(o); },
               getRemainingDailyQuota: () => gas.cuotaCorreo },
    ScriptApp: {
      // gas.sinPermisoDeDisparadores = true: un proyecto que declara sus permisos a mano y no trae el de disparadores (el WMS
      // original). AuthMode: valores de Apps Script, objetos que se escriben con su nombre; un navegador no puede mandar uno.
      AuthMode: { FULL: Object.freeze({ toString: () => 'FULL' }), LIMITED: Object.freeze({ toString: () => 'LIMITED' }), NONE: Object.freeze({ toString: () => 'NONE' }) },
      getProjectTriggers: () => { sinPermiso('getProjectTriggers'); return gas.disparadores.slice(); },
      newTrigger: (fn) => ({ timeBased: () => ({ everyMinutes: (n) => ({ create: () => { sinPermiso('newTrigger'); const uid = 'trg-' + crypto.randomUUID(); const t = { fn, n, uid, getHandlerFunction: () => fn, getUniqueId: () => uid }; gas.disparadores.push(t); return t; } }),
                                                atHour: () => ({ everyDays: () => ({ create: () => {} }) }) }) }),
      deleteTrigger: (t) => { sinPermiso('deleteTrigger'); gas.disparadores = gas.disparadores.filter((x) => x !== t); },
    },
  };
  function sinPermiso(que) {
    if (gas.sinPermisoDeDisparadores) throw new Error('You do not have permission to call ScriptApp.' + que + '. Required permissions: https://www.googleapis.com/auth/script.scriptapp');
  }
  vm.createContext(contexto);
  // Auditoria.js (el candado y WMS_Auditoria, bloque E de la Fase 0) existe desde el 30/11/2026: una carpeta anterior no lo trae.
  const archivos = opciones.archivos || ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Inventario.js', 'Controller_Notificaciones.js',
    'Controller_Recepcion.js', 'Controller_Logistica.js', 'Turnos_Logica.js', 'Controller_Turnos.js', 'Controller_Diferencias.js']
    .filter((a) => a !== 'Auditoria.js' || fs.existsSync(path.join(WMS, a)));
  // Un nombre suelto se lee de la carpeta del WMS; una ruta completa, de donde diga (dos copias del WMS en un proceso).
  for (const a of archivos) vm.runInContext(fs.readFileSync(path.resolve(WMS, a), 'utf8'), contexto, { filename: path.basename(a) });
  // El SIC: la prueba responde por el texto de la consulta.
  vm.runInContext('ejecutarConsultaSQL_ = function (sql, url) { return __sql(sql, url); };', Object.assign(contexto, {
    __sql: (sql, url) => { if (!gas.sql) throw new Error('consulta al SIC sin respuesta en la prueba: ' + sql.slice(0, 80)); return gas.sql(sql, url); } }));
  gas.ctx = contexto;
  gas.libro = libro;
  gas.Blob = Blob;
  gas.correr = (codigo) => vm.runInContext(codigo, contexto);
  return gas;
}

module.exports = { crearGas, httpReal, Blob, formatDate, celda };
