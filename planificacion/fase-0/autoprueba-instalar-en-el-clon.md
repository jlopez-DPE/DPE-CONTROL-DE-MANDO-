# La autoprueba del clon — instalar su reloj (una sola vez, 2 minutos)

**Qué cambió:** el clon se prueba solo. Lo que antes se pegaba en la consola lo corre ahora un reloj dentro del clon.
Para que ese reloj exista hay que instalarlo una vez, desde el libro. Después no hay que tocarlo.

La hace quien entra al libro de Google Sheets del clon con la cuenta del clon.

---

## 1 · Instalar el reloj de la autoprueba (1 minuto)

1. Abre el **libro de Google Sheets del clon**. Si ya estaba abierto, recárgalo (**F5**): el menú nuevo sale al abrir.
2. Arriba, menú **WMS Admin V15** → **🧪 Entorno de pruebas** → **Autoprueba: instalar o quitar su reloj**.
3. Sale una pregunta con tres botones. Pulsa **Sí**.

**Debe salir** un aviso con tres renglones:

- «Usuarios de prueba: PRB1, PRB2, PRB3 (pantallas puestas a PRB1, PRB2, PRB3).»
- «Carpeta de resultados en Drive: lista.»
- «Reloj instalado: cada 5 minutos.»

Si dice «FALTAN usuarios de prueba», dime cuáles.

## 2 · Mirar el reloj del Centro de mando (1 minuto)

1. En el libro: **Extensiones** → **Apps Script**. Se abre el editor.
2. A la izquierda, el icono del **reloj** (Activadores).
3. Busca el renglón que dice **mandoCargarPublicacion** y mira su columna **Implementación**.
   - Si dice **Encabezado**: está bien. No hagas nada.
   - Si dice **Versión** y un número: vuelve al libro → menú **WMS Admin V15** → **⏱️ Reinstalar el reloj del Centro de
     mando** → **Sí**. Debe decir «Reloj reinstalado».
4. En esa misma lista debe estar ahora un renglón **autopruebaReloj_**, con **Encabezado**.

---

**Qué me dices:** «instalado», y qué decía el renglón de `mandoCargarPublicacion` (Encabezado, o qué versión).

**Lo que pasa después, sin que hagas nada:** en los 5 minutos siguientes el reloj corre las pruebas E y F dentro del
clon y deja el resultado en Drive. Yo lo leo desde aquí.

**Lo que vas a ver en el clon:** un conteo cíclico nuevo del almacén 101 que se llama «AUTOPRUEBA E …», a nombre de
PRB1 y cerrado con ajuste. Es de la prueba. Nunca hay más de tres. No sale ningún correo por ellos.
