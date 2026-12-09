NH EDITS — SECURITY-HARDENED WEBSITE
===================================

FILES
- index.html: existing responsive website, animated 3D NH EDITS branding and all 13 video cards.
- app.py: Flask contact backend with private-file blocking, strict input validation, origin checks,
  request-size limits, in-memory rate limiting, CSV formula-injection protection and security headers.
- requirements.txt: Flask and Waitress production WSGI server.
- .gitignore: excludes private data, virtual environments and secrets from Git.

RUN LOCALLY (macOS / Windows / Linux)
1. Install Python 3.10+.
2. Open Terminal in this folder.
3. Create a virtual environment: python3 -m venv .venv
4. Activate it: macOS/Linux: source .venv/bin/activate | Windows: .venv\Scripts\activate
5. Install dependencies: pip install -r requirements.txt
6. Start locally: python app.py
7. Visit http://127.0.0.1:5000

PUBLIC DEPLOYMENT
- Do NOT expose `python app.py` / Flask's development server to the public internet.
- Use a supported host/VPS, Waitress or another production WSGI server, and a reverse proxy.
- Example production process command (behind your HTTPS reverse proxy): `waitress-serve --host=127.0.0.1 --port=8000 app:app`
- Enable HTTPS and redirect all HTTP traffic to HTTPS.
- Configure your host firewall so only HTTPS (and required admin access) is public.
- Set secure backups and restrict server/CSV access to the site owner. The CSV is private and is
  not served by the website routes.
- Keep Python, Flask, the OS and hosting packages patched.
- Use a strong unique password and MFA on the hosting, domain, email and deployment accounts.
- Never put API keys, passwords or database credentials in HTML/JavaScript or Git.
- Add a proper privacy notice and retention policy before collecting visitor details.
- For multiple server workers/instances, replace the in-memory rate limiter and CSV storage with
  shared Redis-backed rate limiting and a managed database with restricted credentials.
- Configure trusted proxy handling only for your actual proxy; do not trust arbitrary forwarded
  headers. Review CSP if you add new third-party scripts, embeds or services.

SECURITY LIMITS
No website can be guaranteed 100% unhackable. This version reduces common risks but does not
replace professional penetration testing, secure hosting, backups, monitoring, patching or account
security. Rate limiting is per process/IP and may reset when the server restarts.

CONTACT FORM
The form sends to POST /api/contact. Enquiries are stored in data/enquiries.csv with restrictive
file permissions on supported systems. No automatic email/SMS/WhatsApp is sent.
