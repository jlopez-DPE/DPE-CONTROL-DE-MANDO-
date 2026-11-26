# -*- coding: utf-8 -*-
# medir_tanda2.py — Medición para el plan de la tanda 2 de la Fase 0 (solo lectura).
# Clasifica todas las funciones de nivel superior del servidor de una carpeta del WMS:
#   privada (termina en «_») · antes de la sesión · disparador · menú del libro · la llama el navegador · interna
# y, de las que llama el navegador, cuáles miran hoy la sesión.
# Uso: python medir_tanda2.py <carpeta> [--lista CATEGORIA] [--csv salida.csv]
#      CATEGORIA: privada · "antes de la sesion" · disparador · menu · navegador · interna
# No imprime el contenido de ningún archivo: solo nombres de funciones, archivos y cuentas.
import io
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
carpeta = Path(sys.argv[1])
ID = r'[A-Za-z0-9_$]'

ANTES_DE_LA_SESION = {'doGet', 'include', 'verificarCredenciales', 'accesoVerificarSesion', 'accesoCerrarSesion',
                      'accesoSolicitarCodigo', 'accesoRestablecerClave'}
# Señales de que una función mira la sesión por su cuenta (la caché del acceso o alguno de los ayudantes que la leen).
MIRA_SESION = re.compile(r"wms_tok_|_reporteSesionViva_|_tokenPuedeVerMoneda|_tokenPuedeVerIA|_tokenAlmacenes|_expUsuarioToken|"
                         r"_mandoSesion_|_usuQuien_|_manualContexto_|_turnosSesion_|_difUsuario|_sesion_\(|accesoVerificarSesion\(")


def leer(p):
    with io.open(p, 'r', encoding='utf-8', errors='replace', newline='') as f:
        return f.read()


js = {p.name: leer(p) for p in sorted(carpeta.glob('*.js'))}
html = {p.name: leer(p) for p in sorted(carpeta.glob('*.html'))}
todo_html = '\n'.join(html.values())
todo_js = '\n'.join(js.values())

# Funciones de nivel superior: «function nombre(» al principio del renglón (así se declaran todas en este proyecto).
DEF = re.compile(r'^(?:async\s+)?function\s+(%s+)\s*\(' % ID, re.M)
funciones = {}          # nombre -> (archivo, renglón, cuerpo)
repetidas = []
for nombre_archivo, texto in js.items():
    marcas = [(m.start(), m.group(1)) for m in DEF.finditer(texto)]
    for i, (pos, nombre) in enumerate(marcas):
        fin = marcas[i + 1][0] if i + 1 < len(marcas) else len(texto)
        if nombre in funciones:
            repetidas.append((nombre, funciones[nombre][0], nombre_archivo))
        funciones[nombre] = (nombre_archivo, texto.count('\n', 0, pos) + 1, texto[pos:fin])

# Otras maneras de declarar algo global que sea función (por si acaso): var/const/let nombre = function / =>
OTRAS = re.compile(r'^(?:var|let|const)\s+(%s+)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|%s+\s*=>)' % (ID, ID), re.M)
otras = sorted({m.group(1) for t in js.values() for m in OTRAS.finditer(t)})

disparadores = set(re.findall(r"newTrigger\(\s*['\"](%s+)['\"]" % ID, todo_js))
disparadores |= {n for n in funciones if n.startswith('trigger')}
disparadores |= {n for n in ('exportarInstantaneaADrive', 'mandoCargarPublicacion', 'turnosRecoger', 'turnosPublicarProveedores') if n in funciones}
# Constantes que nombran un disparador (MANDO_DISPARADOR = 'mandoCargarPublicacion')
for m in re.finditer(r"newTrigger\(\s*(%s+)\s*\)" % ID, todo_js):
    c = re.search(r"\b%s\s*=\s*['\"](%s+)['\"]" % (re.escape(m.group(1)), ID), todo_js)
    if c:
        disparadores.add(c.group(1))
menu = set(re.findall(r"addItem\(\s*(?:'[^']*'|\"[^\"]*\")\s*,\s*['\"](%s+)['\"]" % ID, todo_js)) | ({'onOpen'} & set(funciones))


def en_html(nombre):
    return re.search(r'(?<!%s)%s(?!%s)' % (ID, re.escape(nombre), ID), todo_html) is not None


def donde_html(nombre):
    pal = re.compile(r'(?<!%s)%s(?!%s)' % (ID, re.escape(nombre), ID))
    return sorted(a for a, t in html.items() if pal.search(t))


categoria = {}
for n, (arch, ren, cuerpo) in funciones.items():
    if n.endswith('_'):
        c = 'privada'
    elif n in ANTES_DE_LA_SESION:
        c = 'antes de la sesion'
    elif n in disparadores:
        c = 'disparador'
    elif n in menu:
        c = 'menu'
    elif en_html(n):
        c = 'navegador'
    else:
        c = 'interna'
    categoria[n] = c

cuenta = Counter(categoria.values())
print('carpeta: %s · %d archivos .js · %d .html' % (carpeta.name, len(js), len(html)))
print('funciones de nivel superior: %d' % len(funciones))
for c in ('privada', 'antes de la sesion', 'disparador', 'menu', 'navegador', 'interna'):
    print('   %-20s %4d' % (c, cuenta.get(c, 0)))
publicas = [n for n, c in categoria.items() if c != 'privada']
print('publicas (el navegador puede llamarlas): %d' % len(publicas))
if repetidas:
    print('declaradas dos veces (gana la ultima que carga): %d · %s' % (len(repetidas), ', '.join('%s (%s y %s)' % r for r in repetidas[:8])))
if otras:
    print('globales que son funcion sin «function nombre(»: %d · %s' % (len(otras), ', '.join(otras[:12])))

nav = sorted(n for n, c in categoria.items() if c == 'navegador')
con = [n for n in nav if MIRA_SESION.search(funciones[n][2])]
recibe_token = [n for n in nav if re.search(r'^(?:async\s+)?function\s+%s+\s*\(([^)]*)\)' % ID, funciones[n][2]) and
                re.search(r'\btoken\b', re.search(r'\(([^)]*)\)', funciones[n][2]).group(1))]
print('de las que llama el navegador: %d miran la sesion hoy · %d reciben un parametro «token»' % (len(con), len(recibe_token)))
por_archivo = defaultdict(lambda: Counter())
for n, c in categoria.items():
    por_archivo[funciones[n][0]][c] += 1
print('\npor archivo (publicas: navegador / interna / disparador+menu+antes · privadas):')
for a in sorted(por_archivo, key=lambda x: -(por_archivo[x]['navegador'] + por_archivo[x]['interna'])):
    k = por_archivo[a]
    print('   %-38s %3d / %3d / %2d · %3d' % (a, k['navegador'], k['interna'], k['disparador'] + k['menu'] + k['antes de la sesion'], k['privada']))

# Las que empiezan con «_» pero no terminan con «_»: parecen privadas y no lo son.
falsas = sorted(n for n, c in categoria.items() if c != 'privada' and n.startswith('_'))
print('\nempiezan con «_» pero son publicas: %d' % len(falsas))

if '--lista' in sys.argv:
    cual = sys.argv[sys.argv.index('--lista') + 1]
    for n in sorted(n for n, c in categoria.items() if c == cual):
        extra = ''
        if cual == 'navegador':
            extra = ' · sesion: %s · %s' % ('si' if n in con else 'NO', ', '.join(donde_html(n))[:90])
        print('   %-44s %s:%d%s' % (n, funciones[n][0], funciones[n][1], extra))

if '--csv' in sys.argv:
    salida = Path(sys.argv[sys.argv.index('--csv') + 1])
    with io.open(salida, 'w', encoding='utf-8', newline='') as f:
        f.write('funcion,archivo,renglon,categoria,mira_sesion,recibe_token,paginas\n')
        for n in sorted(funciones):
            a, r, cuerpo = funciones[n]
            f.write('%s,%s,%d,%s,%s,%s,%s\n' % (n, a, r, categoria[n], 'si' if MIRA_SESION.search(cuerpo) else 'no',
                                               'si' if n in recibe_token else 'no', ' '.join(donde_html(n)) if categoria[n] != 'privada' else ''))
    print('csv: %d filas' % len(funciones))
