# AWADHYA Official Website — Version 1.0

A responsive Flask website foundation for AWADHYA, with a custom homepage, department profiles, project showcase, services section and a contact form backed by SQLite.

## Requirements
- Python 3.10+
- pip

## Run locally (Windows PowerShell)

```powershell
cd awadhya_official_website
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FLASK_DEBUG="1"
python app.py
```

Open http://127.0.0.1:5000

If PowerShell blocks activation, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## Run locally (macOS/Linux)

```bash
cd awadhya_official_website
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
FLASK_DEBUG=1 python app.py
```

## What is included
- Responsive single-page company website
- AWADHYA Intelligence, Security and Interactive departments
- About, projects, services and contact sections
- Contact form with server-side validation, CSRF protection and basic honeypot
- SQLite inquiry storage in `instance/awadhya.db`
- Basic security headers and `/health` endpoint
- Render-ready `Procfile`

## Before deployment
1. Set a strong, unique `SECRET_KEY` environment variable.
2. Set `FLASK_ENV=production`.
3. Configure persistent storage for SQLite, or migrate to managed PostgreSQL before scaling.
4. Connect a custom domain when ready.
5. Replace the sample project descriptions and confirm all public company/legal details before publishing.

## Important notes
- The default secret key is for local development only. Never deploy with it.
- SQLite is suitable for this initial single-instance prototype. For production workloads and multiple instances, use managed PostgreSQL and a persistent database connection strategy.
- Contact form submissions are saved locally in SQLite; no email notification is configured yet.
- This starter does not yet include an admin dashboard, authentication for staff, analytics, or a blog CMS. Those can be added in the next phase.
