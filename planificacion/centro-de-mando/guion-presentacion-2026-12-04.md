# Guion · Presentación del Centro de mando · viernes 04/12/2026

**Versión del jueves 03/12/2026.** Vale con la versión 144 del clon (se publica esta noche si pasan sus pruebas). Si no
se publica, la 143 enseña los montos de arriba con el rezago dentro: ver «Si algo falla en vivo».

- Dura 15 minutos y luego preguntas.
- Se presenta con el clon, con tu usuario (el Admin): ves las cinco portadas.
- Las cifras no van aquí: cambian cada 30 minutos. Se leen en la portada, en vivo.

## Antes de empezar (5 minutos antes)

1. Abre el clon y entra al Centro de mando. La primera vez tarda unos segundos; después abre rápido.
2. Mira la hora de arriba: «Revisado a las …». Si dice que el dato tiene más de una hora, dilo al empezar: el cierre
   corre en esta PC y la PC tiene que estar encendida.
3. Ten a mano el PDF «Centro de mando - donde estamos (02-12-2026)», por si el clon no abre.

## 1. La idea, en una frase (1 minuto)

> «Cada persona abre el WMS y ve qué le toca hoy. El sistema revisa solo cada 30 minutos y nadie cierra un caso a mano:
> la revisión siguiente comprueba lo que se hizo.»

## 2. De dónde salen los números (1 minuto)

- Un programa en esta PC lee el SIC y el WMS cada 30 minutos. Solo lee: nunca escribe en el SIC.
- Aplica 27 reglas. Cada cosa que no cuadra es un **caso**, con su almacén, su área y su plazo.
- Cada caso es **pérdida** (falta mercancía o dinero) o **por cerrar** (un documento o un ajuste pendiente; no es
  pérdida).

## 3. Las portadas (8 minutos)

Arriba están los botones de las cinco portadas. Ve en este orden:

**6 · Directiva (2 minutos).** Empieza aquí: es la vista del dinero.

- La frase de arriba: cuánto pierde cada sucursal de lo que cuenta.
- Los tres montos: pérdida abierta, por cerrar y merma de 12 meses.
  - **La pérdida abierta y lo por cerrar son solo del día a día.** Dilo así: «Arriba está lo de hoy. Lo viejo no tapa
    lo nuevo.»
- Justo debajo, en su propia línea: **«El rezago, aparte»**, con su dinero. Dilo así: «Esto es lo viejo, lo de más de
  10 días hábiles. Se reparte en una sola tanda.»
- «Esperan tu decisión»: cada política es una sola decisión, tenga los casos que tenga.
- «Por sucursal»: la tabla con las metas. La pérdida y lo por cerrar de cada sucursal también son solo del día a día.

**4 · Coordinador (2 minutos).** Audita, no firma.

- Los vencidos de cada almacén, sin el rezago.
- «El rezago, aparte»: cuántos, cuántos críticos y su dinero.
- «Los que más se repiten»: los artículos con diferencia 3 veces o más.

**5 · Encargado de Sucursal (1 minuto).** Lo mismo que la Directiva, de una sola sucursal: arriba lo del día a día,
debajo su rezago con su dinero, y «Quién firma qué».

**3 · Encargado de Almacén (1 minuto).** Lo que tiene que resolver hoy, por plazo.

- **Aquí no hay montos.** El almacén ve cantidades, no dinero. Dilo: es a propósito.

**Admin · Repartir (2 minutos).** El cuadro de área por almacén: dónde están los casos.

- Abre «Quién responde» (llega con la versión 143): cada área de cada almacén tiene un dueño, con su segunda firma.
- Dilo así: «Desde aquí se decide de quién es cada caso. Las personas van por su número.»

## 4. Lo que todavía no está (1 minuto)

Cada portada lo dice abajo, en el recuadro «Todavía no». En resumen:

- **M2, lo que sigue:** resolver un caso desde aquí (recontar, justificar, ajustar, firmar) y que un caso vencido
  suba solo al nivel siguiente.
  - Dilo así: «Lo de adentro ya está hecho y probado en la PC: el WMS guarda cada acción, el cierre la revisa (quién
    contó, quién firma, si el documento del SIC cuadra) y contesta en menos de 40 minutos. Falta la pantalla con los
    botones.» (Es el bloque 2 de M2: no está en el clon todavía, a propósito.)
  - Las reglas ya están decididas (03/12): cada paso tiene su plazo en días hábiles; una firma que vence pasa al
    alterno, y si tampoco firma, la Directiva se entera. **El Coordinador nunca firma.**
  - Un ajuste manual del SIC sin sus firmas también será un caso (la regla R29).
- **M3:** el bot avisa a cada persona.
- **M4:** los indicadores con meta e historia.
- **El WMS de todos los días:** todo junto, al final, cuando estén M1 a M4. Lo publica el dueño del WMS.

## 5. Cómo sabemos que los números están bien (1 minuto)

- Cada cifra de las portadas se comparó con el cierre de la misma hora: todas iguales.
- Cada versión pasa sus pruebas automáticas antes de publicarse. Con un error, no se publica.

## Preguntas que pueden salir

| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué no está en el WMS de todos? | Se sube todo junto cuando esté completo. Subirlo a medias es enseñar casos que nadie puede resolver todavía. |
| ¿Qué es el rezago? | Los casos de más de 10 días hábiles. Van aparte para que no tapen lo de hoy, y se reparten en una sola tanda. |
| ¿Por qué la pérdida de arriba es tan chica? | Arriba es solo lo del día a día. Lo viejo está justo debajo, en «El rezago, aparte», con su dinero. Las dos juntas son el total. |
| ¿Y los casos de antes de octubre? | Son los «heredados»: se marcaron cuando arrancó cada regla. Entran a la tanda del rezago el día del arranque. El 02/12 se repasaron las reglas que no los volvían a mirar: 28 ya no se cumplían y se cerraron solos. |
| ¿Cuánto falta? | El plan estima 6 a 7 semanas para M2, M3 y M4. |
| ¿Quién ve el dinero? | Del Coordinador para arriba. El almacén, no. |
| ¿Y si la PC se apaga? | El dato se queda en la última revisión y la portada avisa que tiene más de una hora. |

## Si algo falla en vivo

- **La portada no abre:** usa el PDF «donde estamos» y sigue con la parte 4.
- **Una cifra extraña:** «Lo anoto y lo reviso con el cierre de esa hora.» No la expliques en vivo.
- **Si la 144 no se publicó** (te aviso el viernes temprano): la Directiva y la Sucursal enseñan arriba el total, con el
  rezago dentro, y el rezago no dice su dinero en ninguna portada. Dilo así: «Desde la versión siguiente, arriba queda
  solo lo del día y el rezago va en su propia línea, con su dinero.» El PDF «Centro de mando - antes y despues
  (03-12-2026)» lo enseña con las dos versiones.
