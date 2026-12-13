# CineBook 2.0 — Cloud Deployment Guide

This guide evaluates hosting options and documents exact step-by-step instructions to deploy **CineBook 2.0** (Flask + MySQL 8 + static assets) safely without exposing credentials or damaging local data.

> **Important Scope Notes:**
> - Checkout runs as **Simulated Demo Checkout** (no live payment charges).
> - Free hosting tiers **do not** include persistent managed MySQL 8 AND persistent disk uploads together. Always verify storage/persistence limits before deploying.

---

## 1. Hosting Evaluation & Recommendation

| Platform Stack | Flask Backend | Managed MySQL 8 | Persistent Upload Storage | Free Tier & Limitations | Est. Monthly Cost |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Railway (Recommended)** | Docker or Python Buildpack (`Procfile`) | Native **MySQL 8** service in private network | Persistent Volume (`/app/static/uploads`, up to 5 GB on Hobby) | No permanent free MySQL; Hobby plan includes `$5/mo` base credit, metered usage. | **`~$6–$10 / mo`** (`$5` base + light usage) |
| **Render + External MySQL** | Free Web Service (`$0`, sleeps after 15m idle) or Starter (`$7/mo`) | **No native MySQL add-on** on Render (Free DB is 30-day expiring Postgres only); pair with external **TiDB Cloud Starter** (`$0`, 5 GiB, MySQL-compatible) or paid Render Private Docker MySQL (`$7/mo+`) | **None on Free tier** (ephemeral filesystem wipes uploaded posters on redeploy); Disk starts at `$0.25/GB/mo` on paid services | Cold starts (`~50s` after 15m idle) and ephemeral uploads on Free tier; TiDB Cloud Starter omits triggers/stored procs (not needed by CineBook). | **`$0`** (Free Web + TiDB Starter w/ cold starts & URL posters) or **`~$14+ / mo`** (Always-on Starter + private DB + disk) |
| **Aiven + PaaS** | Render / Fly / Railway | Paid MySQL Developer tier (`~$5/mo`, 8 GB storage) | Depends on web host | Free MySQL tier was discontinued in late 2026 (free tier is PostgreSQL only). | **`~$5/mo` DB + Web host** |

### Why **Railway (Web + Native MySQL 8 + Volume)** Is Recommended
1. **True MySQL 8 InnoDB Semantics:** CineBook relies on `SELECT ... FOR UPDATE`, composite primary key `seat_allocations`, and InnoDB foreign keys. Railway provisions native MySQL 8 in a private network with automatic `MYSQL_URL` injection.
2. **Zero Cold Starts:** Demo showcases stay snappy without Render free tier's 15-minute idle spin-down.
3. **Persistent Storage Option:** Supports mounting a Volume to `/app/static/uploads` so admin-uploaded posters survive deployments.
4. **Simple Deployment:** Deploys directly from GitHub via `Dockerfile` or `Procfile`, reading `$PORT` dynamically.

*(Zero-cost academic alternative: **Render Free Web Service** + **TiDB Cloud Starter** `$0`, using external Poster URLs instead of local file uploads and setting `DB_SSL_VERIFY=1` / `DB_SSL_CA`.)*

---

## 2. Pre-Deployment Preparation (Local Git Hygiene)

Verify secrets and local artifacts remain untracked before pushing to GitHub:

```bash
# Confirm .gitignore excludes .env, _backups/, static/uploads/, __pycache__/
cat .gitignore

# Double check no .env or real passwords are tracked if using Git
git status
```

Never commit `.env`. Generate a fresh production `SECRET_KEY` (at least 32 characters):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## 3. Cloud Deployment Option A — Railway (Recommended)

### Step 1: Create Project & Provision MySQL 8
1. Push your CineBook repository (without `.env` or `_backups/`) to a private or clean GitHub repository.
2. Create a new Railway project → **Add Service → Database → MySQL**.
3. Wait for the MySQL service to report healthy and inspect its connection variables (`MYSQL_URL`).

### Step 2: Deploy Flask Service & Link Volume
1. In the same Railway project → **Add Service → GitHub Repo** (Railway builds automatically using [Dockerfile](Dockerfile) or [Procfile](Procfile)).
2. Under the web service's **Variables**, set:
   ```env
   APP_ENV=production
   FLASK_DEBUG=0
   SESSION_COOKIE_SECURE=1
   TRUST_PROXY=1
   SHOW_DEMO_HINTS=0
   SECRET_KEY=<generated-48-char-secret>
   DATABASE_URL=${{MySQL.MYSQL_URL}}
   DB_POOL_SIZE=12
   GUNICORN_WORKERS=2
   GUNICORN_THREADS=4
   SEED_DEMO_DATA=1
   ```
   *(After the first deploy seeds demo data cleanly, set `SEED_DEMO_DATA=0` for subsequent deploys so seeded counts stay untouched.)*
3. Under **Settings → Volumes**, attach a Volume mounted at **`/app/static/uploads`** so uploaded movie posters persist across deploys.
4. Under **Settings → Networking**, generate a public HTTPS domain (`*.up.railway.app`) and set **`APP_BASE_URL=https://<your-domain>.up.railway.app`** in Variables.
5. Set Healthcheck Path to **`/health`**.

---

## 4. Cloud Deployment Option B — Zero-Cost Demo (Render Free + TiDB Cloud Starter)

### Step 1: Provision Managed Cloud MySQL (TiDB Cloud Starter — `$0`)
1. Sign up for TiDB Cloud (no credit card required), create a **Starter** cluster, and create database `movie_booking`.
2. Download the CA certificate (if required by your region) or copy the connection host, port (`4000`), user, and generated password.

### Step 2: Deploy Render Free Web Service
1. On Render → **New + → Web Service** → connect your GitHub repo.
2. Runtime: **Docker** (uses [Dockerfile](Dockerfile)) or **Python 3** with Build Command `pip install -r requirements.txt` and Start Command `python3 init_db.py && gunicorn --workers 2 --worker-class gthread --threads 4 --bind 0.0.0.0:$PORT app:app`.
3. Add Environment Variables:
   ```env
   APP_ENV=production
   FLASK_DEBUG=0
   SESSION_COOKIE_SECURE=1
   TRUST_PROXY=1
   SHOW_DEMO_HINTS=0
   SECRET_KEY=<generated-48-char-secret>
   DB_HOST=<tidb-host>
   DB_PORT=4000
   DB_NAME=movie_booking
   DB_USER=<tidb-user>
   DB_PASSWORD=<tidb-password>
   DB_SSL_VERIFY=1
   SEED_DEMO_DATA=1
   ```
4. Set Health Check Path to **`/health`**.
5. **Caveat on Free Tier:** Use **Poster URL** (not local file upload) in `/admin/movies` because Render Free disk storage is ephemeral across restarts/deploys.

---

## 5. Production Database Initialization, Backup & Restore

- **Initial Schema & Safe Demo Bootstrap:**  
  `init_db.py` runs automatically on container start via [docker-entrypoint.sh](docker-entrypoint.sh) / [Procfile](Procfile):
  - Executes `schema.sql` using `CREATE TABLE IF NOT EXISTS` and `WHERE NOT EXISTS` only when core tables are absent — **never overwriting or deleting existing rows**.
  - When `SEED_DEMO_DATA=1` and tables are empty, populates sample movies, theatres, seats, shows, and default admin/demo user accounts.
  - **First Action After Production Launch:** Log into `/admin/settings` and rotate the default `admin@cinebook.in` password (or disable/delete demo users if launching beyond academic showcase).

- **Cloud Database Backup & Restore:**
  ```bash
  # Backup from managed cloud MySQL host (never expose password in shell history; use prompt `-p`)
  mysqldump -h <CLOUD_DB_HOST> -P <PORT> -u <USER> -p --single-transaction --set-gtid-purged=OFF <DB_NAME> > cinebook_cloud_backup_$(date +%F).sql

  # Restore cleanly
  mysql -h <CLOUD_DB_HOST> -P <PORT> -u <USER> -p <DB_NAME> < cinebook_cloud_backup_YYYY-MM-DD.sql
  ```

---

## 6. Post-Deploy Smoke Verification
1. `curl -fsS https://<your-domain>/health` → expects `{"status":"ok","database":"connected","env":"production"}`.
2. Browse `/`, `/movie/1`, `/show/<id>/seats` on desktop and mobile (`390px`) confirming `https://` assets load without mixed-content errors.
3. Register a new account, sign in, confirm cookies carry `HttpOnly; Secure; SameSite=Lax`, book a seat (`Simulated Demo Checkout`), verify M-Ticket QR + `/notifications`, and cancel to confirm seat release.
4. Sign into `/admin/`, verify Overview KPIs, Charts, Movies/Shows, and CSV export.
