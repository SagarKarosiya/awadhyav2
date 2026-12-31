
import os
import re
import csv
import io
import json
import secrets
import datetime
import logging
import urllib.request
import urllib.error
import smtplib

from email.message import EmailMessage
from functools import wraps
from xml.sax.saxutils import escape

import psycopg
from psycopg.rows import dict_row

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    g,
    session,
    abort,
    Response,
)

from werkzeug.security import check_password_hash
from flask_wtf.csrf import CSRFProtect


# ============================================================
# APPLICATION CONFIGURATION
# ============================================================

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql://",
        1,
    )

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is missing. Configure your Neon PostgreSQL "
        "connection string in the hosting environment."
    )

app = Flask(__name__, instance_relative_config=True)

app.config.update(
    SECRET_KEY=os.environ.get(
        "SECRET_KEY",
        "dev-only-change-this-secret-before-deploying",
    ),
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("FLASK_ENV") == "production"
        or bool(os.environ.get("RENDER"))
    ),
    PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=8),
)

CSRFProtect(app)

logging.basicConfig(level=logging.INFO)


# ============================================================
# DATABASE CONNECTION
# ============================================================

def get_db():
    """Return one PostgreSQL connection for the current request."""

    if "db" not in g:
        g.db = psycopg.connect(
            DATABASE_URL,
            row_factory=dict_row,
            connect_timeout=15,
        )

    return g.db


@app.teardown_appcontext
def close_db(error=None):
    """Close the request's database connection."""

    db = g.pop("db", None)

    if db is not None:
        if error is not None:
            db.rollback()

        db.close()


# ============================================================
# EMAIL NOTIFICATIONS
# ============================================================

def send_notification_email(
    recipient,
    subject,
    body,
    reply_to=None,
):
    """
    Send email through Resend HTTPS API when configured.
    SMTP is retained as a fallback.
    """

    sender = os.environ.get(
        "MAIL_DEFAULT_SENDER",
        "",
    ).strip()

    resend_api_key = os.environ.get(
        "RESEND_API_KEY",
        "",
    ).strip()

    # Resend HTTPS API
    if resend_api_key:

        if not recipient or not sender:
            app.logger.error(
                "Email skipped: recipient or MAIL_DEFAULT_SENDER missing."
            )
            return False

        payload = {
            "from": sender,
            "to": [recipient],
            "subject": subject.replace(
                "\r", " "
            ).replace(
                "\n", " "
            )[:180],
            "text": body,
        }

        if reply_to:
            payload["reply_to"] = reply_to

        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {resend_api_key}",
                "Content-Type": "application/json",
                "User-Agent": "AWADHYA-Flask-Website",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                req,
                timeout=20,
            ) as response:

                response_body = response.read().decode(
                    "utf-8",
                    errors="replace",
                )

                if 200 <= response.status < 300:
                    app.logger.info(
                        "AWADHYA email accepted by Resend. HTTP %s",
                        response.status,
                    )
                    return True

                app.logger.error(
                    "Resend returned HTTP %s: %s",
                    response.status,
                    response_body[:1000],
                )

                return False

        except urllib.error.HTTPError as exc:

            error_body = exc.read().decode(
                "utf-8",
                errors="replace",
            )

            app.logger.error(
                "Resend HTTP error %s: %s",
                exc.code,
                error_body[:1000],
            )

            return False

        except Exception:

            app.logger.exception(
                "Unable to send email through Resend."
            )

            return False

    # SMTP fallback
    mail_host = os.environ.get(
        "MAIL_SERVER",
        "smtp.gmail.com",
    ).strip()

    try:
        mail_port = int(
            os.environ.get("MAIL_PORT", "587")
        )
    except ValueError:
        app.logger.error(
            "MAIL_PORT must be a valid number."
        )
        return False

    mail_username = os.environ.get(
        "MAIL_USERNAME",
        "",
    ).strip()

    mail_password = os.environ.get(
        "MAIL_PASSWORD",
        "",
    ).replace(" ", "").strip()

    sender = sender or mail_username

    if not all([
        recipient,
        mail_host,
        mail_username,
        mail_password,
        sender,
    ]):
        app.logger.warning(
            "Email skipped: configure Resend or all SMTP variables."
        )
        return False

    message = EmailMessage()

    message["Subject"] = subject.replace(
        "\r", " "
    ).replace(
        "\n", " "
    )[:180]

    message["From"] = sender
    message["To"] = recipient

    if reply_to:
        message["Reply-To"] = reply_to

    message.set_content(body)

    try:
        with smtplib.SMTP(
            mail_host,
            mail_port,
            timeout=15,
        ) as smtp:

            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()

            smtp.login(
                mail_username,
                mail_password,
            )

            smtp.send_message(message)

        app.logger.info(
            "AWADHYA email sent successfully to %s.",
            recipient,
        )

        return True

    except Exception:

        app.logger.exception(
            "Unable to send SMTP notification."
        )

        return False


def notify_new_submission(
    name,
    email,
    subject,
    message,
    division,
):

    admin_email = os.environ.get(
        "ADMIN_EMAIL",
        "awadhya.official@gmail.com",
    ).strip()

    admin_subject = (
        f"New AWADHYA website enquiry: {subject}"
    )

    admin_body = (
        "A new submission was received through the AWADHYA website.\n\n"
        f"Name: {name}\n"
        f"Email: {email}\n"
        f"Area: {division}\n"
        f"Subject: {subject}\n\n"
        f"Message:\n{message}\n\n"
        "This submission is also saved in the AWADHYA Admin Panel."
    )

    admin_sent = send_notification_email(
        admin_email,
        admin_subject,
        admin_body,
        reply_to=email,
    )

    visitor_subject = (
        "We received your message — AWADHYA"
    )

    visitor_body = (
        f"Hello {name},\n\n"
        "Thank you for contacting AWADHYA. "
        "We have received your submission and our team will review it.\n\n"
        f"Subject: {subject}\n\n"
        "This is an automatic confirmation. "
        "Please do not share passwords or sensitive information by email.\n\n"
        "Regards,\n"
        "AWADHYA\n"
        "awadhya.official@gmail.com"
    )

    visitor_sent = send_notification_email(
        email,
        visitor_subject,
        visitor_body,
    )

    return admin_sent, visitor_sent


# ============================================================
# DEPARTMENT DATA
# ============================================================

DIVISIONS = {
    "intelligence": {
        "name": "AWADHYA Intelligence",
        "short": "Intelligence",
        "eyebrow": "INTELLIGENCE / 01",
        "tagline": "Turning information into intelligent action.",
        "summary": (
            "Applied artificial intelligence, machine learning and "
            "data science for useful, explainable and dependable systems."
        ),
        "accent": "violet",
        "symbol": "✳",
        "capabilities": [
            "Artificial intelligence & machine learning",
            "Data science & predictive analytics",
            "Intelligent automation",
            "Custom software & decision-support systems",
        ],
        "products": [
            {
                "name": "AWADHYA Sentinel",
                "status": "In development",
                "desc": "An intelligent monitoring and analysis platform concept.",
            }
        ],
        "services": [
            "AI/ML solution development",
            "Data analysis & visualization",
            "Predictive modelling",
            "Workflow automation",
        ],
        "ongoing": [
            "AWADHYA Sentinel — foundation and prototype"
        ],
        "upcoming": [
            "Applied AI research and intelligent tools"
        ],
        "completed": [],
    },

    "security": {
        "name": "AWADHYA Security",
        "short": "Security",
        "eyebrow": "SECURITY / 02",
        "tagline": "A more intelligent approach to digital protection.",
        "summary": (
            "Security-focused technology, monitoring concepts and "
            "digital protection systems designed around clarity, "
            "resilience and responsible innovation."
        ),
        "accent": "blue",
        "symbol": "⬡",
        "capabilities": [
            "Cybersecurity research & awareness",
            "Intelligent monitoring systems",
            "Digital protection concepts",
            "Security-focused software solutions",
        ],
        "products": [
            {
                "name": "AWADHYA Sentinel",
                "status": "In development",
                "desc": "A planned intelligent monitoring and security platform.",
            }
        ],
        "services": [
            "Security technology consulting",
            "Monitoring-system prototyping",
            "Security assessment support",
            "Custom security software",
        ],
        "ongoing": [
            "AWADHYA Sentinel — concept and architecture"
        ],
        "upcoming": [
            "Intelligent security and monitoring solutions"
        ],
        "completed": [],
    },

    "interactive": {
        "name": "AWADHYA Interactive",
        "short": "Interactive",
        "eyebrow": "INTERACTIVE / 03",
        "tagline": "Worlds to explore. Experiences to remember.",
        "summary": (
            "Interactive entertainment, game development and "
            "immersive digital experiences shaped by original ideas "
            "and technical craft."
        ),
        "accent": "magenta",
        "symbol": "◈",
        "capabilities": [
            "Game development",
            "3D environments & visualization",
            "Interactive storytelling",
            "Real-time interactive experiences",
        ],
        "products": [
            {
                "name": "Project-X",
                "status": "Portfolio project",
                "desc": "A survival-horror game project in development.",
            },
            {
                "name": "Un-named Game",
                "status": "Released prototype",
                "desc": "An independently developed game prototype.",
            },
        ],
        "services": [
            "Game development support",
            "Unreal Engine prototyping",
            "3D environment creation",
            "Interactive experience development",
        ],
        "ongoing": [
            "Project-X — development and redesign"
        ],
        "upcoming": [
            "Original interactive worlds and experiences"
        ],
        "completed": [
            "Un-named Game — prototype"
        ],
    },

    "custom-software": {
        "name": "AWADHYA Custom Software",
        "short": "Custom Software",
        "eyebrow": "CUSTOM SOFTWARE / 04",
        "tagline": "Software shaped around the way you work.",
        "summary": (
            "Design and development of tailored web applications, "
            "desktop software and business tools, built around real "
            "workflows and practical requirements."
        ),
        "accent": "sky",
        "symbol": "⌘",
        "capabilities": [
            "Custom web application development",
            "Windows desktop application development",
            "Business tools and workflow systems",
            "API integration and application modernization",
        ],
        "products": [],
        "services": [
            "Website & web application development",
            "Windows application development",
            "Custom business software",
            "API and system integration",
        ],
        "ongoing": [],
        "upcoming": [
            "Custom application showcases and reusable software components"
        ],
        "completed": [],
    },
}


# ============================================================
# PROJECT DATA
# ============================================================

PROJECTS = {
    "sentinel-intelligence": {
        "title": "AWADHYA Sentinel",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "status": "Ongoing",
        "status_key": "ongoing",
        "description": (
            "An intelligent monitoring and analysis platform designed "
            "to bring useful signals, context and operational awareness "
            "into one coherent workspace."
        ),
        "overview": (
            "Sentinel is being developed as an AWADHYA product initiative. "
            "The current focus is on its foundation, local-first architecture "
            "and a practical prototype."
        ),
        "highlights": [
            "Local-first architecture direction",
            "Monitoring and analysis workflow exploration",
            "Prototype and foundation development",
        ],
    },

    "sentinel-security": {
        "title": "Sentinel Security Architecture",
        "department": "AWADHYA Security",
        "slug": "security",
        "status": "Ongoing",
        "status_key": "ongoing",
        "description": (
            "A security-focused exploration of intelligent monitoring, "
            "digital protection and responsible system design."
        ),
        "overview": (
            "This workstream explores the security architecture and "
            "protection-oriented capabilities that may inform future "
            "AWADHYA Security products."
        ),
        "highlights": [
            "Security use-case research",
            "System architecture exploration",
            "Responsible monitoring principles",
        ],
    },

    "project-x": {
        "title": "Project-X",
        "department": "AWADHYA Interactive",
        "slug": "interactive",
        "status": "Ongoing",
        "status_key": "ongoing",
        "description": (
            "A survival-horror game project set in a world shaped by "
            "an outbreak, abandoned locations and dangerous exploration."
        ),
        "overview": (
            "Project-X is an original interactive entertainment project. "
            "Its experience direction includes exploration, mission-based "
            "progression and a redesigned top-down perspective."
        ),
        "highlights": [
            "Survival-horror experience",
            "Exploration and mission progression",
            "Ongoing design and development",
        ],
    },

    "unnamed-game": {
        "title": "Un-named Game",
        "department": "AWADHYA Interactive",
        "slug": "interactive",
        "status": "Released",
        "status_key": "released",
        "description": (
            "An independently developed game prototype released "
            "as part of the studio portfolio."
        ),
        "overview": (
            "This early release represents part of the creative and "
            "technical experimentation behind AWADHYA Interactive."
        ),
        "highlights": [
            "Independently developed prototype",
            "Interactive game experience",
            "Portfolio release",
        ],
    },
}


# ============================================================
# SERVICE DATA
# ============================================================

SERVICES = {
    "ai-ml-development": {
        "title": "AI & Machine Learning Development",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "description": (
            "Design and prototype machine-learning solutions for "
            "classification, prediction, anomaly detection and decision support."
        ),
        "deliverables": [
            "Problem framing and data review",
            "Model development and evaluation",
            "Explainability and result visualization",
        ],
    },

    "data-analytics": {
        "title": "Data Analytics & Visualization",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "description": (
            "Turn complex datasets into clear analysis, useful dashboards "
            "and actionable findings."
        ),
        "deliverables": [
            "Data cleaning and exploratory analysis",
            "Dashboards and visual reporting",
            "Insight summaries and recommendations",
        ],
    },

    "cybersecurity-consulting": {
        "title": "Security Technology Consulting",
        "department": "AWADHYA Security",
        "slug": "security",
        "description": (
            "Explore security requirements, risks and technology approaches "
            "for digital products and monitoring workflows."
        ),
        "deliverables": [
            "Initial requirements discussion",
            "Security-focused design review",
            "Practical improvement roadmap",
        ],
    },

    "monitoring-prototypes": {
        "title": "Intelligent Monitoring Prototypes",
        "department": "AWADHYA Security",
        "slug": "security",
        "description": (
            "Prototype monitoring concepts that make important system "
            "activity easier to understand."
        ),
        "deliverables": [
            "Use-case definition",
            "Prototype workflow",
            "Technical feasibility notes",
        ],
    },

    "unreal-prototyping": {
        "title": "Unreal Engine Prototyping",
        "department": "AWADHYA Interactive",
        "slug": "interactive",
        "description": (
            "Build and refine interactive prototypes, gameplay systems "
            "and real-time experiences."
        ),
        "deliverables": [
            "Gameplay and interaction prototype",
            "Blueprint implementation",
            "Iteration and performance review",
        ],
    },

    "3d-environments": {
        "title": "3D Environments & Interactive Experiences",
        "department": "AWADHYA Interactive",
        "slug": "interactive",
        "description": (
            "Create real-time environments and immersive visual experiences "
            "for games and interactive applications."
        ),
        "deliverables": [
            "Environment blockout and composition",
            "3D scene development",
            "Interactive presentation",
        ],
    },

    "web-development": {
        "title": "Website & Web Application Development",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Design and build responsive websites, portals and web "
            "applications around your users, workflows and business goals."
        ),
        "deliverables": [
            "Requirements and information architecture",
            "Responsive frontend and backend development",
            "Testing, deployment guidance and handover",
        ],
    },

    "windows-app-development": {
        "title": "Windows Application Development",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Develop purpose-built Windows desktop applications and "
            "utilities for focused workflows and operational needs."
        ),
        "deliverables": [
            "Desktop application planning",
            "Interface and application development",
            "Packaging, testing and documentation",
        ],
    },

    "custom-software": {
        "title": "Custom Software Development",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Build tailored software, internal tools and integrations "
            "that solve specific operational problems."
        ),
        "deliverables": [
            "Workflow and requirements analysis",
            "Application architecture and implementation",
            "Quality checks and technical handover",
        ],
    },

    "seo-services": {
        "title": "SEO Services",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Improve technical website foundations, search visibility "
            "and content structure through practical, measurable SEO work."
        ),
        "deliverables": [
            "Technical SEO review",
            "On-page structure and metadata recommendations",
            "Performance and indexing improvements",
        ],
    },

    "cloud-devops": {
        "title": "Cloud & DevOps",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Support reliable application delivery through deployment "
            "workflows, hosting configuration and operational automation."
        ),
        "deliverables": [
            "Deployment and environment review",
            "CI/CD and release workflow setup",
            "Monitoring and operational documentation",
        ],
    },

    "ai-agents-chatbots": {
        "title": "AI Agents & Chatbots",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "description": (
            "Prototype conversational assistants and task-oriented AI "
            "agents for knowledge access and workflow support."
        ),
        "deliverables": [
            "Use-case and knowledge-source definition",
            "Conversation and agent workflow design",
            "Prototype, evaluation and iteration",
        ],
    },

    "ai-automation": {
        "title": "AI Automation",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "description": (
            "Identify repeatable workflows and prototype AI-assisted "
            "automation with appropriate human oversight."
        ),
        "deliverables": [
            "Workflow discovery",
            "Automation design and prototype",
            "Exception handling and evaluation",
        ],
    },

    "generative-ai-rag": {
        "title": "Generative AI & RAG Solutions",
        "department": "AWADHYA Intelligence",
        "slug": "intelligence",
        "description": (
            "Explore generative AI applications grounded in selected "
            "knowledge sources using retrieval-augmented generation (RAG)."
        ),
        "deliverables": [
            "Knowledge-source assessment",
            "Retrieval and response prototype",
            "Quality, relevance and safety evaluation",
        ],
    },

    "application-development": {
        "title": "Application Development",
        "department": "AWADHYA Custom Software",
        "slug": "custom-software",
        "description": (
            "Plan and develop practical software applications for "
            "web and desktop environments."
        ),
        "deliverables": [
            "Product scope and technical planning",
            "Application implementation",
            "Testing and deployment support",
        ],
    },
}


# ============================================================
# POSTGRESQL DATABASE INITIALIZATION
# ============================================================

def init_db():
    """
    Create required PostgreSQL tables and seed default content.

    Existing records are not overwritten.
    """

    db = get_db()

    try:
        with db.cursor() as cur:

            # Enquiries
            cur.execute("""
                CREATE TABLE IF NOT EXISTS inquiries (
                    id BIGSERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    message TEXT NOT NULL,
                    division TEXT DEFAULT 'AWADHYA',
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                    status TEXT NOT NULL DEFAULT 'New'
                )
            """)

            cur.execute("""
                ALTER TABLE inquiries
                ADD COLUMN IF NOT EXISTS status
                TEXT NOT NULL DEFAULT 'New'
            """)

            # Projects, services and departments
            cur.execute("""
                CREATE TABLE IF NOT EXISTS site_content (
                    id BIGSERIAL PRIMARY KEY,
                    content_type TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    title TEXT NOT NULL,
                    data TEXT NOT NULL,
                    published BOOLEAN NOT NULL DEFAULT TRUE,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(content_type, slug)
                )
            """)

            # Jobs, including duration
            cur.execute("""
                CREATE TABLE IF NOT EXISTS job_listings (
                    id BIGSERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    team TEXT NOT NULL,
                    duration TEXT DEFAULT '',
                    job_type TEXT NOT NULL,
                    location TEXT DEFAULT 'Remote / India',
                    description TEXT NOT NULL,
                    requirements TEXT DEFAULT '',
                    deadline TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Draft',
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Migrate existing job tables safely.
            cur.execute("""
                ALTER TABLE job_listings
                ADD COLUMN IF NOT EXISTS duration TEXT DEFAULT ''
            """)

            # Seed projects without overwriting admin edits.
            for slug, item in PROJECTS.items():

                cur.execute("""
                    INSERT INTO site_content
                    (
                        content_type,
                        slug,
                        title,
                        data,
                        published,
                        sort_order
                    )
                    VALUES (%s, %s, %s, %s, TRUE, 0)
                    ON CONFLICT (content_type, slug) DO NOTHING
                """, (
                    "project",
                    slug,
                    item.get("title", slug),
                    json.dumps(item),
                ))

            # Seed services.
            for slug, item in SERVICES.items():

                cur.execute("""
                    INSERT INTO site_content
                    (
                        content_type,
                        slug,
                        title,
                        data,
                        published,
                        sort_order
                    )
                    VALUES (%s, %s, %s, %s, TRUE, 0)
                    ON CONFLICT (content_type, slug) DO NOTHING
                """, (
                    "service",
                    slug,
                    item.get("title", slug),
                    json.dumps(item),
                ))

            # Seed departments.
            for slug, item in DIVISIONS.items():

                cur.execute("""
                    INSERT INTO site_content
                    (
                        content_type,
                        slug,
                        title,
                        data,
                        published,
                        sort_order
                    )
                    VALUES (%s, %s, %s, %s, TRUE, 0)
                    ON CONFLICT (content_type, slug) DO NOTHING
                """, (
                    "department",
                    slug,
                    item.get("name", slug),
                    json.dumps(item),
                ))

        db.commit()

    except Exception:

        db.rollback()

        app.logger.exception(
            "PostgreSQL database initialization failed."
        )

        raise


@app.before_request
def initialize_database_before_request():
    init_db()


# ============================================================
# ADMIN AUTHENTICATION AND SECURITY
# ============================================================

def admin_required(view):

    @wraps(view)
    def wrapped(*args, **kwargs):

        if not session.get("awadhya_admin"):

            return redirect(
                url_for(
                    "admin_login",
                    next=request.path,
                )
            )

        return view(*args, **kwargs)

    return wrapped


def valid_admin_credentials(username, password):

    expected_user = os.environ.get(
        "ADMIN_USERNAME",
        "",
    ).strip()

    password_hash = os.environ.get(
        "ADMIN_PASSWORD_HASH",
        "",
    ).strip()

    return bool(
        expected_user
        and password_hash
        and secrets.compare_digest(
            username,
            expected_user,
        )
        and check_password_hash(
            password_hash,
            password,
        )
    )


@app.after_request
def security_headers(response):

    response.headers.setdefault(
        "X-Content-Type-Options",
        "nosniff",
    )

    response.headers.setdefault(
        "X-Frame-Options",
        "DENY",
    )

    response.headers.setdefault(
        "Referrer-Policy",
        "strict-origin-when-cross-origin",
    )

    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )

    return response


@app.context_processor
def globals_for_templates():

    return {
        "divisions": DIVISIONS,
        "now_year": datetime.datetime.now().year,
    }


# ============================================================
# CONTENT MANAGEMENT HELPERS
# ============================================================

def slugify(value):

    value = re.sub(
        r"[^a-z0-9]+",
        "-",
        value.lower(),
    ).strip("-")

    return value[:80] or secrets.token_hex(4)


def content_rows(kind, published_only=False):

    sql = """
        SELECT *
        FROM site_content
        WHERE content_type = %s
    """

    params = [kind]

    if published_only:
        sql += " AND published = TRUE"

    sql += " ORDER BY sort_order, id"

    rows = get_db().execute(
        sql,
        params,
    ).fetchall()

    result = {}

    for row in rows:

        try:

            data = json.loads(row["data"])
            data["title"] = row["title"]

            result[row["slug"]] = data

        except (ValueError, TypeError):

            continue

    return result


def content_form_data(kind):

    title = request.form.get(
        "title",
        "",
    ).strip()[:160]

    description = request.form.get(
        "description",
        "",
    ).strip()[:3000]

    department = request.form.get(
        "department",
        "AWADHYA",
    ).strip()[:100]

    slug = slugify(
        request.form.get("slug", "") or title
    )

    status = request.form.get(
        "status",
        "In development",
    ).strip()[:80]

    if not title or not description:
        return None, "Title and description are required."

    if kind == "project":

        data = {
            "title": title,
            "department": department,
            "slug": slugify(
                request.form.get(
                    "department_slug",
                    "",
                )
            ),
            "status": status,
            "status_key": slugify(status),
            "description": description,
            "overview": request.form.get(
                "overview",
                "",
            ).strip()[:5000],
            "highlights": [
                item.strip()
                for item in request.form.get(
                    "highlights",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],
        }

    elif kind == "service":

        data = {
            "title": title,
            "department": department,
            "slug": slugify(
                request.form.get(
                    "department_slug",
                    "",
                )
            ),
            "description": description,
            "deliverables": [
                item.strip()
                for item in request.form.get(
                    "deliverables",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],
        }

    else:

        return None, "Unsupported content type."

    return (slug, title, data), None


# ============================================================
# PUBLIC WEBSITE ROUTES
# ============================================================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/departments")
def departments():

    return render_template(
        "departments.html",
        divisions=content_rows(
            "department",
            True,
        ),
    )


@app.route("/departments/<slug>")
def legacy_division(slug):

    if slug not in DIVISIONS:
        return render_template("404.html"), 404

    return redirect(
        url_for(
            "division_page",
            slug=slug,
        ),
        code=301,
    )


@app.route("/projects")
def projects():

    return render_template(
        "projects.html",
        projects=content_rows(
            "project",
            True,
        ),
    )


@app.route("/projects/<project_id>")
def project_detail(project_id):

    project = content_rows(
        "project",
        True,
    ).get(project_id)

    if not project:
        return render_template("404.html"), 404

    return render_template(
        "project_detail.html",
        project=project,
        project_id=project_id,
    )


@app.route("/services")
def services():

    return render_template(
        "services.html",
        services=content_rows(
            "service",
            True,
        ),
    )


@app.route("/services/<service_id>")
def service_detail(service_id):

    service = content_rows(
        "service",
        True,
    ).get(service_id)

    if not service:
        return render_template("404.html"), 404

    return render_template(
        "service_detail.html",
        service=service,
        service_id=service_id,
    )


@app.route("/<slug>")
def division_page(slug):

    division = content_rows(
        "department",
        True,
    ).get(slug)

    if not division:
        return render_template("404.html"), 404

    return render_template(
        "division.html",
        division=division,
        slug=slug,
    )


# ============================================================
# CAREERS
# ============================================================

@app.route("/careers", methods=["GET"])
def careers():

    rows = get_db().execute("""
        SELECT *
        FROM job_listings
        WHERE status = %s
        ORDER BY id DESC
    """, ("Published",)).fetchall()

    current_opportunities = [
        dict(row)
        for row in rows
    ]

    upcoming_opportunities = []

    return render_template(
        "careers.html",
        current_opportunities=current_opportunities,
        upcoming_opportunities=upcoming_opportunities,
    )


@app.route("/careers/apply", methods=["POST"])
def career_apply():

    name = request.form.get(
        "name",
        "",
    ).strip()

    email = request.form.get(
        "email",
        "",
    ).strip()

    role = request.form.get(
        "role",
        "",
    ).strip()

    message = request.form.get(
        "message",
        "",
    ).strip()

    if request.form.get(
        "website",
        "",
    ).strip():

        flash("Thank you.", "success")

        return redirect(
            url_for("careers")
        )

    if (
        not all([name, email, role, message])
        or "@" not in email
        or "." not in email.rsplit("@", 1)[-1]
    ):

        flash(
            "Please complete all fields with a valid email address.",
            "error",
        )

    elif (
        len(name) > 100
        or len(email) > 254
        or len(role) > 150
        or len(message) > 5000
    ):

        flash(
            "One or more fields exceed the allowed length.",
            "error",
        )

    else:

        db = get_db()

        career_subject = (
            "Career interest: " + role
        )

        try:

            db.execute("""
                INSERT INTO inquiries
                (
                    name,
                    email,
                    subject,
                    message,
                    division
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                name,
                email,
                career_subject,
                message,
                "Careers",
            ))

            db.commit()

        except Exception:

            db.rollback()

            app.logger.exception(
                "Unable to save career submission."
            )

            flash(
                "We could not submit your application. Please try again.",
                "error",
            )

            return redirect(
                url_for("careers")
            )

        notify_new_submission(
            name,
            email,
            career_subject,
            message,
            "Careers",
        )

        flash(
            "Your career interest has been submitted. Thank you.",
            "success",
        )

        return redirect(
            url_for("careers")
        )

    return redirect(
        url_for("careers")
    )


# ============================================================
# POLICIES AND LEGAL PAGES
# ============================================================

POLICIES = {
    "privacy": {
        "title": "Privacy Policy",
        "eyebrow": "LEGAL / PRIVACY",
        "intro": (
            "How AWADHYA handles information submitted through this website."
        ),
        "sections": [
            (
                "Information you provide",
                "When you use our contact or career enquiry forms, "
                "we may collect the name, email address, subject, "
                "selected area and message you submit."
            ),
            (
                "How information is used",
                "Submitted information is used to review and respond "
                "to enquiries, understand requests and maintain "
                "website operations."
            ),
            (
                "Storage and security",
                "Enquiry records are stored in the website application "
                "database. We apply reasonable technical and organizational "
                "safeguards, but no internet transmission or storage system "
                "can be guaranteed completely secure."
            ),
            (
                "Sharing and retention",
                "We do not publish enquiry details. Information may be "
                "disclosed where required by law or to operate the website "
                "through relevant service providers. Records are retained "
                "only as reasonably necessary for the purpose for which "
                "they were submitted or applicable obligations."
            ),
            (
                "Your choices",
                "Avoid submitting passwords, payment details or sensitive "
                "personal information. You may contact AWADHYA to request "
                "information about an enquiry you submitted."
            ),
        ],
    },

    "terms": {
        "title": "Website Terms of Use",
        "eyebrow": "LEGAL / TERMS",
        "intro": (
            "Conditions for accessing and using the AWADHYA website."
        ),
        "sections": [
            (
                "Website information",
                "Website content is provided for general information "
                "about AWADHYA, its work and potential services. "
                "Descriptions may change as projects and capabilities develop."
            ),
            (
                "Acceptable use",
                "You agree not to misuse the website, attempt unauthorized "
                "access, interfere with its operation or submit unlawful, "
                "deceptive or harmful material."
            ),
            (
                "Intellectual property",
                "Unless stated otherwise, website text, branding, graphics, "
                "designs and original materials are owned by or used with "
                "permission by their respective rights holders. No licence "
                "is granted except for ordinary personal access to the website."
            ),
            (
                "Third-party services",
                "Links to external websites are provided for convenience. "
                "AWADHYA does not control and is not responsible for their "
                "content or practices."
            ),
            (
                "No guarantee",
                "The website is provided on an as-available basis. "
                "To the extent permitted by law, AWADHYA makes no guarantee "
                "that the website will always be uninterrupted or error-free."
            ),
            (
                "Updates and contact",
                "These terms may be updated as the website evolves. "
                "Continued use after an update constitutes use under "
                "the revised terms."
            ),
        ],
    },

    "trademark": {
        "title": "Trademark & Intellectual Property",
        "eyebrow": "LEGAL / BRAND & IP",
        "intro": (
            "Information about AWADHYA branding and intellectual property."
        ),
        "sections": [
            (
                "AWADHYA name and identity",
                "AWADHYA™ is used as the brand identity of the independent "
                "technology and creative studio presented on this website."
            ),
            (
                "Trademark notice",
                "The AWADHYA word mark has been filed in India. "
                "The ™ symbol indicates a claimed trademark; it must not "
                "be interpreted as confirmation that registration has been "
                "granted. Any registration status is subject to the official "
                "records of the Trade Marks Registry."
            ),
            (
                "Other materials",
                "Product names, project concepts, software, written content, "
                "visual assets and other materials may be protected by "
                "copyright, trademark or other applicable intellectual "
                "property laws."
            ),
            (
                "Permissions",
                "You may not reproduce, distribute, modify or commercially "
                "exploit AWADHYA branding or proprietary materials without "
                "prior written permission, except where permitted by "
                "applicable law."
            ),
            (
                "Reporting concerns",
                "For permissions or intellectual property enquiries, "
                "use the Contact page and include sufficient details "
                "about the material concerned."
            ),
        ],
    },
}


@app.route("/policies/<policy_slug>")
def policy_page(policy_slug):

    policy = POLICIES.get(policy_slug)

    if not policy:
        return render_template("404.html"), 404

    return render_template(
        "policy.html",
        policy=policy,
        policy_slug=policy_slug,
    )


# ============================================================
# CONTACT FORM
# ============================================================

@app.route(
    "/contact",
    methods=["GET", "POST"],
)
def contact():

    if request.method == "POST":

        if request.form.get(
            "website",
            "",
        ).strip():

            flash(
                "Thank you. Your message has been received.",
                "success",
            )

            return redirect(
                url_for("contact")
            )

        name = request.form.get(
            "name",
            "",
        ).strip()

        email = request.form.get(
            "email",
            "",
        ).strip()

        subject = request.form.get(
            "subject",
            "",
        ).strip()

        message = request.form.get(
            "message",
            "",
        ).strip()

        division = request.form.get(
            "division",
            "AWADHYA",
        ).strip()

        if (
            not all([name, email, subject, message])
            or "@" not in email
            or "." not in email.rsplit("@", 1)[-1]
        ):

            flash(
                "Please provide valid details in all required fields.",
                "error",
            )

        elif (
            len(name) > 100
            or len(email) > 254
            or len(subject) > 150
            or len(message) > 5000
        ):

            flash(
                "One or more fields exceed the allowed length.",
                "error",
            )

        else:

            db = get_db()

            try:

                db.execute("""
                    INSERT INTO inquiries
                    (
                        name,
                        email,
                        subject,
                        message,
                        division
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    name,
                    email,
                    subject,
                    message,
                    division[:80],
                ))

                db.commit()

            except Exception:

                db.rollback()

                app.logger.exception(
                    "Unable to save contact enquiry."
                )

                flash(
                    "We could not submit your message. Please try again.",
                    "error",
                )

                return redirect(
                    url_for("contact")
                )

            # Email failure does not undo the saved enquiry.
            notify_new_submission(
                name,
                email,
                subject,
                message,
                division[:80],
            )

            flash(
                "Your inquiry has been submitted. "
                "Thank you for contacting AWADHYA.",
                "success",
            )

            return redirect(
                url_for("contact")
            )

    return render_template("contact.html")


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.route(
    "/admin/login",
    methods=["GET", "POST"],
)
def admin_login():

    if session.get("awadhya_admin"):

        return redirect(
            url_for("admin_dashboard")
        )

    if request.method == "POST":

        username = request.form.get(
            "username",
            "",
        ).strip()

        password = request.form.get(
            "password",
            "",
        )

        if valid_admin_credentials(
            username,
            password,
        ):

            session.clear()

            session["awadhya_admin"] = True
            session["awadhya_admin_user"] = username

            session.permanent = True

            flash(
                "Signed in successfully.",
                "success",
            )

            next_url = request.args.get(
                "next",
                "",
            )

            if (
                not next_url.startswith("/")
                or next_url.startswith("//")
            ):

                next_url = url_for(
                    "admin_dashboard"
                )

            return redirect(next_url)

        flash(
            "The username or password is incorrect, "
            "or admin access is not configured.",
            "error",
        )

    return render_template(
        "admin_login.html"
    )


@app.route(
    "/admin/logout",
    methods=["POST"],
)
@admin_required
def admin_logout():

    session.clear()

    flash(
        "You have been signed out.",
        "success",
    )

    return redirect(
        url_for("admin_login")
    )


# ============================================================
# ADMIN ENQUIRY DASHBOARD
# ============================================================

@app.route("/admin")
@app.route("/admin/inquiries")
@admin_required
def admin_dashboard():

    db = get_db()

    kind = request.args.get(
        "kind",
        "all",
    )

    status = request.args.get(
        "status",
        "all",
    )

    search = request.args.get(
        "q",
        "",
    ).strip()[:100]

    clauses = []
    params = []

    if kind == "career":

        clauses.append(
            "subject LIKE %s"
        )

        params.append(
            "Career interest:%"
        )

    elif kind == "contact":

        clauses.append(
            "subject NOT LIKE %s"
        )

        params.append(
            "Career interest:%"
        )

    if status in (
        "New",
        "In progress",
        "Responded",
        "Archived",
    ):

        clauses.append(
            "status = %s"
        )

        params.append(status)

    if search:

        clauses.append("""
            (
                name ILIKE %s
                OR email ILIKE %s
                OR subject ILIKE %s
                OR message ILIKE %s
            )
        """)

        search_pattern = f"%{search}%"

        params.extend([
            search_pattern,
            search_pattern,
            search_pattern,
            search_pattern,
        ])

    where = (
        " WHERE " + " AND ".join(clauses)
        if clauses
        else ""
    )

    rows = db.execute(
        f"""
        SELECT *
        FROM inquiries
        {where}
        ORDER BY created_at DESC, id DESC
        LIMIT 250
        """,
        params,
    ).fetchall()

    counts = {

        "all": db.execute(
            "SELECT COUNT(*) AS total FROM inquiries"
        ).fetchone()["total"],

        "new": db.execute(
            """
            SELECT COUNT(*) AS total
            FROM inquiries
            WHERE status = %s
            """,
            ("New",),
        ).fetchone()["total"],

        "contact": db.execute(
            """
            SELECT COUNT(*) AS total
            FROM inquiries
            WHERE subject NOT LIKE %s
            """,
            ("Career interest:%",),
        ).fetchone()["total"],

        "career": db.execute(
            """
            SELECT COUNT(*) AS total
            FROM inquiries
            WHERE subject LIKE %s
            """,
            ("Career interest:%",),
        ).fetchone()["total"],
    }

    return render_template(
        "admin_dashboard.html",
        inquiries=rows,
        counts=counts,
        kind=kind,
        status=status,
        q=search,
    )


@app.route(
    "/admin/inquiries/<int:inquiry_id>/status",
    methods=["POST"],
)
@admin_required
def admin_update_inquiry_status(inquiry_id):

    new_status = request.form.get(
        "status",
        "",
    )

    if new_status not in (
        "New",
        "In progress",
        "Responded",
        "Archived",
    ):
        abort(400)

    db = get_db()

    cur = db.execute(
        """
        UPDATE inquiries
        SET status = %s
        WHERE id = %s
        """,
        (
            new_status,
            inquiry_id,
        ),
    )

    db.commit()

    if cur.rowcount == 0:
        abort(404)

    flash(
        "Enquiry status updated.",
        "success",
    )

    return redirect(
        url_for(
            "admin_dashboard",
            kind=request.form.get(
                "kind",
                "all",
            ),
            status=request.form.get(
                "filter_status",
                "all",
            ),
            q=request.form.get(
                "q",
                "",
            ),
        )
    )


@app.route(
    "/admin/inquiries/<int:inquiry_id>/delete",
    methods=["POST"],
)
@admin_required
def admin_delete_inquiry(inquiry_id):

    db = get_db()

    cur = db.execute(
        """
        DELETE FROM inquiries
        WHERE id = %s
        """,
        (inquiry_id,),
    )

    db.commit()

    if cur.rowcount == 0:
        abort(404)

    flash(
        "Enquiry deleted.",
        "success",
    )

    return redirect(
        url_for("admin_dashboard")
    )


@app.route("/admin/export.csv")
@admin_required
def admin_export_csv():

    rows = get_db().execute("""
        SELECT
            id,
            name,
            email,
            subject,
            message,
            division,
            status,
            created_at
        FROM inquiries
        ORDER BY created_at DESC
    """).fetchall()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "ID",
        "Name",
        "Email",
        "Subject",
        "Message",
        "Department",
        "Status",
        "Received",
    ])

    for row in rows:

        writer.writerow([
            row[key]
            for key in (
                "id",
                "name",
                "email",
                "subject",
                "message",
                "division",
                "status",
                "created_at",
            )
        ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=awadhya-enquiries.csv"
        },
    )


# ============================================================
# ADMIN CONTENT MANAGEMENT
# ============================================================

@app.route("/admin/manage/<kind>")
@admin_required
def admin_manage(kind):

    if kind not in (
        "project",
        "service",
        "department",
    ):
        abort(404)

    rows = get_db().execute("""
        SELECT *
        FROM site_content
        WHERE content_type = %s
        ORDER BY id DESC
    """, (kind,)).fetchall()

    return render_template(
        "admin_content_list.html",
        kind=kind,
        rows=rows,
        label=kind.title() + "s",
    )


@app.route(
    "/admin/manage/<kind>/new",
    methods=["GET", "POST"],
)
@app.route(
    "/admin/manage/<kind>/<slug>/edit",
    methods=["GET", "POST"],
)
@admin_required
def admin_content_edit(kind, slug=None):

    if kind not in (
        "project",
        "service",
    ):
        abort(404)

    db = get_db()

    existing = None

    if slug:

        existing = db.execute("""
            SELECT *
            FROM site_content
            WHERE content_type = %s
            AND slug = %s
        """, (
            kind,
            slug,
        )).fetchone()

    if slug and not existing:
        abort(404)

    data = (
        json.loads(existing["data"])
        if existing
        else {}
    )

    if request.method == "POST":

        payload, error = content_form_data(kind)

        if error:

            flash(
                error,
                "error",
            )

        else:

            new_slug, title, obj = payload

            if existing and new_slug != slug:

                clash = db.execute("""
                    SELECT id
                    FROM site_content
                    WHERE content_type = %s
                    AND slug = %s
                """, (
                    kind,
                    new_slug,
                )).fetchone()

                if clash:

                    flash(
                        "That URL slug is already in use.",
                        "error",
                    )

                    return render_template(
                        "admin_content_form.html",
                        kind=kind,
                        item=data,
                        editing=bool(existing),
                        content_slug=slug or "",
                        published=bool(existing["published"]),
                    )

                db.execute("""
                    UPDATE site_content
                    SET
                        slug = %s,
                        title = %s,
                        data = %s,
                        published = %s
                    WHERE id = %s
                """, (
                    new_slug,
                    title,
                    json.dumps(obj),
                    request.form.get("published") == "on",
                    existing["id"],
                ))

            elif existing:

                db.execute("""
                    UPDATE site_content
                    SET
                        title = %s,
                        data = %s,
                        published = %s
                    WHERE id = %s
                """, (
                    title,
                    json.dumps(obj),
                    request.form.get("published") == "on",
                    existing["id"],
                ))

            else:

                db.execute("""
                    INSERT INTO site_content
                    (
                        content_type,
                        slug,
                        title,
                        data,
                        published
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    kind,
                    new_slug,
                    title,
                    json.dumps(obj),
                    request.form.get("published") == "on",
                ))

            db.commit()

            flash(
                kind.title() + " saved.",
                "success",
            )

            return redirect(
                url_for(
                    "admin_manage",
                    kind=kind,
                )
            )

        data = request.form.to_dict()

    return render_template(
        "admin_content_form.html",
        kind=kind,
        item=data,
        editing=bool(existing),
        content_slug=slug or "",
        published=(
            bool(existing["published"])
            if existing
            else False
        ),
    )


@app.route(
    "/admin/manage/<kind>/<slug>/delete",
    methods=["POST"],
)
@admin_required
def admin_content_delete(kind, slug):

    if kind not in (
        "project",
        "service",
        "department",
    ):
        abort(404)

    db = get_db()

    cur = db.execute("""
        DELETE FROM site_content
        WHERE content_type = %s
        AND slug = %s
    """, (
        kind,
        slug,
    ))

    db.commit()

    if not cur.rowcount:
        abort(404)

    flash(
        kind.title() + " deleted.",
        "success",
    )

    return redirect(
        url_for(
            "admin_manage",
            kind=kind,
        )
    )


@app.route(
    "/admin/manage/<kind>/<slug>/visibility",
    methods=["POST"],
)
@admin_required
def admin_content_visibility(kind, slug):

    if kind not in (
        "project",
        "service",
        "department",
    ):
        abort(404)

    db = get_db()

    row = db.execute("""
        SELECT published
        FROM site_content
        WHERE content_type = %s
        AND slug = %s
    """, (
        kind,
        slug,
    )).fetchone()

    if not row:
        abort(404)

    db.execute("""
        UPDATE site_content
        SET published = %s
        WHERE content_type = %s
        AND slug = %s
    """, (
        not row["published"],
        kind,
        slug,
    ))

    db.commit()

    flash(
        "Publication status updated.",
        "success",
    )

    return redirect(
        url_for(
            "admin_manage",
            kind=kind,
        )
    )


# ============================================================
# ADMIN JOB MANAGEMENT
# ============================================================

@app.route("/admin/jobs")
@admin_required
def admin_jobs():

    rows = get_db().execute("""
        SELECT *
        FROM job_listings
        ORDER BY id DESC
    """).fetchall()

    return render_template(
        "admin_jobs.html",
        jobs=rows,
    )


@app.route(
    "/admin/jobs/new",
    methods=["GET", "POST"],
)
@app.route(
    "/admin/jobs/<int:job_id>/edit",
    methods=["GET", "POST"],
)
@admin_required
def admin_job_edit(job_id=None):

    db = get_db()
    job = None

    if job_id is not None:

        job = db.execute("""
            SELECT *
            FROM job_listings
            WHERE id = %s
        """, (job_id,)).fetchone()

        if not job:
            abort(404)

    if request.method == "POST":

        fields = {
            key: request.form.get(
                key,
                "",
            ).strip()
            for key in (
                "title",
                "team",
                "duration",
                "job_type",
                "location",
                "description",
                "requirements",
                "deadline",
                "status",
            )
        }

        title = fields["title"]
        team = fields["team"]
        duration = fields["duration"]
        job_type = fields["job_type"]
        location = fields["location"] or "Remote / India"
        description = fields["description"]
        requirements = fields["requirements"]
        deadline = fields["deadline"]
        status = fields["status"]

        if (
            not title
            or not team
            or not job_type
            or not description
            or status not in (
                "Draft",
                "Published",
                "Closed",
            )
        ):

            flash(
                "Complete the required fields and choose a valid status.",
                "error",
            )

        else:

            try:

                if job:

                    db.execute("""
                        UPDATE job_listings
                        SET
                            title = %s,
                            team = %s,
                            duration = %s,
                            job_type = %s,
                            location = %s,
                            description = %s,
                            requirements = %s,
                            deadline = %s,
                            status = %s
                        WHERE id = %s
                    """, (
                        title,
                        team,
                        duration,
                        job_type,
                        location,
                        description,
                        requirements,
                        deadline,
                        status,
                        job_id,
                    ))

                    success_message = (
                        "Job listing updated successfully."
                    )

                else:

                    db.execute("""
                        INSERT INTO job_listings (
                            title,
                            team,
                            duration,
                            job_type,
                            location,
                            description,
                            requirements,
                            deadline,
                            status
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s
                        )
                    """, (
                        title,
                        team,
                        duration,
                        job_type,
                        location,
                        description,
                        requirements,
                        deadline,
                        status,
                    ))

                    success_message = (
                        "Job listing created successfully."
                    )

                db.commit()

                flash(
                    success_message,
                    "success",
                )

                return redirect(
                    url_for("admin_jobs")
                )

            except Exception:

                db.rollback()

                app.logger.exception(
                    "Unable to save job listing."
                )

                flash(
                    "Unable to save the job listing. Please try again.",
                    "error",
                )

    return render_template(
        "admin_job_form.html",
        job=job,
    )


@app.route(
    "/admin/jobs/<int:job_id>/delete",
    methods=["POST"],
)
@admin_required
def admin_job_delete(job_id):

    db = get_db()

    try:

        cur = db.execute(
            """
            DELETE FROM job_listings
            WHERE id = %s
            """,
            (job_id,),
        )

        db.commit()

        if not cur.rowcount:
            abort(404)

        flash(
            "Job listing deleted successfully.",
            "success",
        )

    except Exception:

        db.rollback()

        app.logger.exception(
            "Unable to delete job listing."
        )

        flash(
            "Unable to delete the job listing.",
            "error",
        )

    return redirect(
        url_for("admin_jobs")
    )


# ============================================================
# ADMIN DEPARTMENT EDITING
# ============================================================

@app.route(
    "/admin/departments/<slug>/edit",
    methods=["GET", "POST"],
)
@admin_required
def admin_department_edit(slug):

    db = get_db()

    row = db.execute("""
        SELECT *
        FROM site_content
        WHERE content_type = 'department'
        AND slug = %s
    """, (slug,)).fetchone()

    if not row:
        abort(404)

    data = json.loads(row["data"])

    if request.method == "POST":

        data.update({

            "name": request.form.get(
                "name",
                "",
            ).strip()[:160],

            "eyebrow": request.form.get(
                "eyebrow",
                "",
            ).strip()[:100],

            "tagline": request.form.get(
                "tagline",
                "",
            ).strip()[:250],

            "summary": request.form.get(
                "summary",
                "",
            ).strip()[:2000],

            "capabilities": [
                item.strip()
                for item in request.form.get(
                    "capabilities",
                    "",
                ).splitlines()
                if item.strip()
            ][:40],

            "products": [
                {
                    "name": item.strip(),
                    "status": "In development",
                    "desc": "",
                }
                for item in request.form.get(
                    "products",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],

            "services": [
                item.strip()
                for item in request.form.get(
                    "services",
                    "",
                ).splitlines()
                if item.strip()
            ][:40],

            "ongoing": [
                item.strip()
                for item in request.form.get(
                    "ongoing",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],

            "upcoming": [
                item.strip()
                for item in request.form.get(
                    "upcoming",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],

            "completed": [
                item.strip()
                for item in request.form.get(
                    "completed",
                    "",
                ).splitlines()
                if item.strip()
            ][:30],
        })

        if (
            not data["name"]
            or not data["summary"]
        ):

            flash(
                "Department name and summary are required.",
                "error",
            )

        else:

            db.execute("""
                UPDATE site_content
                SET
                    title = %s,
                    data = %s
                WHERE content_type = 'department'
                AND slug = %s
            """, (
                data["name"],
                json.dumps(data),
                slug,
            ))

            db.commit()

            flash(
                "Department updated.",
                "success",
            )

            return redirect(
                url_for(
                    "admin_manage",
                    kind="department",
                )
            )

    return render_template(
        "admin_department_form.html",
        slug=slug,
        item=data,
    )


# ============================================================
# SITEMAP
# ============================================================

@app.route("/sitemap.xml")
def sitemap():

    pages = [
        "",
        "/about",
        "/departments",
        "/intelligence",
        "/security",
        "/interactive",
        "/custom-software",
        "/projects",
        "/services",
        "/careers",
        "/contact",
        "/policies/privacy",
        "/policies/terms",
        "/policies/trademark",
    ]

    today = datetime.date.today().isoformat()

    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]

    for page in pages:

        location = escape(
            f"https://awadhya.com{page}"
        )

        xml.append(
            "<url>"
            f"<loc>{location}</loc>"
            f"<lastmod>{today}</lastmod>"
            "</url>"
        )

    xml.append("</urlset>")

    return Response(
        "\n".join(xml),
        mimetype="application/xml",
    )


# ============================================================
# ROBOTS.TXT
# ============================================================

@app.route("/robots.txt")
def robots():

    content = """User-agent: *
Allow: /

Sitemap: https://awadhya.com/sitemap.xml
"""

    return Response(
        content,
        mimetype="text/plain",
    )


# ============================================================
# HEALTH CHECK
# ============================================================

@app.route("/health")
def health():

    try:

        db = get_db()

        db.execute(
            "SELECT 1"
        ).fetchone()

        return {
            "status": "ok",
            "service": "AWADHYA V5",
            "database": "connected",
        }

    except Exception:

        app.logger.exception(
            "Health check database failure."
        )

        return {
            "status": "error",
            "service": "AWADHYA V5",
            "database": "disconnected",
        }, 503


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.errorhandler(413)
def too_large(error):

    flash(
        "Your submission is too large.",
        "error",
    )

    return redirect(
        url_for("contact")
    )


# ============================================================
# LOCAL DEVELOPMENT
# ============================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(
            os.environ.get("PORT", 10000)
        ),
        debug=False,
    )
