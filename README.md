# Visita

Django visitor management for a boarding house or apartment. A visitor requests a visit, an administrator verifies their ID, the resident approves the request, and a guard scans the visitor’s QR pass at arrival and departure.

- [Final SRS/SDD (PDF)](docs/Visita-Domingo-EarlFrancis-G6-SRS.pdf) · [Editable Word version](docs/Visita-Domingo-EarlFrancis-G6-SRS.docx)
- [GitHub repository](https://github.com/koi-frog143/Visita-Domingo-EarlFrancis-G6)

## Deployment link

[Open Visita on Render](https://visita-domingo-earlfrancis-g6.onrender.com/)

## Deployment from main

1. Create a **dedicated Supabase PostgreSQL project for fictional grading data**. In **Connect**, select the session pooler and copy its exact host, username, database name and port (normally `postgres` and `5432`). Use the database password. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. In Render, create a Blueprint from this GitHub repository, choose branch `main`, and use the committed `render.yaml`. It defines a free Python web service and generates the Django secret. Enter `DB_HOST`, `DB_USER`, and `DB_PASSWORD` as environment variables in Render. Set `VISITA_GRADING_DEMO=true` only on the dedicated grading installation. If the pooler specifies a different database name or port, update `DB_NAME` or `DB_PORT` to match. [Render Blueprint reference](https://render.com/docs/blueprint-spec)
3. Apply the Blueprint. The build installs requirements, runs `collectstatic --noinput`, applies migrations, and runs `seed_grading` when enabled. Gunicorn starts `config.wsgi:application` on Render’s port. Django uses the assigned Render hostname for allowed hosts and the trusted HTTPS origin, disables debug, and requires secure cookies and database SSL. WhiteNoise serves the collected scanner, images, fonts and CSS.
4. Check the build and start logs, then open Render’s assigned HTTPS address signed out. Verify the four logins, the walkthrough below, a nested page’s assets, and the custom 404 at `/missing-page/`. Test the camera on a phone over HTTPS and the image picker on desktop. Open the repository signed out and confirm the PDF opens on `main`.
The grading service was deployed from `main` using this Blueprint and the Supabase session pooler. After the database credentials were updated in Render, the build succeeded and all four grading accounts opened their role dashboards over HTTPS. Keep the app and database available through grading. Free Render services can take about a minute to wake after inactivity. [Free service behavior](https://render.com/docs/free)

## Grading accounts

These public test credentials are created by `seed_grading`. Use fictional identities and sample images on this installation. The grading Administrator can review IDs in the application and has no Django staff or superuser access.

| Role | Email | Test password |
| --- | --- | --- |
| Visitor | `grade.visitor@visita.example` | `Visita-Visitor-Demo!` |
| Resident | `grade.resident@visita.example` | `Visita-Resident-Demo!` |
| Administrator | `grade.admin@visita.example` | `Visita-Admin-Demo!` |
| Security Guard | `grade.guard@visita.example` | `Visita-Guard-Demo!` |

### Walk through a visit

1. Sign in as Visitor. The seed provides a verified fictional ID. To demonstrate review, upload a sample PNG/JPG, open **ID review** as Administrator in a separate browser session, and verify it. To see approval blocked until verification, register a fresh Visitor account.
2. As Visitor, create a request for **Demo Resident**, unit **G6-201**. For an immediate walkthrough, choose an arrival a few minutes ahead and a departure at least an hour later. As Resident, open the pending request and approve it **before arrival**.
3. As Visitor, open **Your QR passes**, select the approved visit, and display or save the QR image. For a ready-to-scan example, use **Grading: scan at the gate** while its window is open.
4. As Guard, select **Check in**, start the phone camera and point it at the visitor’s pass. On a desktop, choose the saved image instead. Review the visitor, host, window and state, then confirm. At departure, choose **Check out**, scan the same pass, and confirm. Open the visit as Visitor or Resident to see both times and the recording guard.
5. Completed passes retain their history. For a fresh pass, repeat steps 1–3 with a new request. A grading deployment build also replenishes missing actionable samples. Active-visitor monitoring and aggregate activity reports are future work.

## Verification

On the hosted HTTPS site, four separate private Chrome sessions opened their respective role dashboards. A visitor created a new visit, the addressed resident approved it, and a guard confirmed check-in and check-out using the downloaded pass image. Reopening the visit showed both gate events. The scanner loaded its static assets and an invalid URL returned the branded HTTP 404.

The release passed 94 Django tests on an isolated PostgreSQL 18 instance with Supabase-style API roles. A headless Chrome walkthrough exercised all four roles, ID review, approval, QR download, check-in with a simulated camera, check-out from an image, and the custom 404.

## Fresh clone setup

Install Python 3.12+ and PostgreSQL, or use your Supabase development project. In Git Bash:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

On Linux/macOS activate with `source .venv/bin/activate`. Put the generated secret in `.env` for a new installation; preserve an existing configured secret.

In Supabase's Connect dialog select **Session pooler**, then copy its exact host and username into `.env`. Use your database password, not an API key:

```dotenv
SECRET_KEY='YOUR_GENERATED_SECRET'
VISITA_DEBUG=False
DB_NAME=postgres
DB_USER=postgres.YOUR_PROJECT_REFERENCE
DB_PASSWORD='YOUR_DATABASE_PASSWORD'
DB_HOST=YOUR_SESSION_POOLER_HOST
DB_PORT=5432
DB_SSLMODE=require
DB_TEST_NAME=test_visita_phase1
```

For local PostgreSQL, use a dedicated Visita database/user, `DB_HOST=127.0.0.1`, the correct port, and `DB_SSLMODE=prefer`. Never use the application database as `DB_TEST_NAME`. With your virtual environment active:

```bash
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8001
```

## Run the test suite

Activate the virtual environment and use a development PostgreSQL account with database creation permission. Set `DB_TEST_NAME` to a separate disposable database name. Django creates it, runs the account, dashboard, and visits suites, then removes it. With a Supabase session pooler, teardown also closes retained connections to that test database.

```bash
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
```

## Private upload storage and current limits

For a PD2 upgrade, pause uploads and run `python manage.py migrate` on the host with the original `media/private/` directory. Migration 0004 copies the referenced files into the protected PostgreSQL table `visits_privateidfile`. If an original is missing, restore the file from backup and retry. The migration preserves the originals. After migration, another host using the same database can download existing IDs through the administrator-only endpoint. Include the private table in protected database backups. Each upload is capped at 5 MB.
