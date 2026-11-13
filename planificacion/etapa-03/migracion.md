# Migración de SQLite a SQL Server (corte 2, F0)

Generado el 2026-10-16 15:15 por `migrar_sqlite.py`. Origen: `C:\Users\Owner\Desktop\App investigacion Productos\turnos\datos\turnos.sqlite`. Destino: localhost\SQLEXPRESS · Recepcion.

- Modo: migración completa en una transacción.
- Resultado: **las cuentas y las sumas coinciden**.
- Fotos en el destino: 2.6 MB en bytes de imagen.

| Tabla | Filas origen | Filas destino | Suma de | Origen | Destino | |
|---|---|---|---|---|---|---|
| meta | 1 | 1 |  | None | None | igual |
| puertas | 3 | 3 |  | None | None | igual |
| contadores | 6 | 6 | ultimo | 11.0 | 11.0 | igual |
| turnos | 8 | 8 | numero | 18.0 | 18.0 | igual |
| fotos | 14 | 14 | bytes | 2739596.0 | 2739596.0 | igual |
| intentos | 31 | 31 |  | None | None | igual |
| eventos | 16 | 16 | id | 136.0 | 136.0 | igual |
| cambios | 5 | 5 | seq | 15.0 | 15.0 | igual |
| intentos_turno | 1 | 1 |  | None | None | igual |
| pantallas | 3 | 3 |  | None | None | igual |
| proveedores_almacen | 51 | 51 |  | None | None | igual |
| aperturas_reales | 1 | 1 |  | None | None | igual |

Los `seq` de `cambios` y los `id` de `eventos` se conservaron (IDENTITY_INSERT): el cursor del WMS sigue valiendo.
La sal de `meta` es la del origen: las huellas de IP de los límites siguen siendo las mismas.