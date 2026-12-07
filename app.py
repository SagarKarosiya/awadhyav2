import os
import sqlite3
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, g
from flask_wtf.csrf import CSRFProtect

BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "instance" / "awadhya.db"))

app = Flask(__name__, instance_relative_config=True)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-before-deployment"),
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("FLASK_ENV") == "production",
)
csrf = CSRFProtect(app)


def get_db():
    if "db" not in g:
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


@app.before_request
def ensure_database():
    init_db()


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/departments")
def departments():
    return render_template("departments.html")


@app.route("/departments/intelligence")
def intelligence():
    return render_template("department_detail.html", department="intelligence")


@app.route("/departments/security")
def security():
    return render_template("department_detail.html", department="security")


@app.route("/departments/interactive")
def interactive():
    return render_template("department_detail.html", department="interactive")


@app.route("/projects")
def projects():
    return render_template("projects.html")


@app.route("/services")
def services():
    return render_template("services.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "GET":
        return render_template("contact.html")

    # Simple honeypot field to deter basic automated spam.
    if request.form.get("website", "").strip():
        flash("Thank you. Your message has been received.", "success")
        return redirect(url_for("contact"))

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    subject = request.form.get("subject", "").strip()
    message = request.form.get("message", "").strip()

    if not all([name, email, subject, message]):
        flash("Please complete all fields before submitting.", "error")
        return redirect(url_for("contact"))

    if len(name) > 100 or len(email) > 254 or len(subject) > 150 or len(message) > 5000:
        flash("One or more fields exceed the allowed length.", "error")
        return redirect(url_for("contact"))

    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("contact"))

    db = get_db()
    db.execute(
        "INSERT INTO inquiries (name, email, subject, message) VALUES (?, ?, ?, ?)",
        (name, email, subject, message),
    )
    db.commit()
    flash("Your inquiry has been submitted. Thank you for contacting AWADHYA.", "success")
    return redirect(url_for("contact"))


@app.errorhandler(413)
def too_large(error):
    flash("Your submission is too large. Please shorten your message.", "error")
    return redirect(url_for("contact"))


@app.route("/health")
def health():
    return {"status": "ok", "service": "AWADHYA website"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
