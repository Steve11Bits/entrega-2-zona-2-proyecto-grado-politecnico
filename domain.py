"""Reglas de negocio, validaciones y aritmética exacta para Zona 2."""

from datetime import date
from decimal import Decimal, InvalidOperation
import re

ACTIVIDADES_VALIDAS = ("Trote", "Caminata")
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")


def normalizar_usuario(username_raw):
    if username_raw is None:
        return ""
    return str(username_raw).strip().lower()


def validar_registro_usuario(username_raw, password, confirm_password):
    errores = {}
    username = normalizar_usuario(username_raw)
    if not USERNAME_RE.match(username):
        errores["username"] = (
            "El nombre de usuario debe tener entre 3 y 30 caracteres "
            "(solo letras, números o guion bajo)."
        )

    pwd = "" if password is None else str(password)
    conf = "" if confirm_password is None else str(confirm_password)
    if len(pwd) < 12 or len(pwd) > 128:
        errores["password"] = "La contraseña debe tener entre 12 y 128 caracteres."
    if pwd != conf:
        errores["confirm_password"] = "La confirmación de contraseña no coincide."

    return username, errores


def parse_decimal_centesimas(valor_raw, nombre_campo):
    if valor_raw is None:
        return None, f"El campo {nombre_campo} es obligatorio."
    texto = str(valor_raw).strip()
    if not texto:
        return None, f"El campo {nombre_campo} es obligatorio."

    if "," in texto and "." in texto:
        return None, f"Formato inválido en {nombre_campo}: no uses separadores de miles."
    if "," in texto:
        if texto.count(",") > 1:
            return None, f"Formato inválido en {nombre_campo}."
        texto = texto.replace(",", ".")

    if texto.lower() in {
        "nan", "+nan", "-nan",
        "inf", "+inf", "-inf",
        "infinity", "+infinity", "-infinity",
    }:
        return None, f"El campo {nombre_campo} debe ser un número finito."

    try:
        numero = Decimal(texto)
    except InvalidOperation:
        return None, f"El campo {nombre_campo} debe ser un valor numérico válido."

    if not numero.is_finite():
        return None, f"El campo {nombre_campo} debe ser un número finito."
    if numero <= 0:
        return None, f"El campo {nombre_campo} debe ser mayor que cero."

    escalado = numero * Decimal("100")
    if escalado != escalado.to_integral_value():
        return None, f"El campo {nombre_campo} admite como máximo dos decimales."

    return int(escalado), None


def validar_edad(edad_raw):
    if edad_raw is None or not str(edad_raw).strip():
        return None, "La edad es obligatoria."
    texto = str(edad_raw).strip()
    if not re.match(r"^-?\d+$", texto):
        return None, "La edad debe ser un número entero."
    edad = int(texto)
    if edad < 18:
        return None, "La edad mínima admitida es 18 años."
    if 220 - edad <= 0:
        return None, "La edad debe producir una frecuencia máxima teórica positiva (menor a 220)."
    return edad, None


def validar_fecha_sesion(fecha_raw, fecha_referencia=None):
    if fecha_raw is None or not str(fecha_raw).strip():
        return None, "La fecha de la sesión es obligatoria."
    texto = str(fecha_raw).strip()
    try:
        fecha_obj = date.fromisoformat(texto)
    except ValueError:
        return None, "La fecha ingresada no existe en el calendario (usa AAAA-MM-DD)."

    hoy = fecha_referencia if fecha_referencia is not None else date.today()
    if fecha_obj > hoy:
        return None, "La fecha de la sesión no puede ser posterior al día actual."
    return fecha_obj.isoformat(), None


def validar_datos_sesion(
    fecha_raw,
    actividad_raw,
    edad_raw,
    duracion_raw,
    promedio_raw,
    fecha_referencia=None,
):
    errores = {}

    fecha_iso, err_fecha = validar_fecha_sesion(fecha_raw, fecha_referencia=fecha_referencia)
    if err_fecha:
        errores["fecha"] = err_fecha

    actividad = "" if actividad_raw is None else str(actividad_raw).strip()
    if actividad not in ACTIVIDADES_VALIDAS:
        errores["actividad"] = "La actividad solo admite Trote o Caminata."

    edad, err_edad = validar_edad(edad_raw)
    if err_edad:
        errores["edad"] = err_edad

    duracion_cent, err_dur = parse_decimal_centesimas(duracion_raw, "duración")
    if err_dur:
        errores["duracion"] = err_dur

    promedio_cent, err_prom = parse_decimal_centesimas(promedio_raw, "frecuencia promedio")
    if err_prom:
        errores["promedio"] = err_prom

    if errores:
        return None, errores

    return {
        "fecha_sesion": fecha_iso,
        "tipo_actividad": actividad,
        "edad_sesion": edad,
        "duracion_centiminutos": duracion_cent,
        "fc_promedio_centesimas": promedio_cent,
    }, {}


def calcular_referencia_zona2(edad_sesion, fc_promedio_centesimas):
    """Regla común en enteros (centésimas) sin redondeo previo."""
    maxima = 220 - int(edad_sesion)
    lim_inf_100 = 60 * maxima
    lim_sup_100 = 70 * maxima
    p100 = int(fc_promedio_centesimas)

    if p100 < lim_inf_100:
        clasificacion = "Inferior"
        etiqueta = "Inferior al intervalo teórico"
    elif p100 > lim_sup_100:
        clasificacion = "Superior"
        etiqueta = "Superior al intervalo teórico"
    else:
        clasificacion = "Dentro"
        etiqueta = "Dentro del intervalo teórico"

    return {
        "maxima": maxima,
        "lim_inf_100": lim_inf_100,
        "lim_sup_100": lim_sup_100,
        "lim_inf": lim_inf_100 / 100,
        "lim_sup": lim_sup_100 / 100,
        "clasificacion": clasificacion,
        "etiqueta_teorica": etiqueta,
    }


def validar_filtros(desde_raw, hasta_raw, actividad_raw):
    desde = "" if desde_raw is None else str(desde_raw).strip()
    hasta = "" if hasta_raw is None else str(hasta_raw).strip()
    actividad = "Todas" if not actividad_raw else str(actividad_raw).strip()

    desde_obj = None
    hasta_obj = None

    if desde:
        try:
            desde_obj = date.fromisoformat(desde)
        except ValueError:
            return None, "La fecha 'Desde' no es válida."
    if hasta:
        try:
            hasta_obj = date.fromisoformat(hasta)
        except ValueError:
            return None, "La fecha 'Hasta' no es válida."

    if desde_obj and hasta_obj and desde_obj > hasta_obj:
        return None, "El rango de fechas está invertido: 'Desde' no puede ser mayor que 'Hasta'."

    if actividad not in ("Todas",) + ACTIVIDADES_VALIDAS:
        return None, "El filtro de actividad no es válido."

    return {"desde": desde, "hasta": hasta, "actividad": actividad}, None


def formatear_centesimas_exacto(valor_cent):
    """Devuelve texto exacto preservando hasta 2 decimales ingresados."""
    entero, frac = divmod(int(valor_cent), 100)
    if frac == 0:
        return f"{entero}"
    if frac % 10 == 0:
        return f"{entero},{frac // 10}"
    return f"{entero},{frac:02d}"


def agrupar_resumen_diario(sesiones):
    """Agrupa sesiones ya filtradas por fecha sumando centiminutos exactos."""
    por_fecha = {}
    orden_fechas = []
    for s in sesiones:
        fecha = s["fecha"]
        if fecha not in por_fecha:
            por_fecha[fecha] = {
                "fecha": fecha,
                "cantidad": 0,
                "duracion_cent_total": 0,
                "sesiones": [],
            }
            orden_fechas.append(fecha)
        grupo = por_fecha[fecha]
        grupo["cantidad"] += 1
        grupo["duracion_cent_total"] += s["duracion_centiminutos"]
        grupo["sesiones"].append(s)

    resultado = []
    for fecha in orden_fechas:
        g = por_fecha[fecha]
        g["minutos"] = g["duracion_cent_total"] / 100
        g["minutos_texto"] = formatear_centesimas_exacto(g["duracion_cent_total"])
        resultado.append(g)
    return resultado