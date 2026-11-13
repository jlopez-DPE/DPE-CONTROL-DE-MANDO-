# -*- coding: utf-8 -*-
"""
conduce_pdf.py - El conduce de devolución en PDF (etapa 5, E3; decisiones D4, D4b y D4c del 02/11/2026).

Lo emite el servicio cuando Compras rechaza un no esperado (desde el bot o la ficha) y cuando el encargado confirma la
llegada con algo que vuelve en el camión. Un conduce por recepción y evento, con todas las líneas que vuelven en ese momento.
Lleva la empresa (empresa.json), el número «REC-… / n», fecha y hora, proveedor y RNC, factura, OC, chofer, placa y turno,
la tabla código · descripción · cantidad · UMB · motivo, quién lo emite y dos renglones de firma. Sin montos: es un conduce.

    datos = generar(empresa, rec, numero, lineas, emitido_por, ahora, turno=None)   -> bytes del PDF

Usa fpdf2 (pura Python, MIT; instalada en turnos\\.venv el 02/11/2026: fpdf2==2.9.0). Las fuentes base de PDF solo saben
cp1252: lo que no cabe (emojis, flechas) se reemplaza antes de escribir.
"""
from fpdf import FPDF

_REEMPLAZOS = {"–": "-", "—": "-", "→": "->", "✓": "v", " ": " ", "…": "..."}


def texto_pdf(s):
    """Solo caracteres de cp1252: lo demás se reemplaza o se quita."""
    s = str("" if s is None else s)
    for a, b in _REEMPLAZOS.items():
        s = s.replace(a, b)
    return s.encode("cp1252", errors="replace").decode("cp1252")


def _g(v):
    try:
        return "{:g}".format(float(v or 0))
    except (TypeError, ValueError):
        return str(v or "")


def nombre_archivo(rec_id, numero, folio=None):
    """04/11: con folio, el archivo se llama como el conduce (DEV-101-000001.pdf); los de antes, conduce_<REC>_<n>.pdf."""
    if folio:
        return "%s.pdf" % str(folio).replace("/", "-")
    return "conduce_%s_%d.pdf" % (str(rec_id).replace("/", "-"), int(numero))


def generar(empresa, rec, numero, lineas, emitido_por, ahora, turno=None, ocs=(), folio=None):
    """
    empresa: {nombre, direccion, telefonos, correo, rnc}; rec: la REC (rec_id, proveedor_nombre, proveedor_rnc, factura, chofer, placa);
    lineas: [{master_id, descripcion, cantidad, umb, motivo}]; emitido_por: nombre; ahora: datetime; turno: {numero} o None; ocs: números de OC;
    folio: el número del conduce (DEV-101-000001, 04/11), grande arriba; la REC queda como referencia.
    """
    e = empresa or {}
    t = turno or {}
    pdf = FPDF(format="letter")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(16, 14, 16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, texto_pdf(e.get("nombre") or "Empresa"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for linea in (e.get("direccion"), " · ".join(x for x in [("Tel. " + e["telefonos"]) if e.get("telefonos") else "", e.get("correo") or "", ("RNC " + e["rnc"]) if e.get("rnc") else ""] if x)):
        if linea:
            pdf.cell(0, 5, texto_pdf(linea), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 17)
    pdf.cell(0, 9, texto_pdf("CONDUCE DE DEVOLUCIÓN"), new_x="LMARGIN", new_y="NEXT")
    if folio:
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 10, texto_pdf("Nº %s" % folio), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, texto_pdf("Recepción %s · %s" % (rec.get("rec_id") or "", ahora.strftime("%d/%m/%Y %H:%M"))), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, texto_pdf("Nº %s / %d · %s" % (rec.get("rec_id") or "", int(numero), ahora.strftime("%d/%m/%Y %H:%M"))), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    datos = [("Proveedor", " · ".join(x for x in [rec.get("proveedor_nombre") or "", ("RNC " + rec["proveedor_rnc"]) if rec.get("proveedor_rnc") else ""] if x)),
             ("Factura", rec.get("factura") or ""), ("Orden(es) de compra", ", ".join(str(o) for o in ocs) or "—"),
             ("Chofer · placa", " · ".join(x for x in [rec.get("chofer") or "", rec.get("placa") or ""] if x) or "—"),
             ("Turno", str(t.get("numero") or "—")), ("Almacén", str(rec.get("almacen") or ""))]
    pdf.set_font("Helvetica", "", 10)
    for k, v in datos:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(42, 6, texto_pdf(k), new_x="END")
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 6, texto_pdf(v), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, texto_pdf("Mercancía que vuelve en el camión"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    filas = [("Código", "Descripción", "Cantidad", "UMB", "Motivo")]
    for l in lineas:
        filas.append((str(l.get("master_id") or ""), str(l.get("descripcion") or l.get("master_id") or ""), _g(l.get("cantidad")), str(l.get("umb") or ""), str(l.get("motivo") or "")))
    # 05/11: el código del SIC tiene 12 dígitos: con 18 se partía en dos renglones; 25 lo deja en uno (el ancho total no cambia)
    with pdf.table(col_widths=(25, 57, 16, 16, 68), text_align=("LEFT", "LEFT", "RIGHT", "LEFT", "LEFT"), line_height=5.5) as tabla:
        for i, fila in enumerate(filas):
            r = tabla.row()
            for celda in fila:
                r.cell(texto_pdf(celda))
    pdf.ln(5)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, texto_pdf("Emite: %s" % (emitido_por or "")), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(14)
    y = pdf.get_y()
    pdf.line(20, y, 95, y)
    pdf.line(120, y, 195, y)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(20, y + 1)
    pdf.cell(75, 5, texto_pdf("Entrega (almacén)"), align="C")
    pdf.set_xy(120, y + 1)
    pdf.cell(75, 5, texto_pdf("Recibe (chofer)"), align="C")
    salida = pdf.output()
    return bytes(salida)
