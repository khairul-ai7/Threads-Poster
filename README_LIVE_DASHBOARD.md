# Threads AI Live Dashboard

This dashboard streams sanitized worker log lines from GitHub Actions to Supabase Realtime.

## 1. Create Supabase backend
1. Create a Supabase project.
2. Open SQL Editor and run `dashboard/supabase.sql`.
3. Copy the Project URL and the **service_role** key from Project Settings → API.
4. In GitHub repository Settings → Secrets and variables → Actions, add:
   - `SUPABASE_URL` = Supabase Project URL
   - `SUPABASE_SERVICE_ROLE_KEY` = service_role key (secret; never put this in the browser)

## 2. Host the dashboard
Publish the `dashboard/` directory as a static site (Netlify, Cloudflare Pages, or GitHub Pages). Open `dashboard/index.html`, enter the Supabase Project URL and the anon/publishable key, then press Connect.

The anon/publishable key is intended for browser use. Do not paste the service_role key into the dashboard.

## 3. Enable the live workflow
The updated GitHub Actions workflows call `live_runner.py` around the Python workers. If the two GitHub secrets are absent, the workers still run normally but live events will not be delivered.

## What is and is not live
- Each worker stdout line is forwarded as it is produced, then appears through Supabase Realtime.
- GitHub Actions remains the compute runner; the dashboard does not keep the Python process alive.
- The dashboard shows operational logs, not Gemini private chain-of-thought.
- Log lines are truncated and common API-key/token patterns are redacted. Do not print secrets or personal data from worker code.
- This feature does not add ON/OFF controls or change posting permissions.
