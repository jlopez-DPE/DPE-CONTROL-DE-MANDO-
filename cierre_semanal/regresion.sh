#!/bin/sh
# La regresion del cierre semanal: cada cierre_semanal/banco_*.py, uno tras otro (nunca en paralelo: varios abren una
# transaccion sobre AuditoriaCierre y la deshacen al final). Desde la raiz del repo, en Git Bash:
#   sh cierre_semanal/regresion.sh              la OBLIGATORIA: la que tiene que estar en verde para etiquetar una fase
#   sh cierre_semanal/regresion.sh --en-vivo    la EN VIVO: informativa, no frena las etiquetas (o regresion_en_vivo.sh)
# El registro completo queda en cierre_semanal/logs/regresion.log (logs/ no se versiona); aqui sale una linea por banco.
#
# EN VIVO (11/11/2026): los bancos que comparan contra el ERP del momento. Su resultado depende de lo que el ERP este
# haciendo mientras corren (el despacho edita los transitos de ruta en sitio; una devolucion entra con fecha de la semana
# pasada), no solo del codigo: el 11/11 a las 9 de la manana banco_foto fallo tres veces seguidas, cada vez con productos
# distintos, y la vispera a las 15:31 habia pasado. Por eso no estan en la obligatoria. Se corren aparte, mejor por la tarde
# y justo despues de una vuelta completa, y lo que digan se anota.
EN_VIVO="banco_foto banco_devoluciones"
cd "$(dirname "$0")/.." || exit 1
# 10/11/2026: el cierre corre en su propio entorno (cierre_semanal/.venv, armado con cierre_semanal/requirements.txt).
# CIERRE_PY cambia el Python, por ejemplo para probar un entorno recien armado.
PY="${CIERRE_PY:-cierre_semanal/.venv/Scripts/python}"
if [ ! -x "$PY" ] && [ ! -x "$PY.exe" ]; then
  echo "No esta $PY: arme el entorno (python -m venv cierre_semanal/.venv y pip install -r cierre_semanal/requirements.txt)"
  exit 1
fi
modo="obligatoria"
[ "$1" = "--en-vivo" ] && modo="en vivo"
es_en_vivo() { case " $EN_VIVO " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
mkdir -p cierre_semanal/logs
L="cierre_semanal/logs/regresion.log"
[ "$modo" = "en vivo" ] && L="cierre_semanal/logs/regresion_en_vivo.log"
: > "$L"
fallas=0
aparte=""
for f in cierre_semanal/banco_*.py; do
  b=$(basename "$f" .py)
  if [ "$modo" = "obligatoria" ] && es_en_vivo "$b"; then
    aparte="$aparte $b"
    continue
  fi
  if [ "$modo" = "en vivo" ] && ! es_en_vivo "$b"; then
    continue
  fi
  echo "===== $b" >> "$L"
  inicio=$(date +%s)
  PYTHONIOENCODING=utf-8 "$PY" "$f" >> "$L" 2>&1
  s=$?
  seg=$(( $(date +%s) - inicio ))
  echo "----- salida $b: $s" >> "$L"
  n=$(awk "/^===== $b\$/{f=1;next} /^=====/{f=0} f && /^ *ok /{c++} END{print c+0}" "$L")
  if [ "$s" -eq 0 ]; then
    printf "  ok    %-22s %4d  (%d s)\n" "$b" "$n" "$seg"
  else
    printf "  FALLO %-22s %4d  (%d s; ver %s)\n" "$b" "$n" "$seg" "$L"
    fallas=$((fallas+1))
  fi
done
if [ "$modo" = "en vivo" ]; then
  # Informativa: dice lo que vio y termina en 0. No frena una etiqueta.
  if [ "$fallas" -eq 0 ]; then
    echo "REGRESIÓN EN VIVO (informativa): todo en verde contra el ERP de las $(date +%H:%M)"
  else
    echo "REGRESIÓN EN VIVO (informativa): $fallas banco(s) no cuadran con el ERP de las $(date +%H:%M); detalle en $L. No frena las etiquetas: se anota"
  fi
  exit 0
fi
[ -n "$aparte" ] && echo "  aparte (en vivo, no cuentan):$aparte  →  sh cierre_semanal/regresion.sh --en-vivo"
if [ "$fallas" -eq 0 ]; then
  echo "REGRESIÓN DEL CIERRE: todo en verde (con $PY)"
else
  copia="cierre_semanal/logs/regresion_$(date +%Y%m%d_%H%M%S)_falla.log"
  cp "$L" "$copia"
  echo "REGRESIÓN DEL CIERRE: $fallas falla(s); detalle en $L (copia en $copia)"
fi
exit $fallas
