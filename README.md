# AWADHYA™ V4

A Flask-based parent website for AWADHYA™ and its three independent divisions:

- **AWADHYA Intelligence** — AI, machine learning, data science and intelligent automation.
- **AWADHYA Security** — cybersecurity, digital protection and intelligent monitoring concepts.
- **AWADHYA Interactive** — game development, 3D and immersive interactive experiences.

The site intentionally distinguishes **AWADHYA-owned products** from **services offered to clients**. Each division has its own About, Products, Client Services, Ongoing, Upcoming and Completed project sections.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Set a strong SECRET_KEY before any public deployment
python app.py
```

Open `http://127.0.0.1:10000`.

## Deployment (Render)

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Set environment variable `SECRET_KEY` to a long random secret.
- Optional: set `DATABASE_PATH` to a persistent-disk path. SQLite data stored on an ephemeral filesystem may be lost on redeploy.
- Keep the existing custom domain configuration; deploy this version to the existing Render service only after testing it in a separate branch or staging service.

## Replace the logo

There is exactly one shared logo reference in the site header and footer:

`static/images/logo.png`

Add your final transparent PNG at that exact path and filename. The text wordmark is shown automatically if the file is absent. All pages use the same asset; no template edits are needed when replacing it.

## Routes

- `/` — AWADHYA™ home
- `/about` — company overview
- `/departments` — division directory
- `/intelligence` — AWADHYA Intelligence sub-application
- `/security` — AWADHYA Security sub-application
- `/interactive` — AWADHYA Interactive sub-application
- `/projects` — selected AWADHYA-owned projects
- `/services` — client services overview
- `/contact` — enquiry form (CSRF-protected, SQLite storage)
- `/health` — deployment health check

Legacy `/departments/<division>` URLs redirect to the new division URLs.

## Editing division content

Division content is centralized in the `DIVISIONS` dictionary near the top of `app.py`. Update the `products`, `services`, `ongoing`, `upcoming`, and `completed` lists there. The included project entries are explicitly marked as development/concept/portfolio status; replace them as the actual project status changes.

## Important operational notes

- The contact form currently stores enquiries in SQLite; it does not send email notifications or include an admin dashboard.
- Configure a persistent disk and `DATABASE_PATH` in Render before relying on SQLite for production enquiries.
- A copy of the V2 SQLite database is retained in `instance/awadhya.db` from the supplied project archive. Back it up before deploying or migrating.
- Review all public project descriptions and status labels before launch.


## V4 additions
- Every project card opens a dedicated project profile at `/projects/<project-id>` with title, description, department, status, overview and highlights.
- Client services have a directory and individual detail pages at `/services/<service-id>`.
- Project statuses use Ongoing, Developed or Released terminology; only verified project facts should be changed in `PROJECTS` inside `app.py`.
- Replace the brand mark at `static/images/logo.png` to update the shared header logo. The Google Drive logo asset could not be imported in this build; add the supplied PNG at that path when available.
