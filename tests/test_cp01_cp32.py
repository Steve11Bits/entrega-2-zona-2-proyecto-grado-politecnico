"""Suite automatizada de verificación técnica: 32 casos de prueba (CP01-CP32).

Valida integralmente los requisitos RF01-RF12, RNF01-RNF06 y RN01-RN12 mediante
pruebas unitarias, de integración con SQLite y recorridos HTTP sobre el cliente
de pruebas de Flask.

Ejecución:
    python -m unittest discover -s tests -v
"""

from contextlib import contextmanager
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
import domain

DATASET_PATH = os.path.join(BASE_DIR, "data", "dataset_simulado_60_sesiones.json")
FECHA_PRUEBA_BASE = "2026-10-05"
CLAVE_VALIDA = "ClaveSegura2026!"

# Tabla 14 de la Entrega 1: sesiones ilustrativas base
TABLA_14 = [
    ("u01", "2026-10-01", "Caminata", "30", "30", "110"),
    ("u01", "2026-10-01", "Trote",    "30", "40", "120"),
    ("u01", "2026-10-02", "Trote",    "30", "35", "140"),
    ("u01", "2026-10-03", "Caminata", "30", "25", "114"),
    ("u01", "2026-10-03", "Trote",    "30", "45", "133"),
    ("u02", "2026-10-01", "Caminata", "40", "20", "108"),
]


class BaseZona2TestCase(unittest.TestCase):
    """Aísla cada caso de prueba con su propia base SQLite temporal."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_zona2.db")
        self.app = self._crear_app(self.db_path, reference_date=FECHA_PRUEBA_BASE)
        self.app.init_db()
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp_dir.cleanup()

    @staticmethod
    def _crear_app(db_path, reference_date=FECHA_PRUEBA_BASE):
        return create_app(
            {
                "TESTING": True,
                "DATABASE": db_path,
                "SECRET_KEY": "clave_pruebas_unitarias_zona2",
                "REFERENCE_DATE": reference_date,
            }
        )

    @contextmanager
    def _db_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
        finally:
            conn.close()

    @staticmethod
    def _extraer_csrf(response):
        html = response.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        if not match:
            raise AssertionError("No se encontró token CSRF en la respuesta HTML.")
        return match.group(1)

    def _registrar_y_entrar(self, username="usuario01", password=CLAVE_VALIDA, client=None):
        c = client or self.client
        tok = self._extraer_csrf(c.get("/"))
        r_reg = c.post(
            "/register",
            data={
                "csrf_token": tok,
                "username": username,
                "password": password,
                "confirm_password": password,
            },
            follow_redirects=True,
        )
        self.assertEqual(r_reg.status_code, 200)
        tok = self._extraer_csrf(r_reg)
        r_log = c.post(
            "/login",
            data={"csrf_token": tok, "username": username, "password": password},
            follow_redirects=True,
        )
        self.assertEqual(r_log.status_code, 200)
        return r_log

    def _crear_sesion(
        self,
        fecha="2026-10-01",
        actividad="Trote",
        edad="30",
        duracion="40",
        promedio="120",
        extra=None,
        follow_redirects=True,
        client=None,
    ):
        c = client or self.client
        tok = self._extraer_csrf(c.get("/add_session"))
        payload = {
            "csrf_token": tok,
            "fecha": fecha,
            "actividad": actividad,
            "edad": edad,
            "duracion": duracion,
            "promedio": promedio,
        }
        if extra:
            payload.update(extra)
        return c.post("/add_session", data=payload, follow_redirects=follow_redirects)

    def _cargar_tabla_14(self):
        c1 = self.app.test_client()
        c2 = self.app.test_client()
        self._registrar_y_entrar("usuario01", client=c1)
        self._registrar_y_entrar("usuario02", client=c2)
        ids = {}
        for idx, (u, fecha, act, edad, dur, prom) in enumerate(TABLA_14, start=1):
            cli = c1 if u == "u01" else c2
            r = self._crear_sesion(fecha, act, edad, dur, prom, follow_redirects=False, client=cli)
            self.assertEqual(r.status_code, 302)
            sid = int(r.headers["Location"].rstrip("/").split("/")[-1])
            ids[f"S{idx:02d}"] = sid
        return c1, c2, ids


class TestCasosCP01aCP32(BaseZona2TestCase):
    """Implementación 1 a 1 de los 32 casos de prueba (CP01-CP32)."""

    # --- BLOQUE 1: Cálculo, límites y datos numéricos (CP01-CP08) ---

    def test_cp01_calculo_registro_base(self):
        self._registrar_y_entrar()
        r = self._crear_sesion(fecha="2026-10-01", actividad="Trote", edad="30", duracion="40", promedio="120")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("190,0 latidos/min", html)
        self.assertIn("114,0–133,0", html)
        self.assertIn("Dentro del intervalo teórico", html)

    def test_cp02_limite_inferior_exacto(self):
        self._registrar_y_entrar()
        r = self._crear_sesion(promedio="114")
        self.assertIn("Dentro del intervalo teórico", r.get_data(as_text=True))

    def test_cp03_limite_superior_exacto(self):
        self._registrar_y_entrar()
        r = self._crear_sesion(promedio="133")
        self.assertIn("Dentro del intervalo teórico", r.get_data(as_text=True))

    def test_cp04_fronteras_sin_redondeo_previo(self):
        self._registrar_y_entrar()
        r_inf = self._crear_sesion(promedio="113,99")
        self.assertIn("Inferior al intervalo teórico", r_inf.get_data(as_text=True))
        r_sup = self._crear_sesion(promedio="133,01")
        self.assertIn("Superior al intervalo teórico", r_sup.get_data(as_text=True))

    def test_cp05_edad_37_limites_decimales(self):
        self._registrar_y_entrar()
        for prom, esperado in [
            ("109,79", "Inferior al intervalo teórico"),
            ("109,8", "Dentro del intervalo teórico"),
            ("128,1", "Dentro del intervalo teórico"),
        ]:
            r = self._crear_sesion(edad="37", promedio=prom)
            html = r.get_data(as_text=True)
            self.assertIn("183,0 latidos/min", html)
            self.assertIn("109,8–128,1", html)
            self.assertIn(esperado, html)

    def test_cp06_promedio_superior_a_maxima_teorica(self):
        self._registrar_y_entrar()
        r = self._crear_sesion(edad="30", promedio="195")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("195 latidos/min", html)
        self.assertIn("Superior al intervalo teórico", html)

    def test_cp07_validacion_edades_limite(self):
        self._registrar_y_entrar()
        for edad_invalida in ("17", "30.5", "220"):
            r = self._crear_sesion(edad=edad_invalida, follow_redirects=False)
            self.assertEqual(r.status_code, 400)
        r_ok = self._crear_sesion(edad="18", promedio="130")
        html = r_ok.get_data(as_text=True)
        self.assertEqual(r_ok.status_code, 200)
        self.assertIn("202,0 latidos/min", html)
        self.assertIn("121,2–141,4", html)

    def test_cp08_rechazo_entradas_numericas_invalidas_y_decimales_validos(self):
        self._registrar_y_entrar()
        for malo in ("0", "-10", "abc", "NaN", "inf", "-inf"):
            self.assertEqual(self._crear_sesion(duracion=malo, follow_redirects=False).status_code, 400)
            self.assertEqual(self._crear_sesion(promedio=malo, follow_redirects=False).status_code, 400)

        r_ok = self._crear_sesion(duracion="40,25", promedio="120,50")
        html = r_ok.get_data(as_text=True)
        self.assertEqual(r_ok.status_code, 200)
        self.assertIn("40,25 minutos", html)
        self.assertIn("120,5 latidos/min", html)
        with self._db_conn() as conn:
            fila = conn.execute("SELECT duracion_centiminutos, fc_promedio_centesimas FROM SESION_ENTRENAMIENTO").fetchone()
            self.assertEqual((fila["duracion_centiminutos"], fila["fc_promedio_centesimas"]), (4025, 12050))

    # --- BLOQUE 2: Validación, acceso e historial (CP09-CP16) ---

    def test_cp09_fechas_invalidas_actividad_y_vacios_conservando_campos(self):
        self._registrar_y_entrar()
        variantes = [
            {"fecha": "2026-02-31"},
            {"fecha": "2026-10-06"},
            {"actividad": "Ciclismo"},
            {"duracion": ""},
        ]
        for cambio in variantes:
            kwargs = {"fecha": "2026-10-01", "actividad": "Trote", "edad": "30", "duracion": "40", "promedio": "120"}
            kwargs.update(cambio)
            r = self._crear_sesion(**kwargs, follow_redirects=False)
            self.assertEqual(r.status_code, 400)
            self.assertIn('value="120"', r.get_data(as_text=True))

        with self._db_conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM SESION_ENTRENAMIENTO").fetchone()[0]
            self.assertEqual(total, 0)

    def test_cp10_rechazo_tres_decimales_y_exactitud_133_01(self):
        self._registrar_y_entrar()
        self.assertEqual(self._crear_sesion(promedio="133,001", follow_redirects=False).status_code, 400)
        r_det = self._crear_sesion(promedio="133,01")
        html_det = r_det.get_data(as_text=True)
        self.assertIn("133,01 latidos/min", html_det)
        self.assertIn("Superior al intervalo teórico", html_det)

        html_dash = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("133,0", html_dash)
        self.assertIn("Superior", html_dash)

    def test_cp11_creacion_de_cuenta_y_rechazo_duplicados_normalizados(self):
        tok = self._extraer_csrf(self.client.get("/"))
        r_bad = self.client.post(
            "/register",
            data={"csrf_token": tok, "username": "usuario01", "password": "corta", "confirm_password": "otra"},
        )
        self.assertEqual(r_bad.status_code, 400)

        r_ok = self.client.post(
            "/register",
            data={"csrf_token": tok, "username": "Usuario01", "password": CLAVE_VALIDA, "confirm_password": CLAVE_VALIDA},
            follow_redirects=True,
        )
        self.assertEqual(r_ok.status_code, 200)

        tok2 = self._extraer_csrf(r_ok)
        r_dup = self.client.post(
            "/register",
            data={"csrf_token": tok2, "username": "USUARIO01", "password": CLAVE_VALIDA, "confirm_password": CLAVE_VALIDA},
        )
        self.assertEqual(r_dup.status_code, 409)

    def test_cp12_login_invalido_valido_y_cierre_de_sesion(self):
        self._registrar_y_entrar("usuario01")
        tok = self._extraer_csrf(self.client.get("/dashboard"))
        r_out = self.client.post("/logout", data={"csrf_token": tok}, follow_redirects=True)
        self.assertEqual(r_out.status_code, 200)

        r_prot = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(r_prot.status_code, 302)

        tok_login = self._extraer_csrf(self.client.get("/"))
        r_err1 = self.client.post(
            "/login", data={"csrf_token": tok_login, "username": "usuario01", "password": "ClaveIncorrecta99!"}
        )
        r_err2 = self.client.post(
            "/login", data={"csrf_token": tok_login, "username": "no_existe", "password": "ClaveIncorrecta99!"}
        )
        self.assertEqual(r_err1.status_code, 401)
        self.assertEqual(r_err2.status_code, 401)
        self.assertIn("Usuario o contraseña incorrectos.", r_err1.get_data(as_text=True))
        self.assertIn("Usuario o contraseña incorrectos.", r_err2.get_data(as_text=True))

    def test_cp13_persistencia_tras_reabrir_aplicacion(self):
        self._registrar_y_entrar("usuario01")
        r_crea = self._crear_sesion(follow_redirects=False)
        sid = int(r_crea.headers["Location"].rstrip("/").split("/")[-1])

        app_reabierta = self._crear_app(self.db_path)
        c_nuevo = app_reabierta.test_client()
        tok = self._extraer_csrf(c_nuevo.get("/"))
        c_nuevo.post("/login", data={"csrf_token": tok, "username": "usuario01", "password": CLAVE_VALIDA})

        r_det = c_nuevo.get(f"/session/{sid}")
        html = r_det.get_data(as_text=True)
        self.assertEqual(r_det.status_code, 200)
        self.assertIn(f"S{sid:02d}", html)
        self.assertIn("30 años", html)
        self.assertIn("Dentro del intervalo teórico", html)

    def test_cp14_multiples_sesiones_misma_fecha(self):
        self._registrar_y_entrar("usuario01")
        r1 = self._crear_sesion(fecha="2026-10-01", actividad="Caminata", duracion="30", promedio="110", follow_redirects=False)
        r2 = self._crear_sesion(fecha="2026-10-01", actividad="Trote", duracion="40", promedio="120", follow_redirects=False)
        id1 = int(r1.headers["Location"].rstrip("/").split("/")[-1])
        id2 = int(r2.headers["Location"].rstrip("/").split("/")[-1])
        self.assertNotEqual(id1, id2)

        html_dia = self.client.get("/daily_summary").get_data(as_text=True)
        self.assertIn("70 minutos", html_dia)
        self.assertIn(f"S{id1:02d}", html_dia)
        self.assertIn(f"S{id2:02d}", html_dia)

    def test_cp15_listado_descendente_y_aislamiento_tabla_14(self):
        c1, _c2, ids = self._cargar_tabla_14()
        html = c1.get("/dashboard").get_data(as_text=True)
        self.assertIn("5 sesiones encontradas", html)
        self.assertNotIn(f"S{ids['S06']:02d}", html)

        posiciones = [html.index(f"S{ids[k]:02d}") for k in ("S05", "S04", "S03", "S02", "S01")]
        self.assertEqual(posiciones, sorted(posiciones))

        r_s02 = c1.get(f"/session/{ids['S02']}")
        self.assertIn("40 minutos", r_s02.get_data(as_text=True))
        self.assertIn("120 latidos/min", r_s02.get_data(as_text=True))

    def test_cp16_filtros_de_fecha_inclusivos_y_extremos_vacios(self):
        c1, _c2, _ids = self._cargar_tabla_14()
        for url in (
            "/dashboard?desde=2026-10-01&hasta=2026-10-03",
            "/dashboard?desde=&hasta=2026-10-03",
            "/dashboard?desde=2026-10-01&hasta=",
        ):
            html = c1.get(url).get_data(as_text=True)
            self.assertIn("5 sesiones encontradas", html)

    # --- BLOQUE 3: Consulta, corrección y pertenencia (CP17-CP24) ---

    def test_cp17_filtro_combinado_trote_y_resumen_diario(self):
        c1, _c2, ids = self._cargar_tabla_14()
        r_dash = c1.get("/dashboard?desde=2026-10-01&hasta=2026-10-03&actividad=Trote")
        html_dash = r_dash.get_data(as_text=True)
        self.assertIn("3 sesiones encontradas", html_dash)
        for k in ("S02", "S03", "S05"):
            self.assertIn(f"S{ids[k]:02d}", html_dash)
        self.assertNotIn(f"S{ids['S01']:02d}", html_dash)
        self.assertNotIn(f"S{ids['S04']:02d}", html_dash)

        html_dia = c1.get("/daily_summary?desde=2026-10-01&hasta=2026-10-03&actividad=Trote").get_data(as_text=True)
        self.assertIn("120 minutos", html_dia)
        self.assertIn("Filtro activo: Trote", html_dia)

    def test_cp18_consulta_vacia_y_rango_invertido(self):
        c1, _c2, _ids = self._cargar_tabla_14()
        r_vacio = c1.get("/dashboard?desde=2026-10-04&hasta=2026-10-04")
        self.assertEqual(r_vacio.status_code, 200)
        self.assertIn("No hay sesiones para estos filtros", r_vacio.get_data(as_text=True))

        r_dia_vacio = c1.get("/daily_summary?desde=2026-10-04&hasta=2026-10-04")
        html_dv = r_dia_vacio.get_data(as_text=True)
        self.assertIn("0 minutos", html_dv)

        r_inv = c1.get("/dashboard?desde=2026-10-03&hasta=2026-10-01")
        self.assertEqual(r_inv.status_code, 400)
        self.assertIn("rango de fechas está invertido", r_inv.get_data(as_text=True))

    def test_cp19_resumen_diario_sin_media_cardiaca_artificial(self):
        c1, _c2, _ids = self._cargar_tabla_14()
        html = c1.get("/daily_summary?desde=2026-10-01&hasta=2026-10-01").get_data(as_text=True)
        self.assertIn("70 minutos", html)
        self.assertIn("110,0 latidos/min", html)
        self.assertIn("120,0 latidos/min", html)
        self.assertNotIn("115,0 latidos/min", html)
        self.assertIn("No se calcula una frecuencia cardíaca promedio diaria", html)

    def test_cp20_correspondencia_grafica_con_tabla_y_oraculo(self):
        c1, _c2, _ids = self._cargar_tabla_14()
        html = c1.get("/dashboard").get_data(as_text=True)
        self.assertIn("showLine: false", html)
        match = re.search(r"const sesiones = (\[.*?\]);", html)
        self.assertIsNotNone(match)
        puntos = json.loads(match.group(1))
        self.assertEqual(len(puntos), 5)
        esperados = [
            ("2026-10-01", 110.0, 114.0, 133.0, "Inferior"),
            ("2026-10-01", 120.0, 114.0, 133.0, "Dentro"),
            ("2026-10-02", 140.0, 114.0, 133.0, "Superior"),
            ("2026-10-03", 114.0, 114.0, 133.0, "Dentro"),
            ("2026-10-03", 133.0, 114.0, 133.0, "Dentro"),
        ]
        observados = [(p["fecha"], p["promedio"], p["lim_inf"], p["lim_sup"], p["clasificacion"]) for p in puntos]
        self.assertEqual(observados, esperados)

    def test_cp21_correccion_de_sesion_y_actualizacion_de_vistas(self):
        c1, _c2, ids = self._cargar_tabla_14()
        tok = self._extraer_csrf(c1.get(f"/edit_session/{ids['S02']}"))
        r = c1.post(
            f"/edit_session/{ids['S02']}",
            data={
                "csrf_token": tok,
                "fecha": "2026-10-01",
                "actividad": "Trote",
                "edad": "30",
                "duracion": "50",
                "promedio": "140",
            },
            follow_redirects=True,
        )
        html = r.get_data(as_text=True)
        self.assertIn(f"S{ids['S02']:02d}", html)
        self.assertIn("Superior al intervalo teórico", html)

        html_dia = c1.get("/daily_summary?desde=2026-10-01&hasta=2026-10-01").get_data(as_text=True)
        self.assertIn("80 minutos", html_dia)

    def test_cp22_conservacion_de_edad_historica_y_correccion_aislada(self):
        c1, _c2, ids = self._cargar_tabla_14()
        self.app.config["REFERENCE_DATE"] = "2027-10-05"
        html_antes = c1.get(f"/session/{ids['S02']}").get_data(as_text=True)
        self.assertIn("114,0–133,0", html_antes)

        tok = self._extraer_csrf(c1.get(f"/edit_session/{ids['S02']}"))
        r_edit = c1.post(
            f"/edit_session/{ids['S02']}",
            data={
                "csrf_token": tok,
                "fecha": "2026-10-01",
                "actividad": "Trote",
                "edad": "40",
                "duracion": "40",
                "promedio": "120",
            },
            follow_redirects=True,
        )
        self.assertIn("108,0–126,0", r_edit.get_data(as_text=True))
        self.assertIn("114,0–133,0", c1.get(f"/session/{ids['S01']}").get_data(as_text=True))

    def test_cp23_eliminacion_con_confirmacion_y_cancelacion(self):
        c1, _c2, ids = self._cargar_tabla_14()
        r_det = c1.get(f"/session/{ids['S02']}")
        self.assertIn("¿Eliminar esta sesión?", r_det.get_data(as_text=True))
        self.assertEqual(c1.get(f"/session/{ids['S02']}/delete").status_code, 405)

        tok = self._extraer_csrf(r_det)
        r_del = c1.post(f"/session/{ids['S02']}/delete", data={"csrf_token": tok}, follow_redirects=True)
        self.assertEqual(r_del.status_code, 200)
        self.assertNotIn(f"S{ids['S02']:02d}", r_del.get_data(as_text=True))

        html_dia = c1.get("/daily_summary?desde=2026-10-01&hasta=2026-10-01").get_data(as_text=True)
        self.assertIn("30 minutos", html_dia)
        self.assertIn(f"S{ids['S01']:02d}", html_dia)

    def test_cp24_separacion_de_pertenencia_y_parametro_adulterado(self):
        c1, _c2, ids = self._cargar_tabla_14()
        s06 = ids["S06"]
        tok = self._extraer_csrf(c1.get("/dashboard"))

        self.assertEqual(c1.get(f"/session/{s06}").status_code, 404)
        self.assertEqual(c1.get(f"/edit_session/{s06}").status_code, 404)
        self.assertEqual(
            c1.post(
                f"/edit_session/{s06}",
                data={"csrf_token": tok, "fecha": "2026-10-01", "actividad": "Trote", "edad": "40", "duracion": "99", "promedio": "120"},
            ).status_code,
            404,
        )
        self.assertEqual(c1.post(f"/session/{s06}/delete", data={"csrf_token": tok}).status_code, 404)

        r_new = self._crear_sesion(extra={"usuario_id": "2"}, follow_redirects=False, client=c1)
        self.assertEqual(r_new.status_code, 302)
        nueva_id = int(r_new.headers["Location"].rstrip("/").split("/")[-1])
        with self._db_conn() as conn:
            u1_id = conn.execute("SELECT usuario_id FROM USUARIO WHERE nombre_usuario = 'usuario01'").fetchone()[0]
            dueno = conn.execute("SELECT usuario_id FROM SESION_ENTRENAMIENTO WHERE sesion_id = ?", (nueva_id,)).fetchone()[0]
            self.assertEqual(dueno, u1_id)

    # --- BLOQUE 4: Controles técnicos y reproducibilidad (CP25-CP32) ---

    def test_cp25_proteccion_csrf_y_clave_foranea_activa(self):
        self._registrar_y_entrar("usuario01")
        r_no_csrf = self.client.post(
            "/add_session",
            data={"fecha": "2026-10-01", "actividad": "Trote", "edad": "30", "duracion": "30", "promedio": "120"},
        )
        self.assertEqual(r_no_csrf.status_code, 400)

        with self._db_conn() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO SESION_ENTRENAMIENTO
                    (usuario_id, fecha_sesion, tipo_actividad, edad_sesion, duracion_centiminutos, fc_promedio_centesimas)
                    VALUES (9999, '2026-10-01', 'Trote', 30, 3000, 12000)
                    """
                )

    def test_cp26_atomicidad_rollback_y_patron_prg(self):
        self._registrar_y_entrar("usuario01")
        r_post = self._crear_sesion(duracion="40", promedio="120", follow_redirects=False)
        self.assertEqual(r_post.status_code, 302)
        destino = r_post.headers["Location"]
        sid = int(destino.rstrip("/").split("/")[-1])

        self.assertEqual(self.client.get(destino).status_code, 200)
        self.assertEqual(self.client.get(destino).status_code, 200)
        with self._db_conn() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM SESION_ENTRENAMIENTO").fetchone()[0], 1)

            try:
                with conn:
                    conn.execute("UPDATE SESION_ENTRENAMIENTO SET duracion_centiminutos = 9999 WHERE sesion_id = ?", (sid,))
                    raise RuntimeError("Fallo simulado antes del commit")
            except RuntimeError:
                pass
            valor_actual = conn.execute("SELECT duracion_centiminutos FROM SESION_ENTRENAMIENTO WHERE sesion_id = ?", (sid,)).fetchone()[0]
        self.assertEqual(valor_actual, 4000)

    def test_cp27_hash_de_claves_y_rechazo_html_sql_en_usuario(self):
        self._registrar_y_entrar("usuario01", CLAVE_VALIDA)
        with self._db_conn() as conn:
            clave_hash = conn.execute("SELECT clave_hash FROM USUARIO WHERE nombre_usuario = 'usuario01'").fetchone()[0]
            self.assertNotEqual(clave_hash, CLAVE_VALIDA)
            self.assertNotIn(CLAVE_VALIDA, clave_hash)

        c2 = self.app.test_client()
        tok = self._extraer_csrf(c2.get("/"))
        for nombre_malicioso in ("<script>alert(1)</script>", "admin' OR '1'='1"):
            r = c2.post(
                "/register",
                data={"csrf_token": tok, "username": nombre_malicioso, "password": CLAVE_VALIDA, "confirm_password": CLAVE_VALIDA},
            )
            self.assertEqual(r.status_code, 400)

    def test_cp28_accesibilidad_teclado_responsive_y_mensajes_teoricos(self):
        self._registrar_y_entrar("usuario01")
        self._crear_sesion()
        vistas = ["/dashboard", "/add_session", "/daily_summary", "/session/1"]
        for ruta in vistas:
            html = self.client.get(ruta).get_data(as_text=True)
            self.assertIn(":focus-visible", html)
            self.assertIn("@media (max-width: 720px)", html)
            self.assertIn("@media (max-width: 480px)", html)
            self.assertIn("Referencia teórica", html)
            self.assertIn("latidos/min", html)

    def test_cp29_reproducibilidad_local_y_chartjs_sin_cdn(self):
        chart_local = os.path.join(BASE_DIR, "static", "chart.js")
        self.assertTrue(os.path.isfile(chart_local), "Falta static/chart.js local.")
        self.assertGreater(os.path.getsize(chart_local), 10000)
        self.assertTrue(os.path.isfile(os.path.join(BASE_DIR, "requirements.txt")))

        templates_dir = os.path.join(BASE_DIR, "templates")
        for nombre in os.listdir(templates_dir):
            if nombre.endswith(".html"):
                with open(os.path.join(templates_dir, nombre), encoding="utf-8") as f:
                    contenido = f.read()
                self.assertNotIn("cdn.jsdelivr.net", contenido, f"Se detectó CDN externo en {nombre}")
                self.assertNotIn("https://", contenido, f"Se detectó recurso externo en {nombre}")

    def test_cp30_validacion_integral_6_perfiles_y_60_sesiones_simuladas(self):
        self.assertTrue(os.path.isfile(DATASET_PATH), "Falta data/dataset_simulado_60_sesiones.json")
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            dataset = json.load(f)

        meta = dataset["metadata"]
        self.assertEqual(meta["etiqueta"], "CONJUNTO_SIMULADO_SIN_PERSONAS_REALES")
        self.assertEqual(meta["total_perfiles"], 6)
        self.assertEqual(meta["total_sesiones"], 60)
        self.assertEqual(meta["dias_ventana"], 30)

        self.app.config["REFERENCE_DATE"] = "2026-10-31"
        sesiones_por_usuario = {}
        for s in dataset["sesiones"]:
            sesiones_por_usuario.setdefault(s["username"], []).append(s)

        clientes = {}
        for perfil in dataset["perfiles"]:
            cli = self.app.test_client()
            self._registrar_y_entrar(perfil["username"], perfil["password"], client=cli)
            clientes[perfil["username"]] = cli
            for s in sesiones_por_usuario[perfil["username"]]:
                r = self._crear_sesion(
                    fecha=s["fecha_sesion"],
                    actividad=s["tipo_actividad"],
                    edad=str(s["edad_sesion"]),
                    duracion=s["duracion_str"],
                    promedio=s["promedio_str"],
                    follow_redirects=False,
                    client=cli,
                )
                self.assertEqual(r.status_code, 302, f"Falló creación de {s['codigo_simulado']}")

        total_verificadas = 0
        for perfil in dataset["perfiles"]:
            u = perfil["username"]
            cli = clientes[u]
            html_dash = cli.get("/dashboard").get_data(as_text=True)
            match = re.search(r"const sesiones = (\[.*?\]);", html_dash)
            self.assertIsNotNone(match)
            puntos = json.loads(match.group(1))
            inv = dataset["inventario_control"][u]
            self.assertEqual(len(puntos), inv["total_sesiones"])

            esperadas = sorted(sesiones_por_usuario[u], key=lambda x: (x["fecha_sesion"], x["codigo_simulado"]))
            for obs, esp in zip(puntos, esperadas):
                orac = esp["oraculo_esperado"]
                self.assertEqual(obs["fecha"], esp["fecha_sesion"])
                self.assertEqual(obs["maxima"], orac["maxima"])
                self.assertAlmostEqual(obs["lim_inf"], orac["lim_inf"], places=2)
                self.assertAlmostEqual(obs["lim_sup"], orac["lim_sup"], places=2)
                self.assertEqual(obs["clasificacion"], orac["clasificacion"])
                total_verificadas += 1

            html_dia = cli.get("/daily_summary").get_data(as_text=True)
            esperado_txt = domain.formatear_centesimas_exacto(inv["duracion_cent_total"])
            self.assertIn(f"{esperado_txt} minutos", html_dia)

        self.assertEqual(total_verificadas, 60)

    def test_cp31_regla_comun_centralizada_y_cobertura_32_casos(self):
        with open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8") as f:
            app_src = f.read()
        self.assertIn("calcular_referencia_zona2", app_src)
        self.assertNotIn("220 -", app_src, "La fórmula 220 - edad no debe duplicarse en app.py")
        metodos_cp = [m for m in dir(self) if m.startswith("test_cp")]
        self.assertEqual(len(metodos_cp), 32)

    def test_cp32_suma_decimal_exacta_y_actualizacion_invalida_sin_cambios(self):
        self._registrar_y_entrar("usuario01")
        r1 = self._crear_sesion(fecha="2026-10-01", duracion="10,01", promedio="120", follow_redirects=False)
        self._crear_sesion(fecha="2026-10-01", duracion="10,02", promedio="122", follow_redirects=False)
        sid = int(r1.headers["Location"].rstrip("/").split("/")[-1])

        html_dia = self.client.get("/daily_summary?desde=2026-10-01&hasta=2026-10-01").get_data(as_text=True)
        self.assertIn("20,03 minutos", html_dia)

        tok = self._extraer_csrf(self.client.get(f"/edit_session/{sid}"))
        r_bad = self.client.post(
            f"/edit_session/{sid}",
            data={
                "csrf_token": tok,
                "fecha": "2026-10-02",
                "actividad": "Caminata",
                "edad": "35",
                "duracion": "-5",
                "promedio": "130",
            },
        )
        self.assertEqual(r_bad.status_code, 400)
        with self._db_conn() as conn:
            fila = conn.execute(
                "SELECT fecha_sesion, tipo_actividad, edad_sesion, duracion_centiminutos FROM SESION_ENTRENAMIENTO WHERE sesion_id = ?",
                (sid,),
            ).fetchone()
            self.assertEqual(tuple(fila), ("2026-10-01", "Trote", 30, 1001))


if __name__ == "__main__":
    unittest.main(verbosity=2)