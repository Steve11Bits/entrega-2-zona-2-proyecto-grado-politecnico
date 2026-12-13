# Plataforma Web para el Seguimiento de Entrenamiento Aeróbico (Zona 2)

Prototipo web desarrollado en **Python (Flask)**, **SQLite** y **Chart.js** para registrar sesiones manuales de trote o caminata, comparar su frecuencia cardíaca promedio frente a una referencia teórica de Zona 2 (60 %–70 % de 220 menos la edad) y consultar históricos por sesión y por día.

Proyecto de grado individual del programa de Ingeniería de Software, Facultad de Ingeniería, Diseño e Innovación — Institución Universitaria Politécnico Grancolombiano.

- **Autor:** Steven Trejos Patiño (Código 100398737)
- **Asesor:** Ing. Carlos David Seligmann Trujillo
- **Repositorio:** https://github.com/Steve11Bits/entrega-2-zona-2-proyecto-grado-politecnico

## Estructura del proyecto

- `app.py`: rutas de Flask, control de acceso por sesión, protección contra falsificación de solicitudes en sitios cruzados (CSRF, *Cross-Site Request Forgery*) y operaciones transaccionales sobre SQLite.
- `domain.py`: reglas de negocio centralizadas, validaciones de entrada con `Decimal` y cálculo exacto en enteros (centésimas) sin redondeo previo.
- `schema.sql`: definición de las tablas `USUARIO` y `SESION_ENTRENAMIENTO`, clave foránea obligatoria e índice compuesto por usuario y fecha.
- `templates/`: vistas HTML correspondientes a UI01–UI05 (`base.html`, `login.html`, `form.html`, `dashboard.html`, `daily.html`, `detail.html`).
- `static/chart.js`: copia local de Chart.js para operar sin conexión a internet tras instalar las dependencias (cumplimiento de RNF05).
- `download_assets.py`: script auxiliar para volver a descargar `static/chart.js` en caso necesario.
- `data/generar_dataset_simulado.py` y `data/dataset_simulado_60_sesiones.json`: conjunto simulado reproducible de 6 perfiles ficticios y 60 sesiones válidas en 30 días, con oráculo aritmético independiente.
- `tests/test_cp01_cp32.py`: suite automatizada que ejecuta los 32 casos de prueba (CP01–CP32) mediante `unittest` y el cliente de pruebas de Flask.

## Entorno y versiones verificadas

- **Python:** 3.14.7
- **Flask:** 3.0.0
- **Werkzeug:** 3.0.0
- **Jinja2:** 3.1.6
- **Base de datos:** SQLite3 (incluida en Python, con `PRAGMA foreign_keys = ON`)
- **Visualización:** Chart.js almacenado localmente en `static/chart.js`

## Guía de instalación, pruebas y ejecución local

Profesor, a continuación detallo los pasos para instalar las dependencias, ejecutar la batería de pruebas automatizadas y revisar la aplicación en su equipo local:

### 1. Ubicar la terminal en el proyecto y activar el entorno virtual

**En Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1