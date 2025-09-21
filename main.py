from flask import Flask, render_template, request, redirect, session, send_file, jsonify, url_for
import sqlite3
import csv
import io
import requests

app = Flask(__name__)
app.secret_key = 'supersecreto'

ADMIN_USERS = {
    "admin": "123",
    "mau": "123",
    "juan": "123",
    "juandi": "123"
}

# Crear conexión
conn = sqlite3.connect("votaciones.db")
cursor = conn.cursor()

# Crear tabla usuarios
cursor.execute("""
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    identificacion TEXT NOT NULL UNIQUE
);
""")

# Crear tabla opciones
cursor.execute("""
CREATE TABLE IF NOT EXISTS opciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_opcion TEXT NOT NULL,
    imagen TEXT
);
""")

# Crear tabla votos
cursor.execute("""
CREATE TABLE IF NOT EXISTS votos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario INTEGER NOT NULL,
    id_opcion INTEGER NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(id_usuario) REFERENCES usuarios(id),
    FOREIGN KEY(id_opcion) REFERENCES opciones(id)
);
""")

# Conteo de votos
cursor.execute("SELECT COUNT(*) FROM opciones")
if cursor.fetchone()[0] == 0:
    cursor.executemany("INSERT INTO opciones (nombre_opcion, imagen) VALUES (?, ?)", [
        ("Candidato A", "candidato1.png"),
        ("Candidato B", "candidato2.png"),
        ("Candidato C", "candidato3.png")
    ])
    
conn.commit()
conn.close()

def get_db_connection():
    conn = sqlite3.connect('votaciones.db')
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/", methods=["GET", "POST"])
def index():
    mensaje = None
    if request.method == "POST":
        nombre = request.form["nombre"]
        identificacion = request.form["identificacion"]

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM usuarios WHERE identificacion = ?", (identificacion,)).fetchone()

        if user:
            voto = conn.execute("SELECT * FROM votos WHERE id_usuario = ?", (user["id"],)).fetchone()
            if voto:
                mensaje = "⚠️ Esta identificación ya ha votado. Verifícala nuevamente."
            else:
                session["usuario_id"] = user["id"]
                return redirect("/home")
        else:
            conn.execute("INSERT INTO usuarios (nombre, identificacion) VALUES (?, ?)", (nombre, identificacion))
            conn.commit()
            user = conn.execute("SELECT * FROM usuarios WHERE identificacion = ?", (identificacion,)).fetchone()
            session["usuario_id"] = user["id"]
            conn.close()
            return redirect("/home")
    return render_template("index.html", mensaje=mensaje)

@app.route("/home", methods=["GET", "POST"])
def home():
    if "usuario_id" not in session:
        return redirect("/")

    conn = get_db_connection()
    opciones = conn.execute("SELECT * FROM opciones").fetchall()

    if request.method == "POST":
        id_opcion = request.form.get("opcion")
        usuario_id = session.get("usuario_id")

        ya_voto = conn.execute("SELECT * FROM votos WHERE id_usuario = ?", (usuario_id,)).fetchone()
        if ya_voto:
            conn.close()
            return render_template("mensaje.html", mensaje="⚠️ Ya has votado. No puedes volver a hacerlo.")

        conn.execute("INSERT INTO votos (id_usuario, id_opcion) VALUES (?, ?)", (usuario_id, id_opcion))
        conn.commit()
        candidato = conn.execute("SELECT nombre_opcion FROM opciones WHERE id = ?", (id_opcion,)).fetchone()["nombre_opcion"]
        conn.close()
        session.pop("usuario_id", None)
        # Mostrar el formulario extra después de votar
        return render_template("formulario_extra.html", candidato=candidato)

    conn.close()
    return render_template("home.html", opciones=opciones)

@app.route("/formulario_extra", methods=["POST"])
def formulario_extra():
    # Recoge los datos del formulario
    nombre = request.form["nombre"]
    edad = request.form["edad"]
    identificacion = request.form["identificacion"]
    telefono = request.form["telefono"]
    gmail = request.form["gmail"]
    candidato = request.form["candidato"]

    # Envía los datos al webhook de n8n
    webhook_url = "https://jacedjd.app.n8n.cloud/webhook-test/62a41386-50b4-445b-9a64-475ed07aeb7b"  
    payload = {
        "nombre": nombre,
        "edad": edad,
        "identificacion": identificacion,
        "telefono": telefono,
        "gmail": gmail,
        "candidato": candidato
    }
    try:
        requests.post(webhook_url, json=payload, timeout=5)
    except Exception as e:
        pass  # Puedes manejar el error si quieres

    return render_template("mensaje.html", mensaje="✅ ¡Formulario enviado correctamente!")

@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        usuario = request.form["usuario"]
        clave = request.form["clave"]
        if usuario in ADMIN_USERS and ADMIN_USERS[usuario] == clave:
            session["admin"] = usuario
            return redirect("/admin_dashboard")
        else:
            error = "Credenciales incorrectas"
    return render_template("admin_login.html", error=error)

@app.route("/admin_dashboard")
def admin_dashboard():
    if "admin" not in session:
        return redirect("/admin_login")

    conn = get_db_connection()
    resultados = conn.execute("""
        SELECT o.nombre_opcion, COUNT(v.id_opcion) as total
        FROM opciones o
        LEFT JOIN votos v ON o.id = v.id_opcion
        GROUP BY o.id
    """).fetchall()
    conn.close()

    labels = [row["nombre_opcion"] for row in resultados]
    values = [row["total"] for row in resultados]

    return render_template("resultados_parciales.html", resultados=resultados, labels=labels, values=values)

@app.route("/exportar_csv")
def exportar_csv():
    if "admin" not in session:
        return redirect("/admin_login")

    conn = get_db_connection()
    votos = conn.execute("""
        SELECT u.nombre, u.identificacion, o.nombre_opcion, v.timestamp
        FROM votos v
        JOIN usuarios u ON v.id_usuario = u.id
        JOIN opciones o ON v.id_opcion = o.id
    """).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Nombre", "Identificación", "Opción Votada", "Fecha y Hora"])
    for voto in votos:
        writer.writerow([voto["nombre"], voto["identificacion"], voto["nombre_opcion"], voto["timestamp"]])
    output.seek(0)

    return send_file(io.BytesIO(output.getvalue().encode()), mimetype="text/csv",
                     as_attachment=True, download_name="votaciones.csv")

@app.route("/exportar_json")
def exportar_json():
    if "admin" not in session:
        return redirect("/admin_login")

    conn = get_db_connection()
    votos = conn.execute("""
        SELECT u.nombre, u.identificacion, o.nombre_opcion, v.timestamp
        FROM votos v
        JOIN usuarios u ON v.id_usuario = u.id
        JOIN opciones o ON v.id_opcion = o.id
    """).fetchall()
    conn.close()

    data = [dict(voto) for voto in votos]
    return jsonify(data)

@app.route("/logout_admin")
def logout_admin():
    session.pop("admin", None)
    return redirect("/admin_login")

if __name__ == "__main__":
    app.run(debug=True)
