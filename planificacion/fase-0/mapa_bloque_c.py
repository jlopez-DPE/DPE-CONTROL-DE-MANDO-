# -*- coding: utf-8 -*-
# mapa_bloque_c.py — Para el bloque C de la tanda 2 (solo lectura): de cada función pública que llama el navegador,
# Uso: python mapa_bloque_c.py <carpeta del WMS> [archivo.js del servidor]
#   - qué páginas la nombran y cómo la llaman (runGoogleScript / google.script.run directo / otro);
#   - sus parámetros, y si recibe un token o un usuario del navegador;
#   - si además la llaman otras funciones del servidor (entonces hay que partirla en puerta + trabajo);
#   - si escribe en hojas (appendRow, setValue, setValues, deleteRow, insertSheet) o manda correo.
import io
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
CLON = Path(sys.argv[1])
ID = 'A-Za-z0-9_$'
ANTES = {'doGet', 'include', 'verificarCredenciales', 'accesoVerificarSesion', 'accesoCerrarSesion', 'accesoSolicitarCodigo', 'accesoRestablecerClave'}


def leer(p):
    return io.open(p, encoding='utf-8', errors='replace', newline='').read()


js = {p.name: leer(p) for p in sorted(CLON.glob('*.js'))}
html = {p.name: leer(p) for p in sorted(CLON.glob('*.html'))}
todo_js = '\n'.join(js.values())
DEF = re.compile(r'^(?:async\s+)?function\s+([%s]+)\s*\(([^)]*)\)' % ID, re.M)
funciones = {}
for a, t in js.items():
    marcas = [(m.start(), m.group(1), m.group(2)) for m in DEF.finditer(t)]
    for i, (pos, n, args) in enumerate(marcas):
        fin = marcas[i + 1][0] if i + 1 < len(marcas) else len(t)
        funciones[n] = (a, [x.strip() for x in args.split(',') if x.strip()], t[pos:fin])
disparadores = set(re.findall(r"newTrigger\(\s*['\"]([%s]+)['\"]" % ID, todo_js)) | {n for n in funciones if n.startswith('trigger')} | {'exportarInstantaneaADrive', 'mandoCargarPublicacion', 'turnosRecoger', 'turnosPublicarProveedores'}
menu = set(re.findall(r"addItem\(\s*(?:'[^']*'|\"[^\"]*\")\s*,\s*['\"]([%s]+)['\"]" % ID, todo_js)) | {'onOpen'}
SESION = re.compile(r'_sesion_\(|_sesionLeer_\(|_reporteSesionViva_\(|_tokenPuedeVerMoneda_?\(|_tokenPuedeVerIA_?\(|_mandoSesion_\(|_usuQuien_\(|_manualContexto_\(|_turnosSesion_\(|_expUsuarioToken_?\(|_difUsuario')
ESCRIBE = re.compile(r'\.appendRow\(|\.setValue\(|\.setValues\(|\.deleteRow\(|\.insertSheet\(|\.clearContent\(|\.clear\(')
CORREO = re.compile(r'MailApp\.|GmailApp\.')

nav = []
for n, (arch, args, cuerpo) in funciones.items():
    if n.endswith('_') or n in ANTES or n in disparadores or n in menu:
        continue
    pal = re.compile(r'(?<![%s])%s(?![%s])' % (ID, re.escape(n), ID))
    paginas = {}
    for h, t in html.items():
        k = []
        for m in pal.finditer(t):
            antes = t[max(0, m.start() - 40):m.start()]
            if re.search(r"runGoogleScript\(\s*['\"]$", antes) or re.search(r"runGS\(\s*['\"]$", antes):
                k.append('envoltorio')
            elif re.search(r'\.\s*$', antes) and 'google.script.run' in t[max(0, m.start() - 400):m.start()]:
                k.append('DIRECTO')
            else:
                k.append('otro')
        if k:
            paginas[h] = k
    if not paginas:
        continue
    llamadas_srv = 0
    for a2, t in js.items():
        for m in pal.finditer(t):
            antes = t[max(0, m.start() - 12):m.start()]
            if re.search(r'function\s+$', antes):
                continue
            if t[m.end():m.end() + 1] == '(' or re.match(r'\s*\(', t[m.end():m.end() + 3]):
                llamadas_srv += 1
    usuario = [x for x in args if re.match(r'(usuarioId|uid|usuario|userId|idUsuario)$', x)]
    nav.append(dict(n=n, arch=arch, args=args, paginas=paginas, srv=llamadas_srv, sesion=bool(SESION.search(cuerpo)),
                    token=('token' in args), pos_token=(args.index('token') if 'token' in args else -1), usuario=usuario,
                    escribe=bool(ESCRIBE.search(cuerpo)), correo=bool(CORREO.search(cuerpo))))

por_arch = defaultdict(list)
for f in nav:
    por_arch[f['arch']].append(f)
print('funciones públicas que nombra alguna página: %d' % len(nav))
print('   sin sesión hoy: %d · con sesión: %d' % (sum(1 for f in nav if not f['sesion']), sum(1 for f in nav if f['sesion'])))
print('   las llama además el servidor: %d (de las sin sesión: %d)' % (sum(1 for f in nav if f['srv']), sum(1 for f in nav if f['srv'] and not f['sesion'])))
print('   reciben un usuario del navegador: %d' % sum(1 for f in nav if f['usuario']))
print('   con alguna llamada DIRECTA (sin el envoltorio): %d · solo «otro» (el nombre aparece, pero no como llamada): %d' % (
    sum(1 for f in nav if any('DIRECTO' in k for k in f['paginas'].values())),
    sum(1 for f in nav if all(set(k) == {'otro'} for k in f['paginas'].values()))))
solo = sys.argv[2] if len(sys.argv) > 2 else ''
for arch in sorted(por_arch):
    if solo and arch != solo:
        continue
    print('\n' + arch)
    for f in sorted(por_arch[arch], key=lambda x: x['n']):
        pag = ', '.join('%s(%s)' % (h.replace('.html', ''), '/'.join(sorted(set(k)))) for h, k in sorted(f['paginas'].items()))
        marcas = []
        marcas.append('SESIÓN' if f['sesion'] else 'sin sesión')
        if f['token']:
            marcas.append('token#%d' % (f['pos_token'] + 1))
        if f['usuario']:
            marcas.append('usuario del navegador: ' + ','.join(f['usuario']))
        if f['srv']:
            marcas.append('servidor ×%d' % f['srv'])
        if f['escribe']:
            marcas.append('ESCRIBE')
        if f['correo']:
            marcas.append('correo')
        print('   %-36s (%s)' % (f['n'], ', '.join(f['args'])[:60]))
        print('        %s · %s' % (' · '.join(marcas), pag[:150]))
