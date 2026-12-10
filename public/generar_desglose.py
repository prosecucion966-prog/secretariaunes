# generar_desglose.py
# Genera:
#   data/datos.json     -> agregado por núcleo (para app.js)
#   data/desglose.json  -> matriz APTO/NO APTO × PNF × NÚCLEO × GÉNERO
import json, re, unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import openpyxl

ARCHIVO_XLSX = "COMPILADO GENERAL.xlsx"
HOJA = "APTOS"
SALIDA_DATOS = Path("data/datos.json")
SALIDA_DESGLOSE = Path("data/desglose.json")
SEMANA = 1

# Columnas: B=N°, C=NOMBRES, D=APELLIDOS, E=CÉDULA,
# F=GENERO, G=PROGRAMA NACIONAL DE FORMACIÓN, H=NÚCLEO, I=ESTATUS
COL_NUMERO   = "N"
COL_GENERO   = "GENERO"
COL_PNF      = "PROGRAMA NACIONAL DE FORMACION"
COL_NUCLEO   = "NUCLEO"
COL_ESTATUS  = "ESTATUS"

MAPA_NUCLEOS = {
    "ALTOS M": "MIRANDA - ALTOS MIRANDINOS",
    "AMAZONAS": "AMAZONAS",
    "ANZOATEGUI": "ANZOÁTEGUI",
    "APURE": "APURE",
    "ARAGUA": "ARAGUA",
    "BARINAS": "BARINAS",
    "BOLIVAR": "BOLIVAR",
    "BOLIVAR PUERTO ORDAZ": "BOLÍVAR - PUERTO ORDAZ",
    "CARMEN DE URIA": "CARMEN DE URIA",
    "CARABOBO": "CARABOBO",
    "CARACAS": "CARACAS",
    "COJEDES": "COJEDES SAN CARLOS",
    "COJEDES SAN CARLOS": "COJEDES SAN CARLOS",
    "DELTA AMACURO": "DELTA AMACURO",
    "EL JUNQUITO": "EL JUNQUITO (ACADEMIA CPNB)",
    "EL JUNQUITO ACADEMIA CPNB": "EL JUNQUITO (ACADEMIA CPNB)",
    "FALCON": "FALCÓN",
    "GUARICO": "GUÁRICO",
    "HELICOIDE": "HELICOIDE",
    "LA GUAIRA": "LA GUAIRA",
    "LARA": "LARA",
    "MERIDA": "MÉRIDA",
    "MIRANDA ALTOS MIRANDINOS": "MIRANDA - ALTOS MIRANDINOS",
    "MIRANDA BARLOVENTO": "MIRANDA - BARLOVENTO",
    "MIRANDA EJE METROPOLITANO": "MIRANDA - EJE METROPOLITANO",
    "MIRANDA EL LLANITO": "MIRANDA - EL LLANITO",
    "MIRANDA GUARENAS GUATIRE": "MIRANDA - GUARENAS-GUATIRE",
    "MIRANDA VALLES DEL TUY": "MIRANDA - VALLES DEL TUY",
    "MONAGAS": "MONAGAS",
    "NUEVA ESPARTA": "NUEVA ESPARTA",
    "PORTUGUESA": "PORTUGUESA",
    "SAN PEDRO": "SAN PEDRO",
    "SUCRE": "SUCRE",
    "TACHIRA": "TÁCHIRA",
    "TINAQUILLO": "TINAQUILLO",
    "TRUJILLO": "TRUJILLO",
    "YARACUY": "YARACUY",
    "ZULIA": "ZULIA",
    "ZULIA GUAJIRA": "ZULIA - GUAJIRA",
}

# Normalización de PNF (unifica variantes con/sin tilde, mayúsculas, paréntesis)
MAPA_PNF = {
    "INVESTIGACION PENAL Y CRIMINALISTICA": "INVESTIGACIÓN PENAL Y CRIMINALÍSTICA",
    "INVESTIGACION PENAL Y CRIMINALITICA": "INVESTIGACIÓN PENAL Y CRIMINALÍSTICA",
    "CIENCIAS DEL FUEGO Y SEGURIDAD CONTRA INCENDIOS": "CIENCIAS DEL FUEGO Y SEGURIDAD CONTRA INCENDIOS",
    "PROTECCION CIVIL Y ADMINISTRACION DE DESASTRES": "PROTECCIÓN CIVIL Y ADMINISTRACIÓN DE DESASTRES",
    "SERVICIO POLICIAL ESTADAL": "SERVICIO POLICIAL ESTADAL",
    "SERVICIO POLICIAL PNB": "SERVICIO POLICIAL (PNB)",
    "SERVICIO POLICIAL PNB ": "SERVICIO POLICIAL (PNB)",
    "SERVICIO POLICIAL CONVENIO ESTATAL": "SERVICIO POLICIAL (CONVENIO ESTATAL)",
    "SERVICIO POLICIAL CONVENIO MUNICIPAL": "SERVICIO POLICIAL (CONVENIO MUNICIPAL)",
}

def norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", " ", s).strip().upper()

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s).lower()).strip("-")

def main():
    wb = openpyxl.load_workbook(ARCHIVO_XLSX, data_only=True)
    ws = wb[HOJA]

    # Cabecera
    header_row = None
    for r in range(1, 15):
        vals = [norm(ws.cell(row=r, column=c).value) for c in range(1, 12)]
        if "NOMBRES" in vals and any("NUCLEO" in v for v in vals):
            header_row = r
            break
    if header_row is None:
        raise SystemExit("No se encontró cabecera (NOMBRES / NÚCLEO).")

    cols = {}
    for c in range(1, 15):
        v = norm(ws.cell(row=header_row, column=c).value)
        if v:
            cols[v] = c

    col_numero  = cols.get(COL_NUMERO)
    col_genero  = cols.get(COL_GENERO)
    col_pnf     = cols.get(COL_PNF)
    col_nucleo  = cols.get(COL_NUCLEO)
    col_estatus = cols.get(COL_ESTATUS)

    if not (col_genero and col_nucleo and col_estatus and col_pnf):
        raise SystemExit(f"Faltan columnas. Detectadas: {list(cols.keys())}")

    # ---------------------------------------------------------
    # Acumuladores
    # ---------------------------------------------------------
    # Por núcleo (para datos.json)
    por_nucleo = defaultdict(lambda: {
        "aptos_f": 0, "aptos_m": 0, "aptos_total": 0,
        "no_aptos_f": 0, "no_aptos_m": 0, "no_aptos_total": 0,
        "sin_estatus": 0,
    })
    # Matriz completa: nucleo -> pnf -> estatus -> genero
    matriz = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: {"F": 0, "M": 0})))
    # Totales globales por PNF
    por_pnf = defaultdict(lambda: {"APTO": {"F": 0, "M": 0}, "NO APTO": {"F": 0, "M": 0}})
    # Totales globales por estatus/genero
    global_estatus = {"APTO": {"F": 0, "M": 0}, "NO APTO": {"F": 0, "M": 0}}

    max_numero = 0
    filas_leidas = 0
    estatus_desconocidos = defaultdict(int)
    nucleos_sin_mapear = set()
    pnf_sin_mapear = set()

    for r in range(header_row + 1, ws.max_row + 1):
        numero  = ws.cell(row=r, column=col_numero).value
        genero  = ws.cell(row=r, column=col_genero).value
        pnf_raw = ws.cell(row=r, column=col_pnf).value
        nucleo  = ws.cell(row=r, column=col_nucleo).value
        estatus = ws.cell(row=r, column=col_estatus).value

        if not nucleo and not genero and not numero:
            continue

        filas_leidas += 1
        try:
            if numero is not None:
                max_numero = max(max_numero, int(numero))
        except (ValueError, TypeError):
            pass

        if not nucleo:
            continue

        nucleo_key = norm(nucleo)
        nombre = MAPA_NUCLEOS.get(nucleo_key)
        if nombre is None:
            nombre = str(nucleo).strip()
            nucleos_sin_mapear.add(nucleo_key)

        pnf_key = norm(pnf_raw)
        pnf = MAPA_PNF.get(pnf_key)
        if pnf is None:
            pnf = str(pnf_raw).strip().upper() if pnf_raw else "(SIN PNF)"
            if pnf_raw:
                pnf_sin_mapear.add(pnf_key)

        est = norm(estatus)
        g   = norm(genero)
        if g not in ("F", "M"):
            g = "F" if g.startswith("F") else "M" if g.startswith("M") else g

        if est == "APTO":
            if g == "F": por_nucleo[nombre]["aptos_f"] += 1
            elif g == "M": por_nucleo[nombre]["aptos_m"] += 1
            por_nucleo[nombre]["aptos_total"] += 1
            if g in ("F", "M"):
                matriz[nombre][pnf]["APTO"][g] += 1
                por_pnf[pnf]["APTO"][g] += 1
                global_estatus["APTO"][g] += 1
        elif est == "NO APTO":
            if g == "F": por_nucleo[nombre]["no_aptos_f"] += 1
            elif g == "M": por_nucleo[nombre]["no_aptos_m"] += 1
            por_nucleo[nombre]["no_aptos_total"] += 1
            if g in ("F", "M"):
                matriz[nombre][pnf]["NO APTO"][g] += 1
                por_pnf[pnf]["NO APTO"][g] += 1
                global_estatus["NO APTO"][g] += 1
        else:
            por_nucleo[nombre]["sin_estatus"] += 1
            estatus_desconocidos[est or "(vacío)"] += 1

    # ---------------------------------------------------------
    # Construir datos.json (agregado por núcleo, para app.js)
    # ---------------------------------------------------------
    nucleos_json = []
    for nombre in sorted(por_nucleo.keys()):
        d = por_nucleo[nombre]
        aptos = d["aptos_total"]
        no_aptos = d["no_aptos_total"]
        nucleos_json.append({
            "id": f"aptos-{slug(nombre)}",
            "semana": SEMANA,
            "nucleo": nombre,
            "asistencia": aptos,
            "formalizados": aptos,
            "femenino": d["aptos_f"],
            "masculino": d["aptos_m"],
            "preinscritos": 0, "convocados": 0,
            "psico_aprobados_f": 0, "psico_aprobados_m": 0,
            "psico_rechazados_f": 0, "psico_rechazados_m": 0,
            "fisico_aprobados_f": 0, "fisico_aprobados_m": 0,
            "fisico_rechazados_f": 0, "fisico_rechazados_m": 0,
            "medico_aprobados_f": 0, "medico_aprobados_m": 0,
            "medico_rechazados_f": 0, "medico_rechazados_m": 0,
            "capacidad": 0,
            "no_aptos": no_aptos,
            "no_aptos_f": d["no_aptos_f"],
            "no_aptos_m": d["no_aptos_m"],
            "total_filas": aptos + no_aptos + d["sin_estatus"],
        })

    total_aptos    = sum(n["asistencia"] for n in nucleos_json)
    total_no_aptos = sum(n["no_aptos"] for n in nucleos_json)
    total_f        = sum(n["femenino"] for n in nucleos_json)
    total_m        = sum(n["masculino"] for n in nucleos_json)

    datos = {
        "version": 2,
        "meta": {
            "institucion": "UNIVERSIDAD NACIONAL EXPERIMENTAL DE LA SEGURIDAD",
            "titulo": "Reporte numérico general de las y los aspirantes del proceso de admisión",
            "proceso": "PROCESO ENERO I-2027",
            "fecha": datetime.now().strftime("%Y-%m-%d"),
            "fuente": f"{ARCHIVO_XLSX} · hoja {HOJA} · {filas_leidas} filas · N° máx = {max_numero}",
            "actualizado": datetime.now(timezone.utc).isoformat(),
            "criterio_agregacion": (
                "Columna H (NÚCLEO) agrupa. Columna F (GENERO): F=femenino, M=masculino. "
                "Columna I (ESTATUS): APTO suma a asistencia/formalizados; NO APTO se reporta aparte en no_aptos. "
                "femenino/masculino cuentan SOLO APTOS. total_filas = aptos + no_aptos. "
                "Desglose completo APTO/NO APTO × PNF × NÚCLEO × GÉNERO en desglose.json."
            ),
            "totales": {
                "filas_leidas": filas_leidas,
                "numero_maximo": max_numero,
                "aptos": total_aptos,
                "no_aptos": total_no_aptos,
                "aptos_femenino": total_f,
                "aptos_masculino": total_m,
                "nucleos": len(nucleos_json),
                "estatus_desconocidos": dict(estatus_desconocidos),
                "nucleos_sin_mapear": sorted(nucleos_sin_mapear),
                "pnf_sin_mapear": sorted(pnf_sin_mapear),
            },
        },
        "nucleos": nucleos_json,
    }
    SALIDA_DATOS.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_DATOS.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------------------------------------------------
    # Construir desglose.json (matriz completa)
    # ---------------------------------------------------------
    desglose_nucleos = []
    for nombre in sorted(matriz.keys()):
        pnfs = []
        for pnf in sorted(matriz[nombre].keys()):
            est = matriz[nombre][pnf]
            apto = est.get("APTO", {"F": 0, "M": 0})
            no_apto = est.get("NO APTO", {"F": 0, "M": 0})
            pnfs.append({
                "pnf": pnf,
                "aptos": {"f": apto["F"], "m": apto["M"], "total": apto["F"] + apto["M"]},
                "no_aptos": {"f": no_apto["F"], "m": no_apto["M"], "total": no_apto["F"] + no_apto["M"]},
                "total": apto["F"] + apto["M"] + no_apto["F"] + no_apto["M"],
            })
        # Totales del núcleo
        tot_apto_f = sum(p["aptos"]["f"] for p in pnfs)
        tot_apto_m = sum(p["aptos"]["m"] for p in pnfs)
        tot_no_f   = sum(p["no_aptos"]["f"] for p in pnfs)
        tot_no_m   = sum(p["no_aptos"]["m"] for p in pnfs)
        desglose_nucleos.append({
            "nucleo": nombre,
            "totales": {
                "aptos":    {"f": tot_apto_f, "m": tot_apto_m, "total": tot_apto_f + tot_apto_m},
                "no_aptos": {"f": tot_no_f,   "m": tot_no_m,   "total": tot_no_f + tot_no_m},
                "total":    tot_apto_f + tot_apto_m + tot_no_f + tot_no_m,
            },
            "por_pnf": pnfs,
        })

    desglose_pnf = []
    for pnf in sorted(por_pnf.keys()):
        apto = por_pnf[pnf]["APTO"]
        no_apto = por_pnf[pnf]["NO APTO"]
        desglose_pnf.append({
            "pnf": pnf,
            "aptos":    {"f": apto["F"], "m": apto["M"], "total": apto["F"] + apto["M"]},
            "no_aptos": {"f": no_apto["F"], "m": no_apto["M"], "total": no_apto["F"] + no_apto["M"]},
            "total":    apto["F"] + apto["M"] + no_apto["F"] + no_apto["M"],
        })

    desglose = {
        "version": 1,
        "meta": {
            "proceso": "PROCESO ENERO I-2027",
            "fuente": f"{ARCHIVO_XLSX} · hoja {HOJA} · {filas_leidas} filas · N° máx = {max_numero}",
            "actualizado": datetime.now(timezone.utc).isoformat(),
            "criterio": (
                "Matriz APTO/NO APTO × PNF × NÚCLEO × GÉNERO. "
                "f = femenino, m = masculino. total = f + m."
            ),
        },
        "totales_globales": {
            "aptos":    {"f": global_estatus["APTO"]["F"],    "m": global_estatus["APTO"]["M"],    "total": global_estatus["APTO"]["F"] + global_estatus["APTO"]["M"]},
            "no_aptos": {"f": global_estatus["NO APTO"]["F"], "m": global_estatus["NO APTO"]["M"], "total": global_estatus["NO APTO"]["F"] + global_estatus["NO APTO"]["M"]},
            "total":    sum(global_estatus["APTO"].values()) + sum(global_estatus["NO APTO"].values()),
        },
        "por_pnf": desglose_pnf,
        "por_nucleo": desglose_nucleos,
    }
    SALIDA_DESGLOSE.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_DESGLOSE.write_text(json.dumps(desglose, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------------------------------------------------
    # Resumen consola
    # ---------------------------------------------------------
    print("=" * 90)
    print(f"Filas leídas:            {filas_leidas}")
    print(f"N° máximo (col B):       {max_numero}")
    print(f"Núcleos únicos:          {len(desglose_nucleos)}")
    print(f"PNF únicos:              {len(desglose_pnf)}")
    print(f"APTOS totales:           {total_aptos}  (F={total_f}, M={total_m})")
    print(f"NO APTOS totales:        {total_no_aptos}")
    print(f"Escrito:                 {SALIDA_DATOS}")
    print(f"                         {SALIDA_DESGLOSE}")
    if estatus_desconocidos:
        print(f"Estatus desconocidos:    {dict(estatus_desconocidos)}")
    if nucleos_sin_mapear:
        print(f"Núcleos sin mapear:      {sorted(nucleos_sin_mapear)}")
    if pnf_sin_mapear:
        print(f"PNF sin mapear:          {sorted(pnf_sin_mapear)}")
    print("=" * 90)

    print("\nDESGLOSE POR PNF (APTOS / NO APTOS):")
    print(f"{'PNF':<55} {'APTO F':>7} {'APTO M':>7} {'APTO T':>7} {'NO F':>5} {'NO M':>5} {'NO T':>5}")
    print("-" * 100)
    for p in desglose_pnf:
        print(f"{p['pnf'][:55]:<55} {p['aptos']['f']:>7} {p['aptos']['m']:>7} {p['aptos']['total']:>7} "
              f"{p['no_aptos']['f']:>5} {p['no_aptos']['m']:>5} {p['no_aptos']['total']:>5}")
    print("-" * 100)
    tot = desglose["totales_globales"]
    print(f"{'TOTAL':<55} {tot['aptos']['f']:>7} {tot['aptos']['m']:>7} {tot['aptos']['total']:>7} "
          f"{tot['no_aptos']['f']:>5} {tot['no_aptos']['m']:>5} {tot['no_aptos']['total']:>5}")

    print("\nDESGLOSE POR NÚCLEO (resumen):")
    print(f"{'NÚCLEO':<40} {'APTO F':>7} {'APTO M':>7} {'APTO T':>7} {'NO F':>5} {'NO M':>5} {'NO T':>5} {'TOTAL':>7}")
    print("-" * 100)
    for n in desglose_nucleos:
        t = n["totales"]
        print(f"{n['nucleo'][:40]:<40} {t['aptos']['f']:>7} {t['aptos']['m']:>7} {t['aptos']['total']:>7} "
              f"{t['no_aptos']['f']:>5} {t['no_aptos']['m']:>5} {t['no_aptos']['total']:>5} {t['total']:>7}")
    print("-" * 100)
    print(f"{'TOTAL':<40} {tot['aptos']['f']:>7} {tot['aptos']['m']:>7} {tot['aptos']['total']:>7} "
          f"{tot['no_aptos']['f']:>5} {tot['no_aptos']['m']:>5} {tot['no_aptos']['total']:>5} {tot['total']:>7}")
    print("=" * 100)
    print(f"VERIFICACIÓN: aptos + no_aptos = {tot['total']}  (debe ser {max_numero})")
    print(f"              F total + M total = {tot['aptos']['f'] + tot['aptos']['m'] + tot['no_aptos']['f'] + tot['no_aptos']['m']}")

if __name__ == "__main__":
    main()
