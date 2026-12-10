from flask import Flask, render_template, request, jsonify, session, send_from_directory
from flask_cors import CORS
import sqlite3
import os
import uuid
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "yangi_yil_2027_secret_key_very_long_and_secure"
CORS(app)

DB_PATH = "newyear.db"
ADMIN_PASSWORD = "2027"  # yoki "admin123"

MUSIC_FOLDER = os.path.join(app.static_folder or "static", "music")
ALLOWED_EXTENSIONS = {".mp3", ".ogg", ".wav", ".m4a", ".aac"}

os.makedirs(MUSIC_FOLDER, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS people (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Boshlang'ich namuna yo'q — admin o'zi cheksiz qo'shadi
    conn.commit()
    conn.close()

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return jsonify({"error": "Ruxsat yo'q. Avval admin sifatida kiring."}), 401
        return f(*args, **kwargs)
    return decorated

def allowed_file(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/people", methods=["GET"])
def get_people():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM people ORDER BY name")
    people = [{"id": row["id"], "name": row["name"]} for row in cursor.fetchall()]
    conn.close()
    return jsonify(people)

@app.route("/api/message/<int:person_id>", methods=["GET"])
def get_message(person_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT name, message FROM people WHERE id = ?", (person_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return jsonify({"name": row["name"], "message": row["message"]})
    return jsonify({"error": "Topilmadi"}), 404

@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json() or {}
    password = data.get("password", "")
    if password in ("2027", "admin123"):
        session["admin_logged_in"] = True
        return jsonify({"success": True, "message": "Admin panelga xush kelibsiz!"})
    return jsonify({"success": False, "message": "Noto'g'ri parol!"}), 401

@app.route("/api/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("admin_logged_in", None)
    return jsonify({"success": True})

@app.route("/api/admin/people", methods=["GET"])
@admin_required
def admin_get_people():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, message, created_at FROM people ORDER BY name")
    people = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(people)

@app.route("/api/admin/people", methods=["POST"])
@admin_required
def admin_add_person():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    message = (data.get("message") or "").strip()
    if not name or not message:
        return jsonify({"error": "Ism va tabrik matni majburiy!"}), 400
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO people (name, message) VALUES (?, ?)", (name, message))
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        return jsonify({"success": True, "id": new_id, "name": name, "message": message})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Bu ism allaqachon mavjud!"}), 400

@app.route("/api/admin/people/<int:person_id>", methods=["PUT"])
@admin_required
def admin_update_person(person_id):
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    message = (data.get("message") or "").strip()
    if not name or not message:
        return jsonify({"error": "Ism va tabrik matni majburiy!"}), 400
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("UPDATE people SET name = ?, message = ? WHERE id = ?", (name, message, person_id))
        conn.commit()
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({"error": "Topilmadi"}), 404
        conn.close()
        return jsonify({"success": True})
    except sqlite3.IntegrityError:
        return jsonify({"error": "Bu ism allaqachon mavjud!"}), 400

@app.route("/api/admin/people/<int:person_id>", methods=["DELETE"])
@admin_required
def admin_delete_person(person_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM people WHERE id = ?", (person_id,))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    if deleted:
        return jsonify({"success": True})
    return jsonify({"error": "Topilmadi"}), 404

# ==================== MUSIQA ====================

@app.route("/api/music-list")
def music_list():
    if not os.path.exists(MUSIC_FOLDER):
        return jsonify([])
    files = []
    for f in sorted(os.listdir(MUSIC_FOLDER)):
        if f.startswith("."):
            continue
        ext = os.path.splitext(f)[1].lower()
        if ext in ALLOWED_EXTENSIONS:
            files.append({
                "filename": f,
                "url": f"/static/music/{f}"
            })
    return jsonify(files)

@app.route("/api/admin/music", methods=["GET"])
@admin_required
def admin_music_list():
    return music_list()

@app.route("/api/admin/music/upload", methods=["POST"])
@admin_required
def admin_upload_music():
    if "file" not in request.files:
        return jsonify({"error": "Fayl tanlanmagan"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Fayl tanlanmagan"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Faqat mp3, ogg, wav, m4a, aac fayllar ruxsat etiladi"}), 400

    # Xavfsiz nom
    original = secure_filename(file.filename)
    name, ext = os.path.splitext(original)
    # Agar bir xil nom bo'lsa, unique qilish
    final_name = original
    counter = 1
    while os.path.exists(os.path.join(MUSIC_FOLDER, final_name)):
        final_name = f"{name}_{counter}{ext}"
        counter += 1

    save_path = os.path.join(MUSIC_FOLDER, final_name)
    file.save(save_path)
    return jsonify({
        "success": True,
        "filename": final_name,
        "url": f"/static/music/{final_name}"
    })

@app.route("/api/admin/music/<path:filename>", methods=["DELETE"])
@admin_required
def admin_delete_music(filename):
    filename = secure_filename(filename)
    filepath = os.path.join(MUSIC_FOLDER, filename)
    if os.path.exists(filepath) and os.path.isfile(filepath):
        os.remove(filepath)
        return jsonify({"success": True})
    return jsonify({"error": "Fayl topilmadi"}), 404

if __name__ == "__main__":
    init_db()
    print("=" * 50)
    print("🎄 Yangi Yil Tabriklash Sayti ishga tushdi!")
    print("📍 Manzil: http://127.0.0.1:5000")
    print("🔑 Admin parol: 2027  yoki  admin123")
    print("=" * 50)
    app.run(debug=True, host="0.0.0.0", port=5000)
