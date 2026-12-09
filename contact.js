// Vercel serverless function for the NH EDITS interest form.
// Store submissions in Supabase. Keep SUPABASE_SERVICE_ROLE_KEY in Vercel env vars only.
const ALLOWED_INTERESTS = new Set([
  'Video editing', 'Reels / Shorts', '3D animation / VFX',
  'Social media content', 'Brand promotion', 'Collaboration',
  'Website / creative project', 'Other'
]);

const recentByIp = new Map();
const WINDOW_MS = 15 * 60 * 1000;
const MAX_REQUESTS = 5;

function reply(res, status, body) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.end(JSON.stringify(body));
}

function cleanString(value, max) {
  return typeof value === 'string' ? value.trim().slice(0, max) : '';
}

module.exports = async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return reply(res, 405, { ok: false, error: 'Method not allowed.' });
  }

  if (!(req.headers['content-type'] || '').toLowerCase().includes('application/json')) {
    return reply(res, 415, { ok: false, error: 'Please submit the form as JSON.' });
  }

  const origin = req.headers.origin;
  const host = req.headers['x-forwarded-host'] || req.headers.host;
  if (origin && host) {
    try {
      if (new URL(origin).host.toLowerCase() !== String(host).toLowerCase()) {
        return reply(res, 403, { ok: false, error: 'Request origin not allowed.' });
      }
    } catch (_) {
      return reply(res, 403, { ok: false, error: 'Invalid request origin.' });
    }
  }

  let body = req.body;
  if (typeof body === 'string') {
    try { body = JSON.parse(body); }
    catch (_) { return reply(res, 400, { ok: false, error: 'Invalid JSON request.' }); }
  }
  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    return reply(res, 400, { ok: false, error: 'Invalid request.' });
  }

  // Honeypot: return a generic success to bots without storing anything.
  if (cleanString(body.website, 200)) return reply(res, 200, { ok: true });

  const name = cleanString(body.name, 100);
  const email = cleanString(body.email, 254);
  const phone = cleanString(body.phone, 25);
  const country = cleanString(body.country, 80);
  const message = cleanString(body.message, 2000);
  const interests = body.interests;

  if (!name || /[\x00-\x1f]/.test(name)) {
    return reply(res, 400, { ok: false, error: 'Enter a valid name (maximum 100 characters).' });
  }
  if (!/^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$/.test(email)) {
    return reply(res, 400, { ok: false, error: 'Enter a valid email address.' });
  }
  if (!/^[+0-9() .-]{7,25}$/.test(phone)) {
    return reply(res, 400, { ok: false, error: 'Enter a valid phone / WhatsApp number.' });
  }
  if (!Array.isArray(interests) || interests.length < 1 || interests.length > 8 ||
      interests.some(item => typeof item !== 'string' || !ALLOWED_INTERESTS.has(item))) {
    return reply(res, 400, { ok: false, error: 'Select valid interests (1–8 options).' });
  }

  // Best-effort per-instance rate limit. Use Vercel Firewall for durable edge rate limiting.
  const forwarded = req.headers['x-forwarded-for'];
  const ip = (typeof forwarded === 'string' ? forwarded.split(',')[0].trim() : '') || 'unknown';
  const now = Date.now();
  const recent = (recentByIp.get(ip) || []).filter(ts => now - ts < WINDOW_MS);
  if (recent.length >= MAX_REQUESTS) {
    return reply(res, 429, { ok: false, error: 'Too many requests. Please try again later.' });
  }
  recent.push(now);
  recentByIp.set(ip, recent);

  const supabaseUrl = process.env.SUPABASE_URL;
  const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!supabaseUrl || !serviceKey) {
    return reply(res, 503, {
      ok: false,
      error: 'The enquiry form is not connected to its secure database yet. Please contact us by email.'
    });
  }

  try {
    const endpoint = `${supabaseUrl.replace(/\/$/, '')}/rest/v1/enquiries`;
    const dbResponse = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'apikey': serviceKey,
        'Authorization': `Bearer ${serviceKey}`,
        'Prefer': 'return=minimal'
      },
      body: JSON.stringify({ name, email, phone, country, interests, message })
    });
    if (!dbResponse.ok) {
      // Do not expose database response details or secrets to visitors.
      console.error('Supabase enquiry insert failed with status:', dbResponse.status);
      return reply(res, 503, { ok: false, error: 'We could not save your enquiry right now. Please try again later.' });
    }
    return reply(res, 200, { ok: true, message: 'Enquiry received.' });
  } catch (error) {
    console.error('Enquiry service error:', error && error.message ? error.message : 'unknown');
    return reply(res, 503, { ok: false, error: 'The enquiry service is temporarily unavailable. Please try again later.' });
  }
};
