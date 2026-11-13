/* captura.js - La captura a ciegas en la mini app (corte 2, F7): conteo de existencia, recuento y llegada; la decisión; la navegación (atrás).
 *
 * Solo presentación e interacción; las reglas viven en el servidor (conteos.py, llegada.py, diferencias.py).
 * Una lista de productos con uno abierto a la vez; cada línea se guarda sola contra el mismo endpoint de
 * «guardar avance» (cabecera X-Requested-With: fetch → respuesta JSON). El verde significa «guardado», nunca
 * «cantidad correcta»: nada aquí mira el esperado ni el stock, porque la página no los trae.
 *
 * Lo prueba turnos/banco_render.js con un DOM de mentira; en el navegador, al tamaño de un celular.
 */
(function (raiz) {
  'use strict';
  var TG = (raiz.Telegram && raiz.Telegram.WebApp) || null;

  function enTelegram() { return !!(TG && TG.initData); }

  function vibrar(tipo) {
    try {
      if (TG && TG.HapticFeedback && typeof TG.HapticFeedback.notificationOccurred === 'function') {
        TG.HapticFeedback.notificationOccurred(tipo === 'success' ? 'success' : 'error');
        return 'telegram';
      }
      if (raiz.navigator && typeof raiz.navigator.vibrate === 'function') {
        raiz.navigator.vibrate(tipo === 'success' ? [30] : [60, 40, 60]);
        return 'navigator';
      }
    } catch (e) { /* sin vibración */ }
    return '';
  }

  /* El tema: el de Telegram si estamos dentro (themeParams + colorScheme); si no, prefers-color-scheme o ?tema=. */
  function tema() {
    var html = raiz.document && raiz.document.documentElement;
    if (!html) return null;
    if (enTelegram() && html.classList) html.classList.add('en-telegram');
    if (!TG) return null;
    var p = TG.themeParams || {}, mapa = { bg_color: '--fondo', secondary_bg_color: '--tarjeta', text_color: '--texto', hint_color: '--sombra', button_color: '--azul', button_text_color: '--azul-texto' };
    var puestos = 0;
    for (var k in mapa) {
      if (p[k] && html.style && typeof html.style.setProperty === 'function') { html.style.setProperty(mapa[k], p[k]); puestos++; }
    }
    if (TG.colorScheme && typeof html.setAttribute === 'function' && !html.getAttribute('data-tema')) html.setAttribute('data-tema', TG.colorScheme === 'dark' ? 'oscuro' : 'claro');
    try { if (typeof TG.expand === 'function') TG.expand(); if (typeof TG.ready === 'function') TG.ready(); } catch (e) { /* nada */ }
    return { puestos: puestos, esquema: TG.colorScheme || '' };
  }

  function num(v) {
    var s = String(v == null ? '' : v).trim().replace(',', '.');
    if (s === '') return null;
    var n = Number(s);
    return isNaN(n) ? NaN : n;
  }
  function g(n) { return String(Math.round(n * 10000) / 10000); }
  function todos(sel, base) { return Array.prototype.slice.call((base || raiz.document).querySelectorAll(sel)); }
  function uno(sel, base) { return (base || raiz.document).querySelector(sel); }
  function texto(el, t) { if (el) el.textContent = t; }

  /* ── la captura ─────────────────────────────────────────────────────────── */
  function Captura(cfg) {
    var yo = this;
    this.cfg = cfg;
    this.doc = cfg.document || raiz.document;
    // fetch tiene que llamarse con window como this: si se llama como método de otro objeto, el navegador lanza «Illegal invocation» (21/10).
    this.fetch = cfg.fetch || (typeof raiz.fetch === 'function' ? raiz.fetch.bind(raiz) : null);
    this.reintentoMs = cfg.reintentoMs == null ? 3000 : cfg.reintentoMs;
    this.productos = todos('[data-producto]', this.doc).map(function (el) {
      return { el: el, m: el.getAttribute('data-m'), nombre: (uno('.p-nombre', el) || {}).textContent || el.getAttribute('data-m'), estado: el.getAttribute('data-estado') || 'sin_contar',
               pendiente: false, intentos: 0, temporizador: null };
    });
    this.abierto = null;
    this.enviando = {};
    this.vibraciones = [];
    this.resumen = null;                 // la llegada (21/10): lo que el servidor dice antes de confirmar
    this.decisiones = {};                // master -> bonificacion | devuelto
    this.unoALaVez = !!cfg.unoALaVez;    // etapa 5: solo se ve el producto abierto (los demás, por el buscador o «anterior / siguiente»)
    this.form = uno(cfg.formSel || 'form[data-captura-form]', this.doc);
    this.productos.forEach(function (p) { yo._enlazar(p); });
    var buscar = uno('#buscar', this.doc);
    if (buscar) buscar.addEventListener('input', function () { yo.filtrar(buscar.value); });
    var ant = uno('#btn-anterior', this.doc), sig = uno('#btn-siguiente', this.doc);
    if (ant) ant.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); yo.anterior(); });
    if (sig) sig.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); yo.siguiente(); });
    var fin = uno('#btn-finalizar', this.doc);
    if (fin) fin.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); yo.finalizar(); });
    var rev = uno('#btn-revisar', this.doc), conf = uno('#btn-confirmar', this.doc);
    if (rev) rev.addEventListener('click', function () { yo.cerrarPanel(); yo.irAlPrimero(function (p) { return yo.esCero(p); }); });
    if (conf) conf.addEventListener('click', function () { yo.confirmar(); });
    this.productos.forEach(function (p) { yo._refrescarEstado(p, p.estado); });
    this.actualizar();
    this._telegram();
    if (cfg.abrirPrimero !== false) {
      var primero = this.siguienteSinContar(null);
      if (primero) this.abrir(primero, false);
    }
  }

  Captura.prototype._enlazar = function (p) {
    var yo = this, cab = uno('.p-cab', p.el);
    if (cab) cab.addEventListener('click', function () { yo.abrir(p, true); });
    todos('input[data-captura]', p.el).forEach(function (i) {
      i.addEventListener('input', function () { yo._recalcular(p); });
      i.addEventListener('keydown', function (ev) { if (ev && (ev.key === 'Enter' || ev.keyCode === 13)) { if (ev.preventDefault) ev.preventDefault(); yo.guardar(p); } });
    });
    todos('button[data-paso]', p.el).forEach(function (b) {
      b.addEventListener('click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        var campo = uno('input[name="' + b.getAttribute('data-para') + '"]', p.el);
        if (!campo) return;
        var v = num(campo.value); v = (v == null || isNaN(v)) ? 0 : v;
        v = Math.max(0, v + Number(b.getAttribute('data-paso')));
        campo.value = g(v);
        yo._recalcular(p);
      });
    });
    var mas = uno('[data-mas-pres]', p.el), pres = uno('.p-pres', p.el);
    if (mas && pres) mas.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); pres.classList.toggle('abierta'); var f = uno('input', pres); if (f && pres.classList.contains('abierta')) f.focus(); });
    var guardar = uno('button[data-guardar]', p.el);
    if (guardar) guardar.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); yo.guardar(p); });
    // etapa 5: «¿Algo dañado?» abre averiado y foto
    todos('[data-danado]', p.el).forEach(function (b) {
      b.addEventListener('click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        var d = uno('.p-dano', p.el);
        if (d && d.classList) { d.classList.add('abierta'); var f = uno('input[data-averiado]', d); if (f && typeof f.focus === 'function') f.focus(); }
      });
    });
  };

  /* etapa 5: un producto a la vez: el anterior / el siguiente entre los visibles (sin los que el buscador ocultó) */
  Captura.prototype.vecino = function (dir) {
    var vis = this.productos.filter(function (p) { return !p.el.classList.contains('oculto'); });
    if (!vis.length) return null;
    var i = this.abierto ? vis.indexOf(this.abierto) : -1;
    return this.abrir(vis[((i + dir) % vis.length + vis.length) % vis.length], true);
  };
  Captura.prototype.siguiente = function () { return this.vecino(1); };
  Captura.prototype.anterior = function () { return this.vecino(-1); };

  /* total en la unidad del master: suma de cantidad × factor (conteo) o lo recibido (llegada); null si nada tecleado */
  Captura.prototype.total = function (p) {
    var t = 0, alguno = false, malo = false;
    todos('input[data-captura][data-cuenta]', p.el).forEach(function (i) {
      var v = num(i.value);
      if (v === null) return;
      if (isNaN(v) || v < 0) { malo = true; return; }
      alguno = true;
      t += v * (Number(i.getAttribute('data-factor')) || 1);
    });
    if (malo) return NaN;
    return alguno ? t : null;
  };
  Captura.prototype.esContado = function (p) { var t = this.total(p); return t !== null && !isNaN(t); };
  Captura.prototype.esCero = function (p) { var t = this.total(p); return t !== null && !isNaN(t) && t === 0; };

  Captura.prototype._recalcular = function (p) {
    var t = this.total(p), tot = uno('.p-total b', p.el);
    if (tot) texto(tot, t === null ? '—' : (isNaN(t) ? '?' : g(t)));
    p.el.classList.toggle('cero', this.esCero(p));
    if (p.estado === 'sin_contar' && this.esContado(p)) { /* tecleado pero no guardado todavía */ }
    this.actualizar();
  };

  Captura.prototype._refrescarEstado = function (p, estado) {
    p.estado = estado;
    p.el.setAttribute('data-estado', estado);
    p.el.classList.remove('guardado', 'sin-guardar');
    if (estado === 'guardado' || estado === 'cero') p.el.classList.add('guardado');
    if (estado === 'sin_guardar') p.el.classList.add('sin-guardar');
    p.el.classList.toggle('cero', this.esCero(p));
    var e = uno('.p-estado', p.el);
    if (e) {
      var textos = { sin_contar: 'sin contar', guardado: '✓ guardado', cero: '✓ guardado · en cero', sin_guardar: '✗ sin guardar', enviando: 'guardando…' };
      texto(e, textos[estado] || estado);
      e.className = 'p-estado etiqueta ' + (estado === 'guardado' || estado === 'cero' ? 'ok' : estado === 'sin_guardar' ? 'mal' : '');
    }
  };

  Captura.prototype.contados = function () { var yo = this; return this.productos.filter(function (p) { return yo.esContado(p); }).length; };
  Captura.prototype.ceros = function () { var yo = this; return this.productos.filter(function (p) { return yo.esCero(p); }); };
  Captura.prototype.faltan = function () { return this.productos.length - this.contados(); };

  Captura.prototype.actualizar = function () {
    var n = this.contados(), total = this.productos.length, faltan = total - n;
    texto(uno('#contador', this.doc), n + ' de ' + total + ' contados');
    var barra = uno('#barra div', this.doc);
    if (barra) barra.style.width = (total ? Math.round(n * 100 / total) : 0) + '%';
    var fin = uno('#btn-finalizar', this.doc), falt = uno('#faltan', this.doc);
    if (fin) { fin.setAttribute('aria-disabled', faltan > 0 ? 'true' : 'false'); }
    texto(falt, faltan > 0 ? ('faltan ' + faltan + ' por contar') : '');
    this._telegram();
  };

  Captura.prototype.abrir = function (p, porToque) {
    var yo = this;
    this.productos.forEach(function (q) { q.el.classList.toggle('abierto', q === p); if (yo.unoALaVez) q.el.classList.toggle('visto', q === p); });
    this.abierto = p;
    var campo = uno('input[data-captura]', p.el);
    if (campo) {
      try { if (typeof p.el.scrollIntoView === 'function') p.el.scrollIntoView({ block: 'center', behavior: porToque ? 'smooth' : 'auto' }); } catch (e) { /* nada */ }
      if (typeof campo.focus === 'function') campo.focus({ preventScroll: true });
    }
    this._telegram();
    return p;
  };

  Captura.prototype.siguienteSinContar = function (desde) {
    var i = desde ? this.productos.indexOf(desde) : -1, n = this.productos.length;
    for (var k = 1; k <= n; k++) {
      var p = this.productos[(i + k) % n];
      if (!this.esContado(p) && !p.el.classList.contains('oculto')) return p;
    }
    return null;
  };

  Captura.prototype.irAlPrimero = function (cond) {
    for (var i = 0; i < this.productos.length; i++) if (cond(this.productos[i])) return this.abrir(this.productos[i], true);
    return null;
  };

  Captura.prototype.filtrar = function (q) {
    var s = String(q || '').trim().toLowerCase();
    if (this.form && this.form.classList) this.form.classList.toggle('buscando', !!s);     // etapa 5: buscando se ven todos los que coinciden
    this.productos.forEach(function (p) {
      var t = (p.el.getAttribute('data-buscar') || p.nombre || '').toLowerCase();
      p.el.classList.toggle('oculto', !!s && t.indexOf(s) < 0);
    });
  };

  /* lo que se manda de un producto: sus campos (vacío = no contado) y el csrf */
  Captura.prototype.campos = function (p) {
    var lista = [];
    todos('input[data-captura]', p.el).forEach(function (i) { lista.push([i.getAttribute('name'), i.value == null ? '' : String(i.value)]); });
    return lista;
  };

  Captura.prototype._cuerpo = function (p) {
    var archivos = todos('input[type="file"]', p.el).filter(function (f) { return f.files && f.files.length; });
    var campos = this.campos(p);
    if (archivos.length && typeof raiz.FormData === 'function') {
      var fd = new raiz.FormData();
      fd.append('csrf', this.cfg.csrf || '');
      campos.forEach(function (c) { fd.append(c[0], c[1]); });
      archivos.forEach(function (f) { fd.append(f.getAttribute('name'), f.files[0]); });
      return { body: fd, headers: { 'X-Requested-With': 'fetch' } };
    }
    var partes = ['csrf=' + encodeURIComponent(this.cfg.csrf || '')];
    campos.forEach(function (c) { partes.push(encodeURIComponent(c[0]) + '=' + encodeURIComponent(c[1])); });
    return { body: partes.join('&'), headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8' } };
  };

  /* lo que se valida aquí antes de mandar (el servidor vuelve a validar): números, negativos, la foto de la avería */
  Captura.prototype.validar = function (p) {
    var t = this.total(p);
    if (t === null) return 'Escriba la cantidad (un 0 también cuenta).';
    if (isNaN(t)) return 'La cantidad no es un número válido.';
    var av = uno('input[data-averiado]', p.el);
    if (av) {
      var a = num(av.value);
      if (a !== null && (isNaN(a) || a < 0)) return 'Lo averiado no es un número válido.';
      if (a !== null && a > t) return 'Lo averiado no puede ser más que lo recibido.';
      if (a !== null && a > 0) {
        var foto = uno('input[type="file"][data-foto]', p.el), ya = Number(p.el.getAttribute('data-fotos') || 0);
        if (!ya && !(foto && foto.files && foto.files.length)) return 'La avería lleva su foto: tómela antes de guardar.';
      }
    }
    return '';
  };

  Captura.prototype.guardar = function (p) {
    var yo = this, msj = uno('.p-msj', p.el);
    var error = this.validar(p);
    if (error) { this._refrescarEstado(p, 'sin_guardar'); texto(msj, error); this.vibraciones.push(vibrar('error')); return Promise.resolve({ ok: false, error: error, validacion: true }); }
    if (this.enviando[p.m]) return this.enviando[p.m];
    var req = this._cuerpo(p);
    this._refrescarEstado(p, 'enviando');
    var prom = Promise.resolve().then(function () {
      if (!yo.fetch) throw new Error('este navegador no tiene fetch');
      return yo.fetch(yo.cfg.urlGuardar, { method: 'POST', body: req.body, headers: req.headers, credentials: 'same-origin' });
    }).then(function (r) {
      return Promise.resolve(r.json()).then(function (j) { return { status: r.status, j: j || {} }; }, function () { return { status: r.status, j: {} }; });
    }).then(function (res) {
      delete yo.enviando[p.m];
      if (res.j && res.j.ok) {
        p.intentos = 0; p.pendiente = false;
        yo._refrescarEstado(p, yo.esCero(p) ? 'cero' : 'guardado');
        yo._flash(p);
        yo.vibraciones.push(vibrar('success'));
        yo.actualizar();
        var sig = yo.siguienteSinContar(p);
        if (sig) yo.abrir(sig, true); else { p.el.classList.remove('abierto'); yo.abierto = null; yo._telegram(); var fin = uno('#btn-finalizar', yo.doc); if (fin && typeof fin.scrollIntoView === 'function') fin.scrollIntoView({ block: 'center' }); }
        return { ok: true, respuesta: res.j };
      }
      var e = (res.j && res.j.error) || ('no se guardó (HTTP ' + res.status + ')');
      yo._fallo(p, e, !(res.j && res.j.error));
      return { ok: false, error: e };
    }, function (err) {
      delete yo.enviando[p.m];
      yo._fallo(p, 'no se guardó: sin conexión', true);
      return { ok: false, error: String(err && err.message || err) };
    });
    this.enviando[p.m] = prom;
    return prom;
  };

  Captura.prototype._fallo = function (p, mensaje, reintentar) {
    var yo = this;
    this._refrescarEstado(p, 'sin_guardar');
    texto(uno('.p-msj', p.el), mensaje + (reintentar ? ' · se reintenta' : ''));
    this.vibraciones.push(vibrar('error'));
    p.pendiente = !!reintentar;
    if (reintentar && p.intentos < 5 && this.reintentoMs >= 0) {
      p.intentos++;
      if (p.temporizador) raiz.clearTimeout(p.temporizador);
      p.temporizador = raiz.setTimeout(function () { p.temporizador = null; if (p.pendiente) yo.guardar(p); }, this.reintentoMs);
    }
    this.actualizar();
  };

  Captura.prototype._flash = function (p) {
    p.el.classList.add('flash-ok');
    var ico = uno('.p-check', p.el);
    if (ico) texto(ico, '✓');
    raiz.setTimeout(function () { p.el.classList.remove('flash-ok'); }, 500);
  };

  /* antes de finalizar: lo pendiente se vuelve a mandar y se espera */
  Captura.prototype.vaciarPendientes = function () {
    var yo = this, esperas = [];
    this.productos.forEach(function (p) { if (p.pendiente) { p.intentos = 0; esperas.push(yo.guardar(p)); } });
    for (var m in this.enviando) esperas.push(this.enviando[m]);
    return Promise.all(esperas);
  };

  Captura.prototype.finalizar = function () {
    var yo = this;
    return this.vaciarPendientes().then(function () {
      var vacio = yo.irAlPrimero(function (p) { return !yo.esContado(p); });
      if (vacio) { texto(uno('#faltan', yo.doc), 'faltan ' + yo.faltan() + ' por contar: empiece por ' + vacio.nombre); yo.vibraciones.push(vibrar('error')); return { ok: false, faltan: yo.faltan() }; }
      var rojo = yo.productos.filter(function (p) { return p.estado === 'sin_guardar'; });
      if (rojo.length) { yo.abrir(rojo[0], true); texto(uno('#faltan', yo.doc), rojo.length + ' sin guardar: ' + rojo[0].nombre); return { ok: false, sinGuardar: rojo.length }; }
      if (!yo.cfg.urlResumen) { yo.abrirPanel(); return { ok: true, ceros: yo.ceros().length }; }
      return yo.pedirResumen().then(function (res) {
        if (!res || !res.ok) { texto(uno('#faltan', yo.doc), (res && res.error) || 'No se pudo preparar la confirmación; intente otra vez.'); return { ok: false, error: res && res.error }; }
        yo.abrirPanel();
        return { ok: true, ceros: yo.ceros().length, faltantes: res.faltantes.length, sobrantes: res.sobrantes.length };
      });
    });
  };

  /* la llegada: el servidor compara con lo esperado (que la pantalla no tiene) y dice qué falta, qué llegó de más y si hace falta el conduce */
  Captura.prototype.pedirResumen = function () {
    var yo = this;
    return Promise.resolve().then(function () {
      if (!yo.fetch) throw new Error('este navegador no tiene fetch');
      return yo.fetch(yo.cfg.urlResumen, { method: 'POST', body: 'csrf=' + encodeURIComponent(yo.cfg.csrf || ''), credentials: 'same-origin',
                                           headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8' } });
    }).then(function (r) { return r.json(); }).then(function (j) { yo.resumen = j || null; return j; }, function (e) { return { ok: false, error: 'sin conexión: ' + (e && e.message || e) }; });
  };

  Captura.prototype.conduceListo = function () {
    var c = uno('input[type="file"][data-conduce]', this.doc);
    return !!((this.resumen && this.resumen.conduce_ya) || (c && c.files && c.files.length));
  };
  Captura.prototype.conduceRequerido = function () {
    var yo = this, dev = Object.keys(this.decisiones).some(function (m) { return yo.decisiones[m] === 'devuelto'; });
    // 04/11: lo que el encargado devuelve en «¿Algo vuelve en el camión?» también pide el conduce firmado (y el no esperado rechazado)
    var vuelve = todos('input[data-vuelve]', this.doc).some(function (i) { return parseFloat(String(i.value || '').replace(',', '.')) > 0; })
      || todos('[data-vuelve-forzada]', this.doc).length > 0;
    return !!((this.resumen && this.resumen.conduce_requerido) || dev || vuelve);
  };

  Captura.prototype._pintarResumen = function () {
    var yo = this, cont = uno('#resumen-entrega', this.doc), res = this.resumen;
    if (!cont || !res) return;
    cont.innerHTML = '';
    var nombre = function (m) { var p = yo.productos.filter(function (x) { return x.m === String(m); })[0]; return p ? p.nombre : String(m); };
    if (res.faltantes && res.faltantes.length) {
      var f = this.doc.createElement('div'); f.className = 'aviso';
      f.innerHTML = '<b>Falta mercancía en ' + res.faltantes.length + ' producto' + (res.faltantes.length === 1 ? '' : 's') + '</b>: ' + res.faltantes.map(function (x) { return escapar(x.descripcion || nombre(x.master_id)); }).join(', ') + '. La entrega queda incompleta y Compras recibe el aviso.';
      cont.appendChild(f);
    }
    (res.sobrantes || []).forEach(function (s) {
      var caja = yo.doc.createElement('div'); caja.className = 'tarjeta'; caja.setAttribute('data-sobrante', String(s.master_id));
      var t = yo.doc.createElement('div'); t.innerHTML = '<b>' + escapar(s.descripcion || nombre(s.master_id)) + '</b>: llegaron <b>' + escapar(String(s.sobrante)) + '</b> de más. ¿Qué se hace?'; caja.appendChild(t);
      var fila = yo.doc.createElement('div'); fila.className = 'fila'; fila.style.marginTop = '8px';
      [['bonificacion', 'Es bonificación: entra'], ['devuelto', 'No es bonificación: no se recibe']].forEach(function (op) {
        var b = yo.doc.createElement('button'); b.setAttribute('type', 'button'); b.className = 'sec'; b.setAttribute('data-valor', op[0]); b.setAttribute('data-para', String(s.master_id)); b.textContent = op[1];
        b.addEventListener('click', function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); yo.decidirSobrante(String(s.master_id), op[0]); });
        fila.appendChild(b);
      });
      caja.appendChild(fila);
      var m = yo.doc.createElement('div'); m.className = 'p-msj'; m.setAttribute('data-msj-sobrante', String(s.master_id)); caja.appendChild(m);
      cont.appendChild(caja);
    });
    var c = this.doc.createElement('div'); c.setAttribute('id', 'msj-conduce-panel'); c.className = 'sombra'; cont.appendChild(c);
    this._pintarDecisiones();
  };

  Captura.prototype._pintarDecisiones = function () {
    var yo = this;
    todos('[data-sobrante] button[data-valor]', this.doc).forEach(function (b) {
      var elegido = yo.decisiones[b.getAttribute('data-para')] === b.getAttribute('data-valor');
      b.className = elegido ? '' : 'sec';
      b.setAttribute('aria-pressed', elegido ? 'true' : 'false');
    });
    var c = uno('#msj-conduce-panel', this.doc), campo = uno('#msj-conduce', this.doc);
    var req = this.conduceRequerido(), ok = this.conduceListo();
    var t = req ? (ok ? 'Conduce firmado: listo.' : 'Falta la foto del conduce firmado: agréguela en «Conduce y nota» antes de confirmar.') : '';
    texto(c, t); texto(campo, req && !ok ? 'Agregue la foto del conduce firmado: falta mercancía o algo vuelve en el camión.' : '');
    if (campo) campo.style.display = (req && !ok) ? 'block' : 'none';
    var sf = uno('[data-sin-firma]', this.doc);          // 07/11: «El chofer se negó a firmar», solo cuando el conduce es obligatorio
    if (sf) sf.hidden = !req;
  };

  Captura.prototype.decidirSobrante = function (m, valor) {
    this.decisiones[String(m)] = valor;
    this._pintarDecisiones();
    this.vibraciones.push(vibrar('success'));
    return this.decisiones;
  };

  Captura.prototype.abrirPanel = function () {
    var panel = uno('#panel-ceros', this.doc), lista = uno('#lista-ceros', this.doc), ceros = this.ceros();
    if (lista) lista.innerHTML = ceros.length ? ceros.map(function (p) { return '<li>' + escapar(p.nombre) + ' <span class="sombra">· en cero</span></li>'; }).join('') : '<li class="sombra">Ningún producto en cero.</li>';
    var res = this.resumen, titulo = ceros.length ? (ceros.length + (ceros.length === 1 ? ' producto en cero' : ' productos en cero')) : 'Todo contado';
    if (res && res.ok) {
      var partes = [];
      if (res.faltantes && res.faltantes.length) partes.push('falta en ' + res.faltantes.length);
      if (res.sobrantes && res.sobrantes.length) partes.push('llegó de más en ' + res.sobrantes.length);
      if (ceros.length) partes.push(ceros.length + ' en cero');
      titulo = partes.length ? ('Antes de confirmar: ' + partes.join(' · ')) : 'Entrega completa';
      this._pintarResumen();
    }
    texto(uno('#panel-titulo', this.doc), titulo);
    if (panel) panel.classList.add('abierto');
    this._telegram('confirmar');
  };
  Captura.prototype.cerrarPanel = function () { var panel = uno('#panel-ceros', this.doc); if (panel) panel.classList.remove('abierto'); this._telegram(); };
  Captura.prototype.confirmar = function () {
    var yo = this, form = uno(this.cfg.formSel || 'form[data-captura-form]', this.doc);
    if (!form) return false;
    if (this.resumen && this.resumen.ok) {
      var sinDecidir = (this.resumen.sobrantes || []).filter(function (s) { return !yo.decisiones[String(s.master_id)]; });
      if (sinDecidir.length) {
        sinDecidir.forEach(function (s) { texto(uno('[data-msj-sobrante="' + s.master_id + '"]', yo.doc), 'Diga si es bonificación o si no se recibe.'); var m = uno('[data-msj-sobrante="' + s.master_id + '"]', yo.doc); if (m) m.style.display = 'block'; });
        this.vibraciones.push(vibrar('error'));
        return false;
      }
      if (this.conduceRequerido() && !this.conduceListo()) { this._pintarDecisiones(); this.vibraciones.push(vibrar('error')); return false; }
      todos('input[data-decision-sobrante]', form).forEach(function (i) { i.value = yo.decisiones[i.getAttribute('data-decision-sobrante')] || ''; });
      Object.keys(this.decisiones).forEach(function (m) {
        if (uno('input[data-decision-sobrante="' + m + '"]', form)) return;
        var h = yo.doc.createElement('input'); h.setAttribute('type', 'hidden'); h.setAttribute('name', 's_' + m); h.setAttribute('data-decision-sobrante', m); h.value = yo.decisiones[m]; form.appendChild(h);
      });
    }
    if (this.cfg.urlFinalizar) form.setAttribute('action', this.cfg.urlFinalizar);
    this.cerrarPanel();
    if (typeof form.submit === 'function') form.submit();
    return true;
  };

  /* Dentro de Telegram: la acción principal va en el MainButton y hay BackButton; fuera, los botones del pie. */
  Captura.prototype._telegram = function (modo) {
    var T = this.cfg.telegram === undefined ? TG : this.cfg.telegram;
    if (!T || !T.MainButton) return;
    var yo = this, mb = T.MainButton;
    if (modo === 'confirmar') { mb.setText(this.cfg.textoConfirmar || 'Confirmar'); this._accionMain = function () { yo.confirmar(); }; }
    else if (this.abierto) { mb.setText('Guardar y siguiente'); this._accionMain = function () { yo.guardar(yo.abierto); }; }
    else { mb.setText(this.cfg.textoFinalizar || 'Finalizar'); this._accionMain = function () { yo.finalizar(); }; }
    if (!this._mainEnlazado) {
      this._mainEnlazado = true;
      if (typeof mb.onClick === 'function') mb.onClick(function () { if (yo._accionMain) yo._accionMain(); });
      // el BackButton lo maneja Captura.navegacion (21/10): va a la dirección «atrás» de la pantalla, no al historial
    }
    if (typeof mb.show === 'function') mb.show();
  };

  Captura.prototype.estado = function () {
    var yo = this;
    return { contados: this.contados(), total: this.productos.length, faltan: this.faltan(), ceros: this.ceros().map(function (p) { return p.m; }),
             estados: this.productos.map(function (p) { return p.estado; }), abierto: this.abierto ? this.abierto.m : null, decisiones: this.decisiones, resumen: this.resumen,
             pendientes: this.productos.filter(function (p) { return p.pendiente; }).map(function (p) { return p.m; }), vibraciones: this.vibraciones.slice() };
  };

  function escapar(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* ── la decisión de una diferencia: motivo con botones, salidas con nombre, habilitadas después del motivo ── */
  function Decision(cfg) {
    var doc = (cfg && cfg.document) || raiz.document, yo = this;
    this.doc = doc;
    this.form = uno('form[data-decision]', doc);
    if (!this.form) return;
    this.motivos = todos('.motivos input[name="motivo_id"]', this.form);
    this.texto = uno('[data-texto-otro]', this.form);
    this.ajustar = uno('#btn-ajustar', this.form);
    this.investigar = uno('#btn-investigar', this.form);
    this.porque = uno('#porque-no-ajuste', this.form);
    this.salida = uno('input[name="salida"]', this.form);
    this.motivos.forEach(function (r) {
      r.addEventListener('change', function () { yo.actualizar(); });
      var lab = r.parentNode;
      if (lab && lab.addEventListener) lab.addEventListener('click', function () { if (!r.checked) { r.checked = true; yo.motivos.forEach(function (o) { if (o !== r) o.checked = false; }); } yo.actualizar(); });
    });
    if (this.ajustar) this.ajustar.addEventListener('click', function (ev) { yo.enviar(ev, 'ajuste'); });
    if (this.investigar) this.investigar.addEventListener('click', function (ev) { yo.enviar(ev, 'investigacion'); });
    this.actualizar();
  }
  Decision.prototype.elegido = function () { for (var i = 0; i < this.motivos.length; i++) if (this.motivos[i].checked) return this.motivos[i]; return null; };
  Decision.prototype.actualizar = function () {
    var m = this.elegido(), hay = !!m, exige = !!(m && m.getAttribute('data-exige') === '1'), otro = !!(m && m.getAttribute('data-texto') === '1');
    this.motivos.forEach(function (r) { var lab = r.parentNode; if (lab && lab.classList) lab.classList.toggle('elegido', !!r.checked); });
    if (this.texto) { this.texto.style.display = otro ? 'block' : 'none'; }
    if (this.ajustar) { this.ajustar.disabled = !hay || exige; this.ajustar.setAttribute('aria-disabled', (!hay || exige) ? 'true' : 'false'); }
    if (this.investigar) { this.investigar.disabled = !hay; this.investigar.setAttribute('aria-disabled', !hay ? 'true' : 'false'); }
    if (this.porque) { this.porque.style.display = exige ? 'block' : 'none'; texto(this.porque, exige ? ('El motivo «' + (m.getAttribute('data-nombre') || '') + '» exige investigación: no admite ajuste directo.') : ''); }
    return { hay: hay, exige: exige, otro: otro };
  };
  Decision.prototype.enviar = function (ev, salida) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var m = this.elegido();
    if (!m) return { ok: false, error: 'motivo' };
    if (salida === 'ajuste' && m.getAttribute('data-exige') === '1') return { ok: false, error: 'exige' };
    if (m.getAttribute('data-texto') === '1' && this.texto && String(this.texto.value || '').trim().length < 10) { this.texto.focus(); return { ok: false, error: 'texto' }; }
    if (this.salida) this.salida.value = salida;
    if (typeof this.form.submit === 'function') this.form.submit();
    return { ok: true, salida: salida };
  };

  /* ── la navegación (21/10): atrás siempre. Cada pantalla trae su dirección «atrás» (tarea → ficha → inicio); dentro de
     Telegram el BackButton nativo va a ella; fuera, la flecha de la cabecera es un enlace normal. Sin «atrás» (el inicio)
     el BackButton se esconde. No se reemplaza el historial: el botón del navegador sigue funcionando. ── */
  function navegacion(cfg) {
    cfg = cfg || {};
    var atras = cfg.atras || null, T = cfg.telegram === undefined ? TG : cfg.telegram;
    function ir() {
      if (atras) { if (raiz.location && typeof raiz.location.assign === 'function') raiz.location.assign(atras); else if (raiz.location) raiz.location.href = atras; return atras; }
      if (raiz.history && typeof raiz.history.back === 'function') raiz.history.back();
      return null;
    }
    var nativo = false;
    if (T && T.BackButton) {
      try {
        if (atras) { if (typeof T.BackButton.onClick === 'function') T.BackButton.onClick(ir); if (typeof T.BackButton.show === 'function') T.BackButton.show(); nativo = true; }
        else if (typeof T.BackButton.hide === 'function') T.BackButton.hide();
      } catch (e) { /* sin BackButton */ }
    }
    return { atras: atras, ir: ir, nativo: nativo };
  }

  raiz.Captura = { iniciar: function (cfg) { return new Captura(cfg || {}); }, decision: function (cfg) { return new Decision(cfg || {}); }, navegacion: navegacion, vibrar: vibrar, tema: tema, enTelegram: enTelegram, _num: num };
})(typeof window !== 'undefined' ? window : this);
