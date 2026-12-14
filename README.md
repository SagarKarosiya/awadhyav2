# AWADHYA Website

Flask website for AWADHYA, an independent technology and creative studio.

## Current structure

- `app.py` — Flask routes and contact inquiry handling
- `templates/` — shared layout and individual website pages
- `static/css/style.css` — site styling and responsive layouts
- `static/js/main.js` — mobile navigation and footer year
- `instance/` — local SQLite database location (created when the app runs)

## Pages

- `/` — Home
- `/about` — About AWADHYA
- `/departments` — Department overview
- `/departments/intelligence` — AWADHYA Intelligence
- `/departments/security` — AWADHYA Security
- `/departments/interactive` — AWADHYA Interactive
- `/projects` — Project overview
- `/services` — Services
- `/contact` — Contact form
- `/health` — Health check

## Run locally

```bash
python -m venv .venv
```

Activate the environment, then install dependencies:

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:10000`.

## Deployment notes

The production environment must define a strong, unique `SECRET_KEY`. Do not use the development fallback in a public deployment. Configure `DATABASE_PATH` to a persistent location if SQLite is used on the hosting provider, and ensure that location is backed by persistent storage. The contact form stores inquiries in SQLite; it does not currently send email notifications or provide an admin dashboard.

## V2.1 homepage refinement

This update refines the homepage hero, information hierarchy, department previews, project cards and collaboration section. It retains the existing Flask routes, shared base template, contact form flow and visual identity. No database schema changes are included.

The ZIP distribution intentionally does not include `instance/awadhya.db`. Preserve and back up your existing production database separately before replacing application files.
### https://awadhyav2.onrender.com/
