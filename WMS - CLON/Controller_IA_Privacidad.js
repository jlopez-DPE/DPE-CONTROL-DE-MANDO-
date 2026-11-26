/**
 * Controller_IA_Privacidad.gs — el maquillaje antes de la IA y la traducción de vuelta
 * ════════════════════════════════════════════════════════════════════════════
 * La capa de IA (Controller_IA.gs) nunca manda el reporte a NVIDIA: manda un
 * DIGESTO donde nada de la empresa se lee tal cual.
 *
 *  1) _iaMascara_: cambia cada dato de la empresa por una FICHA local, en las
 *     columnas y también dentro de los textos del sistema:
 *        productos → Producto-N      códigos de artículo → Art-N
 *        clases    → Clase-N         líneas y marcas     → Linea-N
 *        almacenes → Almacen-N       empresas            → Empresa-N
 *        proveedores, clientes, usuarios → Proveedor-N, Cliente-N, Usuario-N
 *        documentos → Doc-N          conteos del WMS → Conteo-N     NCF → NCF-N
 *     Lo que escribió el personal (observaciones, motivos, citas) NO viaja:
 *     viaja solo su lectura (qué declara: cruce, error, provisional…). Quita
 *     enlaces, correos, teléfonos y cédulas; pone los montos en bandas, o los
 *     quita sin permiso de moneda. La leyenda (ficha → valor real) no sale del
 *     servidor: Controller_IA la usa para devolverle al usuario la respuesta con
 *     los productos, almacenes y documentos de verdad.
 *  2) _iaVerificarValores_: barrera sobre VALORES. Aborta si en lo que va a salir
 *     queda un enlace, un correo, un NCF, un ID de conteo, un número de
 *     documento, un monto exacto, un almacén, el nombre de la empresa o un
 *     producto, clase, línea, proveedor, cliente o usuario de la leyenda.
 *  3) _iaDigestoPropio_: los reportes con digesto y prompt propios (Cartera,
 *     Expediente, Auditoría de Recepciones). Si el módulo no está instalado,
 *     devuelve null y el reporte sigue por el digesto genérico, que usa la
 *     misma máscara.
 *
 * Lo que viaja sin ficha: cantidades, fechas, días, porcentajes, unidades de
 * medida, estados y el vocabulario del propio motor (causas, pruebas, veredictos).
 * ════════════════════════════════════════════════════════════════════════════
 */

var IA_FICHAS = ['Producto', 'Art', 'Clase', 'Linea', 'Almacen', 'Empresa', 'Proveedor', 'Cliente', 'Usuario', 'Vehiculo', 'Doc', 'Conteo', 'NCF'];
// Fichas cuyo valor real es un nombre: además de la columna, se buscan dentro del texto.
var IA_FICHAS_NOMBRE = { Producto: 1, Clase: 1, Linea: 1, Proveedor: 1, Cliente: 1, Usuario: 1 };
// Las dos empresas, con los nombres con que aparecen en los textos. El orden fija la ficha.
var IA_EMPRESAS = [['DPE', ['D Plásticos Edison', 'D Plasticos Edison', 'Plásticos Edison', 'Plasticos Edison', 'DPlasticos']],
                   ['OPT', ['Optimar']]];
var IA_ALMACENES = ['101', '102', '202', '203'];
// Un número de almacén seguido de una unidad es una cantidad: «102 fardos».
var IA_UNIDADES = 'unidades|unidad|und|uds|fardos|fardo|cajas|caja|paquetes|paquete|pqs|pq|bultos|bulto|rollos|rollo|docenas|docena|piezas|pieza|sacos|saco|galones|galon|libras|libra|lbs';
var IA_ES_FICHA = /^\[?(Producto|Art|Clase|Linea|Almacen|Empresa|Proveedor|Cliente|Usuario|Vehiculo|Doc|Conteo|NCF)-\d+\]?$|^\[omitido\]$/;

// Después de «cliente», «colaborador», «validado por»…, estas palabras no son un nombre:
// «DEVOLUCION COMPLETA CLIENTE NO LA RECIBO» conserva su sentido.
var IA_NO_NOMBRE = /^(no|ni|la|lo|las|los|el|de|del|que|se|y|o|a|al|en|con|por|para|fue|ya|le|les|su|sus|un|una|es|sin|pero|porque|mismo|misma|este|esta|ese|esa|nos|me|te|cuando|como|donde)$/i;
// Palabras que anuncian a una PERSONA o un cliente: lo que sigue se omite si va en mayúscula.
var IA_GUIA_PERSONA = /\b(clientes?|proveedor(?:es)?|suplidor(?:es)?|se[ñn]ora?|sra?\.|lic\.|licda\.|ing\.|colaborador(?:a|es)?|emplead[oa]s?|chofer|vendedor(?:a)?|supervisor(?:a)?|encargad[oa]|digitador(?:a)?|cajer[oa]|ayudante|despachador(?:a)?|auxiliar|a\s+nombre\s+de|solicitud(?:\s+de)?|(?:validad|autorizad|aprobad|solicitad|firmad|recibid|entregad|realizad|hech|enviad|reportad)[oa]s?\s+por|a\s+cargo\s+de)\s*[:,]?\s+/i;
// Palabras que anuncian un NEGOCIO: lo que sigue se omite aunque vaya en minúscula.
var IA_GUIA_NEGOCIO = /\b(colmados?|farmacias?|supermercados?|super\s+mercados?|mini\s*markets?|minimarkets?|ferreter[íi]as?|cafeter[íi]as?|restaurantes?|bodegas?|importadoras?|distribuidoras?|almacenes|tiendas?|panader[íi]as?|reposter[íi]as?|licorer[íi]as?|hotel(?:es)?|cl[íi]nicas?|hospital(?:es)?|comercial)\s*[:,]?\s+/i;
var IA_NO_NEGOCIO = /^(se|que|y|con|por|para|a|al|en|fue|le|les|lo|no|ni|nos|pero|porque|ya|cuando|donde|como|c[oó]digo|factura|fact|ruta|su|sus|un|una|es|son|era|trajo|devolvi[oó]|compr[oó]|pag[oó]|recibi[oó]|entreg[oó]|pidi[oó]|solicit[oó]|ajuste|salida|entrada|cambio)$/i;
// Cuentas de la hoja de usuarios que son un área, no una persona: no se buscan en el texto.
var IA_NO_PERSONA = /^(admin|administrador|inventario|almac[eé]n|logistica|log[ií]stica|compras|gerencia|finanzas|recepci[oó]n|despacho|supervisor|auditor|conteo|operador|usuario|prueba|test)\b/i;

// Columnas, por su nombre sin prefijo numérico, sin guion bajo inicial, sin acentos y en minúsculas.
var IA_CLAVE_LIBRE    = /^(observacion|observaciones|obs|obs_entrada|obs_salida|cita|motivo|motivos|comentario|comentarios|concepto|nota_usuario)$/;
var IA_CLAVE_PRODUCTO = /^(producto|productos|prod|descripcion|desc|desc_det|nombre|nombre_articulo|articulo_nombre|nombremaster|master_nombre|item)$/;
var IA_CLAVE_CLASE    = /^(clase|clases|claseart|clasif|clasificacion|categoria)$/;
var IA_CLAVE_LINEA    = /^(linea|lineas|marca)$/;
var IA_CLAVE_ALMACEN  = /^(almacen|almacenes|alm|alm_par|sucursal|sucursal_factura|suc|bodega|edificio|destino|origen|ruta)$/;
var IA_CLAVE_EMPRESA  = /^(empresa|emp|compania)$/;
var IA_CLAVE_VEHICULO = /^(vehiculo|placa)$/;
var IA_CLAVE_DOC      = /^(doc|docs|documento|documentos|doc_entrada|doc_salida|docs_entrada|docs_salida|entrada|entry_ids|orden|factura|facturas|factura_wms|fac|devolucion|envio|mov|movid|movimiento|pedido|ped|pedido_gemelo|factura_gemela|packing|recepcion|transaccion|referencia|ref|serie|cnf|ncf)$/;
var IA_CLAVE_ART      = /^(codigo|cod|articulo|master|socio|original)$/;
var IA_CLAVE_CONTEO   = /^(conteo|conteoid|tarea|conteo_padre)$/;
var IA_CLAVE_ENLACE   = /escaneada|foto|url|archivo|link/;
var IA_CLAVE_FUERA    = /^(id|familia|prefijo)$/;

function _iaClaveNormal_(k) {
  return String(k).replace(/^\d+_/, '').replace(/^_+/, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}

/**
 * La lectura de un texto que escribió el personal, sin el texto: qué declara.
 * Usa el lector del Expediente (26 reglas) o, si no está, las familias de la Cartera.
 */
function _iaClasificarTexto_(t) {
  var s = String(t == null ? '' : t).trim();
  if (!s) return '';
  if (typeof _expExtraer_ === 'function') {
    try {
      var tipos = [];
      _expExtraer_(s, { exacto: true }).forEach(function (c) { if (tipos.indexOf(c.tipo) < 0) tipos.push(c.tipo); });
      if (tipos.length) return tipos.join(', ');
    } catch (e) {}
  }
  if (typeof _carteraCategoria_ === 'function') {
    var cat = _carteraCategoria_(s);
    if (cat && cat !== 'Sin clasificar') return cat;
  }
  return 'sin lectura';
}

/**
 * La máscara de un digesto. Una por llamada: el mismo producto o la misma
 * factura recibe siempre la misma ficha dentro del digesto.
 * opciones: { conDinero: false } quita los montos en vez de ponerlos en banda;
 * { leyenda: {} } comparte la leyenda; { nombres: [] } reemplaza la lista de
 * personas de la hoja de usuarios.
 */
function _iaMascara_(opciones) {
  opciones = opciones || {};
  var leyenda = opciones.leyenda || {};
  var conDinero = opciones.conDinero !== false;
  var mapa = {}, cuenta = {}, nombres = [], almacenes = IA_ALMACENES.slice(), articulos = [];

  function registrarNombre(texto, ficha) {
    if (String(texto).length < 4) return;
    var patron = String(texto).replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s+');
    nombres.push({ largo: String(texto).length, ficha: ficha,
                   re: new RegExp('(^|[^\\wÁÉÍÓÚÑáéíóúñ])' + patron + '(?![\\wÁÉÍÓÚÑáéíóúñ])', 'gi') });
    nombres.sort(function (a, b) { return b.largo - a.largo; });
  }

  function ficha(tipo, valor) {
    var real = String(valor == null ? '' : valor).replace(/\s+/g, ' ').trim();
    if (!real || real === '—' || real === '-') return real;
    var k = tipo + '|' + real.toUpperCase();
    if (!mapa[k]) {
      cuenta[tipo] = (cuenta[tipo] || 0) + 1;
      mapa[k] = tipo + '-' + cuenta[tipo];
      leyenda[mapa[k]] = real;
      if (IA_FICHAS_NOMBRE[tipo]) registrarNombre(real, mapa[k]);
      if (tipo === 'Almacen' && almacenes.indexOf(real) < 0) almacenes.push(real);
      if (tipo === 'Art' && /^[0-9A-Za-z]{4,}$/.test(real)) { articulos.push(real); articulos.sort(function (a, b) { return b.length - a.length; }); }
    }
    return mapa[k];
  }

  // Las empresas primero: Empresa-1 es DPE y Empresa-2 es OPT en todos los digestos.
  IA_EMPRESAS.forEach(function (e) { var f = ficha('Empresa', e[0]); e[1].forEach(function (n) { registrarNombre(n, f); }); });
  function empresa(v) {
    var s = String(v).trim();
    if (/^dpe$|pl[aá]sticos/i.test(s)) return ficha('Empresa', 'DPE');
    if (/^opt$|optimar/i.test(s)) return ficha('Empresa', 'OPT');
    return ficha('Empresa', s);
  }
  // Las personas de la hoja de usuarios del WMS se cambian por su ficha donde aparezcan.
  var conocidos = opciones.nombres !== undefined ? opciones.nombres : _iaNombresConocidos_();
  (conocidos || []).forEach(function (x) { ficha('Usuario', x); });

  // Parte un texto en [palabra, espacio, palabra, …] y dice cuántas palabras seguidas forman el nombre.
  function tomarNombre(resto, esNombre, conectores) {
    var palabras = resto.split(/(\s+)/);
    var tomadas = 0, corte = 0, cierre = '', i = 0;
    while (i < palabras.length && tomadas < 4) {
      var w = palabras[i] || '';
      var limpia = w.replace(/[,.;:()«»"!?]+$/, '');
      var puntuacion = w.substring(limpia.length);
      if (tomadas > 0 && !puntuacion && conectores.test(limpia) && palabras[i + 2]) { i += 2; continue; }
      if (!limpia || /^[(«"\[]/.test(limpia) || IA_ES_FICHA.test(limpia) || !esNombre(limpia)) break;
      tomadas++; corte = i + 1; cierre = puntuacion;
      if (puntuacion) break;
      i += 2;
    }
    return { tomadas: tomadas, cierre: cierre, cola: palabras.slice(corte).join('') };
  }

  // Lo que sigue a «cliente», «colaborador», «a nombre de», «validado por»… si va en mayúscula.
  function personas(t) {
    var m = IA_GUIA_PERSONA.exec(t);
    if (!m) return t;
    var antes = t.substring(0, m.index + m[0].length);
    var resto = t.substring(m.index + m[0].length);
    // Un número suelto es cantidad («al cliente 1 fardo»); de 4 dígitos en adelante, código de cliente.
    var n = tomarNombre(resto, function (w) { return !IA_NO_NOMBRE.test(w) && (/^[A-ZÁÉÍÓÚÑ]/.test(w) || /^\d{4,}$/.test(w)); }, /^(de|del|la|los|las|y)$/i);
    if (n.tomadas) return antes + '[omitido]' + n.cierre + personas(n.cola);
    // «hacer llegar a cliente cuando tengamos ruta cercana (CASA LOS MELLIZOS)»
    var entre = /^(clientes?|proveedor|suplidor|se[ñn]or)/i.test(m[1]) ? /^([^.;()\n]{0,60})\(([^()]{3,50})\)/.exec(resto) : null;
    if (entre && /^[A-ZÁÉÍÓÚÑ0-9]/.test(entre[2].trim()) && !IA_ES_FICHA.test(entre[2].trim())) {
      return antes + entre[1] + '([omitido])' + personas(resto.substring(entre[0].length));
    }
    return antes + personas(resto);
  }

  // Lo que sigue a «colmado», «farmacia», «importadora»…, en mayúscula o no; y el nombre
  // que va delante de «mini market» («NICANOR MINI MARKET»).
  function negocios(t) {
    t = t.replace(/(^|[\s,.;:(])([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ]{2,})(\s+)(mini\s*market|minimarket|supermercado|market)\b/gi, function (x, previo, nombre, esp, negocio) {
      return IA_NO_NEGOCIO.test(nombre) || IA_NO_NOMBRE.test(nombre) || /^(mini|super)$/i.test(nombre) ? x : previo + '[omitido]' + esp + negocio;
    });
    var partes = [], m;
    while ((m = IA_GUIA_NEGOCIO.exec(t))) {
      var antes = t.substring(0, m.index + m[0].length);
      var resto = t.substring(m.index + m[0].length);
      var n = tomarNombre(resto, function (w) { return !IA_NO_NEGOCIO.test(w) && !/^\d+([.,]\d+)?$/.test(w); }, /^(de|del|el|la|los|las|y)$/i);
      partes.push(n.tomadas ? antes + '[omitido]' + n.cierre : antes);
      t = n.tomadas ? n.cola : resto;
    }
    return partes.join('') + t;
  }

  // Los almacenes, cuando el texto dice que lo son: «(almacén 101, …)», «el 102», «101+102»,
  // «101 a 203», «(101: -0.05)». Un número suelto es cantidad: «el ERP entró 202 más».
  function almacenesEnTexto(t, enClave) {
    var ids = almacenes.join('|');
    if (enClave) {
      return String(t).replace(new RegExp('(^|[^\\d])(' + ids + ')(?!\\d)', 'g'), function (x, previo, id) {
        return previo + (/[A-Za-z]$/.test(previo) ? '_' : '') + ficha('Almacen', id);
      });
    }
    var cantidad = '(?!\\d|[.,]\\d)(?!\\s*(?:' + IA_UNIDADES + '|m[aá]s|menos)\\b)';
    t = String(t).replace(new RegExp('\\b(almac[eé]n(?:es)?|sucursal(?:es)?|edificios?|bodegas?|alm\\.?|libros?|el|del|al|desde|hacia|entre)(\\s*(?:#|n[º°o]\\.?|:)?\\s*)(' + ids + ')' + cantidad, 'gi'),
                          function (x, g, sep, id) { return g + sep + ficha('Almacen', id); });
    t = t.replace(new RegExp('(^|[^\\d.,\\-\\/A-Za-z#])(' + ids + ')(?=\\s*(?:\\+|↔|:(?!\\d))|\\s+(?:a|y)\\s+(?:' + ids + ')(?!\\d)|\\s*,\\s*(?:' + ids + ')(?!\\d))', 'g'),
                  function (x, previo, id) { return previo + ficha('Almacen', id); });
    var siguiente = new RegExp('((?:Almacen|Empresa)-\\d+)(\\s*(?:\\+|↔|,|\\s(?:a|y)\\s)\\s*)(' + ids + ')(?!\\d|[.,]\\d)', 'g'), antes;
    do { antes = t; t = t.replace(siguiente, function (x, f, sep, id) { return f + sep + ficha('Almacen', id); }); } while (t !== antes);
    return t;
  }
  function clave(k) {
    return almacenesEnTexto(String(k).replace(/\b(DPE|OPT)\b/g, function (x) { return ficha('Empresa', x); }), true);
  }

  function texto(valor) {
    if (valor === null || valor === undefined) return valor;
    var t = String(valor);
    t = t.replace(/https?:\/\/\S+|www\.[\w-]+\.\S+/gi, '[enlace]');
    t = t.replace(/[\w.+-]+@[\w-]+\.[a-z]{2,}[\w.]*/gi, '[correo]');
    t = t.replace(/\b\d{3}-\d{7}-\d\b/g, '[cédula]');
    t = t.replace(/\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b/g, '[teléfono]');
    // Lo que escribió el personal y el motor cita: «…su propia observación dice: «entrada provisional»».
    t = t.replace(/(:\s*|\bpor\s+|\(\s*)«[^»]*»/g, '$1«texto del ERP»');
    nombres.forEach(function (n) { t = t.replace(n.re, function (x, previo) { return previo + n.ficha; }); });
    t = t.replace(/\b(DPE|OPT)\b/gi, function (x) { return ficha('Empresa', x.toUpperCase()); });
    t = t.replace(/(?:[−-]\s?)?RD\$\s?[−-]?[\d,]+(?:\.\d+)?/g, function (x) {
      var v = parseFloat(x.replace(/[−]/g, '-').replace(/[^\d.-]/g, ''));
      return conDinero && !isNaN(v) ? _iaBandaMonto_(v) : '[monto]';
    });
    t = t.replace(/\b[A-Z]{2,4}-\d{8}-\d{2,4}(?:-\d+)?\b/g, function (x) { return ficha('Conteo', x); });
    t = t.replace(/\b[BE]\d{10,12}\b/g, function (x) { return ficha('NCF', x); });
    t = t.replace(/\b00\d{10}\b/g, function (x) { return ficha('Art', x); });
    // Un código corto (1611, 1615) no tiene forma propia: se cambian los que el digesto ya
    // conoce como artículo, aunque vayan sueltos («revisar juntos 1611 y 1615»).
    articulos.forEach(function (c) {
      t = t.replace(new RegExp('(^|[^0-9A-Za-z.,])' + c + '(?![0-9A-Za-z]|[.,]\\d)', 'g'), function (x, previo) { return previo + ficha('Art', c); });
    });
    // «FACT.203-10027903»: el guion no protege a un número de 6 dígitos o más.
    t = t.replace(/(^|[^\d\/.,])#?(\d{6,})(?![\d\/]|[.,]\d)/g, function (x, previo, n) { return previo + ficha('Doc', n); });
    t = t.replace(/\b(facturas?|fact\.?|ordene?s?|orden|pedidos?|recepci[óo]n|entradas?|salidas?|movimientos?|mov\.?|documentos?|doc\.?|env[íi]os?|conduces?|notas?|devoluci[óo]n|transacci[óo]n|c[óo]digo(?:\s+(?:de\s+)?cliente)?|n[º°o]\.)(\s*[#:]*\s*[#:]?\s*)(\d{4,5})\b/gi,
                  function (x, g, sep, n) { return /^(19|20)\d\d$/.test(n) ? x : g + sep + ficha('Doc', n); });
    t = t.replace(/#(\d{4,5})\b/g, function (x, n) { return ficha('Doc', n); });
    t = almacenesEnTexto(t, false);
    return personas(negocios(t));
  }

  // En una columna de documento, cualquier número de 4 dígitos o más es el documento.
  function docs(v) {
    return texto(v).replace(/(^|[^\d\/.,A-Za-z-])(\d{4,5})(?![\d\/-]|[.,]\d)/g, function (x, previo, n) { return previo + ficha('Doc', n); });
  }

  function almacen(v) {
    if (Array.isArray(v)) return v.map(almacen);
    if (typeof v === 'number' && Math.floor(v) === v && v >= 100 && v <= 999) return ficha('Almacen', String(v));
    var s = String(v);
    if (/^\s*\d{3}\s*$/.test(s)) return ficha('Almacen', s.trim());
    (s.match(/(^|[^\d])(\d{3})(?!\d)/g) || []).forEach(function (x) { ficha('Almacen', x.replace(/\D/g, '')); });
    return texto(s);
  }

  function escalar(v) {
    if (typeof v === 'string') return texto(v);
    if (typeof v === 'number' && isFinite(v)) {
      if (Math.floor(v) === v && Math.abs(v) >= 1e7) return ficha('Doc', v);
      return Math.round(v * 1000) / 1000;
    }
    return v;
  }

  // Primera pasada: los nombres de un objeto entran a la leyenda antes de cambiar ningún texto,
  // para que un producto que aparece en una lectura ya tenga su ficha.
  function registrar(v, kl) {
    if (Array.isArray(v)) { v.forEach(function (x) { registrar(x, kl); }); return; }
    if (v && typeof v === 'object') { Object.keys(v).forEach(function (k) { registrar(v[k], _iaClaveNormal_(k)); }); return; }
    if (v === null || v === undefined || v === '' || !kl || IA_CLAVE_LIBRE.test(kl) || _iaEsMoneyKey_(kl)) return;
    var esTexto = typeof v === 'string' && !/^-?[\d.,]+$/.test(v.trim());
    if (esTexto && /proveedor|suplidor/.test(kl)) ficha('Proveedor', v);
    else if (esTexto && /cliente/.test(kl)) ficha('Cliente', v);
    else if (esTexto && (_iaEsUserKey_(kl) || /chofer|conductor/.test(kl))) ficha('Usuario', v);
    else if (esTexto && IA_CLAVE_PRODUCTO.test(kl)) ficha('Producto', v);
    else if (esTexto && IA_CLAVE_CLASE.test(kl)) ficha('Clase', v);
    else if (esTexto && IA_CLAVE_LINEA.test(kl)) ficha('Linea', v);
    else if (IA_CLAVE_ALMACEN.test(kl) && /^\s*\d{3}\s*$/.test(String(v))) ficha('Almacen', String(v).trim());
    // Los códigos de artículo también, para cambiarlos después dentro de los textos aunque sean
    // cortos (1611, 1615) y vengan varios juntos («1615, 001015030001»).
    else if (IA_CLAVE_ART.test(kl)) String(v).split(/[\s,;]+/).forEach(function (c) { if (/^[0-9A-Za-z]{4,}$/.test(c) && /\d/.test(c)) ficha('Art', c); });
  }

  function par(k, v) {
    var kl = _iaClaveNormal_(k);
    var nombre = clave(/cliente/.test(kl) ? String(k).replace(/clientes?/gi, 'contraparte') : k);
    if (v === null || v === undefined || v === '') return [nombre, v];
    if (IA_CLAVE_LIBRE.test(kl)) {
      var lee = Array.isArray(v) ? v.map(_iaClasificarTexto_).join(' · ') : (typeof v === 'object' ? '' : _iaClasificarTexto_(v));
      return lee ? [nombre + '_lee', lee] : null;
    }
    if (IA_CLAVE_ALMACEN.test(kl) && (Array.isArray(v) || typeof v !== 'object')) return [nombre, almacen(v)];
    if (v && typeof v === 'object' && !(Array.isArray(v) && IA_CLAVE_DOC.test(kl))) return [nombre, convertir(v)];
    if (_iaEsMoneyKey_(kl)) {
      var n = parseFloat(v);
      return isNaN(n) || !conDinero ? null : [nombre, _iaBandaMonto_(n)];
    }
    // Nombres y enlaces solo si el valor es texto: «Registradas en el ERP antes de recibirse: 85»
    // y «Sin factura escaneada: 46» son recuentos, no un usuario ni un archivo.
    var esTexto = typeof v === 'string' && !/^-?[\d.,]+$/.test(v.trim());
    if (esTexto && IA_CLAVE_EMPRESA.test(kl)) return [nombre, empresa(v)];
    if (esTexto && /proveedor|suplidor/.test(kl)) return [nombre, ficha('Proveedor', v)];
    if (/cliente/.test(kl)) return [nombre, esTexto ? ficha('Cliente', v) : escalar(v)];
    if (esTexto && (_iaEsUserKey_(kl) || /chofer|conductor/.test(kl))) return [nombre, ficha('Usuario', v)];
    if (esTexto && IA_CLAVE_VEHICULO.test(kl)) return [nombre, ficha('Vehiculo', v)];
    if (esTexto && IA_CLAVE_ENLACE.test(kl)) return [nombre, 'sí'];
    if (IA_CLAVE_FUERA.test(kl)) return null;
    if (esTexto && IA_CLAVE_PRODUCTO.test(kl)) return [nombre, ficha('Producto', v)];
    if (esTexto && IA_CLAVE_CLASE.test(kl)) return [nombre, ficha('Clase', v)];
    if (esTexto && IA_CLAVE_LINEA.test(kl)) return [nombre, ficha('Linea', v)];
    if (IA_CLAVE_ART.test(kl) && (typeof v === 'string' || typeof v === 'number')) return [nombre, ficha('Art', v)];
    if (IA_CLAVE_CONTEO.test(kl) && typeof v === 'string') return [nombre, /^[A-Z]{2,4}-\d{8}/.test(v) ? ficha('Conteo', v) : texto(v)];
    if (IA_CLAVE_DOC.test(kl)) {
      if (typeof v === 'number') return [nombre, Math.floor(v) === v && Math.abs(v) >= 1e5 ? ficha('Doc', v) : v];
      if (typeof v === 'string') return [nombre, docs(v)];
      if (Array.isArray(v)) return [nombre, v.map(function (x) { return typeof x === 'string' ? docs(x) : escalar(x); })];
    }
    return [nombre, escalar(v)];
  }

  function convertir(v) {
    if (Array.isArray(v)) return v.map(convertir);
    if (v && typeof v === 'object') {
      var o = {};
      Object.keys(v).forEach(function (k) { var p = par(k, v[k]); if (p) o[p[0]] = p[1]; });
      return o;
    }
    return escalar(v);
  }

  return {
    ficha: ficha, texto: texto, docs: docs, almacen: almacen, empresa: empresa, escalar: escalar, clave: clave, par: par,
    registrar: function (v) { registrar(v, ''); },
    objeto: function (v) { registrar(v, ''); return convertir(v); },
    leyenda: leyenda,
    banda: function (v) { var n = parseFloat(v); return conDinero && !isNaN(n) ? _iaBandaMonto_(n) : undefined; }
  };
}


/**
 * Los nombres y usuarios de la hoja WMS_Usuarios ([0] ID, [1] Nombre): quien ajusta o
 * cuenta aparece en las observaciones sin palabra que lo anuncie («Ramiro Pablo Modelo -
 * Discrepancia»). Se guardan seis horas en caché. Las cuentas de área no entran.
 */
var IA_CACHE_NOMBRES = 'ia_nombres_wms_v1';
function _iaNombresConocidos_() {
  try {
    var cache = CacheService.getScriptCache();
    var guardado = cache.get(IA_CACHE_NOMBRES);
    if (guardado) return JSON.parse(guardado);
    var hoja = getWmsSheet_().getSheetByName('WMS_Usuarios');
    if (!hoja) return [];
    var nombres = [];
    var agregar = function (x) {
      var v = String(x || '').replace(/\s+/g, ' ').trim();
      if (v.length >= 5 && !/^\d+$/.test(v) && !IA_NO_PERSONA.test(v) && nombres.indexOf(v) < 0) nombres.push(v);
    };
    hoja.getDataRange().getValues().slice(1).forEach(function (r) {
      agregar(r[0]);
      var p = String(r[1] || '').replace(/\s+/g, ' ').trim().split(' ');
      if (p.length < 2) return;
      agregar(p.join(' '));
      agregar(p[0] + ' ' + p[1]);
      agregar(p[0] + ' ' + p[p.length - 1]);
    });
    cache.put(IA_CACHE_NOMBRES, JSON.stringify(nombres), 21600);
    return nombres;
  } catch (e) {
    return [];
  }
}


/** Lo que nunca puede quedar en un VALOR del digesto. */
var IA_VALORES_PROHIBIDOS = [
  ['un enlace', /https?:\/\/|www\.[\w-]+\./i],
  ['un correo', /[\w.+-]+@[\w-]+\.[a-z]{2,}/i],
  ['un NCF', /\b[BE]\d{10,12}\b/],
  ['un ID de conteo del WMS', /\b[A-Z]{2,4}-\d{8}-\d{2,4}\b/],
  ['un teléfono o una cédula', /\b\d{3}-\d{3}-\d{4}\b|\b\d{3}-\d{7}-\d\b/],
  ['un número de documento o de código', /(^|[^\d\/.,])\d{6,}(?![\d\/]|[.,]\d)/],
  ['el nombre de la empresa', /\b(DPE|OPT)\b|optimar|pl[aá]sticos\s+edison/i],
  ['un almacén', /almac[eé]n(?:es)?\s+\d{3}\b|\b\d{3}\s?\+\s?\d{3}\b/i]
];

/**
 * BARRERA sobre valores: aborta antes de llamar a la IA. El mensaje dice qué y
 * dónde, nunca el valor.
 */
function _iaVerificarValores_(obj, leyenda) {
  var almacenes = IA_ALMACENES.slice();
  var nombres = [];
  Object.keys(leyenda || {}).forEach(function (t) {
    var tipo = t.split('-')[0], real = String(leyenda[t]);
    if (tipo === 'Almacen' && almacenes.indexOf(real) < 0) almacenes.push(real);
    if (IA_FICHAS_NOMBRE[tipo] && real.length >= 5) {
      nombres.push(new RegExp('(^|[^\\wÁÉÍÓÚÑáéíóúñ])' + real.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s+') + '(?![\\wÁÉÍÓÚÑáéíóúñ])', 'i'));
    }
  });
  var ids = almacenes.join('|');
  var reAlmacen = new RegExp('\\b(almac[eé]n(?:es)?|sucursal(?:es)?|edificios?)\\s*(?:#|:)?\\s*(' + ids + ')(?!\\d)|(^|[^\\d.,])(' + ids + ')\\s*[+↔]|[+↔]\\s*(' + ids + ')(?!\\d)|\\((' + ids + '):', 'i');
  var reAlmacenClave = new RegExp('(^|[^\\d])(' + ids + ')(?!\\d)');
  (function revisar(v, ruta) {
    if (Array.isArray(v)) { v.forEach(function (x, i) { revisar(x, ruta + '[' + i + ']'); }); return; }
    if (v && typeof v === 'object') {
      Object.keys(v).forEach(function (k) {
        if (_iaEsMoneyKey_(k) && typeof v[k] === 'number') throw new Error("Barrera IA: monto exacto en '" + k + "' (" + ruta + ')');
        if (reAlmacenClave.test(k.replace(/^\d+_/, '')) || /\b(DPE|OPT)\b/.test(k)) throw new Error('Barrera IA: un almacén o una empresa en el nombre de una columna (' + ruta + ')');
        if (/^(almacen|almacenes|alm|sucursal|suc|edificio|destino|origen)$/.test(_iaClaveNormal_(k)) && typeof v[k] === 'number') throw new Error('Barrera IA: un almacén en ' + ruta + '.' + k);
        revisar(v[k], ruta + '.' + k);
      });
      return;
    }
    if (typeof v === 'number') {
      if (Math.floor(v) === v && Math.abs(v) >= 1e7) throw new Error('Barrera IA: un número de documento en ' + ruta);
      return;
    }
    if (typeof v !== 'string') return;
    IA_VALORES_PROHIBIDOS.forEach(function (p) { if (p[1].test(v)) throw new Error('Barrera IA: ' + p[0] + ' en ' + ruta); });
    if (reAlmacen.test(v)) throw new Error('Barrera IA: un almacén en ' + ruta);
    nombres.forEach(function (re) { if (re.test(v)) throw new Error('Barrera IA: un producto, clase, proveedor, cliente o usuario en ' + ruta); });
  })(obj, 'raíz');
}


/**
 * Los reportes que arman su propio digesto y su propio prompt. Devuelve
 * { digesto, leyenda, system, user } o null si el tipo no tiene uno instalado.
 */
function _iaDigestoPropio_(tipo, kpis, data, extra, opciones) {
  var dg = null, pr = null;
  if (tipo === 'cartera' && typeof _carteraDigestoIA_ === 'function') {
    dg = _carteraDigestoIA_(kpis, data, opciones);
    pr = _carteraPromptIA_(dg.digesto);
  } else if (tipo === 'expediente' && typeof _expDigestoIA_ === 'function' && extra && extra.ficha) {
    dg = _expDigestoIA_(kpis, extra, opciones);
    pr = _expPromptIA_(dg.digesto);
  } else if (tipo === 'audit_erp' && typeof _recepDigestoIA_ === 'function') {
    dg = _recepDigestoIA_(kpis, data, opciones);
    pr = _recepPromptIA_(dg.digesto);
  }
  if (!dg) return null;
  return { digesto: dg.digesto, leyenda: dg.leyenda || {}, system: pr.system, user: pr.user };
}
