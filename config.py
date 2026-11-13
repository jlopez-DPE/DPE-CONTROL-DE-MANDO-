# -*- coding: utf-8 -*-
"""
config.py - Parametros del Motor de Investigacion de Inventario.

Todo lo que sea una decision de negocio vive aqui, no en el codigo.
"""
from pathlib import Path

# ============================================================
# RUTAS
# ============================================================
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
INPUT_DIR = DATA_DIR / "input"
OUTPUT_DIR = DATA_DIR / "output"
DB_PATH = DATA_DIR / "almacen_analitico.db"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Se toma el export mas reciente de data/input/ si no se pasa uno explicito.
INPUT_GLOB = "WMS_export*.xlsx"

# Nombres de pestana en el libro del WMS
HOJAS = {
    "usuarios":   "WMS_Usuarios",
    "cache":      "WMS_Dashboard_Cache",
    "config":     "WMS_Config",
    "proveedores": "WMS_Maestro_Proveedores",
    "productos":  "WMS_Maestro_Productos",
    "conteos":    "WMS_Conteos_Header",
    "detalle":    "WMS_Conteos_Detalle",
    "logistica":  "WMS_Logistica_Historial",
}

# ============================================================
# ALMACENES  -  el 102 es LOGICO: no tiene espacio propio
# ============================================================
ALMACENES = {
    101: {"nombre": "Principal",      "tipo": "fisico", "sitio": "101", "empresa": "DPE"},
    202: {"nombre": "San Cristobal",  "tipo": "fisico", "sitio": "202", "empresa": "DPE"},
    203: {"nombre": "Detalle",        "tipo": "fisico", "sitio": "203", "empresa": "DPE"},
    102: {"nombre": "Optimar",        "tipo": "logico", "sitio": "101", "empresa": "OPT"},
}
# El conteo del 101 cubre fisicamente tambien al 102.
SITIOS = {"101": [101, 102], "202": [202], "203": [203]}

# ============================================================
# CALIDAD DE DATO
# ------------------------------------------------------------
# Ninguna fila se borra. Todo se marca. Cada indicador declara
# sobre que base se calculo.
# ============================================================
# Digitaciones redondas detectadas en el diagnostico (10k / 100k / 1M)
CANTIDADES_IMPOSIBLES = [10_000, 100_000, 1_000_000]

# Un conteo fisico N veces mayor que el stock del sistema y por encima
# de este piso absoluto se marca como sospechoso de digitacion.
RATIO_FISICO_VS_STOCK = 100
PISO_ABSOLUTO_SOSPECHA = 1_000

# ============================================================
# TOLERANCIA  -  DECISION DE NEGOCIO PENDIENTE
# ------------------------------------------------------------
# Con tolerancia 0 el ERI es 28.5%. Con +-1 unidad sube a 65.2%.
# Lo correcto es tolerar por VALOR, no por unidades: una unidad de
# un producto de RD$5 no es lo mismo que una de RD$1,500.
# Mientras no se decida, se calculan las dos versiones.
# ============================================================
TOLERANCIA_UNIDADES = 0.0      # |diferencia| <= esto  -> se considera exacta
TOLERANCIA_VALOR = 0.0         # |diferencia * costo| <= esto -> exacta
TOLERANCIAS_REPORTE = [0.0, 1.0, 2.0]   # se reporta el ERI a cada nivel

# ============================================================
# SCORING DE RIESGO
# ============================================================
# Nada entra a un ranking con menos conteos que esto.
MIN_CONTEOS_RANKING = 3
MIN_VERIFICACIONES = 1

# Suavizado bayesiano de la tasa de confirmacion.
# Con 1 sola verificacion, una tasa de 100% no es creible: se
# encoge hacia la media global usando un peso equivalente a K observaciones.
SUAVIZADO_K = 3.0

# Pesos del promedio geometrico ponderado. Deben sumar 1.
PESOS_RIESGO_INVENTARIO = {
    "impacto":     0.35,   # valor economico medio de la diferencia
    "frecuencia":  0.25,   # tasa de falla por conteo
    "confianza":   0.30,   # tasa de confirmacion en recuento
    "persistencia": 0.10,  # recencia + racha
}
PESOS_RIESGO_MEDICION = {
    "frecuencia":   0.30,
    "inconsistencia": 0.35,  # 1 - tasa de confirmacion
    "volatilidad":  0.25,    # dispersion entre recuentos del mismo origen
    "exposicion":   0.10,    # cuantas veces se ha contado
}

# Piso para el promedio geometrico (evita que un cero anule todo el score)
PISO_FACTOR = 0.02

# Ventana para "racha" y recencia
DIAS_RECENCIA_MAX = 180

# ============================================================
# PATRONES
# ============================================================
# Un subgrupo por debajo de esto no se reporta: no es patron, es azar.
MIN_N_SUBGRUPO = 15
# Nivel de significancia antes de corregir por comparaciones multiples
ALFA = 0.05

# ============================================================
# PRIORIZACION DE CONTEOS
# ============================================================
# Fraccion de la capacidad diaria que se sortea al azar para romper el
# sesgo de muestreo. Sin esto el sistema solo aprende de lo que ya se mira.
CUOTA_ALEATORIA = 0.20
TOP_PRIORIZACION = 40

# Semilla fija: la priorizacion tiene que ser reproducible y auditable.
SEMILLA = 20260828


# ============================================================
# EXPEDIENTES  (Fase 4)
# ------------------------------------------------------------
# La unidad de investigacion es PRODUCTO x ALMACEN, no la linea de
# conteo: se investiga "este producto en este almacen", y esa clave
# se mantiene estable entre corridas.
# ============================================================
EXPEDIENTES_PATH = DATA_DIR / "expedientes.xlsx"

# Se abre expediente por encima de este score... pero ademas con tope.
# Un umbral solo produjo 222 casos: una cartera que nadie puede trabajar.
# Un equipo de auditoria atiende una cola, no un universo.
UMBRAL_ABRIR_EXPEDIENTE = 60
MAX_EXPEDIENTES_POR_RIESGO = 25

# Maquina de estados. El motor solo crea en 'Detectada'; el resto lo mueve una persona.
ESTADOS = [
    "Detectada",              # el motor la encontro; nadie la ha tomado
    "En investigacion",       # alguien la asumio
    "Evidencia recopilada",   # se junto lo necesario
    "Analizada",              # hay conclusion
    "Pendiente de decision",  # espera a un supervisor
    "Resuelta",               # se actuo
    "Cerrada",                # se verifico que quedo resuelta
    "Reabierta",              # volvio a fallar despues de cerrada
    "Descartada",             # falso positivo
]
ESTADOS_ABIERTOS = ["Detectada", "En investigacion", "Evidencia recopilada",
                    "Analizada", "Pendiente de decision", "Reabierta"]

# Catalogo de causas. Las dos ultimas salieron del diagnostico de Fase 0.
CAUSAS = [
    "Error de conteo", "Error de registro", "Error de recepcion",
    "Error de despacho", "Error de traslado", "Error de ubicacion",
    "Devolucion no procesada", "Movimiento pendiente", "Duplicidad",
    "Anulacion incorrecta", "Ajuste incorrecto", "Problema de parametrizacion",
    "Problema del sistema", "Perdida fisica",
    "Error de conversion de empaque",          # Factor_Caja / Master-Dependiente
    "Frontera entre almacen logico y fisico",  # 101 <-> 102
    "Diferencia no explicada",                 # <- salida por defecto
    "Otra causa",
]

ACCIONES = [
    "A - Ajustar",            "B - No ajustar todavia",
    "C - Revisar documento",  "D - Revisar proceso",
    "E - Escalar",            "F - Diferencia no explicada",
]

CONFIANZA = ["Alto", "Medio", "Bajo"]

# Dias tras el cierre en los que se vigila si el producto vuelve a fallar.
VENTANA_SEGUIMIENTO_DIAS = 90
