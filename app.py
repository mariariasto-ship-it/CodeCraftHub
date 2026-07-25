# app.py
# API REST con Flask para gestionar cursos almacenados en un archivo JSON (courses.json)
# Requisitos cumplidos:
# - CRUD completo para /api/courses
# - Almacenamiento en JSON (courses.json)
# - Creación automática de id (comienza en 1)
# - Campos por curso: id, name, description, target_date (YYYY-MM-DD), status
# - status válidos: "No Comenzado", "En Progreso" o "Completado"
# - created_at generado automáticamente (UTC)
# - Manejo básico de errores (faltan campos, curso no encontrado, fecha/estado inválidos, IO de archivos)
# - Comentarios para principiantes
# - La BD es un archivo; se crea courses.json automáticamente si no existe

from flask import Flask, request, jsonify
import json
import os
import threading
import datetime

# ----------------------------
# Configuración y utilidades
# ----------------------------

# Ruta del archivo JSON donde se almacenan los cursos
DATA_FILE = os.path.join(os.path.dirname(__file__), "courses.json")

# Bloque de lock para evitar condiciones de carrera al leer/escribir el archivo
_LOCK = threading.Lock()

# Estados permitidos (en español, tal como lo solicitaste)
ALLOWED_STATUSES = {"No Comenzado", "En Progreso", "Completado"}

# ----------------------------
# Lógica de almacenamiento
# ----------------------------

def ensure_file():
    """
    Asegura que el archivo courses.json exista.
    Si no existe, lo crea con una lista vacía [].
    """
    if not os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump([], f, indent=2)
        except Exception as e:
            # No falla la app por este detalle; solo imprime en consola
            print(f"Error creando el archivo de datos: {e}")

def load_courses():
    """
    Carga y devuelve la lista de cursos desde el JSON.
    Se protege con un lock para evitar grandes problemas en entornos simples.
    """
    with _LOCK:
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
                # Si por alguna razón no es una lista, devolver lista vacía
                return []
        except FileNotFoundError:
            # Debe existir por ensure_file, pero por seguridad
            return []
        except json.JSONDecodeError:
            # Archivo corrupto: devolver lista vacía para que la app siga funcionando
            return []
        except Exception as e:
            # Re-levantar para que la ruta pueda capturarlo y responder 500
            raise

def save_courses(data):
    """
    Guarda la lista de cursos en el JSON.
    """
    with _LOCK:
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            # Propaga el error para que la ruta lo maneje
            raise

def get_next_id(courses):
    """
    Calcula el siguiente id disponible (incremental).
    Si la lista está vacía, retorna 1.
    """
    if not courses:
        return 1
    ids = [c.get("id", 0) for c in courses]
    return max(ids) + 1

def is_valid_date(date_str):
    """
    Valida que target_date tenga formato YYYY-MM-DD.
    """
    try:
        datetime.datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False

def validate_course_payload(payload, require_all=True):
    """
    Valida el payload recibido en POST/PUT.
    - require_all: si es True, exige los campos name, description, target_date y status.
    - Valida target_date y status.
    Retorna (bool, mensaje_de_error).
    """
    if not payload or not isinstance(payload, dict):
        return False, "El cuerpo de la solicitud debe ser JSON."

    required = ["name", "description", "target_date", "status"]
    if require_all:
        for key in required:
            if key not in payload:
                return False, f"Falta el campo requerido: {key}"

    if "target_date" in payload and not is_valid_date(payload["target_date"]):
        return False, "target_date debe tener el formato YYYY-MM-DD."

    if "status" in payload:
        if payload["status"] not in ALLOWED_STATUSES:
            return False, f"Status invalido. Debe ser uno de: {', '.join(ALLOWED_STATUSES)}"

    return True, ""

# Inicializamos el archivo si no existe
ensure_file()

# ----------------------------
# Aplicación Flask
# ----------------------------

app = Flask(__name__)

# ----------------------------
# Operaciones CRUD (endpoints)
# ----------------------------

# Crear un nuevo curso
@app.route("/api/courses", methods=["POST"])
def create_course():
    """
    Endpoint: POST /api/courses
    Crea un nuevo curso con los campos requeridos.
    Devuelve 201 con el curso creado o 400/500 en caso de error.
    """
    try:
        payload = request.get_json(force=True)
    except Exception:
        payload = None

    ok, msg = validate_course_payload(payload, require_all=True)
    if not ok:
        return jsonify({"error": msg}), 400

    new_course = {
        "name": payload["name"],
        "description": payload["description"],
        "target_date": payload["target_date"],
        "status": payload["status"],
        "created_at": datetime.datetime.utcnow().isoformat() + "Z",
    }

    try:
        created = add_course_to_store(new_course)
    except Exception:
        return jsonify({"error": "Error al guardar el curso."}), 500

    return jsonify(created), 201

def add_course_to_store(course):
    """
    Lógica de negocio para añadir un curso al JSON.
    Asigna un id único y guarda.
    """
    courses = load_courses()
    course["id"] = get_next_id(courses)
    courses.append(course)
    save_courses(courses)
    return course

# Obtener todos los cursos
@app.route("/api/courses", methods=["GET"])
def get_all_courses():
    """
    Endpoint: GET /api/courses
    Devuelve la lista de todos los cursos.
    """
    try:
        courses = load_courses()
    except Exception:
        return jsonify({"error": "Error al leer los cursos."}), 500
    return jsonify(courses), 200

def get_course_from_store(course_id):
    """
    Busca y devuelve un curso por su id desde el JSON.
    """
    courses = load_courses()
    for c in courses:
        if c.get("id") == course_id:
            return c
    return None

# Obtener curso específico
@app.route("/api/courses/<int:course_id>", methods=["GET"])
def get_course_by_id(course_id):
    """
    Endpoint: GET /api/courses/<id>
    Devuelve el curso si existe, 404 si no.
    """
    try:
        course = get_course_from_store(course_id)
    except Exception:
        return jsonify({"error": "Error al leer el curso."}), 500

    if not course:
        return jsonify({"error": "Curso no encontrado."}), 404

    return jsonify(course), 200

# Actualizar un curso (PUT)
@app.route("/api/courses/<int:course_id>", methods=["PUT"])
def update_course_by_id(course_id):
    """
    Endpoint: PUT /api/courses/<id>
    Reemplaza/actualiza completamente el curso especificado.
    Requiere que el payload tenga name, description, target_date y status.
    Mantiene id y created_at intactos.
    """
    try:
        payload = request.get_json(force=True)
    except Exception:
        payload = None

    ok, msg = validate_course_payload(payload, require_all=True)
    if not ok:
        return jsonify({"error": msg}), 400

    existing = get_course_from_store(course_id)
    if not existing:
        return jsonify({"error": "Curso no encontrado."}), 404

    updates = {
        "name": payload["name"],
        "description": payload["description"],
        "target_date": payload["target_date"],
        "status": payload["status"],
        # created_at se mantiene igual; id también
    }

    try:
        updated = update_course_in_store(course_id, updates)
    except Exception:
        return jsonify({"error": "Error al actualizar el curso."}), 500

    return jsonify(updated), 200

def update_course_in_store(course_id, updates):
    """
    Actualiza un curso existente con los campos proporcionados.
    Mantiene id y created_at sin cambios.
    """
    courses = load_courses()
    for i, c in enumerate(courses):
        if c.get("id") == course_id:
            courses[i].update(updates)
            save_courses(courses)
            return courses[i]
    return None

# Eliminar un curso
@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course_by_id(course_id):
    """
    Endpoint: DELETE /api/courses/<id>
    Elimina el curso si existe.
    Devuelve 204 No Content en éxito, 404 si no existe.
    """
    try:
        ok = delete_course_from_store(course_id)
    except Exception:
        return jsonify({"error": "Error al eliminar el curso."}), 500

    if not ok:
        return jsonify({"error": "Curso no encontrado."}), 404

    return "", 204

def delete_course_from_store(course_id):
    """
    Elimina un curso del JSON por su id.
    Retorna True si se eliminó, False si no se encontró.
    """
    courses = load_courses()
    new_list = [c for c in courses if c.get("id") != course_id]
    if len(new_list) == len(courses):
        return False
    save_courses(new_list)
    return True

# ----------------------------
# Ejecución de la app
# ----------------------------

if __name__ == "__main__":
    # Para desarrollo: ejecuta la app en http://127.0.0.1:5000/
    app.run(debug=True)