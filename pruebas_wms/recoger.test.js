// Recogida de turnos (Controller_Turnos.js → turnosRecoger) con el código REAL del WMS.
// Contra un servicio falso (con fallas inyectadas) y contra el servicio Python real en esta PC.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');
const net = require('node:net');
const { spawn } = require('node:child_process');
const { crearGas, httpReal } = require('./gas_falso');
const { armarLibro } = require('./libro_base');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));
// Los turnos de mentira nacen hoy: el WMS solo sincroniza los de hoy y ayer, y una fecha fija caduca a los dos días.
const HOY = require('./gas_falso').formatDate(new Date(), '', 'yyyy-MM-dd');

const CLAVE = 'clave-de-prueba';
const jpg = (n) => Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), Buffer.alloc(200, n)]);
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');

function servicioFalso() {
  const s = { turnos: [], fotos: new Map(), confirmados: new Map(), pendientesConfirmados: new Map(), fallarFoto: new Set(), fallarConfirmar: 0, corromper: new Set() };
  let n = 0;
  // nFotos: cuántas fotos trae el turno (1 por omisión); tamFoto: bytes de relleno de cada una.
  s.agregar = (cambios, nFotos, tamFoto) => {
    n++;
    const id = crypto.randomUUID(), fotos = [];
    for (let k = 1; k <= (nFotos || 1); k++) {
      const fid = crypto.randomUUID();
      const bytes = tamFoto ? Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), Buffer.alloc(tamFoto, (n + k) % 256)]) : jpg((n * 31 + k) % 256);
      s.fotos.set(fid, bytes);
      fotos.push({ id: fid, tipo: 'image/jpeg', bytes: bytes.length, sha256: sha(bytes) });
    }
    const t = Object.assign({ id, puerta: '101', almacen: '101', numero: n, fecha: HOY,
      llegada: HOY + 'T08:' + String(n).padStart(2, '0') + ':00-04:00', chofer: 'Chofer ' + n, placa: 'L42188' + n,
      placa_motivo: '', placa_motivo_texto: '', factura: 'F-' + String(n).padStart(5, '0'),
      fotos, estado: 'nuevo' }, cambios || {});
    s.turnos.push(t);
    return t;
  };
  const resp = (status, obj, tipo) => ({ status, tipo: tipo || 'application/json', cuerpo: Buffer.isBuffer(obj) ? obj : Buffer.from(JSON.stringify(obj)) });
  // Corte 1.1: lo que el servicio recibe y entrega además de los turnos.
  s.cambios = []; s.sincronizaciones = []; s.eventos = []; s.proveedores = new Map(); s.avisos = []; s.fallarSincronizar = 0;
  // Corte 2: las copias del servicio (rec.crear, turno.estado…), su acuse, las fotos de las REC y el modo de atención por almacén.
  s.copias = []; s.copiasAplicadas = new Set(); s.recFotos = new Map(); s.atencion = null;
  s.http = (metodo, url, cab, cuerpo) => {
    if (cab['X-Turnos-Clave'] !== CLAVE) return resp(401, { error: { codigo: 'clave_invalida', mensaje: 'Clave ausente o inválida.' } });
    const u = new URL(url), p = u.pathname.split('/').filter(Boolean);       // api v1 turnos <id> fotos <fid>
    if (metodo === 'get' && p.length === 3) {
      return resp(200, { turnos: s.turnos.filter((t) => !s.confirmados.has(t.id)).slice(0, Number(u.searchParams.get('limite') || 20)), hay_mas: false });
    }
    if (metodo === 'post' && p[2] === 'sincronizar') {
      if (s.fallarSincronizar > 0) { s.fallarSincronizar--; return resp(500, { error: { codigo: 'error_interno', mensaje: 'caída' } }); }
      const j = JSON.parse(cuerpo), cursor = Number(j.cursor || 0);
      s.sincronizaciones.push(j);
      (j.copias_aplicadas || []).forEach((x) => s.copiasAplicadas.add(Number(x)));
      const pendientes = s.cambios.filter((c) => c.seq > cursor);
      return resp(200, { nuevos: s.turnos.filter((t) => !s.confirmados.has(t.id)).slice(0, Number(j.limite || 20)), hay_mas: false,
        cambios: pendientes, cursor: s.cambios.length ? s.cambios[s.cambios.length - 1].seq : cursor, avisos: s.avisos, ventanas: s.ventanas || null,
        copias: s.copias.filter((c) => !s.copiasAplicadas.has(c.seq)), atencion: s.atencion, funciones: s.funciones || null });
    }
    if (metodo === 'post' && p[4] === 'eventos') { s.eventos.push(Object.assign({ turno: p[3] }, JSON.parse(cuerpo))); return resp(200, { ok: true }); }
    if (metodo === 'post' && p[2] === 'proveedores') { const j = JSON.parse(cuerpo); s.proveedores.set(j.almacen, j); return resp(200, { ok: true, cantidad: j.proveedores.length }); }
    if (metodo === 'post' && p[2] === 'usuarios') { const j = JSON.parse(cuerpo); s.usuarios = j; return resp(200, { ok: true, recibidos: j.usuarios.length }); }
    if (metodo === 'get' && p[2] === 'recs' && p[4] === 'fotos') { const b = s.recFotos.get(p[5]); return b ? resp(200, b, 'image/jpeg') : resp(404, { error: { codigo: 'no_existe' } }); }
    if (metodo === 'get' && p[4] === 'fotos') {
      if (s.fallarFoto.has(p[5])) return resp(500, { error: { codigo: 'error_interno', mensaje: 'caída' } });
      const b = s.fotos.get(p[5]);
      return s.corromper.has(p[5]) ? resp(200, Buffer.concat([b, Buffer.from('x')]), 'image/jpeg') : resp(200, b, 'image/jpeg');
    }
    if (metodo === 'post' && p[4] === 'confirmar') {
      if (s.fallarConfirmar > 0) { s.fallarConfirmar--; return resp(500, { error: { codigo: 'error_interno', mensaje: 'caída' } }); }
      const j = JSON.parse(cuerpo), w = j.wms_id;
      if (s.confirmados.has(p[3]) && s.confirmados.get(p[3]) !== w) return resp(409, { error: { codigo: 'ya_confirmado' } });
      s.confirmados.set(p[3], w);
      s.pendientesConfirmados.set(p[3], j.fotos_pendientes || []);
      return resp(200, { id: p[3], estado: 'entregado', wms_id: w, fotos_completas: !(j.fotos_pendientes || []).length });
    }
    return resp(404, { error: { codigo: 'no_existe' } });
  };
  return s;
}

function preparar(opciones) {
  const gas = crearGas(opciones);
  const base = armarLibro(gas, opciones);
  const s = servicioFalso();
  gas.http = s.http;
  gas.sql = () => [];                      // la lista de proveedores sale del SIC: aquí, sin OC abiertas
  return { gas, s, base, filas: () => gas.hojas.get('WMS_Recepcion_Llegada').objetos(), recoger: () => gas.correr('turnosRecoger()') };
}

test('trae cada turno una sola vez, con sus fotos en Drive, y confirma', () => {
  const { gas, s, base, filas, recoger } = preparar();
  s.agregar(); s.agregar({ fotos: [] });
  const r1 = recoger();
  assert.deepEqual([r1.vistos, r1.escritos, r1.confirmados, r1.errores.length], [2, 2, 2, 0], JSON.stringify(r1));
  const f = filas();
  assert.equal(f.length, 2);
  assert.equal(f[0].Estado, 'En espera');
  assert.equal(f[0].Origen, 'QR');
  assert.match(String(f[0].TurnoID), /^[0-9a-f-]{36}$/, 'TurnoID es un UUID');
  assert.equal(f[0].ServicioID, s.turnos[0].id);
  assert.equal(s.confirmados.get(s.turnos[0].id), f[0].TurnoID, 'confirma con el TurnoID de la fila');
  const fotos = JSON.parse(f[0].Fotos);
  assert.equal(fotos.length, 1);
  const archivo = gas.drive.archivos.get(fotos[0].id);
  assert.equal(archivo.carpeta, base.carpetaFotos, 'en la carpeta de Logística');
  assert.equal(archivo.compartido, 'PRIVATE', 'sin enlace público');
  assert.equal(archivo.getName(), 'LLEGADA_' + HOY + '_101-1_1.jpg');
  const r2 = recoger();
  assert.deepEqual([r2.vistos, r2.escritos], [0, 0], 'la segunda vuelta no trae nada');
  assert.equal(filas().length, 2);
});

test('si falla una foto no escribe ni confirma, y no deja archivos sueltos; al minuto siguiente sí', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar();
  s.fallarFoto.add(t.fotos[0].id);
  const r = recoger();
  assert.equal(r.escritos, 0);
  assert.equal(r.confirmados, 0);
  assert.match(r.errores[0], /foto: HTTP 500/);
  assert.equal(filas().length, 0);
  assert.equal([...gas.drive.archivos.values()].filter((a) => !a.papelera).length, 0);
  s.fallarFoto.clear();
  const r2 = recoger();
  assert.deepEqual([r2.escritos, r2.confirmados], [1, 1]);
});

test('una foto incompleta (sha256 distinto) no se guarda', () => {
  const { s, filas, recoger } = preparar();
  const t = s.agregar();
  s.corromper.add(t.fotos[0].id);
  const r = recoger();
  assert.match(r.errores[0], /incompleta/);
  assert.equal(filas().length, 0);
});

test('si falla la confirmación, la vuelta siguiente reconfirma sin duplicar la fila', () => {
  const { s, filas, recoger } = preparar();
  const t = s.agregar();
  s.fallarConfirmar = 1;
  const r1 = recoger();
  assert.deepEqual([r1.escritos, r1.confirmados], [1, 0]);
  assert.equal(filas().length, 1);
  const r2 = recoger();
  assert.deepEqual([r2.vistos, r2.escritos, r2.confirmados], [1, 0, 1], 'lo ve otra vez, no escribe, confirma');
  assert.equal(filas().length, 1);
  assert.equal(s.confirmados.get(t.id), filas()[0].TurnoID);
});

// ── Fotos por partes (15/10/2026) ───────────────────────────────────────────
const fotosDe = (fila) => JSON.parse(fila.Fotos);
const pendientesDe = (fila) => fotosDe(fila).filter((f) => f.pendiente);

test('un turno con 30 fotos entra a la cola en la primera vuelta y sus fotos se completan en las siguientes', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar(null, 30);
  const r1 = recoger();
  assert.deepEqual([r1.vistos, r1.escritos, r1.confirmados, r1.fotosCompletadas, r1.errores.length], [1, 1, 1, 0, 0], JSON.stringify(r1));
  let f = filas()[0];
  assert.equal(f.Estado, 'En espera', 'el turno ya está en la cola');
  assert.equal(fotosDe(f).length, 30);
  assert.equal(pendientesDe(f).length, 18, '12 bajadas, 18 pendientes');
  assert.equal(s.pendientesConfirmados.get(t.id).length, 18, 'la confirmación dice cuáles faltan');
  assert.deepEqual(s.pendientesConfirmados.get(t.id), t.fotos.slice(12).map((x) => x.id));
  assert.equal(fotosDe(f)[0].servicioId, t.fotos[0].id);
  const r2 = recoger();
  assert.deepEqual([r2.vistos, r2.escritos, r2.fotosCompletadas, r2.errores.length], [0, 0, 12, 0], JSON.stringify(r2));
  f = filas()[0];
  assert.equal(pendientesDe(f).length, 6);
  assert.equal(s.pendientesConfirmados.get(t.id).length, 6, 'reconfirma con las 6 que faltan');
  const r3 = recoger();
  assert.deepEqual([r3.fotosCompletadas, r3.errores.length], [6, 0], JSON.stringify(r3));
  f = filas()[0];
  assert.equal(pendientesDe(f).length, 0);
  assert.deepEqual(s.pendientesConfirmados.get(t.id), [], 'la confirmación final va sin pendientes');
  const fotos = fotosDe(f);
  assert.match(fotos[29].nombre, /_101-1_30\.jpg$/, 'el orden y el nombre se conservan');
  assert.equal([...gas.drive.archivos.values()].filter((a) => !a.papelera).length, 30);
  assert.equal(recoger().fotosCompletadas, 0, 'sin pendientes no baja nada');
  assert.equal(filas().length, 1, 'una sola fila');
});

test('el cupo de peso: dos fotos de 5 MB llenan la vuelta y el turno siguiente igual entra a la cola', () => {
  const { s, filas, recoger } = preparar();
  s.agregar(null, 3, 5 * 1024 * 1024);
  const t2 = s.agregar(null, 1, 5 * 1024 * 1024);
  const r1 = recoger();
  assert.deepEqual([r1.escritos, r1.confirmados, r1.errores.length], [2, 2, 0], JSON.stringify(r1));
  const f = filas();
  assert.equal(pendientesDe(f[0]).length, 1, 'del primero quedó 1 de 3 pendiente (10 MB + 5 MB pasa el cupo)');
  assert.equal(pendientesDe(f[1]).length, 1, 'el segundo entró a la cola con su foto de 5 MB pendiente');
  assert.equal(f[1].Estado, 'En espera');
  assert.deepEqual(s.pendientesConfirmados.get(t2.id), [t2.fotos[0].id]);
  const r2 = recoger();
  assert.deepEqual([r2.fotosCompletadas, r2.errores.length], [2, 0], JSON.stringify(r2));
  assert.equal(filas().every((x) => pendientesDe(x).length === 0), true);
});

test('si falla una foto pendiente, la fila y las demás se quedan; la vuelta siguiente la completa', () => {
  const { s, filas, recoger } = preparar();
  const t = s.agregar(null, 14);
  recoger();
  s.fallarFoto.add(t.fotos[12].id);
  const r2 = recoger();
  assert.equal(r2.fotosCompletadas, 0);
  assert.match(r2.errores[0], /fotos del turno 1 del 101: foto: HTTP 500/);
  assert.equal(pendientesDe(filas()[0]).length, 2, 'las dos siguen pendientes, nada a medias');
  s.fallarFoto.clear();
  const r3 = recoger();
  assert.deepEqual([r3.fotosCompletadas, r3.errores.length], [2, 0]);
  assert.equal(pendientesDe(filas()[0]).length, 0);
});

test('la cola y el detalle distinguen las fotos pendientes; turnoFoto no intenta abrirlas', () => {
  const { gas, filas, s, recoger } = preparar();
  s.agregar(null, 14);
  recoger();
  const turnoId = filas()[0].TurnoID;
  gas.cache.set('wms_tok_t1', JSON.stringify({ id: '7', almacenes: ['101'], verMoneda: false, verIA: false }));
  const cola = gas.correr('turnosCola("t1", "101")');
  assert.deepEqual([cola.turnos[0].fotos, cola.turnos[0].fotosPendientes], [12, 2]);
  const det = gas.correr('turnoAtender("t1", ' + JSON.stringify(turnoId) + ')');
  assert.equal(det.fotosLista.filter((f) => f.pendiente).length, 2, 'el detalle marca las pendientes');
  assert.throws(() => gas.correr('turnoFoto("t1", ' + JSON.stringify(turnoId) + ', 13)'), /todavía se está bajando/);
});

// ── Sincronización, cambios del servicio y proveedores (corte 1.1) ─────────
test('cada vuelta manda el estado de la cola en una sola llamada y aplica los cambios del servicio una vez', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar({ proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA', estimacion: { hora: '2026-10-14T09:00:00-04:00', delante: 1, fuera_de_horario: true } });
  const r1 = recoger();
  assert.deepEqual([r1.escritos, r1.cambios, r1.errores.length], [1, 0, 0], JSON.stringify(r1));
  assert.equal(gas.llamadasHttp.filter((x) => /\/api\/v1\/turnos\?/.test(x.url)).length, 0, 'ya no lista: sincroniza');
  assert.equal(s.sincronizaciones.length, 1);
  assert.deepEqual(s.sincronizaciones[0].cola, {}, 'la primera vuelta no tenía turnos que informar');
  let f = filas()[0];
  assert.deepEqual([f.ProveedorChofer, f.EmpresaTexto, f.FueraDeHorario], ['8', 'PLASTIFAR SA', 'SI']);
  assert.equal(Object.prototype.toString.call(f.HoraEstimada), '[object Date]');
  const r2 = recoger();
  assert.equal(r2.errores.length, 0);
  const cola = s.sincronizaciones[1].cola['101'];
  assert.deepEqual([cola[0].servicio_id, cola[0].wms_id, cola[0].estado], [t.id, f.TurnoID, 'espera'], 'la segunda vuelta informa el turno en espera');
  // El chofer se fue: el servicio lo cuenta como cambio.
  s.cambios.push({ seq: 1, turno_id: t.id, wms_id: f.TurnoID, tipo: 'me_voy', hora: '2026-10-14T09:10:00-04:00', numero: 1 });
  const r3 = recoger();
  assert.equal(r3.cambios, 1);
  f = filas()[0];
  assert.deepEqual([f.Estado, f.MotivoCierre, f.CanceladoPor], ['Cancelado', 'Se fue sin ser atendido', 'Chofer']);
  assert.equal(gas.props.get('TURNOS_CURSOR'), '1', 'el cursor queda guardado');
  const r4 = recoger();
  assert.equal(r4.cambios, 0, 'no se vuelve a aplicar');
  assert.equal(s.sincronizaciones[3].cursor, 1);
  s.avisos = ['Faltan horarios en almacenes.json'];
  recoger();
  assert.deepEqual(JSON.parse(gas.cache.get('turnos_avisos')), ['Faltan horarios en almacenes.json'], 'los avisos del servicio quedan para la cola');
});

test('la salida por QR llega a la fila, a la col. M de la REC y al historial de Logística', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar();
  recoger();
  let f = filas()[0];
  gas.cache.set('wms_tok_t7', JSON.stringify({ id: '7', almacenes: ['101'], verMoneda: false, verIA: false }));
  gas.sql = (sql) => {
    if (/TsupProveedores/.test(sql) && /SELECT TOP 1/.test(sql)) return [{ ProveedorID: 8, Nombre: 'PLASTIFAR SA', RNC: '101' }];
    if (/TsupOrdenesComprasDetalle d/.test(sql) && /o\.ProveedorID = 8/.test(sql)) return [{ OrdenID: '10102374', Fecha: '2026-10-01', ArticuloID: '001', MasterID: '001', Factor: 1, Descripcion: 'VASO', MasterNombre: 'VASO', UMB: 'CAJA', Cantidad: 10, Oferta: 0, RecCantidad: 0, RecOferta: 0 }];
    if (/FactorReal/.test(sql)) return [{ ArticuloID: '001', UMB_Real: 'CAJA', FactorReal: '1', MasterID: '001', MasterNombre: 'VASO', MasterUMB: 'CAJA' }];
    return [];
  };
  gas.correr('turnoAtender("t7", ' + JSON.stringify(f.TurnoID) + ')');
  const rec = gas.correr('turnoCrearREC("t7", ' + JSON.stringify(f.TurnoID) + ', ' + JSON.stringify({ proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] }) + ')').conteoId;
  assert.ok(rec);
  s.cambios.push({ seq: 1, turno_id: t.id, wms_id: f.TurnoID, tipo: 'salida', hora: '2026-10-14T11:20:00-04:00', numero: 1 });
  const r = recoger();
  assert.equal(r.cambios, 1, JSON.stringify(r));
  f = filas()[0];
  assert.equal(f.SalidaOrigen, 'QR');
  assert.equal(Object.prototype.toString.call(f.HoraSalida), '[object Date]');
  const h = gas.hojas.get('WMS_Conteos_Header').objetos().find((x) => x.ConteoID === rec);
  assert.equal(h.HoraSalida, '11:20', 'col. M');
  assert.equal(h.HoraLlegada, '', 'la col. L no se toca');
  const hist = gas.hojas.get('WMS_Logistica_Historial').objetos().filter((x) => x['Conteo ID'] === rec);
  assert.equal(hist.length, 1, 'Logística no había guardado: se agrega una fila con los datos del turno');
  assert.deepEqual([hist[0]['Hora Salida'], hist[0]['Placa Vehículo'], hist[0].Documentos], ['11:20', t.placa, t.factura]);
  assert.match(String(hist[0].Usuario), /salida por QR/);
  const cola = gas.correr('turnosCola("t7", "101")');
  assert.equal(cola.enPatio.length, 0, 'con salida, ya no está en patio');
});

test('la lista de proveedores va en su propio disparador: resumen por proveedor, mercancía de las OC dentro de la ventana P90, tiempos por almacén', () => {
  const { gas, s, recoger } = preparar();
  const hoy = require('./gas_falso').formatDate(new Date(), '', 'yyyy-MM-dd');
  const hace = (d) => new Date(Date.now() - d * 86400000).toISOString().slice(0, 10);
  let consultas = [];
  gas.sql = (sql) => {
    assert.equal(/\bWITH\s+\w+\s+AS\s*\(/i.test(sql) || sql.includes('--'), false, 'sin CTE ni comentarios');
    const suc = /d\.SucursalID = (\d+)/.exec(sql)[1];
    const resumen = /GROUP BY q\.ProveedorID/.test(sql);
    consultas.push([suc, resumen ? 'resumen' : 'recientes']);
    if (!resumen) assert.match(sql, /o\.Fecha >= '\d{8}'/, 'el detalle solo trae las OC recientes, con la fecha como YYYYMMDD');
    if (suc !== '101') return [];
    if (resumen) return [{ ProveedorID: 8, ProveedorNombre: ' PLASTIFAR  SA ', RNC: '101', OCs: 3, Lineas: 7, Unidades: 580 },
                         { ProveedorID: 41, ProveedorNombre: 'COMERCIAL MIDA', RNC: '', OCs: 1, Lineas: 1, Unidades: 24 }];
    return [{ OrdenID: '10102400', Fecha: hoy, ReferenciaID: '', ProveedorID: 8, ProveedorNombre: 'PLASTIFAR SA', RNC: '101', ArticuloID: '1', Descripcion: 'VASO 7', MasterID: '1', Factor: 1, MasterNombre: 'VASO 7', UMB: 'CAJA', Cantidad: 100, Oferta: 0, RecCantidad: 20, RecOferta: 0 },
            { OrdenID: '10102390', Fecha: hace(20), ReferenciaID: '', ProveedorID: 8, ProveedorNombre: 'PLASTIFAR SA', RNC: '101', ArticuloID: '2', Descripcion: 'TAPA', MasterID: '2', Factor: 1, MasterNombre: 'TAPA', UMB: 'CAJA', Cantidad: 10, Oferta: 0, RecCantidad: 0, RecOferta: 0 },
            { OrdenID: '10102395', Fecha: hace(20), ReferenciaID: '', ProveedorID: 41, ProveedorNombre: 'COMERCIAL MIDA', RNC: '', ArticuloID: '9', Descripcion: 'X', MasterID: '9', Factor: 12, MasterNombre: 'X', UMB: 'CAJA', Cantidad: 2, Oferta: 0, RecCantidad: 0, RecOferta: 0 }];
  };
  const r0 = recoger();
  assert.equal('proveedores' in r0, false, 'la recogida ya no publica: va aparte');
  assert.equal(consultas.length, 0, 'la vuelta de cada minuto no consulta el SIC');
  // Sin ventanas del servicio: 30 días.
  const r1 = gas.correr('turnosPublicarProveedores()');
  assert.deepEqual([r1.listas, r1.errores.length], [3, 0], JSON.stringify(r1));
  assert.deepEqual(consultas, [['101', 'resumen'], ['101', 'recientes'], ['202', 'resumen'], ['202', 'recientes'], ['203', 'resumen'], ['203', 'recientes']], 'dos consultas por almacén');
  assert.ok(r1.almacenes['101'].msTotal >= 0 && 'msResumen' in r1.almacenes['101'] && 'msRecientes' in r1.almacenes['101'] && 'msEnvio' in r1.almacenes['101'], 'mide cada consulta y el envío');
  assert.deepEqual([r1.almacenes['101'].proveedores, r1.almacenes['101'].lineasRecientes, r1.almacenes['101'].conEsperadas], [2, 3, 2]);
  // Corte 2 (F1): en el mismo disparador va la copia de WMS_Usuarios, sin la contraseña.
  assert.ok(r1.usuarios >= 5 && s.usuarios.usuarios.length === r1.usuarios, 'los usuarios del libro viajan al servicio');
  const u7 = s.usuarios.usuarios.find((u) => u.id === '7');
  assert.deepEqual(u7, { id: '7', nombre: 'Encargado Uno', almacenes: '101', rol: 'ALMACEN', activo: true, vistas: 'recepcion,logistica,conteo', correo: 'enc1@prueba.test' });
  assert.ok(s.usuarios.usuarios.every((u) => !('password' in u) && !Object.values(u).includes('x')), 'ninguna contraseña (col C = x) sale del libro');
  let l101 = s.proveedores.get('101').proveedores;
  assert.deepEqual(l101.map((p) => [p.id, p.nombre, p.ocs, p.lineas, p.unidades]), [['41', 'COMERCIAL MIDA', 1, 1, 24], ['8', 'PLASTIFAR SA', 3, 7, 580]], 'los totales salen del resumen');
  assert.deepEqual(l101[1].esperadas.map((e) => e.orden), ['10102400', '10102390'], 'sin ventanas, las OC de hasta 30 días llevan mercancía');
  assert.deepEqual(l101[1].esperadas[0].productos, [{ articulo: '1', nombre: 'VASO 7', cantidad: 80, umb: 'CAJA' }]);
  assert.deepEqual(s.proveedores.get('202').proveedores, []);
  // Con las ventanas P90 que manda el servicio en la sincronización: PLASTIFAR 10 días, general 11.
  s.ventanas = { general: 11, por_proveedor: { 8: 10 } };
  recoger();
  assert.deepEqual(JSON.parse(gas.cache.get('turnos_ventanas')), { general: 11, por_proveedor: { 8: 10 } }, 'las ventanas quedan en caché');
  gas.correr('turnosPublicarProveedores()');
  l101 = s.proveedores.get('101').proveedores;
  assert.deepEqual(l101[1].esperadas.map((e) => e.orden), ['10102400'], 'la OC de hace 20 días ya no lleva mercancía: pasa el P90 de PLASTIFAR (10)');
  assert.deepEqual(l101[0].esperadas, [], 'MIDA: la de hace 20 días pasa el general (11)');
  assert.deepEqual([l101[1].ocs, l101[1].unidades], [3, 580], 'los totales no cambian con la ventana');
  // Candado propio, horario y TURNOS_ACTIVO.
  gas.cache.set('turnos_publicando', '1');
  assert.equal(gas.correr('turnosPublicarProveedores()').omitido, 'otra publicación en curso');
  gas.cache.delete('turnos_publicando');
  gas.props.set('TURNOS_ACTIVO', 'NO');
  assert.equal(gas.correr('turnosPublicarProveedores()').omitido, 'TURNOS_ACTIVO no es SI');
  gas.props.set('TURNOS_ACTIVO', 'SI');
  gas.sql = () => { throw new Error('SIC caído'); };
  const r = gas.correr('turnosPublicarProveedores()');
  assert.equal(r.listas, 0);
  assert.match(r.errores[0], /proveedores del 101: SIC caído/);
  assert.match(JSON.parse(gas.cache.get('turnos_estado')).ultimoError, /SIC caído/, 'el error queda a la vista en la cola');
  assert.equal(recoger().errores.length, 0, 'y la recogida sigue sin tocar el SIC');
});

test('si falla la sincronización, la vuelta termina con el error y la siguiente sigue', () => {
  const { s, filas, recoger } = preparar();
  s.agregar();
  s.fallarSincronizar = 1;
  const r = recoger();
  assert.match(r.errores[0], /HTTP 500 al sincronizar/);
  assert.equal(filas().length, 0);
  assert.deepEqual([recoger().escritos, filas().length], [1, 1]);
});

test('placa, factura y número quedan como texto (Sheets no los vuelve número)', () => {
  const { s, gas, recoger } = preparar();
  s.agregar({ placa: '123456', factura: '90541310', numero: 12 });
  recoger();
  const crudo = gas.hojas.get('WMS_Recepcion_Llegada').v[1];
  const enc = gas.hojas.get('WMS_Recepcion_Llegada').v[0];
  const val = (c) => crudo[enc.indexOf(c)];
  assert.equal(val('Placa'), '123456');
  assert.equal(typeof val('Placa'), 'string');
  assert.equal(typeof val('FacturaProveedor'), 'string');
  assert.equal(val('NumeroTurno'), '12');
  assert.equal(Object.prototype.toString.call(val('HoraLlegada')), '[object Date]', 'la hora es fecha (nace en el contexto vm)');
});

test('fuera de horario, inactivo, sin pestaña o con un almacén que no recibe turnos: no escribe', () => {
  let p = preparar();
  p.gas.props.set('TURNOS_ACTIVO', 'NO');
  assert.equal(p.recoger().omitido, 'TURNOS_ACTIVO no es SI');
  p = preparar();
  const hoy = Number(require('./gas_falso').formatDate(new Date(), '', 'u')) % 7;      // 0 = domingo
  const otroDia = ['D', 'L', 'M', 'X', 'J', 'V', 'S'][(hoy + 3) % 7];                     // un día que no es hoy
  p.gas.props.set('TURNOS_HORARIO', otroDia + ' 00:00-24:00');
  p.s.agregar();
  assert.equal(p.recoger().omitido, 'fuera de horario');
  p = preparar({ conPestana: false });
  p.s.agregar();
  assert.match(p.recoger().errores[0], /Falta la pestaña WMS_Recepcion_Llegada/);
  p = preparar();
  p.s.agregar({ almacen: '102', puerta: '102' });
  const r = p.recoger();
  assert.match(r.errores[0], /no recibe turnos/);
  assert.equal(p.filas().length, 0);
});

test('los disparadores siguen a TURNOS_ACTIVO: recogida cada minuto y proveedores cada 15', () => {
  const { gas } = preparar();
  assert.match(gas.correr('turnosSincronizarDisparador()'), /recogida cada minuto y proveedores cada 15 min/);
  gas.correr('turnosSincronizarDisparador()');
  assert.deepEqual(gas.disparadores.map((t) => t.getHandlerFunction()).sort(), ['turnosPublicarProveedores', 'turnosRecoger'], 'dos, sin duplicar');
  gas.props.set('TURNOS_PROVEEDORES_MIN', '20');
  assert.match(gas.correr('turnosSincronizarDisparador()'), /proveedores cada 15 min/, '20 no existe en Apps Script: el más cercano, 15');
  gas.props.set('TURNOS_PROVEEDORES_MIN', '30');
  assert.match(gas.correr('turnosSincronizarDisparador()'), /proveedores cada 30 min/);
  gas.props.set('TURNOS_ACTIVO', 'NO');
  assert.match(gas.correr('turnosSincronizarDisparador()'), /retirados/);
  assert.equal(gas.disparadores.length, 0);
});

test('DRIVE fuera del libro del clon: sale con error y no lee nada', () => {
  const { gas, s, recoger } = preparar();
  gas.props.set('TURNOS_TRANSPORTE', 'DRIVE');
  gas.props.set('TURNOS_PUENTE_CARPETA', 'cualquiera');
  s.agregar();
  const r = recoger();
  assert.match(r.errores[0], /solo corre en el libro del clon/);
  assert.equal(gas.llamadasHttp.length, 0);
});

test('DRIVE en el libro del clon: lee el puente y escribe la confirmación', () => {
  const { gas, s, filas, recoger } = preparar({ libroId: '1sOyml0r3a_1GG6kvfThGUHFJO2GCjv7HgtA18ahyQrc' });
  gas.props.set('TURNOS_TRANSPORTE', 'DRIVE');
  const raiz = new gas.drive.Carpeta('Puente');
  const pend = raiz.createFolder('pendientes'), fotos = raiz.createFolder('fotos'), conf = raiz.createFolder('confirmados');
  gas.props.set('TURNOS_PUENTE_CARPETA', raiz.getId());
  const t = s.agregar();
  pend.createFile(t.id + '.json', JSON.stringify(t), 'application/json');
  fotos.createFile(new gas.Blob(s.fotos.get(t.fotos[0].id), 'image/jpeg', t.id + '_' + t.fotos[0].id + '.jpg'));
  pend.createFile('a-medio-bajar.json', '{"id":', 'application/json');
  const r = recoger();
  assert.deepEqual([r.vistos, r.escritos, r.confirmados], [1, 1, 1], JSON.stringify(r));
  const c = conf.getFilesByName(t.id + '.json');
  assert.ok(c.hasNext());
  assert.deepEqual(JSON.parse(c.next().getBlob().getDataAsString()), { wms_id: filas()[0].TurnoID, fotos_pendientes: [] });
  assert.equal(recoger().vistos, 0, 'confirmado: no se vuelve a leer');
  // Un turno con 14 fotos por el puente: la confirmación nace con 2 pendientes y se reescribe al completarlas.
  const t2 = s.agregar(null, 14);
  pend.createFile(t2.id + '.json', JSON.stringify(t2), 'application/json');
  t2.fotos.forEach((f) => fotos.createFile(new gas.Blob(s.fotos.get(f.id), 'image/jpeg', t2.id + '_' + f.id + '.jpg')));
  const r2 = recoger();
  assert.deepEqual([r2.escritos, r2.confirmados, r2.fotosCompletadas], [1, 1, 0], JSON.stringify(r2));
  const leer = () => JSON.parse(conf.getFilesByName(t2.id + '.json').next().getBlob().getDataAsString());
  assert.deepEqual(leer().fotos_pendientes, t2.fotos.slice(12).map((f) => f.id));
  const r3 = recoger();
  assert.equal(r3.fotosCompletadas, 2);
  assert.deepEqual(leer().fotos_pendientes, [], 'la misma confirmación, reescrita sin pendientes');
  let cuantos = 0;
  for (const it = conf.getFilesByName(t2.id + '.json'); it.hasNext(); it.next()) cuantos++;
  assert.equal(cuantos, 1, 'un solo archivo de confirmación');
  // Corte 1.1 por el puente: el estado de la cola, los eventos, los cambios y los proveedores van y vienen por carpetas.
  const sub = (n) => { const it = raiz.getFoldersByName(n); assert.ok(it.hasNext(), 'carpeta ' + n); return it.next(); };
  const archivos = (carpeta) => { const out = []; for (const it = carpeta.getFiles(); it.hasNext();) out.push(it.next()); return out; };
  const colaJson = JSON.parse(sub('estado').getFilesByName('cola.json').next().getBlob().getDataAsString());
  assert.equal(colaJson.cola['101'].length, 2, 'estado/cola.json trae los dos turnos');
  gas.correr('turnosPublicarProveedores()');
  assert.equal(archivos(sub('proveedores')).length, 3, 'un proveedores/<almacén>.json por almacén');
  const usuariosDrive = JSON.parse(archivos(sub('usuarios'))[0].getBlob().getDataAsString('UTF-8'));
  assert.ok(usuariosDrive.usuarios.length >= 5 && usuariosDrive.usuarios.every((u) => !('password' in u)), 'por Drive, usuarios/usuarios.json sin contraseñas');
  gas.cache.set('wms_tok_t7', JSON.stringify({ id: '7', almacenes: ['101'], verMoneda: false, verIA: false }));
  gas.correr('turnoAtender("t7", ' + JSON.stringify(filas()[0].TurnoID) + ')');
  const ev = archivos(sub('eventos'));
  assert.equal(ev.length, 1, 'el llamado quedó en eventos/');
  assert.deepEqual(JSON.parse(ev[0].getBlob().getDataAsString()).tipo, 'llamado');
  sub('cambios').createFile('1.json', JSON.stringify({ seq: 1, turno_id: t2.id, wms_id: filas()[1].TurnoID, tipo: 'me_voy', hora: '2026-10-14T09:10:00-04:00' }), 'application/json');
  const r4 = recoger();
  assert.equal(r4.cambios, 1, JSON.stringify(r4));
  assert.equal(filas()[1].Estado, 'Cancelado');
  assert.equal(archivos(sub('cambios')).length, 0, 'el cambio aplicado se tira');
  sub('estado').createFile('avisos.json', JSON.stringify({ avisos: ['Faltan horarios'], ventanas: { general: 11, por_proveedor: { 8: 10 } }, base_url: 'http://192.168.7.154:8080/' }), 'application/json');
  recoger();
  assert.deepEqual(JSON.parse(gas.cache.get('turnos_avisos')), ['Faltan horarios']);
  assert.deepEqual(JSON.parse(gas.cache.get('turnos_ventanas')), { general: 11, por_proveedor: { 8: 10 } }, 'por Drive las ventanas vienen en avisos.json');
  assert.equal(gas.props.get('TURNOS_URL_SERVICIO'), 'http://192.168.7.154:8080', '30/10: la dirección del servicio viaja en avisos.json y queda en TURNOS_URL_SERVICIO (sin la barra final)');
  // Corte 2 por el puente: copias/<seq>.json se aplican, el acuse queda en estado/copias.json y cola.json lleva recs_abiertas.
  sub('copias').createFile('5.json', JSON.stringify({ seq: 5, tipo: 'turno.estado', turno_id: t.id, almacen: '101', datos: { turno_id: t.id, estado: 'espera', estado_wms: 'En espera', atendido_por: '', atencion_inicio: null, hora: HOY + 'T10:00:00-04:00' } }), 'application/json');
  const r5 = recoger();
  assert.equal(r5.copias, 1, JSON.stringify(r5));
  assert.equal(filas()[0].Estado, 'En espera', 'la copia soltó el turno');
  recoger();
  const leerEstado = (n) => JSON.parse(sub('estado').getFilesByName(n).next().getBlob().getDataAsString());
  assert.deepEqual(leerEstado('copias.json').aplicadas, [5], 'el acuse en estado/copias.json');
  assert.deepEqual(Object.keys(leerEstado('cola.json').recs_abiertas), ['101', '202', '203'], 'cola.json lleva recs_abiertas');
});


// ── Corte 2 (F2): las copias del servicio y la cola de solo lectura ──────────
const sqlPlastifar = (sql) => {
  if (/TsupProveedores/.test(sql) && /SELECT TOP 1/.test(sql)) return [{ ProveedorID: 8, Nombre: 'PLASTIFAR SA', RNC: '101' }];
  if (/TsupOrdenesComprasDetalle d/.test(sql) && /o\.ProveedorID = 8/.test(sql)) return [{ OrdenID: '10102374', Fecha: '2026-10-01', ArticuloID: '001', MasterID: '001', Factor: 1, Descripcion: 'VASO', MasterNombre: 'VASO', UMB: 'CAJA', Cantidad: 10, Oferta: 0, RecCantidad: 0, RecOferta: 0 }];
  if (/FactorReal/.test(sql)) return [{ ArticuloID: '001', UMB_Real: 'CAJA', FactorReal: '1', MasterID: '001', MasterNombre: 'VASO', MasterUMB: 'CAJA' }];
  return [];
};

test('corte 2: las copias del servicio crean la REC y mueven el turno, el acuse vuelve, y la REC queda de solo lectura aquí', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar({ proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA' });
  recoger();
  let f = filas()[0];
  const hora = HOY + 'T10:05:00-04:00';
  s.copias.push({ seq: 1, tipo: 'turno.estado', turno_id: t.id, almacen: '101', datos: { turno_id: t.id, estado: 'atencion', estado_wms: 'En atención', atendido_por: '7', atencion_inicio: hora, atencion_fin: null, hora } });
  let r = recoger();
  assert.equal(r.copias, 1, JSON.stringify(r));
  f = filas()[0];
  assert.deepEqual([f.Estado, String(f.AtendidoPor), f.AtendidoEn], ['En atención', '7', 'Servicio'], 'Sheets vuelve número el id, como con «Atender» aquí; el WMS lo lee como texto');
  assert.equal(Object.prototype.toString.call(f.AtencionInicio), '[object Date]');
  assert.deepEqual(s.sincronizaciones.at(-1).copias_aplicadas, [], 'el acuse va en la sincronización siguiente');
  assert.deepEqual(s.sincronizaciones.at(-1).recs_abiertas, { 101: [], 202: [], 203: [] }, 'cada vuelta manda las REC manuales abiertas por almacén (hoy ninguna)');
  const recId = 'REC-20261019-1007-001';
  const rec = { rec_id: recId, tipo: 'Recepcion', referencia: 'REC - PLASTIFAR SA - 19/10', almacen: '101', creada_por: '7', creada_en: HOY + 'T10:07:00-04:00', turno_id: t.id, wms_id: f.TurnoID,
    transporte: { placa: t.placa, chofer: t.chofer, docs: [t.factura], fotos: [], turno: t.id, llegada: HOY + ' 08:01', placa_motivo: '' },
    lineas: [{ detalle_id: 'L1', master_id: '1652', descripcion: 'VASO #7', umb: 'UNIDAD', esperado: 30, comentario: '', ordenes: [{ orden: '10102001', cantidad: 30 }] },
             { detalle_id: 'L2', master_id: '5000', descripcion: 'CUCHARA', umb: 'PAQUETE', esperado: 0, comentario: L.TURNOS_COMENTARIO_NO_ESPERADO, ordenes: [] }],
    turno: { estado: 'atendido', estado_wms: 'Atendido', atencion_fin: HOY + 'T10:07:00-04:00', conteo_id: recId, proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA', proveedor_rnc: '101592761',
             clave_duplicado: '101592761|F00001', oc_json: [{ orden: '10102001', fecha: '2026-10-15' }], productos_json: [{ masterId: '1652', vino: true }], rec_lineas: 2, rec_unidades: 30 } };
  s.copias.push({ seq: 2, tipo: 'rec.crear', rec_id: recId, turno_id: t.id, almacen: '101', datos: rec });
  r = recoger();
  assert.equal(r.copias, 1, JSON.stringify(r));
  assert.deepEqual(s.sincronizaciones.at(-1).copias_aplicadas, [1], 'la copia 1 se acusó en esta vuelta');
  const header = () => gas.hojas.get('WMS_Conteos_Header').objetos().filter((x) => x.ConteoID === recId);
  const detalle = () => gas.hojas.get('WMS_Conteos_Detalle').objetos().filter((x) => x.ConteoID === recId);
  let h = header()[0];
  assert.ok(h, 'la REC está en el Header');
  assert.deepEqual([h.TipoOrigen, String(h.AlmacenID), h.Estado, String(h.UsuarioAsignado), h.ReferenciaOrigen], ['Recepcion', '101', 'Abierto', '7', rec.referencia]);
  assert.equal(Object.prototype.toString.call(h.FechaCreacion), '[object Date]');
  const tr = JSON.parse(h.Transporte_Datos);
  assert.deepEqual([tr.docs, tr.placa, tr.fotos.length], [[t.factura], t.placa, 1], 'Transporte_Datos con la factura, la placa y la foto del turno (URL de Drive)');
  assert.deepEqual(detalle().map((x) => [x.DetalleID, String(x.ArticuloID).replace(/'/g, ''), x.Cantidad_Esperada, x.Comentario_Linea]),
    [['L1', '1652', 30, ''], ['L2', '5000', 0, L.TURNOS_COMENTARIO_NO_ESPERADO]], 'el detalle con DetalleID del servicio y el comentario del no esperado');
  assert.deepEqual(JSON.parse(detalle()[0].Metadata_Ordenes), [{ orden: '10102001', cantidad: 30 }]);
  // F7: Logística marca la REC del servicio (su parte de almacén es de solo lectura allá).
  const pendLog = gas.correr('getRecepcionesPendientesLogistica_("7", "101")');
  const miRec = pendLog.find((x) => String(x.id) === recId);
  assert.ok(miRec && miRec.servicio === true, 'getRecepcionesPendientesLogistica trae servicio: true para la REC del servicio: ' + JSON.stringify(pendLog.map((x) => [x.id, x.servicio])));
  f = filas()[0];
  assert.deepEqual([f.Estado, f.ConteoID, f.ProveedorNombre, f.ProveedorRNC, f.ClaveDuplicado, f.AtendidoEn], ['Atendido', recId, 'PLASTIFAR SA', '101592761', '101592761|F00001', 'Servicio']);
  assert.deepEqual(JSON.parse(f.OC_JSON), [{ orden: '10102001', fecha: '2026-10-15' }]);
  // Idempotente: la misma copia otra vez no duplica nada (se borra el acuse de los dos lados para que vuelvan a venir).
  s.copiasAplicadas.clear(); gas.props.delete('TURNOS_COPIAS_APLICADAS');
  r = recoger();
  assert.equal(r.copias, 2);
  assert.deepEqual([header().length, detalle().length], [1, 2], 'ni otra REC ni otras líneas');
  // De solo lectura en el WMS: la lleva el servicio.
  gas.cache.set('wms_tok_t7', JSON.stringify({ id: '7', almacenes: ['101'], verMoneda: false, verIA: false }));
  // (Desde el paso C6 de la Fase 0 el bloqueo vive en el trabajo de cada función, el que termina en «_».)
  const b = gas.correr('guardarAvanceConteo_(' + JSON.stringify(recId) + ', [])');
  assert.equal(b.success, false); assert.match(b.msg, /mini app/);
  assert.match(gas.correr('cerrarConAjuste_(' + JSON.stringify(recId) + ', "x", "1")').msg, /solo lectura/);
  assert.match(gas.correr('guardarReferenciaSIC_(' + JSON.stringify(recId) + ', "E-1")').msg, /solo lectura/);
  assert.match(gas.correr('registrarImpresionConteo_(' + JSON.stringify(recId) + ', "Pedro", "7")').msg, /solo lectura/);
  assert.match(gas.correr('cancelarConteo_(' + JSON.stringify(recId) + ', "x", "1")').msg, /solo lectura/);
  assert.throws(() => gas.correr('guardarLogisticaAlmacen_(' + JSON.stringify(recId) + ', {}, [], [], [], "7")'), /solo lectura/);
  assert.equal(header()[0].Estado, 'Abierto', 'nada cambió');
  // La REC del servicio no va en recs_abiertas; una REC manual (creada aquí) sí, con sus OC.
  gas.sql = sqlPlastifar;
  const m = gas.correr('turnoRegistrarManual("t7", "101", ' + JSON.stringify({ chofer: 'Pedro Pérez', placa: 'A123456', placaMotivo: '', placaMotivoTexto: '', factura: 'M-1' }) + ')');
  assert.ok(m.ok, JSON.stringify(m));
  gas.correr('turnoAtender("t7", ' + JSON.stringify(m.turno.turnoId) + ')');
  const manual = gas.correr('turnoCrearREC("t7", ' + JSON.stringify(m.turno.turnoId) + ', ' + JSON.stringify({ proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] }) + ')').conteoId;
  assert.ok(manual);
  recoger();
  const abiertas = s.sincronizaciones.at(-1).recs_abiertas['101'];
  assert.deepEqual(abiertas.map((x) => x.conteoId), [manual], 'solo la REC manual');
  assert.deepEqual(abiertas[0].lineas, [{ masterId: '001', esperado: 10, recibido: null, ordenes: [{ orden: '10102374', cantidad: 10 }] }]);
  // rec.cancelar y rec.fotos
  s.copias.push({ seq: 3, tipo: 'rec.cancelar', rec_id: recId, turno_id: t.id, datos: { rec_id: recId, motivo: 'Factura equivocada', fecha_cierre: HOY + 'T10:20:00-04:00' } });
  const fotoRec = jpg(9);
  s.recFotos.set('ff-1', fotoRec);
  s.copias.push({ seq: 4, tipo: 'rec.fotos', rec_id: manual, datos: { rec_id: manual, fotos: [{ foto_id: 'ff-1', uso: 'averia', tipo: 'image/jpeg', bytes: fotoRec.length, sha256: sha(fotoRec) }] } });
  r = recoger();
  assert.equal(r.copias, 2, JSON.stringify(r));
  h = header()[0];
  assert.equal(h.Estado, 'Cancelado'); assert.match(h.MotivoCierre, /Factura equivocada/);
  const hm = gas.hojas.get('WMS_Conteos_Header').objetos().find((x) => x.ConteoID === manual);
  const trm = JSON.parse(hm.Transporte_Datos);
  assert.equal(trm.fotos.length, 1, 'la foto de avería quedó en Transporte_Datos');
  assert.deepEqual(trm.fotos_ids, ['ff-1']);
  assert.ok([...gas.drive.archivos.values()].some((a) => /^REC_.*_averia_/.test(a.getName())), 'y en Drive');
  s.copiasAplicadas.clear(); gas.props.delete('TURNOS_COPIAS_APLICADAS');
  recoger();
  assert.equal(JSON.parse(gas.hojas.get('WMS_Conteos_Header').objetos().find((x) => x.ConteoID === manual).Transporte_Datos).fotos.length, 1, 'repetida, la foto no se baja dos veces');
});

test('corte 2 (F3): la foto del SIC, lo contado y el recuento del servicio llegan al Header y al Detalle, sin tocar la col. L', () => {
  const { gas, s, filas, recoger } = preparar();
  const t = s.agregar({ proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA' });
  recoger();
  const f = filas()[0], recId = 'REC-20261019-1100-001', rctId = 'RCT-20261019-1130-001';
  s.copias.push({ seq: 1, tipo: 'rec.crear', rec_id: recId, turno_id: t.id, almacen: '101', datos: { rec_id: recId, tipo: 'Recepcion', referencia: 'REC - PLASTIFAR SA - 19/10', almacen: '101', creada_por: '7',
    creada_en: HOY + 'T11:00:00-04:00', turno_id: t.id, wms_id: f.TurnoID, transporte: { placa: t.placa, chofer: t.chofer, docs: [t.factura], fotos: [] },
    lineas: [{ detalle_id: 'L1', master_id: '1652', descripcion: 'VASO #7', umb: 'UNIDAD', esperado: 500, comentario: '', ordenes: [{ orden: '10102001', cantidad: 500 }] },
             { detalle_id: 'L2', master_id: '1248', descripcion: 'BANDEJA #1', umb: 'PAQUETE', esperado: 300, comentario: '', ordenes: [{ orden: '10102002', cantidad: 300 }] }],
    turno: { estado: 'atendido', estado_wms: 'Atendido', conteo_id: recId, proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA' } } });
  recoger();
  const header = (id) => gas.hojas.get('WMS_Conteos_Header').objetos().find((x) => x.ConteoID === id);
  const detalle = (id) => gas.hojas.get('WMS_Conteos_Detalle').objetos().filter((x) => x.ConteoID === id);
  s.copias.push({ seq: 2, tipo: 'conteo.foto_sic', rec_id: recId, almacen: '101', datos: { conteo_id: recId, rec_id: recId, estado_wms: 'Conteo Iniciado', iniciado_en: HOY + 'T11:10:00-04:00',
    lineas: [{ detalle_id: 'L1', master_id: '1652', stock: 53, costo: 48.47 }, { detalle_id: 'L2', master_id: '1248', stock: 30, costo: 1022.35 }] } });
  let r = recoger();
  assert.equal(r.copias, 1, JSON.stringify(r));
  let det = detalle(recId);
  assert.deepEqual(det.map((x) => [x.DetalleID, x.Stock_Snapshot, x.Costo_Snapshot]), [['L1', 53, 48.47], ['L2', 30, 1022.35]], 'la foto del SIC en G y H');
  assert.equal(header(recId).Estado, 'Conteo Iniciado');
  s.copias.push({ seq: 3, tipo: 'conteo.capturado', rec_id: recId, almacen: '101', datos: { conteo_id: recId, rec_id: recId, finalizado_en: HOY + 'T11:30:00-04:00',
    header: { estado_wms: 'Cerrado', fecha_cierre: HOY + 'T11:30:00-04:00', motivo_cierre: 'Reenvío 1/3: diferencias mayores de RD$ 200 en 1 renglones (RD$ 1,022)' },
    lineas: [{ detalle_id: 'L1', master_id: '1652', contado: 51, total: 51, diferencia: -2 }, { detalle_id: 'L2', master_id: '1248', contado: 29, total: 29, diferencia: -1 }] } });
  s.copias.push({ seq: 4, tipo: 'rct.crear', rec_id: recId, almacen: '101', datos: { conteo_id: rctId, rec_id: recId, padre_id: recId, referencia: 'Recuento de ' + recId, almacen: '101', creada_por: '8',
    creada_en: HOY + 'T11:30:00-04:00', lineas: [{ detalle_id: 'R1', master_id: '1248', descripcion: 'BANDEJA #1', umb: 'PAQUETE' }] } });
  r = recoger();
  assert.equal(r.copias, 2, JSON.stringify(r));
  det = detalle(recId);
  assert.deepEqual(det.map((x) => [x.Conteo_Unidades, x.Total_Convertido, x.Diferencia]), [[51, 51, -2], [29, 29, -1]], 'lo contado en J, M y O');
  const h = header(recId);
  assert.deepEqual([h.Estado, h.MotivoCierre.substring(0, 12), h.HoraLlegada], ['Cerrado', 'Reenvío 1/3:', ''], 'Header Cerrado con el reenvío; la col. L sigue vacía');
  assert.equal(Object.prototype.toString.call(h.FechaCierre), '[object Date]');
  const hr = header(rctId);
  assert.deepEqual([hr.TipoOrigen, hr.ReferenciaOrigen, hr.ConteoPadreID, hr.Estado, String(hr.AlmacenID)], ['Recuento', 'Recuento de ' + recId, recId, 'Abierto', '101'], 'el RCT con su padre');
  assert.deepEqual(detalle(rctId).map((x) => [x.DetalleID, String(x.ArticuloID).replace(/'/g, ''), x.Cantidad_Esperada, x.Metadata_Ordenes]), [['R1', '1248', 0, '[]']], 'solo la línea recontada, esperado 0');
  assert.match(gas.correr('guardarAvanceConteo_(' + JSON.stringify(rctId) + ', [])').msg, /solo lectura/, 'el recuento hereda el bloqueo de su REC');
  s.copiasAplicadas.clear(); gas.props.delete('TURNOS_COPIAS_APLICADAS');
  recoger();
  assert.equal(gas.hojas.get('WMS_Conteos_Header').objetos().filter((x) => x.ConteoID === rctId).length, 1, 'repetir rct.crear no duplica el recuento');
  assert.deepEqual(detalle(recId).map((x) => x.Diferencia), [-2, -1], 'repetir conteo.capturado deja lo mismo');
  // F4: la decisión sobre la diferencia llega al Header del conteo que la midió.
  s.copias.push({ seq: 5, tipo: 'conteo.cerrado_ajuste', rec_id: recId, almacen: '101', datos: { conteo_id: rctId, estado_wms: 'Cerrado con Ajuste', fecha_cierre: HOY + 'T12:00:00-04:00', motivo_cierre: 'Compra recibida sin entrada en el SIC' } });
  s.copias.push({ seq: 6, tipo: 'conteo.referencia_sic', rec_id: recId, almacen: '101', datos: { conteo_id: rctId, referencia_sic: 'AJ-123' } });
  s.copias.push({ seq: 7, tipo: 'conteo.investigacion', rec_id: recId, almacen: '101', datos: { conteo_id: recId, estado_wms: 'Finalizado', motivo_cierre: 'En investigación (auditor Luis, vence 22/10): Mercancía en otro almacén' } });
  const r7 = recoger();
  assert.equal(r7.copias, 3, JSON.stringify(r7));
  const hr2 = header(rctId);
  assert.deepEqual([hr2.Estado, hr2.MotivoCierre, hr2.ReferenciaERP_Cierre, hr2.HoraLlegada], ['Cerrado con Ajuste', 'Compra recibida sin entrada en el SIC', 'AJ-123', ''], 'el RCT: Cerrado con Ajuste, motivo y referencia; la col. L vacía');
  assert.equal(Object.prototype.toString.call(hr2.FechaCierre), '[object Date]', 'con FechaCierre (ajuste 5 del visto bueno)');
  assert.deepEqual([header(recId).Estado, header(recId).MotivoCierre.substring(0, 17)], ['Finalizado', 'En investigación '], 'la investigación deja Finalizado con su motivo');
  // F5: lo recibido (Q y K), el conduce en Transporte_Datos.docs, el historial de Logística, la decisión de Compras y el no esperado.
  s.copias.push({ seq: 8, tipo: 'rec.no_esperado', rec_id: recId, almacen: '101', datos: { rec_id: recId, lineas: [{ detalle_id: 'L2', master_id: '1248', comentario: 'No esperado – autorizado por Compras (Carla)', autorizacion: 'autorizado' }] } });
  s.copias.push({ seq: 9, tipo: 'rec.llegada', rec_id: recId, almacen: '101', datos: { rec_id: recId, almacen: '101',
    lineas: [{ detalle_id: 'L1', master_id: '1652', recibido: 480, averiado: 5 }, { detalle_id: 'L2', master_id: '1248', recibido: 300, averiado: 0 }], docs_extra: ['conduce'],
    entrega: { tipo: 'incompleta', nota: '', faltantes: 1, sobrantes: 0 },
    historial: { fecha: HOY + 'T13:00:00-04:00', referencia: 'REC - PLASTIFAR SA - 19/10', proveedor: 'PLASTIFAR SA', almacen: '101', usuario: 'Pedro (mini app)', placa: t.placa, chofer: t.chofer,
      hora_llegada: '08:01', hora_salida: '', documentos: t.factura + ', conduce', total_esperado: 800, total_recibido: 780, diferencia_global: -20, total_averias: 5 } } });
  s.copias.push({ seq: 10, tipo: 'rec.entrega', rec_id: recId, almacen: '101', datos: { rec_id: recId, almacen: '101',
    historial: { fecha: HOY + 'T14:00:00-04:00', referencia: 'REC - PLASTIFAR SA - 19/10', proveedor: 'PLASTIFAR SA', almacen: '101', usuario: 'Compras: Carla', documentos: 'Sobrante aceptado por Compras' } } });
  const r10 = recoger();
  assert.equal(r10.copias, 3, JSON.stringify(r10));
  const det10 = detalle(recId);
  assert.deepEqual(det10.map((x) => [x.Cantidad_Recibida_Logistica, x.Cantidad_Averiada]), [[480, 5], [300, 0]], 'lo recibido en Q y lo averiado en K');
  assert.equal(det10[1].Comentario_Linea, 'No esperado – autorizado por Compras (Carla)', 'el comentario del no esperado');
  const tr10 = JSON.parse(header(recId).Transporte_Datos);
  assert.deepEqual(tr10.docs, [t.factura, 'conduce'], 'el conduce se suma a los documentos');
  const hist = gas.hojas.get('WMS_Logistica_Historial').objetos().filter((x) => x['Conteo ID'] === recId);
  assert.equal(hist.length, 2, 'dos filas del historial: la llegada y la decisión de Compras');
  assert.deepEqual([hist[0].Usuario, hist[0].Documentos, hist[0]['Total Esperado'], hist[0]['Total Recibido'], hist[0]['Diferencia Global'], hist[0]['Total Averías'], hist[0]['Hora Llegada']],
    ['Pedro (mini app)', t.factura + ', conduce', 800, 780, -20, 5, '08:01'], 'la fila de la llegada con las 16 columnas de Logística');
  assert.equal(hist[0]['URLs Fotos'].split('\n').length, 1, 'con la URL de la foto del turno');
  assert.deepEqual([hist[1].Usuario, hist[1].Documentos], ['Compras: Carla', 'Sobrante aceptado por Compras']);
  assert.equal(header(recId).HoraLlegada, '', 'la col. L sigue vacía');
  // C4 (corte 3): la entrada del ERP ligada por el servicio: P con el entryID del SIC, Q «Exportado ERP» y la fila del historial.
  s.copias.push({ seq: 11, tipo: 'rec.entrada_erp', rec_id: recId, almacen: '101', datos: { rec_id: recId, almacen: '101',
    entrada: { id: 10104600, base: 'DPE', fecha: HOY, factura: t.factura, orden: '10102374', fuente: 'referencia', referencia: recId },
    entrada_erp_datos: [{ doc: 'Entrada SIC', entryID: '10104600', fileUrl: null, fuente: 'servicio de recepción: ligada por referencia', base: 'DPE', fecha: HOY }],
    estado_logistica: 'Exportado ERP',
    historial: { fecha: HOY + 'T15:00:00-04:00', referencia: 'REC - PLASTIFAR SA - 19/10', proveedor: 'PLASTIFAR SA', almacen: '101', usuario: 'servicio de recepción', documentos: 'Entrada ERP 10104600 ligada por referencia' } } });
  const r11 = recoger();
  assert.equal(r11.copias, 1, JSON.stringify(r11));
  assert.deepEqual(JSON.parse(header(recId).EntradaERP_Datos).map((x) => [x.doc, x.entryID]), [['Entrada SIC', '10104600']], 'C4: la col. P con el número de la entrada del SIC');
  assert.equal(header(recId).Estado_Logistica, 'Exportado ERP', 'y el paso de Logística cerrado');
  const hist11 = gas.hojas.get('WMS_Logistica_Historial').objetos().filter((x) => x['Conteo ID'] === recId);
  assert.deepEqual([hist11.length, hist11[2].Usuario, hist11[2].Documentos], [3, 'servicio de recepción', 'Entrada ERP 10104600 ligada por referencia'], 'la fila del historial de la entrada');
  // C5 (corte 3): la fila de la diferencia llega a WMS_Diferencias y se actualiza en su sitio.
  const filaDif = { DifID: 'dif-1', ConteoID: recId, RecuentoID: rctId, Proveedor: 'PLASTIFAR SA', AlmacenID: '101', ArticuloID: '1248', Descripcion: 'BANDEJA #1', UMB: 'PAQUETE', Cantidad: -1, ImpactoRD: -1022.35,
    StockSIC: 30, Fisico: 29, ContadoPor: 'Pedro', FechaMedida: HOY + 'T12:00:00-04:00', Estado: 'Persistente', Actualizado: HOY + 'T12:00:00-04:00',
    RecibidoSinSIC: 100, SinEntradaSIC: recId + ' · 100 el 19/10 · sin entrada en el SIC' };
  s.copias.push({ seq: 12, tipo: 'diferencia.fila', rec_id: recId, almacen: '101', datos: { dif_id: 'dif-1', fila: filaDif } });
  s.copias.push({ seq: 13, tipo: 'diferencia.fila', rec_id: recId, almacen: '101', datos: { dif_id: 'dif-1', fila: Object.assign({}, filaDif, { Estado: 'Ajustada', Motivo: 'Compra recibida sin entrada en el SIC', DecididoPor: 'Ana', ReferenciaSIC: 'AJ-100' }) } });
  const r12 = recoger();
  assert.equal(r12.copias, 2, JSON.stringify(r12));
  const difs = gas.hojas.get('WMS_Diferencias').objetos().filter((x) => x.DifID === 'dif-1');
  assert.deepEqual([difs.length, difs[0].Estado, difs[0].ReferenciaSIC, difs[0].ContadoPor, difs[0].RecibidoSinSIC], [1, 'Ajustada', 'AJ-100', 'Pedro', 100], 'una sola fila por DifID, con el último estado y lo recibido sin entrada en el SIC (29/10)');
  gas.cache.set('wms_tok_t9', JSON.stringify({ id: '7', almacenes: ['101'], vistas: ['recepcion'], verMoneda: false, verIA: false }));
  const lista = gas.correr('diferenciasListar("t9", "101", "todas")');
  assert.deepEqual([lista.filas.length, lista.filas[0].DifID, lista.transporte], [1, 'dif-1', 'HTTP'], 'el módulo lista la pestaña del almacén');
  // Etapa 5 (E7, D1): quién decide, aprueba o investiga llega del servicio (funciones en sincronizar) y el WMS lo comprueba antes de mandar.
  assert.deepEqual([lista.usuario.puedeDecidir, lista.usuario.puedeAprobar, lista.usuario.puedeInvestigar], [false, false, false], 'Pedro (ALMACEN, sin función) no decide, no aprueba, no investiga: la lista lo dice');
  assert.throws(() => gas.correr('diferenciaDecidir("t9", "decidir", "dif-1", { motivo_id: "OTRO", salida: "ajuste", texto: "se cayó una tarima" })'), /auditor/, 'y el WMS no manda la decisión al servicio');
  s.funciones = { '7': [{ funcion: 'auditor', almacenes: '' }] };
  const rFun = recoger();
  assert.equal(gas.cache.get('turnos_funciones'), JSON.stringify(s.funciones), 'las funciones quedan en la caché del WMS en cada vuelta (' + JSON.stringify(rFun) + ')');
  const lista2 = gas.correr('diferenciasListar("t9", "101", "todas")');
  assert.deepEqual([lista2.usuario.puedeDecidir, lista2.usuario.puedeInvestigar, lista2.usuario.puedeAprobar], [true, true, false], 'con la función auditor decide e investiga, no aprueba');
  const detDif = gas.correr('diferenciaDetalle("t9", "dif-1")');
  assert.deepEqual([detDif.fila.Estado, detDif.evidencia.conteo && detDif.evidencia.conteo.stock, detDif.evidencia.recuento && detDif.evidencia.recuento.conteoId], ['Ajustada', 30, rctId], 'el detalle trae la evidencia del conteo y del recuento desde WMS_Conteos_Detalle');
  s.copiasAplicadas.clear(); gas.props.delete('TURNOS_COPIAS_APLICADAS');
  recoger();
  assert.equal(gas.hojas.get('WMS_Logistica_Historial').objetos().filter((x) => x['Conteo ID'] === recId).length, 3, 'repetir las copias no duplica el historial');
  assert.deepEqual(JSON.parse(header(recId).EntradaERP_Datos).length, 1, 'ni pisa la col. P');
  assert.equal(gas.hojas.get('WMS_Diferencias').objetos().filter((x) => x.DifID === 'dif-1').length, 1, 'ni duplica la diferencia');
  // 29/10: la dirección del QR de la OC llega como copia oc.enlace (la única vez con el código en claro) y vive en WMS_OC_Enlaces; revocar la reemplaza.
  s.copias.push({ seq: 14, tipo: 'oc.enlace', rec_id: null, almacen: '101', datos: { orden: '10102374', almacen: '101', url: 'http://127.0.0.1:8080/oc/10102374-abcDEF12345678xy', creado_en: HOY + 'T16:00:00-04:00', revocaciones: 0, revocado: false } });
  s.copias.push({ seq: 15, tipo: 'oc.enlace', rec_id: null, almacen: '101', datos: { orden: '10102374', almacen: '101', url: 'http://127.0.0.1:8080/oc/10102374-NUEVO0000000000x', creado_en: HOY + 'T16:05:00-04:00', revocaciones: 1, revocado: true } });
  const r14 = recoger();
  assert.equal(r14.copias, 2, JSON.stringify(r14));
  const enlacesOc = gas.hojas.get('WMS_OC_Enlaces').objetos().filter((x) => String(x.OrdenID) === '10102374');
  assert.deepEqual([enlacesOc.length, enlacesOc[0].URL, enlacesOc[0].Revocaciones], [1, 'http://127.0.0.1:8080/oc/10102374-NUEVO0000000000x', 1], 'una fila por OC y almacén, con la dirección nueva tras revocar');
});

test('corte 2: con el almacén en modo miniapp la cola del WMS es de solo lectura para los turnos del servicio; los manuales se atienden aquí', () => {
  const { gas, s, filas, recoger } = preparar();
  s.atencion = { 101: 'miniapp', 202: 'wms', 203: 'wms' };
  s.agregar();
  recoger();
  assert.equal(gas.props.get('TURNOS_ATENCION'), JSON.stringify(s.atencion), 'el modo de atención queda en las propiedades');
  gas.cache.set('wms_tok_t7', JSON.stringify({ id: '7', almacenes: ['101'], verMoneda: false, verIA: false }));
  assert.equal(gas.correr('turnosCola("t7", "101")').atencion, 'miniapp');
  // F7: la cola se retira para el almacén en la mini app: el turno del servicio no se lista, se cuenta; «Camión salió» se niega.
  const colaMini = gas.correr('turnosCola("t7", "101")');
  assert.deepEqual([colaMini.turnos.length, colaMini.enPatio.filter((t) => t.delServicio).length, JSON.stringify(colaMini.delServicio)], [0, 0, '{"espera":1,"atencion":0,"patio":0}'],
    'el turno del servicio no se lista ni en patio: se cuenta como en espera: ' + JSON.stringify({ turnos: colaMini.turnos.map((t) => [t.numero, t.estado, t.delServicio, t.origen]), patio: colaMini.enPatio.map((t) => [t.numero, t.delServicio]), delServicio: colaMini.delServicio }));
  assert.throws(() => gas.correr('turnoSalida("t7", ' + JSON.stringify(filas()[0].TurnoID) + ')'), /mini app/, 'la salida de un turno del servicio se marca en la mini app');
  assert.throws(() => gas.correr('turnoAtender("t7", ' + JSON.stringify(filas()[0].TurnoID) + ')'), /mini app/);
  assert.throws(() => gas.correr('turnoCancelar("t7", ' + JSON.stringify(filas()[0].TurnoID) + ', "motivo largo")'), /mini app/);
  const m = gas.correr('turnoRegistrarManual("t7", "101", ' + JSON.stringify({ chofer: 'Pedro Pérez', placa: 'A123456', placaMotivo: '', placaMotivoTexto: '', factura: 'M-1' }) + ')');
  assert.equal(gas.correr('turnoAtender("t7", ' + JSON.stringify(m.turno.turnoId) + ')').estado, 'En atención', 'el turno manual sí se atiende en el WMS');
  const colaManual = gas.correr('turnosCola("t7", "101")');
  assert.deepEqual([colaManual.turnos.length, colaManual.turnos[0].origen, colaManual.delServicio.espera], [1, 'Encargado', 1], 'F7: solo el manual se lista; el del servicio sigue contado');
  gas.cache.set('wms_tok_t1', JSON.stringify({ id: '1', almacenes: ['101', '202', '203'], verMoneda: false, verIA: false }));
  assert.equal(gas.correr('turnosCola("t1", "202")').atencion, 'wms');
});

// ── Contra el servicio Python de verdad ────────────────────────────────────
function puertoLibre() {
  return new Promise((ok) => { const srv = net.createServer().listen(0, '127.0.0.1', () => { const p = srv.address().port; srv.close(() => ok(p)); }); });
}

test('contra el servicio Python real en esta PC: registra por la página, recoge y confirma una vez', async () => {
  const puerto = await puertoLibre();
  const py = path.resolve(__dirname, '..', 'turnos', '.venv', 'Scripts', 'python.exe');
  const proc = spawn(py, [path.join(__dirname, 'servicio_de_prueba.py'), String(puerto), CLAVE], { stdio: ['ignore', 'pipe', 'pipe'] });
  try {
    const codigos = await new Promise((ok, mal) => {
      let txt = '';
      proc.stdout.on('data', (d) => { txt += d; if (txt.includes('\n')) ok(JSON.parse(txt.split('\n')[0])); });
      proc.on('exit', (c) => mal(new Error('el servicio salió con ' + c)));
      setTimeout(() => mal(new Error('el servicio no arrancó')), 20000);
    });
    const base = 'http://127.0.0.1:' + puerto;
    for (let i = 0; i < 40; i++) {                      // espera a que Waitress escuche
      try { if ((await fetch(base + '/api/v1/salud', { headers: { 'X-Turnos-Clave': CLAVE } })).ok) break; } catch (e) { /* aún no */ }
      await new Promise((r) => setTimeout(r, 250));
    }
    // Uno con placa, otro sin placa (motivo) y un tercero con 15 fotos (se baja en dos vueltas).
    for (const [i, placa, nFotos] of [[0, 'L421883', 1], [1, '', 1], [2, 'L421885', 15]]) {
      const fd = new FormData();
      fd.append('envio_id', crypto.randomUUID());
      fd.append('chofer', 'Chofer Real ' + i);
      fd.append('placa', placa);
      fd.append('placa_motivo', placa ? '' : 'NO_SE_VE');
      fd.append('factura', '6231-233' + i);
      for (let k = 0; k < nFotos; k++) fd.append('fotos', new Blob([jpg((i + 1) * 10 + k)], { type: 'image/jpeg' }), 'f' + k + '.jpg');
      const r = await fetch(base + '/t/101-' + codigos['101'], { method: 'POST', body: fd });
      assert.equal(r.status, 201, await r.text());
    }
    const { gas, filas } = preparar();
    gas.props.set('TURNOS_URL', base);
    gas.http = httpReal;
    const r1 = gas.correr('turnosRecoger()');
    assert.deepEqual([r1.vistos, r1.escritos, r1.confirmados, r1.errores.length], [3, 3, 3, 0], JSON.stringify(r1));
    let f = filas();
    assert.deepEqual(f.map((x) => x.NumeroTurno), ['1', '2', '3']);
    assert.equal(f[1].Placa, '');
    assert.equal(f[1].PlacaMotivo, 'No se ve la placa');
    assert.equal(f[0].FacturaProveedor, '6231-2330');
    assert.equal('NCF' in f[0], false, 'la pestaña ya no tiene NCF');
    assert.equal(pendientesDe(f[2]).length, 5, 'del tercero quedaron 5 pendientes: la vuelta bajó 1 + 1 + 10 = 12');
    const cab = { headers: { 'X-Turnos-Clave': CLAVE } };
    const servicioT3 = async () => (await fetch(base + '/api/v1/turnos/' + f[2].ServicioID, cab)).json();
    assert.equal((await servicioT3()).fotos_completas_en, null, 'el servicio sabe que faltan fotos');
    const r2 = gas.correr('turnosRecoger()');
    assert.deepEqual([r2.vistos, r2.escritos, r2.fotosCompletadas, r2.errores.length], [0, 0, 5, 0], 'la segunda vuelta solo completa fotos');
    f = filas();
    assert.equal(pendientesDe(f[2]).length, 0);
    assert.ok((await servicioT3()).fotos_completas_en, 'y el servicio ya las da por completas');
    const entregados = await (await fetch(base + '/api/v1/turnos?estado=entregado', cab)).json();
    assert.deepEqual(entregados.turnos.map((t) => t.wms_id).sort(), f.map((x) => x.TurnoID).sort(), 'el servicio guarda el TurnoID de cada fila');
    gas.props.set('TURNOS_API_CLAVE', 'otra-clave');
    const r3 = gas.correr('turnosRecoger()');
    assert.match(r3.errores[0], /HTTP 401/, 'con otra clave el servicio no entrega nada');
  } finally {
    proc.kill();
  }
});
