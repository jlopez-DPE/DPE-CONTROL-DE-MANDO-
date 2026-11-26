/**
 * ============================================================================
 * SEGUIMIENTO DE TRASLADOS (Controller_Traslados.gs)
 * ============================================================================
 *
 * QUÉ RESPONDE
 *
 *   Qué salió de un almacén y no ha entrado en el otro. Los dos circuitos en la
 *   misma tabla:
 *     · entre almacenes de la misma empresa  (clases 5, 10, 13)
 *     · entre empresas, DPE ↔ OPT            (clases 27, 28, 29, 30)
 *
 * POR RENGLÓN, NO POR DOCUMENTO
 *
 *   Un traslado de doce códigos puede tener once perfectos y uno que entró con
 *   el código de al lado. Sumando el documento, eso se cancela y nadie lo ve.
 *   De las 145 salidas entre empresas de 2026, 14 parecían «sin recibir» y
 *   todas habían llegado: detrás había clases equivocadas, códigos cambiados y
 *   entradas duplicadas. Por eso cada fila es un documento y un código.
 *
 * DE DÓNDE SALEN LAS REGLAS
 *
 *   El pareo entre empresas es `_expConciliarInter_` del Expediente: la misma
 *   función, no una copia. Si mañana mejora allá, mejora aquí. Lo propio de este
 *   módulo es el recorrido de los traslados internos —que se parean por
 *   documento y código, sin ambigüedad— y cómo se nombra cada estado.
 *
 * LO QUE NO HACE
 *
 *   No convierte a unidades del master: cada renglón va en las unidades de su
 *   código, que es como se ve en el ERP. La conversión sirve para comparar un
 *   dependiente con su master, y aquí la salida y la entrada son el mismo código
 *   salvo cuando alguien lo cambió, que es justo lo que se quiere ver.
 */

var TRAS_DIAS_RECIBIR = 31;      // hasta aquí se busca la entrada de una salida
var TRAS_MAX_DIAS = 180;         // rango máximo del reporte
var TRAS_TOL = 0.001;            // menos de esto es residuo de decimales

/** Los estados que no dejan mercancía en el aire: el documento está mal, el inventario no. */
var TRAS_DOCUMENTAL = { 'CUADRA': 1, 'CUADRA CON CLASE EQUIVOCADA': 1, 'CUADRA EN VARIAS ENTRADAS': 1,
                        'RECIBIDO TARDE': 1, 'CORREGIDO EN LA MISMA EMPRESA': 1, 'SALIDA CON OTRA CLASE': 1 };
/** Los que sí: algo salió y no está. */
var TRAS_ABIERTO = { 'SIN RECIBIR': 1, 'EN TRÁNSITO': 1, 'RECIBIDO INCOMPLETO': 1, 'CÓDIGO CAMBIADO': 1,
                     'RECIBIDO DE MÁS': 1, 'ENTRADA SIN SALIDA': 1, 'ENTRADA DUPLICADA': 1 };

function _trasRed_(n) { return Math.round((parseFloat(n) || 0) * 1000) / 1000; }
function _trasDia_(f) { var p = String(f).substring(0, 10).split('-'); return Math.round(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000); }
function _trasDias_(a, b) { return (!a || !b) ? null : _trasDia_(b) - _trasDia_(a); }
function _trasSumar_(f, n) { var d = new Date(String(f).substring(0, 10) + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().substring(0, 10); }
function _trasDdMm_(f) { var p = String(f || '').substring(0, 10).split('-'); return p.length === 3 ? p[2] + '/' + p[1] : String(f || ''); }

/**
 * Los renglones del kardex que hacen falta: traslados internos, traslados entre
 * empresas y —solo para el pareo entre empresas— las salidas de otras clases que
 * podrían explicar una entrada huérfana.
 */
function _trasSql_(desde, hasta, config) {
  var finRec = _trasSumar_(hasta, TRAS_DIAS_RECIBIR);
  var iniRec = _trasSumar_(desde, -TRAS_DIAS_RECIBIR);
  var sel = function (emp, base, tipo) {
    return "SELECT '" + emp + "' AS Empresa, '" + tipo + "' AS Tipo, CAST(m.MovimientoID AS varchar(30)) AS Mov, " +
           "CAST(m.DocumentoID AS varchar(30)) AS Doc, CONVERT(varchar(10), m.Fecha, 120) AS Fecha, dt.AlmacenID AS Alm, " +
           "dt.ClaseMovimientoID AS Clase, cm.Accion, cm.Nombre, dt.ArticuloID AS Codigo, ABS(dt.Cantidad) AS Cant, " +
           "ISNULL(a.Nombre, '') AS Producto " +
           "FROM " + base + ".dbo.TinvMovimientosDetalle dt WITH (NOLOCK) " +
           "JOIN " + base + ".dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = dt.MovimientoID " +
           "JOIN " + base + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = dt.ClaseMovimientoID " +
           "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = dt.ArticuloID " +
           "WHERE dt.AlmacenID NOT IN (0,204) AND dt.Cantidad <> 0 ";
  };
  // NADA se acota por almacén en la consulta: la salida del 101 y su entrada en
  // el 203 son el mismo traslado, y pidiendo solo el 101 llegaría media historia
  // —47 renglones salían «sin recibir» habiendo llegado—. El almacén filtra
  // después, sobre el traslado ya pareado.
  var interno = function (emp, base) {
    return sel(emp, base, 'I') + " AND dt.ClaseMovimientoID IN (5,10,13) " +
           "AND m.Fecha >= '" + iniRec + "' AND m.Fecha < DATEADD(day, 1, '" + finRec + "')";
  };
  var inter = function (emp, base) {
    return sel(emp, base, 'X') + " AND dt.ClaseMovimientoID IN (27,28,29,30) " +
           "AND m.Fecha >= '" + iniRec + "' AND m.Fecha < DATEADD(day, 1, '" + finRec + "')";
  };
  var otras = function (emp, base) {
    return sel(emp, base, 'O') + " AND cm.Accion = 'Salida' AND dt.ClaseMovimientoID NOT IN (5,6,10,13,26,27,28,29,30) " +
           "AND m.Fecha >= '" + iniRec + "' AND m.Fecha < DATEADD(day, 1, '" + finRec + "')";
  };
  return [interno('DPE', config.dbDpe), interno('OPT', config.dbSic),
          inter('DPE', config.dbDpe), inter('OPT', config.dbSic),
          otras('DPE', config.dbDpe), otras('OPT', config.dbSic)].join(' UNION ALL ');
}

/**
 * Traslados internos, renglón a renglón: la salida y la entrada llevan el mismo
 * DocumentoID, así que no hay que adivinar. Lo único que se decide es el estado.
 */
function _trasInternos_(rows, desde, hasta, hoy) {
  var porLinea = {}, orden = [];
  rows.filter(function (r) { return String(r.Tipo) === 'I'; }).forEach(function (r) {
    var c = cleanID_(r.Codigo), k = r.Empresa + '|' + r.Doc + '|' + c;
    if (!porLinea[k]) {
      porLinea[k] = { empresa: String(r.Empresa), doc: String(r.Doc), codigo: c, producto: String(r.Producto || ''),
                      entre_empresas: false, origen: null, destino: null, clase_salida: '', clase_entrada: '',
                      fecha_envio: '', fecha_recepcion: '', enviado: 0, recibido: 0, entradas: 0, hallazgos: [] };
      orden.push(k);
    }
    var d = porLinea[k], cant = parseFloat(r.Cant) || 0, f = String(r.Fecha).substring(0, 10), alm = parseInt(r.Alm, 10);
    if (String(r.Accion) === 'Salida') {
      d.enviado += cant; d.origen = alm; d.clase_salida = String(r.Clase);
      if (!d.fecha_envio || f < d.fecha_envio) d.fecha_envio = f;
    } else {
      d.recibido += cant; d.destino = alm; d.clase_entrada = String(r.Clase); d.entradas++;
      if (!d.fecha_recepcion || f > d.fecha_recepcion) d.fecha_recepcion = f;
    }
  });
  return orden.map(function (k) { return porLinea[k]; }).filter(function (d) {
    return d.fecha_envio >= desde && d.fecha_envio <= hasta;
  }).map(function (d) {
    var pend = _trasRed_(d.enviado - d.recibido), dias = _trasDias_(d.fecha_envio, d.fecha_recepcion);
    var estado;
    if (!d.enviado && d.recibido) estado = 'ENTRADA SIN SALIDA';
    else if (Math.abs(pend) <= TRAS_TOL) estado = d.entradas > 1 ? 'CUADRA EN VARIAS ENTRADAS' : (dias !== null && dias > EXPEDIENTE_DIAS_TRANSITO ? 'RECIBIDO TARDE' : 'CUADRA');
    else if (d.recibido <= TRAS_TOL) estado = (hoy && _trasDias_(d.fecha_envio, hoy) <= EXPEDIENTE_DIAS_TRANSITO) ? 'EN TRÁNSITO' : 'SIN RECIBIR';
    else if (pend < 0) estado = 'RECIBIDO DE MÁS';
    else estado = 'RECIBIDO INCOMPLETO';
    d.estado = estado; d.pendiente = pend; d.dias = dias;
    d.ruta = (d.origen === null ? '?' : d.origen) + ' a ' + (d.destino === null ? '?' : d.destino);
    return d;
  });
}

/**
 * Traslados entre empresas: el pareo lo hace `_expConciliarInter_`, que ya sabe
 * de clases equivocadas, códigos cambiados, entradas duplicadas y salidas de
 * otra clase. Aquí solo se leen sus enlaces y se nombra el estado de cada línea.
 */
function _trasEntreEmpresas_(rows, desde, hasta, hoy) {
  if (typeof _expConciliarInter_ !== 'function') return [];
  var lineas = [], otras = [], nombres = {};
  rows.forEach(function (r) {
    var c = cleanID_(r.Codigo);
    if (String(r.Producto || '')) nombres[c] = String(r.Producto);
    var base = { empresa: String(r.Empresa), mov: String(r.Mov), doc: String(r.Doc), fecha: String(r.Fecha).substring(0, 10),
                 alm: parseInt(r.Alm, 10), clase: String(r.Clase), nombre: String(r.Nombre || ''), codigo: c, cant: parseFloat(r.Cant) || 0 };
    if (String(r.Tipo) === 'X') { base.accion = String(r.Accion); lineas.push(base); }
    else if (String(r.Tipo) === 'O') otras.push(base);
  });
  var res = _expConciliarInter_(lineas, otras);
  var out = [];

  (res.salidas || []).forEach(function (s) {
    if (s.fecha < desde || s.fecha > hasta) return;
    Object.keys(s.arts).sort().forEach(function (c) {
      var enviado = s.arts[c], rem = s.rem[c] || 0;
      var enlaces = (s.enlaces || []).filter(function (l) { return l.codigo === c; });
      var cambios = (s.cambios || []).filter(function (x) { return x.codigo_salida === c; });
      var entrada = (enlaces[0] || cambios[0] || {}).entrada || null;
      var recibidoTarde = enlaces.some(function (l) { return l.via === 'tarde'; });
      var claseMal = enlaces.some(function (l) { return l.entrada && EXPEDIENTE_CONCILIA_ESPERADA[s.clase] &&
                                                        String(l.entrada.clase) !== EXPEDIENTE_CONCILIA_ESPERADA[s.clase]; });
      var recibido = _trasRed_(enviado - rem);
      var estado, hallazgos = [];
      if (s.lectura === 'misma_empresa') { estado = 'CORREGIDO EN LA MISMA EMPRESA'; hallazgos.push('La entrada la hizo la misma empresa, no la otra.'); }
      else if (cambios.length) {
        estado = 'CÓDIGO CAMBIADO';
        cambios.forEach(function (x) { hallazgos.push('Entró como ' + x.codigo_entrada + ' (' + _trasRed_(x.cant) + ') con el ' + (x.entrada ? x.entrada.doc : '?') + '.'); });
      } else if (rem > TRAS_TOL && recibido > TRAS_TOL) estado = 'RECIBIDO INCOMPLETO';
      else if (rem > TRAS_TOL) estado = (hoy && _trasDias_(s.fecha, hoy) <= EXPEDIENTE_DIAS_TRANSITO) ? 'EN TRÁNSITO' : 'SIN RECIBIR';
      else if (recibidoTarde) estado = 'RECIBIDO TARDE';
      else if (claseMal) {
        estado = 'CUADRA CON CLASE EQUIVOCADA';
        hallazgos.push('Salió con la clase ' + s.clase + ' y entró con la ' + (entrada ? entrada.clase : '?') +
                       '; para esa salida corresponde la ' + EXPEDIENTE_CONCILIA_ESPERADA[s.clase] + '.');
      }
      else estado = enlaces.length > 1 ? 'CUADRA EN VARIAS ENTRADAS' : 'CUADRA';
      out.push({ empresa: s.empresa, doc: s.doc, codigo: c, producto: nombres[c] || '', entre_empresas: true,
                 origen: s.alm, destino: entrada ? entrada.alm : null, clase_salida: s.clase, clase_entrada: entrada ? entrada.clase : '',
                 fecha_envio: s.fecha, fecha_recepcion: entrada ? entrada.fecha : '', doc_entrada: entrada ? entrada.doc : '',
                 enviado: _trasRed_(enviado), recibido: recibido, pendiente: _trasRed_(rem),
                 dias: entrada ? _trasDias_(s.fecha, entrada.fecha) : null, estado: estado, hallazgos: hallazgos,
                 ruta: s.empresa + ' a ' + (entrada ? entrada.empresa : '?') });
    });
  });

  // Entradas que nadie explicó. La lectura de `_expConciliarInter_` es del
  // DOCUMENTO: si una sola de sus doce líneas la explicó una salida de otra
  // clase, el documento entero queda como 'otra_clase'. Por eso aquí se decide
  // renglón por renglón, y lo que ya salió en la fila de su salida no se repite.
  (res.entradas || []).forEach(function (e) {
    if (!e.lectura || e.fecha < desde || e.fecha > hasta) return;
    Object.keys(e.arts).sort().forEach(function (c) {
      var rem = e.rem[c] || 0;
      var explicado = (e.otras || []).filter(function (o) { return o.codigo === c; });
      var enlazado = (e.enlaces || []).filter(function (l) { return l.codigo === c; });
      var cambiado = (e.cambios || []).filter(function (x) { return x.codigo_entrada === c; });
      var duplicada = e.lectura === 'duplicada', misma = e.lectura === 'misma_empresa';
      // Ya contada del lado de su salida: no se duplica la fila.
      if (!duplicada && !misma && !explicado.length && (enlazado.length || cambiado.length) && rem <= TRAS_TOL) return;
      var estado = duplicada ? 'ENTRADA DUPLICADA'
        : misma ? 'CORREGIDO EN LA MISMA EMPRESA'
        : explicado.length ? 'SALIDA CON OTRA CLASE'
        : rem > TRAS_TOL ? 'ENTRADA SIN SALIDA' : null;
      if (!estado) return;
      var hallazgos = [];
      if (duplicada && e.duplica) hallazgos.push('El ' + e.duplica.doc + ' del ' + _trasDdMm_(e.duplica.fecha) + ' ya había entrado lo mismo.');
      if (misma) hallazgos.push('La entró la misma empresa que la sacó.');
      explicado.forEach(function (o) {
        hallazgos.push(o.salida.empresa + ' lo sacó con el ' + o.salida.doc + ', clase ' + o.salida.clase + ' «' + o.salida.nombre + '», el ' + _trasDdMm_(o.salida.fecha) + '.');
      });
      if (estado === 'ENTRADA SIN SALIDA') hallazgos.push('Entró sin que ninguna salida de la otra empresa lo justifique.');
      out.push({ empresa: e.empresa, doc: e.doc, codigo: c, producto: nombres[c] || '', entre_empresas: true, entrada: true,
                 origen: null, destino: e.alm, clase_salida: '', clase_entrada: e.clase,
                 fecha_envio: '', fecha_recepcion: e.fecha, doc_entrada: e.doc,
                 enviado: 0, recibido: _trasRed_(e.arts[c]), pendiente: 0, dias: null,
                 estado: estado, hallazgos: hallazgos, ruta: '? a ' + e.alm });
    });
  });
  return out;
}

/**
 * El reporte. Filtros: fechaInicio, fechaFin, sucursal (opcional, solo afecta a
 * los traslados internos), texto (código o nombre) y soloAbiertos.
 */
function getReporteTraslados_(filtros) {
  filtros = filtros || {};
  var config = getDbConfig_();
  var hoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd');
  var desde = String(filtros.fechaInicio || '').substring(0, 10) || _trasSumar_(hoy, -30);
  var hasta = String(filtros.fechaFin || '').substring(0, 10) || hoy;
  var avisos = [];
  if (desde > hasta) { var t = desde; desde = hasta; hasta = t; avisos.push('El rango estaba al revés: se invirtió para poder calcular.'); }
  if (_trasDias_(desde, hasta) > TRAS_MAX_DIAS) {
    throw new Error('El rango tiene ' + _trasDias_(desde, hasta) + ' días y el máximo es ' + TRAS_MAX_DIAS + '. Acorte el rango.');
  }
  var suc = String(filtros.sucursal || '').trim();
  var almacenes = suc === '101' || suc === '102' ? [101, 102] : suc ? [parseInt(suc, 10)] : [];

  var rows = ejecutarConsultaSQL_(_trasSql_(desde, hasta, config)) || [];
  var data = _trasInternos_(rows, desde, hasta, hoy).concat(_trasEntreEmpresas_(rows, desde, hasta, hoy));

  var texto = String(filtros.texto || '').trim().toUpperCase();
  if (texto.length > 2) {
    data = data.filter(function (d) { return d.codigo.indexOf(texto) >= 0 || String(d.producto).toUpperCase().indexOf(texto) >= 0; });
  }
  if (almacenes.length) {
    // El traslado entero, lo toque por donde lo toque: la salida del 101 y la
    // entrada en el 202 son la misma fila y cualquiera de las dos puntas cuenta.
    data = data.filter(function (d) {
      return almacenes.indexOf(d.origen) >= 0 || almacenes.indexOf(d.destino) >= 0;
    });
  }
  if (String(filtros.soloAbiertos) === 'true' || filtros.soloAbiertos === true) {
    data = data.filter(function (d) { return TRAS_ABIERTO[d.estado]; });
  }

  data.sort(function (a, b) {
    var fa = a.fecha_envio || a.fecha_recepcion, fb = b.fecha_envio || b.fecha_recepcion;
    return fa < fb ? 1 : fa > fb ? -1 : (a.doc < b.doc ? 1 : -1);
  });

  var abiertos = data.filter(function (d) { return TRAS_ABIERTO[d.estado]; });
  var documental = data.filter(function (d) { return TRAS_DOCUMENTAL[d.estado] && d.estado !== 'CUADRA'; });
  var docs = {}, docsAbiertos = {};
  data.forEach(function (d) { docs[d.empresa + '|' + d.doc] = 1; });
  abiertos.forEach(function (d) { docsAbiertos[d.empresa + '|' + d.doc] = 1; });
  var conFecha = data.filter(function (d) { return d.dias !== null && d.dias >= 0; });
  var mediaDias = conFecha.length ? Math.round(conFecha.reduce(function (s, d) { return s + d.dias; }, 0) / conFecha.length * 10) / 10 : 0;
  var viejo = abiertos.reduce(function (m, d) { var x = _trasDias_(d.fecha_envio, hoy); return x > m ? x : m; }, 0);

  return {
    kpis: {
      'Renglones': data.length,
      'Documentos': Object.keys(docs).length,
      'Renglones abiertos': abiertos.length,
      'Documentos abiertos': Object.keys(docsAbiertos).length,
      'Con error de documento': documental.length,
      'Días promedio en recibir': mediaDias,
      'El más viejo sin recibir (días)': viejo
    },
    avisos: avisos,
    data: data.map(function (d) {
      return {
        '01_FECHA': d.fecha_envio || '',
        '02_DOC': d.doc,
        '03_EMPRESA': d.empresa,
        '04_TIPO': d.entre_empresas ? 'Entre empresas' : 'Entre almacenes',
        '05_RUTA': d.ruta,
        '06_CODIGO': d.codigo,
        '07_PRODUCTO': d.producto,
        '08_ENVIADO': _trasRed_(d.enviado),
        '09_RECIBIDO': _trasRed_(d.recibido),
        '10_PENDIENTE': _trasRed_(d.pendiente),
        '11_FECHA_REC': d.fecha_recepcion || '',
        '12_DIAS': d.dias === null || d.dias === undefined ? '' : d.dias,
        '13_DOC_ENTRADA': d.doc_entrada && d.doc_entrada !== d.doc ? d.doc_entrada : '',
        '14_CLASES': d.clase_salida + (d.clase_entrada ? ' → ' + d.clase_entrada : ''),
        '15_ESTADO': d.estado,
        '16_LECTURA': (d.hallazgos || []).join(' ')
      };
    })
  };
}
