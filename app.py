"""Aplicación web Flask para el seguimiento de entrenamiento aeróbico (Zona 2)."""

from datetime import date
import hmac
import os
import secrets
import sqlite3

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from domain import (
    agrupar_resumen_diario,
    calcular_referencia_zona2,
    formatear_centesimas_exacto,
    normalizar_usuario,
    validar_datos_sesion,
    validar_filtros,
    validar_registro_usuario,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _formatear_un_decimal(valor_cent):
    return f"{valor_cent / 100:.1f}".replace(".", ",")


def _construir_vista_sesion(fila):
    ref = calcular_referencia_zona2(fila["edad_sesion"], fila["fc_promedio_centesimas"])
    return {
        "id": fila["sesion_id"],
        "codigo": f"S{fila['sesion_id']:02d}",
        "fecha": fila["fecha_sesion"],
        "actividad": fila["tipo_actividad"],
        "edad": fila["edad_sesion"],
        "duracion_centiminutos": fila["duracion_centiminutos"],
        "fc_promedio_centesimas": fila["fc_promedio_centesimas"],
        "minutos": fila["duracion_centiminutos"] / 100,
        "minutos_texto": formatear_centesimas_exacto(fila["duracion_centiminutos"]),
        "promedio": fila["fc_promedio_centesimas"] / 100,
        "promedio_resumen": _formatear_un_decimal(fila["fc_promedio_centesimas"]),
        "promedio_exacto": formatear_centesimas_exacto(fila["fc_promedio_centesimas"]),
        "maxima": ref["maxima"],
        "maxima_texto": f"{ref['maxima']},0",
        "lim_inf": ref["lim_inf"],
        "lim_sup": ref["lim_sup"],
        "lim_inf_texto": _formatear_un_decimal(ref["lim_inf_100"]),
        "lim_sup_texto": _formatear_un_decimal(ref["lim_sup_100"]),
        "clasificacion": ref["clasificacion"],
        "etiqueta_teorica": ref["etiqueta_teorica"],
    }


def create_app(test_config=None):
    app = Flask(__name__, root_path=BASE_DIR)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("ZONA2_SECRET_KEY", "clave_local_zona2_poli_2026"),
        DATABASE=os.path.join(BASE_DIR, "zona2.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        REFERENCE_DATE=None,
    )
    if test_config:
        app.config.update(test_config)

    def get_db():
        if "db" not in g:
            conn = sqlite3.connect(app.config["DATABASE"])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
        return g.db

    @app.teardown_appcontext
    def close_db(_exc=None):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def init_db():
        db_path = app.config["DATABASE"]
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        schema_path = os.path.join(BASE_DIR, "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.commit()
        conn.close()

    def get_csrf_token():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_hex(32)
            session["csrf_token"] = token
        return token

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": get_csrf_token,
            "usuario_actual": session.get("nombre_usuario"),
        }

    @app.before_request
    def verificar_csrf():
        if request.method == "POST":
            token_sesion = session.get("csrf_token")
            token_form = request.form.get("csrf_token", "")
            if not token_sesion or not token_form or not hmac.compare_digest(token_sesion, token_form):
                abort(400, description="Solicitud rechazada: token CSRF inválido o ausente.")

    def fecha_actual_referencia():
        ref = app.config.get("REFERENCE_DATE")
        if isinstance(ref, str):
            return date.fromisoformat(ref)
        if isinstance(ref, date):
            return ref
        return date.today()

    def consultar_sesiones_filtradas(usuario_id, filtros):
        query = "SELECT * FROM SESION_ENTRENAMIENTO WHERE usuario_id = ?"
        params = [usuario_id]
        if filtros["desde"]:
            query += " AND fecha_sesion >= ?"
            params.append(filtros["desde"])
        if filtros["hasta"]:
            query += " AND fecha_sesion <= ?"
            params.append(filtros["hasta"])
        if filtros["actividad"] != "Todas":
            query += " AND tipo_actividad = ?"
            params.append(filtros["actividad"])
        query += " ORDER BY fecha_sesion DESC, sesion_id DESC"

        conn = get_db()
        filas = conn.execute(query, params).fetchall()
        return [_construir_vista_sesion(f) for f in filas]

    @app.route("/")
    def index():
        if "usuario_id" in session:
            return redirect(url_for("dashboard"))
        return render_template(
            "login.html",
            login_username="",
            register_username="",
            errores_login={},
            errores_registro={},
            active_tab="login",
        )

    @app.route("/register", methods=("GET", "POST"))
    def register():
        if "usuario_id" in session:
            return redirect(url_for("dashboard"))
        if request.method == "GET":
            return render_template(
                "login.html",
                login_username="",
                register_username="",
                errores_login={},
                errores_registro={},
                active_tab="register",
            )

        username_raw = request.form.get("username", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        username, errores = validar_registro_usuario(username_raw, password, confirm_password)
        if errores:
            return (
                render_template(
                    "login.html",
                    login_username="",
                    register_username=username_raw.strip(),
                    errores_login={},
                    errores_registro=errores,
                    active_tab="register",
                ),
                400,
            )

        conn = get_db()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO USUARIO (nombre_usuario, clave_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
        except sqlite3.IntegrityError:
            errores["username"] = "Ese nombre de usuario ya está registrado."
            return (
                render_template(
                    "login.html",
                    login_username="",
                    register_username=username_raw.strip(),
                    errores_login={},
                    errores_registro=errores,
                    active_tab="register",
                ),
                409,
            )

        flash("Cuenta creada correctamente. Ahora inicia sesión con tus credenciales.", "success")
        return redirect(url_for("index"))

    @app.route("/login", methods=("POST",))
    def login():
        username_raw = request.form.get("username", "")
        username = normalizar_usuario(username_raw)
        password = request.form.get("password", "")

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM USUARIO WHERE nombre_usuario = ?",
            (username,),
        ).fetchone()

        if user and check_password_hash(user["clave_hash"], password):
            csrf_actual = session.get("csrf_token")
            session.clear()
            session["usuario_id"] = user["usuario_id"]
            session["nombre_usuario"] = user["nombre_usuario"]
            session["csrf_token"] = csrf_actual or secrets.token_hex(32)
            return redirect(url_for("dashboard"))

        return (
            render_template(
                "login.html",
                login_username=username_raw.strip(),
                register_username="",
                errores_login={"general": "Usuario o contraseña incorrectos."},
                errores_registro={},
                active_tab="login",
            ),
            401,
        )

    @app.route("/logout", methods=("POST",))
    def logout():
        session.clear()
        flash("Sesión cerrada correctamente.", "info")
        return redirect(url_for("index"))

    @app.route("/dashboard")
    def dashboard():
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        desde = request.args.get("desde", "")
        hasta = request.args.get("hasta", "")
        actividad = request.args.get("actividad", "Todas")

        filtros, error_filtro = validar_filtros(desde, hasta, actividad)
        if error_filtro:
            return (
                render_template(
                    "dashboard.html",
                    sesiones=[],
                    sesiones_grafica=[],
                    usuario=session["nombre_usuario"],
                    desde=desde,
                    hasta=hasta,
                    actividad=actividad,
                    error_filtro=error_filtro,
                ),
                400,
            )

        sesiones = consultar_sesiones_filtradas(session["usuario_id"], filtros)
        sesiones_grafica = sorted(sesiones, key=lambda x: (x["fecha"], x["id"]))
        return render_template(
            "dashboard.html",
            sesiones=sesiones,
            sesiones_grafica=sesiones_grafica,
            usuario=session["nombre_usuario"],
            desde=filtros["desde"],
            hasta=filtros["hasta"],
            actividad=filtros["actividad"],
            error_filtro=None,
        )

    @app.route("/daily_summary")
    def daily_summary():
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        desde = request.args.get("desde", "")
        hasta = request.args.get("hasta", "")
        actividad = request.args.get("actividad", "Todas")

        filtros, error_filtro = validar_filtros(desde, hasta, actividad)
        if error_filtro:
            return (
                render_template(
                    "daily.html",
                    resumen=[],
                    total_sesiones=0,
                    total_minutos_texto="0",
                    usuario=session["nombre_usuario"],
                    desde=desde,
                    hasta=hasta,
                    actividad=actividad,
                    error_filtro=error_filtro,
                ),
                400,
            )

        sesiones = consultar_sesiones_filtradas(session["usuario_id"], filtros)
        resumen = agrupar_resumen_diario(sesiones)
        total_cent = sum(g["duracion_cent_total"] for g in resumen)
        return render_template(
            "daily.html",
            resumen=resumen,
            total_sesiones=len(sesiones),
            total_minutos_texto=formatear_centesimas_exacto(total_cent),
            usuario=session["nombre_usuario"],
            desde=filtros["desde"],
            hasta=filtros["hasta"],
            actividad=filtros["actividad"],
            error_filtro=None,
        )

    @app.route("/add_session", methods=("GET", "POST"))
    def add_session():
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        if request.method == "GET":
            return render_template(
                "form.html",
                modo="crear",
                sesion_id=None,
                valores={"fecha": "", "actividad": "Trote", "edad": "", "duracion": "", "promedio": ""},
                errores={},
            )

        valores = {
            "fecha": request.form.get("fecha", "").strip(),
            "actividad": request.form.get("actividad", "").strip(),
            "edad": request.form.get("edad", "").strip(),
            "duracion": request.form.get("duracion", "").strip(),
            "promedio": request.form.get("promedio", "").strip(),
        }
        datos, errores = validar_datos_sesion(
            valores["fecha"],
            valores["actividad"],
            valores["edad"],
            valores["duracion"],
            valores["promedio"],
            fecha_referencia=fecha_actual_referencia(),
        )
        if errores:
            return (
                render_template("form.html", modo="crear", sesion_id=None, valores=valores, errores=errores),
                400,
            )

        conn = get_db()
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO SESION_ENTRENAMIENTO
                (usuario_id, fecha_sesion, tipo_actividad, edad_sesion, duracion_centiminutos, fc_promedio_centesimas)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session["usuario_id"],
                    datos["fecha_sesion"],
                    datos["tipo_actividad"],
                    datos["edad_sesion"],
                    datos["duracion_centiminutos"],
                    datos["fc_promedio_centesimas"],
                ),
            )
            nueva_id = cursor.lastrowid

        flash("Sesión registrada correctamente.", "success")
        return redirect(url_for("session_detail", id=nueva_id))

    @app.route("/session/<int:id>")
    def session_detail(id):
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        conn = get_db()
        fila = conn.execute(
            "SELECT * FROM SESION_ENTRENAMIENTO WHERE sesion_id = ? AND usuario_id = ?",
            (id, session["usuario_id"]),
        ).fetchone()
        if not fila:
            return render_template("detail.html", s=None, error_no_disponible="Registro no disponible."), 404

        return render_template("detail.html", s=_construir_vista_sesion(fila), error_no_disponible=None)

    @app.route("/session/<int:id>/delete", methods=("POST",))
    def delete_session(id):
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        conn = get_db()
        with conn:
            cursor = conn.execute(
                "DELETE FROM SESION_ENTRENAMIENTO WHERE sesion_id = ? AND usuario_id = ?",
                (id, session["usuario_id"]),
            )
        if cursor.rowcount == 0:
            return render_template("detail.html", s=None, error_no_disponible="Registro no disponible."), 404

        flash("Sesión eliminada correctamente.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/edit_session/<int:id>", methods=("GET", "POST"))
    def edit_session(id):
        if "usuario_id" not in session:
            return redirect(url_for("index"))

        conn = get_db()
        fila = conn.execute(
            "SELECT * FROM SESION_ENTRENAMIENTO WHERE sesion_id = ? AND usuario_id = ?",
            (id, session["usuario_id"]),
        ).fetchone()
        if not fila:
            return render_template("detail.html", s=None, error_no_disponible="Registro no disponible."), 404

        if request.method == "GET":
            valores = {
                "fecha": fila["fecha_sesion"],
                "actividad": fila["tipo_actividad"],
                "edad": str(fila["edad_sesion"]),
                "duracion": f"{fila['duracion_centiminutos'] / 100:.2f}".rstrip("0").rstrip("."),
                "promedio": f"{fila['fc_promedio_centesimas'] / 100:.2f}".rstrip("0").rstrip("."),
            }
            return render_template("form.html", modo="editar", sesion_id=id, valores=valores, errores={})

        valores = {
            "fecha": request.form.get("fecha", "").strip(),
            "actividad": request.form.get("actividad", "").strip(),
            "edad": request.form.get("edad", "").strip(),
            "duracion": request.form.get("duracion", "").strip(),
            "promedio": request.form.get("promedio", "").strip(),
        }
        datos, errores = validar_datos_sesion(
            valores["fecha"],
            valores["actividad"],
            valores["edad"],
            valores["duracion"],
            valores["promedio"],
            fecha_referencia=fecha_actual_referencia(),
        )
        if errores:
            return (
                render_template("form.html", modo="editar", sesion_id=id, valores=valores, errores=errores),
                400,
            )

        with conn:
            conn.execute(
                """
                UPDATE SESION_ENTRENAMIENTO
                SET fecha_sesion = ?, tipo_actividad = ?, edad_sesion = ?,
                    duracion_centiminutos = ?, fc_promedio_centesimas = ?,
                    actualizado_en = CURRENT_TIMESTAMP
                WHERE sesion_id = ? AND usuario_id = ?
                """,
                (
                    datos["fecha_sesion"],
                    datos["tipo_actividad"],
                    datos["edad_sesion"],
                    datos["duracion_centiminutos"],
                    datos["fc_promedio_centesimas"],
                    id,
                    session["usuario_id"],
                ),
            )

        flash("Sesión actualizada correctamente.", "success")
        return redirect(url_for("session_detail", id=id))

    app.init_db = init_db
    return app


app = create_app()


if __name__ == "__main__":
    app.init_db()
    app.run(debug=True)