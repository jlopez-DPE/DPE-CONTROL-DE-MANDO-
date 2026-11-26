# -*- coding: utf-8 -*-
# medir_tanda2_riesgo.py — Para el plan de la tanda 2 (solo lectura): de las funciones públicas «internas» (las que el navegador
# no nombra), cuáles se pueden renombrar con «_» mecánicamente y cuáles piden mirarlas a mano.
# Clasifica cada aparición del nombre en los .js: definición · llamada «nombre(» · propiedad «.nombre» · llave «nombre:»
# · dentro de comillas · referencia suelta (se pasa como valor: arr.map(nombre)) · variable o parámetro con ese nombre.
# Uso: python medir_tanda2_riesgo.py <carpeta> [--ver limpias|comillas|propiedad|llave|suelta|variable|nadie] [--n 40]
import io
import re
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
carpeta = Path(sys.argv[1])
ID = r'[A-Za-z0-9_$]'
ANTES = {'doGet', 'include', 'verificarCredenciales', 'accesoVerificarSesion', 'accesoCerrarSesion', 'accesoSolicitarCodigo', 'accesoRestablecerClave'}


def leer(p):
    with io.open(p, 'r', encoding='utf-8', errors='replace', newline='') as f:
        return f.read()


js = {p.name: leer(p) for p in sorted(carpeta.glob('*.js'))}
html = '\n'.join(leer(p) for p in sorted(carpeta.glob('*.html')))
todo = '\n'.join(js.values())
DEF = re.compile(r'^(?:async\s+)?function\s+(%s+)\s*\(' % ID, re.M)
nombres = {m.group(1) for t in js.values() for m in DEF.finditer(t)}
disparadores = set(re.findall(r"newTrigger\(\s*['\"](%s+)['\"]" % ID, todo)) | {n for n in nombres if n.startswith('trigger')} | \
    ({'exportarInstantaneaADrive', 'mandoCargarPublicacion', 'turnosRecoger', 'turnosPublicarProveedores'} & nombres)
menu = set(re.findall(r"addItem\(\s*(?:'[^']*'|\"[^\"]*\")\s*,\s*['\"](%s+)['\"]" % ID, todo)) | ({'onOpen'} & nombres)
internas = sorted(n for n in nombres if not n.endswith('_') and n not in ANTES and n not in disparadores and n not in menu
                  and not re.search(r'(?<!%s)%s(?!%s)' % (ID, re.escape(n), ID), html))

# Quita comentarios y marca las cadenas, para saber si una aparición está dentro de comillas.
TOKEN = re.compile(r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", re.S)


def zonas(texto):
    """Devuelve una lista paralela al texto: 'c' comentario, 's' cadena, ' ' código."""
    z = [' '] * len(texto)
    for m in TOKEN.finditer(texto):
        clase = 'c' if texto[m.start()] == '/' else 's'
        for i in range(m.start(), m.end()):
            z[i] = clase
    return z


ZONAS = {a: zonas(t) for a, t in js.items()}
resumen = {}
for n in internas:
    pal = re.compile(r'(?<!%s)%s(?!%s)' % (ID, re.escape(n), ID))
    c = Counter()
    for a, t in js.items():
        z = ZONAS[a]
        for m in pal.finditer(t):
            i, j = m.start(), m.end()
            if z[i] == 'c':
                c['comentario'] += 1
                continue
            if z[i] == 's':
                c['comillas'] += 1
                continue
            antes = t[max(0, i - 12):i]
            despues = t[j:j + 3]
            if re.search(r'function\s+$', antes):
                c['definicion'] += 1
            elif antes.rstrip().endswith('.'):
                c['propiedad'] += 1
            elif re.match(r'\s*:(?!:)', despues) and not re.search(r'[?]\s*$', antes):
                c['llave'] += 1
            elif re.search(r'\b(?:var|let|const)\s+$', antes) or (
                    re.search(r'[,(]\s*$', antes) and re.match(r'\s*[,)=]', despues)
                    and re.search(r'function\s*%s*\s*\([^)]*$' % ID, t[max(0, i - 200):i])):
                c['variable'] += 1
            elif re.match(r'\s*\(', despues):
                c['llamada'] += 1
            else:
                c['suelta'] += 1
    resumen[n] = c

limpias = [n for n, c in resumen.items() if not (c['comillas'] or c['propiedad'] or c['llave'] or c['suelta'] or c['variable']) and c['definicion'] == 1]
print('carpeta: %s · internas: %d' % (carpeta.name, len(internas)))
print('   limpias (una definición y solo llamadas «nombre(»): %d' % len(limpias))
for k, texto in (('comillas', 'aparecen también entre comillas'), ('propiedad', 'también como propiedad «.nombre»'), ('llave', 'también como llave «nombre:»'),
                 ('suelta', 'también sueltas (se pasan como valor)'), ('variable', 'hay una variable o un parámetro con ese nombre')):
    print('   %-52s %d' % (texto + ':', sum(1 for c in resumen.values() if c[k])))
print('   definidas más de una vez: %d' % sum(1 for c in resumen.values() if c['definicion'] > 1))
print('   sin ninguna llamada (nadie las usa desde el servidor): %d' % sum(1 for c in resumen.values() if c['llamada'] == 0 and c['suelta'] == 0))
print('   menciones a cambiar en las limpias: %d' % sum(resumen[n]['definicion'] + resumen[n]['llamada'] for n in limpias))

if '--ver' in sys.argv:
    cual = sys.argv[sys.argv.index('--ver') + 1]
    tope = int(sys.argv[sys.argv.index('--n') + 1]) if '--n' in sys.argv else 40
    lista = limpias if cual == 'limpias' else [n for n, c in resumen.items() if c[cual]]
    if cual == 'nadie':
        lista = [n for n, c in resumen.items() if c['llamada'] == 0 and c['suelta'] == 0]
    for n in sorted(lista)[:tope]:
        print('   %-44s %s' % (n, dict(resumen[n])))
