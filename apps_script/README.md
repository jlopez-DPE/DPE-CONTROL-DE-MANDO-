# Tablero en Apps Script

El motor corre local y publica aqui. Este lado no calcula nada: recibe el
resultado ya verificado y lo deja en la hoja.

## Puesta en marcha

1. Crear la hoja de calculo del tablero y abrir su Apps Script.
2. Anotar el ID del script en `.clasp.json` (ver plantilla abajo).
3. `clasp push`
4. En **Configuracion del proyecto -> Propiedades del script**, agregar:
   `TOKEN` = una cadena larga y aleatoria.
   Esa misma cadena va en el `.env` del motor como `TABLERO_TOKEN`.
   Nunca en el codigo, nunca en el repositorio.
5. Proteger las hojas `Hallazgos` e `Indicadores`: son salida del motor,
   no un lugar donde escribir a mano.

## El camino que funciona: Drive para escritorio + disparador

El dominio cierra la Web App por dos lados a la vez, y el segundo es el que
la mata: no permite acceso *cualquier persona*, y ademas fuerza
**ejecutar como el usuario que accede**. Aunque se resolviera lo primero, el
script correria con los permisos de quien llama, y el motor no tiene ninguno.

Con un disparador el sentido se invierte: en vez de que el motor empuje
desde fuera, la hoja va a buscar. Y como el disparador corre con la cuenta
de quien lo instala, tiene todos los permisos sin credencial nueva.

1. Instalar **Google Drive para escritorio**.
2. Correr el motor apuntando la salida a la carpeta sincronizada:

   ```
   python investigar.py discrepancias.csv --fecha 2026-08-26 ^
       --carpeta-tablero "G:\Mi unidad\Tablero"
   ```

3. En la hoja: **Tablero -> Importar sola cada 15 min**.

Y ya. El motor escribe, Drive sincroniza, el disparador importa y el tablero
se rehace. Sin token, sin Web App, sin administrador.

Guarda el id del ultimo archivo procesado, asi que un disparador cada quince
minutos no reescribe la hoja noventa y seis veces al dia.

**Tablero -> Importar resultados desde Drive** hace lo mismo a mano, para
cuando no se quiere esperar.

## Por que la Web App quedo descartada

El diseno era que el motor publicara solo con un POST a la Web App. No se
puede todavia:

- El administrador de `optimarrd.com` tiene **desactivado el acceso
  "cualquier persona"** para aplicaciones web. `clasp deploy` lo dice:
  *ANYONE access has been disabled by your domain administrator*.
- Con acceso **dominio** si despliega, pero entonces el motor tiene que
  autenticarse. Las credenciales de clasp no alcanzan: llegan hasta
  `drive.metadata.readonly` y el script necesita `spreadsheets`. La Web App
  responde HTML de *Authorization needed*.

Para desbloquearlo hace falta **una de estas dos**:

1. Que el administrador permita el acceso "cualquier persona" para
   aplicaciones web. Con eso el token compartido vuelve a ser suficiente y
   `--publicar` funciona.
2. Un cliente OAuth propio en Google Cloud (proyecto, API de Sheets
   habilitada, cliente de aplicacion de escritorio). El motor pide consentimiento
   una vez en el navegador y guarda el token localmente.

Mientras tanto, la importacion desde Drive hace el mismo trabajo.

## Importar sin credenciales

1. Correr el motor. Deja dos CSV en `data/salida/`.
2. Subirlos a Drive, arrastrandolos.
3. En la hoja: **Tablero -> Importar resultados desde Drive**.

Toma los mas recientes que empiecen por `hallazgos_` e `indicadores_`,
escribe las dos hojas y rehace el tablero. Escribe exactamente lo mismo que
escribiria `doPost`: la hoja no distingue por donde entro el dato.

Si el archivo trae mas de un conteo no lo importa y avisa. Eso solo pasa si
alguien concateno dos salidas, y el resultado seria un tablero mezclado.

## `.clasp.json`

No se versiona porque lleva el ID del script. Plantilla:

```json
{ "scriptId": "EL_ID_DE_TU_SCRIPT", "rootDir": "apps_script" }
```

## Hojas que crea

| Hoja | Que lleva |
|---|---|
| `Hallazgos` | una fila por referencia investigada, con causa, confianza y veredicto |
| `Indicadores` | los numeros de portada del tablero |
| `Bitacora` | cuando se publico cada conteo, para saber si lo que se ve esta fresco |
| `Tablero` | la vista de gerencia, que se rehace sola en cada publicacion |

Publicar el mismo conteo dos veces reemplaza sus filas, no las duplica:
volver a correr el motor tras corregir el archivo de entrada es normal.

## Comprobar que esta vivo

Abrir la URL de la implementacion en el navegador. Responde JSON con la
fecha de la ultima publicacion. No expone ningun dato del inventario.

## El tablero

`Tablero.gs` arma la vista que mira la gerencia y **no calcula nada**: los
indicadores llegan ya calculados desde el motor. Si el tablero recalculara
por su cuenta habria dos versiones del mismo numero y tarde o temprano
dejarian de coincidir, sin que nadie sepa cual creer.

La unica excepcion es el estatus por familia, con la misma regla que el
redactor en Python: manda el hallazgo mas debil. Cinco referencias
conciliadas y una en investigacion no dan una familia conciliada.

Se rehace solo al publicar, no con un boton. Si publicar y actualizar fueran
dos pasos, tarde o temprano se haria el primero y no el segundo, y la
gerencia miraria cifras del conteo anterior sin saberlo. El menu
**Tablero -> Actualizar** existe igual, para rehacerlo a mano.

### Lo primero que se ve es si el dato esta fresco

El motor corre a mano, cuando hay algo que investigar. Arriba del todo va la
antiguedad del analisis, y pasados 7 dias se pone en rojo y lo dice con
todas sus letras. Un tablero que muestra cifras de hace tres semanas sin
avisarlo es peor que no tener tablero.

### El razonamiento esta, pero no estorba

Cada causa lleva el razonamiento completo y su contraevidencia en la nota de
la celda. Se ve al pasar el cursor y no ocupa espacio en la vista.
