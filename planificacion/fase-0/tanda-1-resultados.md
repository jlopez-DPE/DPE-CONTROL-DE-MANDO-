# Fase 0 · Tanda 1 — resultados de la prueba dentro del clon

El clon tiene la tanda 1 desde el 26/11/2026 a las 12:01 p. m. (implementación V40, versión 127; desde las 12:58 p. m.,
versión 128, que es la misma sin la prueba temporal del disparador). La prueba la hizo ese mismo día quien entra al clon
como Admin, con la hoja `tanda-1-prueba-en-el-clon.md`. Aquí está lo que salió.

**Resumen: las tres partes pasaron, y la copia a Drive de la noche del 26/11 también.** La prueba de la tanda 1 dentro
del clon está completa.

## Parte 1 · La consola, sin sesión — **31 de 31, todas OK** (26/11/2026, 12:12 p. m.)

Lo que imprimió la consola del clon, tal cual:

```
OK   ejecutarConsultaSQL → no existe para el navegador
OK   ejecutarConsultaSQL_ → no existe para el navegador
OK   getDbConfig → no existe para el navegador
OK   getDbConfig_ → no existe para el navegador
OK   exportarInstantanea → no existe para el navegador
OK   exportarInstantanea_ → no existe para el navegador
OK   exportarHoja → no existe para el navegador
OK   exportarHoja_ → no existe para el navegador
OK   getEmailsPorAlmacen → no existe para el navegador
OK   getEmailsPorAlmacen_ → no existe para el navegador
OK   sincronizarMaestrosDesdeSQL → no existe para el navegador
OK   sincronizarMaestrosDesdeSQL_ → no existe para el navegador
OK   configurarConexionSIC → no existe para el navegador
OK   configurarConexionSIC_ → no existe para el navegador
OK   getReporteKardex → no existe para el navegador
OK   getReporteKardex_ → no existe para el navegador
OK   getReporteAuditoriaDocumentos → no existe para el navegador
OK   getReporteAuditoriaDocumentos_ → no existe para el navegador
OK   getReporteKardexSemanal → no existe para el navegador
OK   getReporteKardexSemanal_ → no existe para el navegador
OK   getReporteKardexDetalle → no existe para el navegador
OK   getReporteKardexDetalle_ → no existe para el navegador
OK   reporte sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   reporte con una sesión inventada → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   Kárdex sin sesión → rechazó: Error: Tu sesión venció. Vuelve a entrar.
OK   la consulta al SIC por la puerta de los reportes → rechazó: Error: Reporte no permitido: ejecutarConsultaSQL_
OK   la conexión por la puerta de los reportes → rechazó: Error: Reporte no permitido: getDbConfig
OK   la copia a Drive, sin disparador → rechazó: Error: Solo la corre su disparador.
OK   la copia a Drive, con un disparador inventado → rechazó: Error: Solo la corre su disparador.
OK   sincronizar maestros, fuera del libro → rechazó: Error: Solo desde el menú del libro.
OK   configurar la conexión, fuera del libro → rechazó: Error: Solo desde el menú del libro.
FIN · 31 pruebas · todas OK · 26/11/2026, 12:12:25 p. m
```

Qué prueba, en Apps Script de verdad y no solo en las pruebas de esta PC:

- Las funciones cerradas no existen para el navegador, ni con el nombre de antes ni con el nuevo.
- La puerta de los reportes no contesta sin sesión ni con una sesión inventada, y no abre nada que no esté en su lista.
- La guardia de disparador rechaza al navegador, también cuando manda un disparador inventado.
- La guardia de menú rechaza fuera del libro: desde el web app no hay interfaz del libro.

## Parte 2 · El recorrido por pantalla — como Admin, **las 13 pantallas y los 31 reportes abren** (26/11/2026)

Las pantallas, a las 12:23 p. m.; los reportes, poco después. **Con un usuario de almacén, que no ve montos:** tres
reportes y el Kárdex abren, y los reportes salen sin montos (12:45 p. m.).

| # | Pantalla | Admin | Otro rol | Nota |
|---|---|---|---|---|
| 1 | Dashboard | OK | | |
| 2 | Recepción | OK | | Una orden de compra con sus renglones |
| 3 | Conteo cíclico | OK | | |
| 4 | Mis tareas | OK | | |
| 5 | Ejecución de un conteo | OK | | Sin cerrarlo |
| 6 | Logística · Almacén | OK | | |
| 7 | Logística · Compras | OK | | |
| 8 | Monitor · Kárdex | OK | OK | Entra por la puerta de los reportes |
| 9 | Centro de Reportes (los 31) | OK | OK, sin montos (tres reportes) | Los 31 abren con los filtros que la pantalla propone |
| 10 | Expediente de producto | OK | | |
| 11 | Control de ajuste | OK | | |
| 12 | Usuarios y roles | OK | — | |
| 13 | Manual | OK | | |
| 14 | Centro de mando | OK | | Con el aviso del archivo roto: era el corte de prueba |

## Parte 3 · Lo que queda por mirar

| Qué | Resultado |
|---|---|
| La prueba del disparador con «_» final (`cargador.prueba` en las «Cifras») | **Sí puede.** Un disparador creado por código llamó a una función privada: pedido a las 12:04:43, corrió a los 89 segundos, con el sobre de un disparador de verdad (`object:FULL`), y borró su propio disparador (26/11/2026) |
| El menú del libro: «Sincronizar Maestros SQL» y «Configurar conexión SIC» preguntan antes | **Sí, las dos preguntan antes** (26/11/2026). La entrada nueva «Configurar conexión SIC» está en el menú |
| Activadores del clon: qué funciones hay | Cinco, todos por tiempo (foto del 26/11, 12:45 p. m.): ver la tabla de abajo |
| ¿El editor ofrece una función terminada en «_» al agregar un activador? | **No.** La lista de «Añadir activador» no enseña ninguna función terminada en «_». Es la otra mitad de la pregunta, y la que le importa al original |
| Una pasada del cargador del Centro de mando después del cambio | **Sí.** Pasó a las 12:04:43 (arrancó la prueba del disparador) y siguió cada 5 minutos; a las 12:34:43, con la señal del disparador correcta |
| La copia a Drive de la noche del 26/11, y que el cierre la acepte | **Sí.** Salió a las 7:58:10 p. m., la primera corrida de `exportarInstantaneaADrive` con la guardia: su disparador pasó. Trae 10 hojas (ya sin `WMS_Diferencias` ni `WMS_OC_Enlaces`, y ninguna del Centro de mando), `WMS_Usuarios` con «Nivel» al final y sin la clave, y **pasa la revisión del cierre sin ningún reparo** |

### Los activadores del clon (26/11/2026, 12:45 p. m.)

| Función | Corre con | Última corrida | Tasa de error | Nota |
|---|---|---|---|---|
| `mandoCargarPublicacion` | **Versión 127** | 12:39:40 p. m. | 0 % | Se creó desde el web app: corre la versión publicada, no el código del editor |
| `exportarInstantaneaADrive` | Encabezado (el código del editor) | 25/11, 7:57:49 p. m. | 0 % | La de la noche del 26/11 será la primera con la guardia de disparador |
| `turnosRecoger` | Encabezado | 12:42:07 p. m. | 0.22 % | Del módulo de turnos (solo en el clon). Pública y sin guardia: tanda 2 |
| `turnosPublicarProveedores` | Encabezado | 12:40:57 p. m. | 0.47 % | Igual |
| `motorImportarAutomatico` | Encabezado | 12:35:24 p. m. | **100 %** | **Esa función no existe** en el código del clon ni en la historia del repositorio: es un activador viejo que falla siempre. No es de la tanda 1 |

- En el clon no hay activadores de correo ni de vencimiento: esos solo se podrán ver en el original.
- **«Ejecuciones», desde las 12:00 p. m. del 26/11: ninguna en rojo** (mirado por quien entra al clon, hacia las
  12:50 p. m.). Los dos de turnos corren con el código del editor, que desde las 12:00 es el de la tanda 1, y terminan
  bien.

**La prueba temporal del disparador ya contestó y se retiró del clon el 26/11/2026 a las 12:58 p. m.** (versión 128:
fuera `Prueba_Disparo.js`, su llamada en el cargador, el dato del diagnóstico, el renglón de la página y sus pruebas;
la versión 128 quedó igual a la carpeta local, 83 archivos). En el clon queda una propiedad del script que ya nadie
lee (`F0_PRUEBA_DISPARO`); se puede borrar a mano en la configuración del proyecto.
