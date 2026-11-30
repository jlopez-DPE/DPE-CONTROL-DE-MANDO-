# -*- coding: utf-8 -*-
# aplicar_reingreso.py — Fase 0, tanda 2 (30/11/2026): el reingreso, como lo pidió la dirección.
#
#   - La pantalla de acceso sale con el usuario FIJO.
#   - Una sola pantalla de acceso aunque fallen varias llamadas a la vez: se encolan y se repiten EN ORDEN, una vez.
#     Nunca en bucle.
#   - Si entra otra persona, nada de lo pendiente se repite y la página se recarga.
#
# Cambia en Global_JS.html el trozo que va de «const WMS_SESION_VENCIDA» a «fin del token y el reingreso».
#   python aplicar_reingreso.py <carpeta del WMS> [--aplicar]
import io
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if len(sys.argv) < 2:
    sys.exit('uso: python aplicar_reingreso.py <carpeta del WMS> [--aplicar]')
RUTA = Path(sys.argv[1]) / 'Global_JS.html'
DESDE = "    const WMS_SESION_VENCIDA = 'Tu sesión venció. Vuelve a entrar.';"
HASTA = '    // ── fin del token y el reingreso'

NUEVO = r'''    const WMS_SESION_VENCIDA = 'Tu sesión venció. Vuelve a entrar.';
    // Mientras se pide la clave otra vez, y mientras se repite lo que quedó a medias: {usuario, cola, repitiendo}.
    //   cola: las llamadas que esperan, en el orden en que llegaron. Cada una se repite UNA vez, en su turno.
    let accesoReingreso = null;

    function _wmsLlamar(funcName, args) {
        return new Promise((resolve, reject) => {
            google.script.run
                .withSuccessHandler(resolve)
                .withFailureHandler(reject)
                [funcName](...args);
        });
    }

    function _wmsSesionVencida(err) {
        return String((err && err.message) || err || '').indexOf(WMS_SESION_VENCIDA) >= 0;
    }

    function runGoogleScript(funcName, ...args) {
        if (!WMS_CON_TOKEN[funcName]) return _wmsLlamar(funcName, args);
        const conToken = () => _wmsLlamar(funcName, [(currentUser && currentUser.token) || ''].concat(args));
        // Si ya se está pidiendo la clave (o repitiendo lo pendiente), esta llamada no sale todavía: va a la cola, detrás de
        // las que llegaron antes. Así lo que la persona hizo se guarda en el orden en que lo hizo.
        if (accesoReingreso && currentUser) return accesoALaCola(conToken);
        return conToken().catch(err => {
            // Sin nadie dentro (la página recién cargada) no hay sesión que retomar: la llamada falla y ya. El reingreso es
            // solo para quien estaba trabajando y se le venció la sesión.
            if (!_wmsSesionVencida(err) || !currentUser) throw err;
            return accesoALaCola(conToken);              // espera el reingreso y se repite una sola vez, en su turno
        });
    }

    // Pone una llamada a esperar. Abre el acceso si no estaba abierto: una sola pantalla de acceso para todas.
    function accesoALaCola(repetir) {
        return new Promise((listo, falla) => {
            accesoPedirClaveOtraVez();
            accesoReingreso.cola.push({ repetir: repetir, listo: listo, falla: falla });
        });
    }

    // La sesión venció con la pantalla abierta: el acceso se abre encima, sin tocar la pantalla, con el usuario FIJO
    // (quien entra tiene que ser la misma persona; otra entra por «No soy esa persona», que recarga la página).
    function accesoPedirClaveOtraVez() {
        if (accesoReingreso) return;
        accesoReingreso = { usuario: currentUser ? String(currentUser.id) : '', cola: [], repitiendo: false };
        accesoTextoDeEntrada(true);
        const usuario = document.getElementById('user'), clave = document.getElementById('pass'), error = document.getElementById('loginError');
        if (usuario) usuario.value = accesoReingreso.usuario;
        if (clave) clave.value = '';
        if (error) error.classList.add('hidden');
        if (typeof accesoPanel === 'function') accesoPanel('entrar');
        showLoader(false);
        document.getElementById('modalLogin').classList.remove('hidden');
    }

    // El acceso, como siempre o como reingreso: el título, el usuario fijo y el enlace para quien no sea esa persona.
    function accesoTextoDeEntrada(reingreso) {
        const titulo = document.getElementById('loginTitulo'), sub = document.getElementById('loginSub');
        if (titulo) titulo.innerText = reingreso ? 'Tu sesión venció' : 'Iniciar sesión';
        if (sub) sub.innerText = reingreso ? 'Entra otra vez para seguir donde estabas. No pierdes lo que tenías abierto.' : 'Entra con tu usuario o tu correo, y tu clave.';
        const usuario = document.getElementById('user'), otro = document.getElementById('loginOtro');
        if (usuario) {
            usuario.readOnly = !!reingreso;
            usuario.classList.toggle('bg-slate-100', !!reingreso);
            usuario.classList.toggle('text-slate-500', !!reingreso);
            usuario.classList.toggle('cursor-not-allowed', !!reingreso);
        }
        if (otro) otro.classList.toggle('hidden', !reingreso);
    }

    // Después de comprobar la clave: entrar de cero (lo de siempre) o, si era un reingreso, seguir donde estaba.
    function accesoDespuesDeEntrar(user) {
        if (!accesoReingreso || accesoReingreso.repitiendo) return accesoEntrar(user);
        if (currentUser && user && String(user.id) === accesoReingreso.usuario) {
            // La misma persona: solo cambia el token. La pantalla queda como estaba y lo pendiente se repite en su orden.
            currentUser.token = user.token;
            accesoToken(user.token);
            accesoTextoDeEntrada(false);
            const clave = document.getElementById('pass');
            if (clave) clave.value = '';
            document.getElementById('modalLogin').classList.add('hidden');
            accesoRepetirCola();
            return;
        }
        // Entró otra persona (con el usuario fijo solo pasa si creó una clave nueva con otro correo): nada de lo pendiente
        // se repite a su nombre, la pantalla se limpia y entra de cero.
        accesoOtraPersona();
        accesoEntrar(user);
    }

    // Lo que quedó a medias, en el orden en que llegó, de una en una y UNA sola vez. Si una vuelve a fallar, sale su
    // error: no se vuelve a pedir la clave por ella (nunca en bucle). Lo que llegue mientras tanto va detrás.
    async function accesoRepetirCola() {
        const r = accesoReingreso;
        if (!r || r.repitiendo) return;
        r.repitiendo = true;
        while (r.cola.length) {
            const p = r.cola.shift();
            try { p.listo(await p.repetir()); } catch (e) { p.falla(e); }
        }
        if (accesoReingreso === r) accesoReingreso = null;
    }

    // «No soy esa persona: entrar con otro usuario». Nada de lo pendiente se repite, la pantalla queda limpia (como al
    // salir) y el enlace recarga la página entera. Devuelve si hay adónde recargar: sin dirección, se queda en el acceso
    // limpio, que para quien entra es lo mismo.
    function accesoOtraPersona() {
        accesoSoltarReingreso('Entró otra persona: lo que estaba a medias no se guardó.');
        logout();
        const enlace = document.getElementById('loginOtroEnlace');
        const destino = enlace && typeof enlace.getAttribute === 'function' ? String(enlace.getAttribute('href') || '') : '';
        return destino.indexOf('https://') === 0;
    }

    // Si la persona sale (o entra otra) con un reingreso pendiente, lo pendiente se suelta: no se repite.
    function accesoSoltarReingreso(motivo) {
        if (!accesoReingreso) return;
        const r = accesoReingreso;
        accesoReingreso = null;
        accesoTextoDeEntrada(false);
        const error = new Error(motivo || 'Saliste del WMS: lo que estaba a medias no se guardó.');
        r.cola.splice(0).forEach(p => p.falla(error));
    }
'''

t = io.open(RUTA, encoding='utf-8', newline='').read()
salto = '\r\n' if '\r\n' in t else '\n'
i, j = t.find(DESDE), t.find(HASTA)
if t.count(DESDE) != 1 or t.count(HASTA) != 1 or j < i:
    sys.exit('MAL: no encuentro el trozo (desde %d, hasta %d)' % (t.count(DESDE), t.count(HASTA)))
viejo = t[i:j]
for hace_falta in ('function accesoPedirClaveOtraVez()', 'function accesoDespuesDeEntrar(user)', 'function accesoSoltarReingreso(motivo)', 'function runGoogleScript(funcName, ...args)'):
    if hace_falta not in viejo:
        sys.exit('MAL: el trozo de ahora no trae «%s»: no es el que esperaba' % hace_falta)
nuevo = t[:i] + NUEVO.replace('\n', salto) + t[j:]
print('El trozo pasa de %d a %d renglones.' % (viejo.count('\n'), NUEVO.count('\n')))
if '--aplicar' not in sys.argv:
    print('Con --aplicar se guarda.')
    sys.exit(0)
io.open(RUTA, 'w', encoding='utf-8', newline='').write(nuevo)
print('Guardado.')
