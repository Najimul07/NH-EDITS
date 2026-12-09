NH EDITS — WEBSITE + VERCEL INTEREST FORM
========================================

FILES
- index.html: existing NH EDITS website and robust interest-form response handling.
- api/contact.js: Vercel serverless POST endpoint for /api/contact.
- supabase/schema.sql: database table setup for enquiry storage.
- app.py: optional Flask backend for local development / non-Vercel hosting.
- requirements.txt: Flask and Waitress dependencies for the optional Python backend.

VERCEL DEPLOYMENT
1. Keep the project root as the Vercel project's Root Directory.
2. Commit and deploy the root index.html and the api/contact.js file. Vercel automatically maps
   api/contact.js to https://YOUR-DOMAIN/api/contact.
3. Create a Supabase project.
4. In Supabase Dashboard > SQL Editor, run the SQL in supabase/schema.sql.
5. In Supabase Project Settings > API, copy the Project URL and service_role key.
6. In Vercel > Project > Settings > Environment Variables, add:
   - SUPABASE_URL = your Supabase Project URL
   - SUPABASE_SERVICE_ROLE_KEY = your Supabase service_role key
   Add them to Production (and Preview if you test previews), then redeploy.
7. Never put the service_role key in index.html, client-side JavaScript, Git, or a public file.

FORM BEHAVIOUR
- The browser reads the response as text and parses JSON safely, so an HTML 404/error page will no
  longer produce the confusing "Unexpected token '<'" message.
- The Vercel API validates fields and stores enquiries in Supabase.
- If the Supabase environment variables/table are not configured, the form returns a clear error
  rather than pretending that the enquiry was saved.
- A best-effort per-instance rate limit is included. Use Vercel Firewall / edge protection for
  stronger persistent rate limiting.

LOCAL DEVELOPMENT
The existing Flask backend can still be run locally:
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  python app.py
Then open http://127.0.0.1:5000. The Flask backend stores enquiries in data/enquiries.csv.
For local testing of the Vercel function itself, use `vercel dev` after installing the Vercel CLI.

SECURITY NOTES
- Do not expose Flask's development server publicly.
- Do not commit database keys or secrets.
- Keep Supabase Row Level Security enabled and do not add public policies for the enquiries table.
- No automatic email/SMS/WhatsApp notification is configured; submissions are saved to Supabase.
- No website can be guaranteed 100% unhackable. Keep dependencies and accounts secure and enable
  MFA on GitHub, Vercel and Supabase.
