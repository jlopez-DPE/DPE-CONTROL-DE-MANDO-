# Fase 0 · Tanda 2 — la prueba dentro del clon (bloque F: el margen del Kárdex)

**Qué cambió (decisión de la dirección del 26/11/2026):** el % de margen de una venta cuenta como un monto. **A quien no
ve montos, el Kárdex ya no le manda ese % ni su alerta** (margen de más, venta bajo el costo, margen normal), y el Excel
del Kárdex sale sin esas dos columnas. A quien sí ve montos le llega igual que antes.

La hace quien entra al clon como Admin. **Son unos 3 minutos.** Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

Hace falta **un usuario de prueba que no vea montos** (uno de almacén).

---

## 1 · Qué pegar en la consola (1 minuto, dos veces)

1. Entra **como Admin**, ve al **Monitor → Kárdex**, busca un producto que tenga ventas este mes y pulsa **Buscar**.
2. **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**. Pega este texto.
3. Sal, entra **con el usuario de almacén**, busca **el mismo producto** en el Kárdex y pega el mismo texto.
4. Copia los dos renglones que salieron y pégalos en el chat.

```js
(() => {
  if (typeof currentKardexData === 'undefined' || !currentKardexData || !Array.isArray(currentKardexData.movimientos)) {
    console.log('AQUÍ NO. Elige «userHtmlFrame» donde dice «top», busca primero un producto en el Kárdex y vuelve a pegar.'); return;
  }
  const m = currentKardexData.movimientos;
  const conMargen = m.filter((x) => x.margenPct !== null && x.margenPct !== undefined).length;
  const conAlerta = m.filter((x) => x.auditVentas && x.auditVentas !== 'N/A').length;
  console.log('Kárdex · ' + (currentUser && currentUser.verMoneda ? 've montos' : 'NO ve montos') + ' · movimientos: ' + m.length +
    ' · con % de margen: ' + conMargen + ' · con alerta de ventas: ' + conAlerta + ' · marca «sin margen» del servidor: ' + (currentKardexData.sinMargen === true ? 'sí' : 'no'));
})();
```

**Qué debe salir:**

- Como Admin: `ve montos`, con **% de margen** y **alerta de ventas** en varios movimientos, y `marca … : no`.
- Con el usuario de almacén: `NO ve montos`, los **mismos movimientos**, **con % de margen: 0**, **con alerta de ventas:
  0** y `marca … : sí`.

---

## 2 · Qué mirar (2 minutos)

Con el usuario de almacén, en ese mismo Kárdex:

1. **En la tabla** no hay ninguna etiqueta con porcentaje al lado de las ventas, ni renglones en rojo o naranja por margen.
2. Pulsa **Excel**. En el archivo **no están** las columnas `Audit_Ventas` ni `Margen%`. Las demás, sí.

**Qué me dices:** los dos renglones de la consola, y «bien» o el número del paso que no salió como dice aquí.
