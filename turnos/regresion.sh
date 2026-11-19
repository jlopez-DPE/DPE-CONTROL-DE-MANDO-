#!/bin/sh
# La regresión completa del servicio de recepción: los bancos uno tras otro (nunca en paralelo: comparten el Telegram
# falso y la base de pruebas), las pruebas Node del WMS y banco_render. Desde la raíz del repo, en Git Bash:
#   sh turnos/regresion.sh
# El registro completo queda en turnos/datos/regresion.log (fuera de git); aquí sale una línea por banco y el resumen.
cd "$(dirname "$0")/.." || exit 1
mkdir -p turnos/datos
L="turnos/datos/regresion.log"
BANCOS="identidad rol bot avisos transicion e1 piloto ocultamiento oficina expediente aud salud instancia vigia configuracion jornada conteos llegada devolucion navegacion diferencias entradas viajes corte11 miniapp turnos atencion recepcion repositorio citas respaldo estimador recalibrar migracion traslado"
: > "$L"
fallas=0
total=0
# 10/11/2026: TURNOS_PY cambia el Python, por ejemplo para probar un entorno recien armado con turnos/requirements.txt.
PY="${TURNOS_PY:-turnos/.venv/Scripts/python}"
echo "Python: $PY" >> "$L"
for b in $BANCOS; do
  echo "===== $b" >> "$L"
  "$PY" "turnos/banco_$b.py" >> "$L" 2>&1
  s=$?
  echo "----- salida $b: $s" >> "$L"
  n=$(awk "/^===== $b\$/{f=1;next} /^=====/{f=0} f && /^  ok /{c++} END{print c+0}" "$L")
  total=$((total+n))
  if [ "$s" -eq 0 ]; then
    printf "  ok    %-12s %4d\n" "$b" "$n"
  else
    printf "  FALLO %-12s %4d (ver %s)\n" "$b" "$n" "$L"
    fallas=$((fallas+1))
  fi
done
echo "===== node" >> "$L"
node --test "pruebas_wms/*.test.js" >> "$L" 2>&1
s=$?
printf "  %s    node         %s\n" "$([ "$s" -eq 0 ] && echo ok || echo FALLO)" "$(grep -E '^ℹ (tests|pass|fail) ' "$L" | tail -3 | tr '\n' ' ')"
[ "$s" -eq 0 ] || fallas=$((fallas+1))
echo "===== render" >> "$L"
node turnos/banco_render.js >> "$L" 2>&1
s=$?
if [ "$s" -eq 0 ]; then echo "  ok    render"; else echo "  FALLO render"; fallas=$((fallas+1)); fi
if [ "$fallas" -eq 0 ]; then
  echo "REGRESIÓN: todo en verde ($total comprobaciones en los bancos)"
else
  # 10/11: una copia con fecha, para que la vuelta siguiente no borre la evidencia (asi se perdio el traceback de banco_e1).
  copia="turnos/datos/regresion_$(date +%Y%m%d_%H%M%S)_falla.log"
  cp "$L" "$copia"
  echo "REGRESIÓN: $fallas falla(s); detalle en $L (copia en $copia)"
  grep -n "FALLO\|falla(s)\|^ℹ fail [1-9]" "$L" | head -20
fi
exit $fallas
