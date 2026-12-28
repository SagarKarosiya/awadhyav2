# AWADHYA V5

AWADHYA's Flask website upgraded from the supplied V4 codebase.

## Included
- Refreshed white, off-white, sky-blue, blue and grey visual system.
- Responsive corporate navigation and multi-column footer.
- Four departments: Intelligence, Security, Interactive and Custom Software.
- Expanded service directory covering AI/ML, data analytics, web and Windows application development, SEO, Cloud & DevOps, AI agents, chatbots, AI automation, Generative AI and RAG.
- Careers page with separate current and upcoming opportunity sections.
- Career expression-of-interest form stored in the existing SQLite `inquiries` table.
- Privacy Policy, Website Terms of Use and Trademark & Intellectual Property pages.
- Existing contact, projects, SQLite database structure, Flask-WTF CSRF protection and Render/Gunicorn deployment approach retained.

## Run locally
```bash
pip install -r requirements.txt
python app.py
```

Set a strong `SECRET_KEY` in production. The app uses `DATABASE_PATH` when configured, otherwise `instance/awadhya.db`.

## Careers status
No current vacancies are represented as open. The listed future role categories are explicitly marked as upcoming and not open. The expression-of-interest form is not an application to an active vacancy.

## Legal content
The policy pages are starter website disclosures and should be reviewed for AWADHYA's actual operational practices and applicable legal requirements before being treated as final legal advice.


## Private admin panel
- Admin URL: `/admin` (not linked in the public navigation).
- Features: secure sign-in, enquiry and career-interest inbox, search/filter, status tracking, email reply shortcut, CSV export and deletion.
- Existing enquiry rows are preserved. On startup, the app adds a `status` column if it is missing. Career interests are stored in the same `inquiries` table with subject prefix `Career interest:`.

### Configure admin credentials
Set these environment variables in Render **before deploying**:
- `SECRET_KEY`: a long, random secret used by Flask sessions and CSRF.
- `ADMIN_USERNAME`: your chosen admin username.
- `ADMIN_PASSWORD_HASH`: a Werkzeug password hash (do not store a plain-text password in source code). Generate one locally with:
  ```bash
  python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('YOUR-STRONG-UNIQUE-PASSWORD'))"
  ```
  Copy the resulting hash into Render as `ADMIN_PASSWORD_HASH`. Use a unique password and do not share the hash.

If `ADMIN_USERNAME` or `ADMIN_PASSWORD_HASH` is missing, admin sign-in is disabled. Do not deploy with the development `SECRET_KEY` fallback. Use HTTPS and a persistent disk/database for production enquiry retention.


## Admin content management (extended)

The admin workspace now includes:
- Enquiry inbox and CSV export (existing feature)
- Job listing create/edit/delete with Draft, Published and Closed states
- Project create/edit/delete and publish/unpublish
- Service create/edit/delete and publish/unpublish
- Department content editing
- Public Projects, Services, Departments and Careers pages read published records from SQLite

### Render environment variables
Configure these in the Render service Environment page:
- `SECRET_KEY`: long random secret
- `ADMIN_USERNAME`: chosen admin username
- `ADMIN_PASSWORD_HASH`: Werkzeug password hash generated locally

Generate a password hash from the activated virtual environment:
```powershell
python -c "from werkzeug.security import generate_password_hash; from getpass import getpass; print(generate_password_hash(getpass('New admin password: ')))"
```

The existing SQLite database is migrated additively: existing enquiry records are retained. For Render production, attach a persistent disk and set `DATABASE_PATH` to a path on that disk (for example `/var/data/awadhya.db`), otherwise an ephemeral filesystem can lose database changes on redeploy/restart. Back up the existing database before deploying.

## Email notifications (Resend HTTPS API — recommended for Render Free)

Contact-form enquiries and career applications are saved to SQLite first, then the app attempts to send an admin notification to `ADMIN_EMAIL` (defaults to `awadhya.official@gmail.com`) and an acknowledgement to the submitter.

**Important:** Render Free web services block outbound SMTP ports 25, 465 and 587. Gmail SMTP/App Password will therefore time out from a Render Free web service. This build supports the Resend REST API over HTTPS (port 443), which works with Render Free.

1. Create a free account at https://resend.com/.
2. Add and verify `awadhya.com` in Resend. Add the DNS records Resend provides at your domain DNS provider (GoDaddy). Do not change existing MX records unless you intend to move email receiving.
3. Create a restricted **Sending access** API key for the verified domain.
4. Configure these Render environment variables:

| Variable | Value |
|---|---|
| `RESEND_API_KEY` | Your Resend sending API key |
| `MAIL_DEFAULT_SENDER` | `AWADHYA <notifications@awadhya.com>` |
| `ADMIN_EMAIL` | `awadhya.official@gmail.com` |

The sender address must use the verified domain. Keep the API key private and store it only in Render Environment Variables. Resend's free plan currently lists 3,000 emails/month and 100/day; check its current pricing and limits before relying on it.

For local testing or paid hosting, SMTP remains as a fallback when `RESEND_API_KEY` is not set. Email failures do not prevent an enquiry/application from being stored; detailed errors are written to the Render application logs. A successful API response means the provider accepted the email, not necessarily that it reached the inbox; check Resend email logs for delivery/bounce status.

