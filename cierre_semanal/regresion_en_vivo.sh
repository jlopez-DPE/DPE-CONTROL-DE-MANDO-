#!/bin/sh
# La regresion EN VIVO del cierre (11/11/2026): los bancos que comparan contra el ERP del momento (banco_foto y
# banco_devoluciones). Es informativa: no frena las etiquetas y siempre termina en 0. Mejor por la tarde y justo despues de
# una vuelta completa del cierre. La lista y el porque estan en regresion.sh.
#   sh cierre_semanal/regresion_en_vivo.sh
exec sh "$(dirname "$0")/regresion.sh" --en-vivo
