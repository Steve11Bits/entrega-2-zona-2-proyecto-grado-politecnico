"""Generador reproducible del conjunto simulado (6 perfiles, 60 sesiones en 30 días).

Cumple la estrategia de validación de OE4 / CP30:
- Perfiles 100 % ficticios (sin personas reales ni datos clínicos).
- 60 sesiones válidas distribuidas en un periodo de 30 días (2026-10-01 a 2026-10-30).
- Incluye trote y caminata, días con múltiples sesiones, días vacíos y casos frontera.
- Calcula un oráculo aritmético independiente para contrastar el prototipo.

Uso:
    python data/generar_dataset_simulado.py
    python data/generar_dataset_simulado.py --cargar-db
"""

import argparse
from datetime import date
from decimal import Decimal
import json
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_JSON = os.path.join(BASE_DIR, "data", "dataset_simulado_60_sesiones.json")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
DEFAULT_DB = os.path.join(BASE_DIR, "zona2.db")

PERFILES_FICTICIOS = [
    {"alias": "U01", "username": "perfil_sim_01", "password": "ClaveSimulada01!", "edad_base": 30},
    {"alias": "U02", "username": "perfil_sim_02", "password": "ClaveSimulada02!", "edad_base": 40},
    {"alias": "U03", "username": "perfil_sim_03", "password": "ClaveSimulada03!", "edad_base": 37},
    {"alias": "U04", "username": "perfil_sim_04", "password": "ClaveSimulada04!", "edad_base": 24},
    {"alias": "U05", "username": "perfil_sim_05", "password": "ClaveSimulada05!", "edad_base": 48},
    {"alias": "U06", "username": "perfil_sim_06", "password": "ClaveSimulada06!", "edad_base": 55},
]

# 60 sesiones deterministas (10 por perfil) en la ventana 2026-10-01 .. 2026-10-30 (30 días).
# Formato: (username, fecha, actividad, edad, duracion_str, promedio_str)
SESIONES_DEFINICION = [
    # --- U01 (perfil_sim_01, edad 30 -> M=190, L=114.0, U=133.0) ---
    ("perfil_sim_01", "2026-10-01", "Caminata", 30, "30", "110"),
    ("perfil_sim_01", "2026-10-01", "Trote",    30, "40", "120"),
    ("perfil_sim_01", "2026-10-02", "Trote",    30, "35", "140"),
    ("perfil_sim_01", "2026-10-03", "Caminata", 30, "25", "114"),       # Límite exacto L
    ("perfil_sim_01", "2026-10-03", "Trote",    30, "45", "133"),       # Límite exacto U
    ("perfil_sim_01", "2026-10-08", "Trote",    30, "40.25", "133.01"), # Frontera superior sin redondeo
    ("perfil_sim_01", "2026-10-12", "Caminata", 30, "32.50", "113.99"), # Frontera inferior sin redondeo
    ("perfil_sim_01", "2026-10-15", "Caminata", 30, "10.01", "118"),    # Suma decimal exacta
    ("perfil_sim_01", "2026-10-15", "Trote",    30, "10.02", "126.50"), # Suma decimal exacta -> 20.03
    ("perfil_sim_01", "2026-10-25", "Trote",    30, "28", "195"),       # Superior a M (permitido RN06)

    # --- U02 (perfil_sim_02, edad 40 -> M=180, L=108.0, U=126.0) ---
    ("perfil_sim_02", "2026-10-01", "Caminata", 40, "20", "108"),       # Límite exacto L
    ("perfil_sim_02", "2026-10-05", "Trote",    40, "38", "118"),
    ("perfil_sim_02", "2026-10-07", "Caminata", 40, "45", "105.50"),
    ("perfil_sim_02", "2026-10-10", "Trote",    40, "50", "126"),       # Límite exacto U
    ("perfil_sim_02", "2026-10-10", "Caminata", 40, "22.5", "102"),     # Día múltiple
    ("perfil_sim_02", "2026-10-14", "Trote",    40, "42", "126.01"),    # Frontera superior
    ("perfil_sim_02", "2026-10-19", "Caminata", 40, "35", "115"),
    ("perfil_sim_02", "2026-10-22", "Trote",    40, "48", "132"),
    ("perfil_sim_02", "2026-10-26", "Caminata", 40, "30", "110.25"),
    ("perfil_sim_02", "2026-10-30", "Trote",    40, "55", "122"),

    # --- U03 (perfil_sim_03, edad 37 -> M=183, L=109.8, U=128.1) ---
    ("perfil_sim_03", "2026-10-02", "Caminata", 37, "30", "109.79"),    # Frontera inferior decimal
    ("perfil_sim_03", "2026-10-04", "Trote",    37, "40", "109.8"),     # Límite exacto decimal L
    ("perfil_sim_03", "2026-10-06", "Trote",    37, "45", "128.1"),     # Límite exacto decimal U
    ("perfil_sim_03", "2026-10-09", "Trote",    37, "36", "128.11"),    # Frontera superior decimal
    ("perfil_sim_03", "2026-10-11", "Caminata", 37, "25", "104"),
    ("perfil_sim_03", "2026-10-11", "Trote",    37, "33.75", "121"),    # Día múltiple
    ("perfil_sim_03", "2026-10-17", "Caminata", 37, "50", "115.40"),
    ("perfil_sim_03", "2026-10-21", "Trote",    37, "41", "136"),
    ("perfil_sim_03", "2026-10-24", "Caminata", 37, "28", "112"),
    ("perfil_sim_03", "2026-10-29", "Trote",    37, "44", "124.5"),

    # --- U04 (perfil_sim_04, edad 24 -> M=196, L=117.6, U=137.2) ---
    ("perfil_sim_04", "2026-10-01", "Trote",    24, "35", "125"),
    ("perfil_sim_04", "2026-10-03", "Caminata", 24, "40", "112"),
    ("perfil_sim_04", "2026-10-06", "Trote",    24, "50", "137.2"),     # Límite exacto U
    ("perfil_sim_04", "2026-10-08", "Caminata", 24, "30", "117.6"),     # Límite exacto L
    ("perfil_sim_04", "2026-10-13", "Trote",    24, "42.5", "145"),
    ("perfil_sim_04", "2026-10-16", "Caminata", 24, "20", "110"),
    ("perfil_sim_04", "2026-10-16", "Trote",    24, "35", "130"),       # Día múltiple
    ("perfil_sim_04", "2026-10-20", "Trote",    24, "60", "137.21"),    # Frontera superior
    ("perfil_sim_04", "2026-10-23", "Caminata", 24, "45", "117.59"),    # Frontera inferior
    ("perfil_sim_04", "2026-10-28", "Trote",    24, "38", "129.8"),

    # --- U05 (perfil_sim_05, edad 48 -> M=172, L=103.2, U=120.4) ---
    ("perfil_sim_05", "2026-10-02", "Caminata", 48, "45", "103.2"),     # Límite exacto L
    ("perfil_sim_05", "2026-10-05", "Trote",    48, "32", "115"),
    ("perfil_sim_05", "2026-10-09", "Caminata", 48, "55", "98.5"),
    ("perfil_sim_05", "2026-10-12", "Trote",    48, "40", "120.4"),     # Límite exacto U
    ("perfil_sim_05", "2026-10-18", "Caminata", 48, "30", "108"),
    ("perfil_sim_05", "2026-10-18", "Trote",    48, "25", "125"),       # Día múltiple
    ("perfil_sim_05", "2026-10-21", "Caminata", 48, "50", "111.15"),
    ("perfil_sim_05", "2026-10-24", "Trote",    48, "37", "120.41"),    # Frontera superior
    ("perfil_sim_05", "2026-10-27", "Caminata", 48, "40", "103.19"),    # Frontera inferior
    ("perfil_sim_05", "2026-10-30", "Trote",    48, "45", "116"),

    # --- U06 (perfil_sim_06, edad 55 -> M=165, L=99.0, U=115.5; última sesión con edad 56) ---
    ("perfil_sim_06", "2026-10-01", "Caminata", 55, "40", "99"),        # Límite exacto L
    ("perfil_sim_06", "2026-10-04", "Caminata", 55, "50", "105"),
    ("perfil_sim_06", "2026-10-07", "Trote",    55, "30", "115.5"),     # Límite exacto U
    ("perfil_sim_06", "2026-10-11", "Caminata", 55, "35", "95.25"),
    ("perfil_sim_06", "2026-10-14", "Trote",    55, "28", "121"),
    ("perfil_sim_06", "2026-10-19", "Caminata", 55, "45", "108.5"),
    ("perfil_sim_06", "2026-10-22", "Caminata", 55, "20", "101"),
    ("perfil_sim_06", "2026-10-22", "Trote",    55, "25", "114"),       # Día múltiple
    ("perfil_sim_06", "2026-10-26", "Caminata", 55, "60", "115.51"),    # Frontera superior
    ("perfil_sim_06", "2026-10-29", "Caminata", 56, "42", "114.8"),     # Edad 56: M=164, L=98.4, U=114.8
]


def oraculo_independiente(edad, promedio_str):
    """Cálculo independiente en Decimal puro para contrastar el sistema."""
    m = Decimal(220 - edad)
    l_val = Decimal("0.60") * m
    u_val = Decimal("0.70") * m
    p_val = Decimal(promedio_str)
    if p_val < l_val:
        clasif = "Inferior"
    elif p_val > u_val:
        clasif = "Superior"
    else:
        clasif = "Dentro"
    return {
        "maxima": int(m),
        "lim_inf": float(l_val),
        "lim_sup": float(u_val),
        "clasificacion": clasif,
    }


def construir_dataset():
    sesiones = []
    resumen_por_usuario = {}
    conteo_clasificaciones = {"Inferior": 0, "Dentro": 0, "Superior": 0}
    conteo_actividades = {"Trote": 0, "Caminata": 0}

    for idx, (username, fecha, actividad, edad, dur_str, prom_str) in enumerate(SESIONES_DEFINICION, start=1):
        oraculo = oraculo_independiente(edad, prom_str)
        dur_cent = int(Decimal(dur_str) * 100)
        prom_cent = int(Decimal(prom_str) * 100)

        registro = {
            "codigo_simulado": f"SIM{idx:02d}",
            "username": username,
            "fecha_sesion": fecha,
            "tipo_actividad": actividad,
            "edad_sesion": edad,
            "duracion_str": dur_str,
            "promedio_str": prom_str,
            "duracion_centiminutos": dur_cent,
            "fc_promedio_centesimas": prom_cent,
            "oraculo_esperado": oraculo,
        }
        sesiones.append(registro)
        conteo_clasificaciones[oraculo["clasificacion"]] += 1
        conteo_actividades[actividad] += 1

        u_res = resumen_por_usuario.setdefault(
            username,
            {"sesiones": 0, "duracion_cent_total": 0, "dias_con_actividad": set(), "sesiones_por_dia": {}},
        )
        u_res["sesiones"] += 1
        u_res["duracion_cent_total"] += dur_cent
        u_res["dias_con_actividad"].add(fecha)
        u_res["sesiones_por_dia"][fecha] = u_res["sesiones_por_dia"].get(fecha, 0) + 1

    inventario_usuarios = {}
    for u, info in resumen_por_usuario.items():
        dias_multiples = sorted([d for d, c in info["sesiones_por_dia"].items() if c > 1])
        inventario_usuarios[u] = {
            "total_sesiones": info["sesiones"],
            "total_minutos": info["duracion_cent_total"] / 100,
            "duracion_cent_total": info["duracion_cent_total"],
            "dias_distintos": len(info["dias_con_actividad"]),
            "dias_vacios_en_30d": 30 - len(info["dias_con_actividad"]),
            "dias_multiples": dias_multiples,
        }

    fechas = [date.fromisoformat(s["fecha_sesion"]) for s in sesiones]
    return {
        "metadata": {
            "etiqueta": "CONJUNTO_SIMULADO_SIN_PERSONAS_REALES",
            "descripcion": "6 perfiles ficticios y 60 sesiones válidas en una ventana de 30 días para validación técnica (OE4 / CP30).",
            "ventana_inicio": min(fechas).isoformat(),
            "ventana_fin": max(fechas).isoformat(),
            "dias_ventana": (max(fechas) - min(fechas)).days + 1,
            "total_perfiles": len(PERFILES_FICTICIOS),
            "total_sesiones": len(sesiones),
            "conteo_actividades": conteo_actividades,
            "conteo_clasificaciones": conteo_clasificaciones,
        },
        "perfiles": PERFILES_FICTICIOS,
        "sesiones": sesiones,
        "inventario_control": inventario_usuarios,
    }


def guardar_json(dataset, ruta=OUTPUT_JSON):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)


def cargar_en_sqlite(dataset, db_path=DEFAULT_DB, reiniciar=True):
    from werkzeug.security import generate_password_hash

    if reiniciar and os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    ids_por_usuario = {}
    with conn:
        for p in dataset["perfiles"]:
            cur = conn.execute(
                "INSERT INTO USUARIO (nombre_usuario, clave_hash) VALUES (?, ?)",
                (p["username"], generate_password_hash(p["password"])),
            )
            ids_por_usuario[p["username"]] = cur.lastrowid

        for s in dataset["sesiones"]:
            conn.execute(
                """
                INSERT INTO SESION_ENTRENAMIENTO
                (usuario_id, fecha_sesion, tipo_actividad, edad_sesion, duracion_centiminutos, fc_promedio_centesimas)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ids_por_usuario[s["username"]],
                    s["fecha_sesion"],
                    s["tipo_actividad"],
                    s["edad_sesion"],
                    s["duracion_centiminutos"],
                    s["fc_promedio_centesimas"],
                ),
            )
    conn.close()


def main():
    parser = argparse.ArgumentParser(description="Genera el dataset simulado de 6 perfiles y 60 sesiones.")
    parser.add_argument(
        "--cargar-db",
        action="store_true",
        help="Reinicia zona2.db y carga los 6 perfiles y las 60 sesiones simuladas para inspección visual.",
    )
    args = parser.parse_args()

    dataset = construir_dataset()
    guardar_json(dataset)
    meta = dataset["metadata"]
    print(f"Dataset generado en: {OUTPUT_JSON}")
    print(
        f"Perfiles: {meta['total_perfiles']} | Sesiones: {meta['total_sesiones']} | "
        f"Ventana: {meta['ventana_inicio']} a {meta['ventana_fin']} ({meta['dias_ventana']} días)"
    )
    print(f"Actividades: {meta['conteo_actividades']}")
    print(f"Clasificaciones (oráculo): {meta['conteo_clasificaciones']}")

    if args.cargar_db:
        cargar_en_sqlite(dataset)
        print(f"Base de datos poblada en: {DEFAULT_DB}")
        print("Usuario de demostración sugerido -> usuario: perfil_sim_01 | clave: ClaveSimulada01!")


if __name__ == "__main__":
    main()