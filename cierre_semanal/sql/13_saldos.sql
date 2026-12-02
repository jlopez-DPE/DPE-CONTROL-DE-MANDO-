/* =====================================================================
   13_saldos.sql - El area «Saldos» (M2, bloque 1, 02/12/2026).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/13_saldos.sql', B.BASE))"

   POR QUE

   Decision de la direccion (01/12/2026): «Saldos» = R08, R09 y R14. Hasta hoy
   las tres iban en «Inventario», que es del Encargado de Almacen de cada
   sucursal; un saldo negativo, una fraccion imposible o unos decimales que no
   son residuo no los arregla el: los mira el Coordinador de Operaciones. La
   R13 («Saldo guardado descuadrado») se queda en Sistemas.

   QUE CAMBIA (ninguna tabla nueva; solo la etiqueta del area)

   aud.regla.area_responsable   'Saldos' en R08, R09 y R14
   aud.hallazgo.area            'Saldos' en TODOS los renglones de esas tres
                                reglas, tambien los cerrados: un renglon que
                                desaparece y vuelve (un saldo negativo que va
                                y viene entre dos fotos) se reabre con el area
                                que tenia, y volveria a caer en «Inventario».

   El area solo la lee el Centro de mando (mando.py): con ella busca al dueño
   del caso en la tabla de «Quien responde» del WMS. Ni las reglas, ni los
   montos, ni los mensajes, ni los reportes cambian.

   Las reglas nuevas nacen ya con su area: reglas.py (R08, R09, R14) y la
   semilla de cargar.py dicen «Saldos» desde el mismo cambio.

   Para deshacerlo: lo mismo con 'Inventario'.
   ===================================================================== */

UPDATE aud.regla SET area_responsable = 'Saldos'
WHERE RTRIM(regla_id) IN ('R08', 'R09', 'R14') AND ISNULL(area_responsable, '') <> 'Saldos';
GO

UPDATE aud.hallazgo SET area = 'Saldos'
WHERE RTRIM(regla_id) IN ('R08', 'R09', 'R14') AND ISNULL(area, '') <> 'Saldos';
GO
