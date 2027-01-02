// طبقة أمان حوالين العامل (middleware) — ملف مستقل بدل تعديل src/index.js.
// بضيف هيدرز الأمان على كل رد، وبتخلي روابط الدخول تُستخدم مرة واحدة بس.
//
// السبب إنها ملف مستقل: src/index.js ملف كبير وحسّاس، وأي تعديل فيه بيلامس كل المسارات.
// الطبقة دي بتغلف الـfetch الأصلي وبتسيب كل حاجة تانية زي ما هي.
import worker from './index.js';
// اللقطة الثابتة: قراءة من ملف/ـKV متولّد بدل D1، والرجوع للقاعدة لو الملف ناقص/قديم/بايظ.
import {
  snapshotForPath, readFreshSnapshot, storeSnapshot, invalidateSnapshots, snapshotPayload,
} from './snapshot.js';

// ---------- هيدرز الأمان ----------

const BASE_HEADERS = {
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'no-referrer',
  'x-frame-options': 'DENY',
  'permissions-policy': 'geolocation=(), microphone=(), camera=(), payment=(), usb=()',
  'strict-transport-security': 'max-age=31536000; includeSubDomains',
  'cross-origin-opener-policy': 'same-origin',
  'cross-origin-resource-policy': 'same-origin',
};

// الصفحة بتستخدم سكربت وستايل مضمّنين جوه نفس الـHTML، ومبتجيبش أي سكربت من برّه.
// الصور والأفلام بتيجي من مصادر الأخبار (https)، فمسموح https للصور والوسائط بس.
const CSP_PAGE = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' https://accounts.google.com",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https:",
  "media-src 'self' https:",
  "font-src 'self' data:",
  "connect-src 'self' https://accounts.google.com",
  "frame-src 'self' https://www.youtube.com https://accounts.google.com",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join('; ');

const CSP_API = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'";

function secureResponse(res) {
  if (!res || !res.headers || typeof res.status !== 'number') return res;
  if (res.status === 101) return res; // ترقية WebSocket: مش بنعيد بناء الرد
  const headers = new Headers(res.headers);
  for (const k in BASE_HEADERS) headers.set(k, BASE_HEADERS[k]);
  if (!headers.has('content-security-policy')) {
    const ct = (headers.get('content-type') || '').toLowerCase();
    headers.set('content-security-policy', ct.indexOf('text/html') === 0 ? CSP_PAGE : CSP_API);
  }
  const noBody = res.status === 204 || res.status === 304;
  return new Response(noBody ? null : res.body, {
    status: res.status,
    statusText: res.statusText,
    headers,
  });
}

// ---------- اللقطة الثابتة (static snapshot) ----------
// الطبقة دي بتتوسط قبل العامل: لو فيه لقطة حديثة للمسار، بتتخدم من الملف/ـKV على طول
// من غير ما تلمس D1. التحقق من الجلسة بيفضل شغل العامل نفسه (نداء /api/me الرخيص)،
// فالطبقة دي مش بتفتح أي مسار من غير جلسة صحيحة.
async function sessionLooksValid(request, env, ctx, url) {
  try {
    const probe = new Request(url.origin + '/api/me', { method: 'GET', headers: request.headers });
    const r = await worker.fetch(probe, env, ctx);
    return !!(r && r.status === 200);
  } catch (_) {
    return false;
  }
}

async function serveFromSnapshot(request, env, ctx, key, url) {
  let snap = null;
  try { snap = await readFreshSnapshot(env, key); } catch (_) { return null; }
  if (!snap) return null;
  if (!(await sessionLooksValid(request, env, ctx, url))) return null; // العامل هيرد 401 بنفسه
  const p = snapshotPayload(snap);
  const headers = new Headers(p.headers);
  headers.set('content-type', 'application/json; charset=utf-8');
  headers.set('cache-control', 'no-store');
  return new Response(JSON.stringify(p.body), { status: 200, headers });
}

// ---------- روابط الدخول: استخدام مرة واحدة ----------

const enc = new TextEncoder();

const sha256hex = async (s) =>
  [...new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(s)))]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');

const LINK_RE = /^ml_[a-f0-9]{48}$/;

const linkJson = (data, status) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
  });

// صلاحية رابط الدخول: ٧ أيام من إنشائه. «مرة واحدة» لوحدها مش كفاية — رابط متسرب
// ولسه مستخدمش كان يفضل شغال للأبد، لأن الجدول مفيهوش تاريخ انتهاء.
const LINK_TTL_DAYS = 7;

// بيحجز الرابط للطلب ده. بيرجع true لو الرابط كان لسه مستخدمش ولسه في مدته.
// julianday بتفهم الصيغتين الموجودتين في الجدول (ISO بالـT وZ، و'YYYY-MM-DD HH:MM:SS').
async function claimLink(env, raw) {
  const hash = await sha256hex(raw);
  const r = await env.DB.prepare(
    "UPDATE login_links SET use_count = 1, last_used_at = datetime('now') WHERE token_hash = ? AND use_count = 0 AND revoked_at IS NULL AND julianday(created_at) >= julianday('now','-" + LINK_TTL_DAYS + " days')"
  )
    .bind(hash)
    .run();
  return !!(r && r.meta && r.meta.changes === 1);
}

// لو الطلب اللي بعده فشل، نرجّع الرابط لحالته بدل ما نحرقه على الفاضي.
async function releaseLink(env, raw) {
  const hash = await sha256hex(raw);
  await env.DB.prepare('UPDATE login_links SET use_count = 0, last_used_at = NULL WHERE token_hash = ? AND use_count = 1')
    .bind(hash)
    .run();
}

// ---------- الدخول بحساب Google ----------
// مسار مستقل جوه الطبقة دي بدل تعديل src/index.js: التحقق من توكن جوجل هنا،
// والجلسة بتتكتب بنفس شكل جلسات المنصة (sessions + audit_log) عشان باقي المسارات تقبلها.
const GOOGLE_JWKS = 'https://www.googleapis.com/oauth2/v3/certs';
const GOOGLE_ISS = ['accounts.google.com', 'https://accounts.google.com'];
const SESSION_DAYS_GOOGLE = 60;
const SESSION_MS_GOOGLE = SESSION_DAYS_GOOGLE * 24 * 3600 * 1000;
let jwksCache = { at: 0, keys: new Map() };

const randHex = (n) => {
  const b = crypto.getRandomValues(new Uint8Array(n));
  return [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
};

function b64urlBytes(v) {
  const s = String(v || '').replace(/-/g, '+').replace(/_/g, '/');
  const padded = s + '='.repeat((4 - (s.length % 4)) % 4);
  const raw = atob(padded);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) out[i] = raw.charCodeAt(i);
  return out;
}

function decodePart(v) {
  return JSON.parse(new TextDecoder().decode(b64urlBytes(v)));
}

async function googleKeys(force) {
  if (!force && jwksCache.keys.size && Date.now() - jwksCache.at < 3600 * 1000) return jwksCache.keys;
  const r = await fetch(GOOGLE_JWKS);
  if (!r.ok) throw new Error('jwks_failed');
  const body = await r.json();
  const keys = new Map();
  for (const jwk of body.keys || []) {
    if (jwk.kty !== 'RSA' || !jwk.kid) continue;
    try {
      const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
      keys.set(jwk.kid, key);
    } catch (e) { /* مفتاح مش قابل للاستيراد: نتخطاه */ }
  }
  if (!keys.size) throw new Error('jwks_empty');
  jwksCache = { at: Date.now(), keys };
  return keys;
}

async function verifyGoogleToken(idToken, clientId) {
  const parts = String(idToken || '').split('.');
  if (parts.length !== 3) throw new Error('invalid_token');
  const header = decodePart(parts[0]);
  if (header.alg !== 'RS256' || !header.kid) throw new Error('unsupported_alg');
  let keys = await googleKeys(false);
  let key = keys.get(header.kid);
  if (!key) { keys = await googleKeys(true); key = keys.get(header.kid); }
  if (!key) throw new Error('unknown_key');
  const signed = enc.encode(parts[0] + '.' + parts[1]);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64urlBytes(parts[2]), signed);
  if (!ok) throw new Error('bad_signature');
  const claims = decodePart(parts[1]);
  if (!claims.iss || GOOGLE_ISS.indexOf(claims.iss) < 0) throw new Error('bad_issuer');
  if (!clientId || claims.aud !== clientId) throw new Error('bad_audience');
  const nowS = Math.floor(Date.now() / 1000);
  if (typeof claims.exp !== 'number' || claims.exp + 120 < nowS) throw new Error('expired');
  if (claims.email_verified === false || claims.email_verified === 'false') throw new Error('email_unverified');
  if (!claims.email) throw new Error('no_email');
  return claims;
}

async function handleGoogleAuth(request, env) {
  const clientId = String(env.GOOGLE_CLIENT_ID || '');
  const allowed = String(env.OWNER_EMAIL || '').split(',').map((s) => s.trim().toLowerCase()).filter(Boolean);
  if (!clientId) return linkJson({ error: 'google_disabled' }, 503);
  let body = {};
  try { body = await request.json(); } catch (e) { return linkJson({ error: 'invalid_json' }, 400); }
  let claims;
  try {
    claims = await verifyGoogleToken(body && body.credential, clientId);
  } catch (e) {
    return linkJson({ error: 'google_token_invalid', detail: String((e && e.message) || e) }, 401);
  }
  const email = String(claims.email || '').toLowerCase();
  if (!allowed.length || allowed.indexOf(email) < 0) return linkJson({ error: 'not_owner' }, 403);
  const user = await env.DB.prepare('SELECT id, email, name, role, active FROM users WHERE lower(email) = ?').bind(email).first();
  if (!user || !user.active) return linkJson({ error: 'user_not_found_or_disabled' }, 403);
  if (user.role !== 'owner') return linkJson({ error: 'not_owner' }, 403);
  const token = randHex(32);
  const expires = new Date(Date.now() + SESSION_MS_GOOGLE).toISOString();
  await env.DB.prepare('INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?,?,?)')
    .bind(await sha256hex(token), user.id, expires).run();
  await env.DB.prepare('INSERT INTO audit_log (actor, action, entity, entity_id, detail) VALUES (?,?,?,?,?)')
    .bind(String(user.email), 'auth.google', 'users', String(user.id), null).run();
  return linkJson({ token, expires_at: expires, session_days: SESSION_DAYS_GOOGLE, user: { id: user.id, email: user.email, name: user.name, role: user.role } }, 200);
}

// سكربت الزرار: معرّف العميل العام بيتحط جوه السكربت نفسه، والزرار بيظهر بس لما مفيش جلسة.
function googleLoginScript(clientId) {
  if (!clientId) return '';
  return [
    '(function(){',
    '  var K="mersad_token";',
    '  try{ if(localStorage.getItem(K)) return; }catch(e){ return; }',
    '  var s=document.createElement("script"); s.src="https://accounts.google.com/gsi/client"; s.async=true; s.defer=true;',
    '  s.onload=function(){',
    '    var box=document.createElement("div");',
    '    box.style.cssText="position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:9999;background:#12203d;border:1px solid #d9a93a;border-radius:12px;padding:10px 14px;text-align:center;font-family:inherit;box-shadow:0 6px 24px rgba(0,0,0,.35)";',
    '    box.innerHTML=\'<div style="font-size:12px;color:#c6d2e8;margin-bottom:6px">الدخول بحساب Google</div><div id="gbtn"></div><div id="gerr" style="font-size:12px;color:#ff8a8a;margin-top:6px"></div>\';',
    '    document.body.appendChild(box);',
    '    google.accounts.id.initialize({client_id:"' + clientId + '",callback:function(resp){',
    '      var g=document.getElementById("gerr"); if(g) g.textContent="جارٍ التحقق…";',
    '      fetch("/api/auth/google",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({credential:resp.credential})})',
    '        .then(function(r){return r.json().catch(function(){return{}}).then(function(j){return{ok:r.ok,j:j}});})',
    '        .then(function(x){',
    '          if(x.ok&&x.j&&x.j.token){try{localStorage.setItem(K,x.j.token);}catch(e){} location.reload(); return;}',
    '          var m=(x.j&&(x.j.error||x.j.detail))||"failed";',
    '          if(g) g.textContent=(m==="not_owner")?"الحساب ده مش المالك المسموح":(m==="google_disabled")?"الدخول بجوجل مش متظبّط على السيرفر":("تعذر الدخول: "+m);',
    '        })',
    '        .catch(function(){ if(g) g.textContent="تعذر الوصول للسيرفر"; });',
    '    }});',
    '    google.accounts.id.renderButton(document.getElementById("gbtn"),{theme:"filled_black",size:"large",text:"signin_with",locale:"ar"});',
    '  };',
    '  document.head.appendChild(s);',
    '})();',
  ].join('\n');
}

function withGoogleButton(html) {
  if (html.indexOf('</body>') < 0) return html;
  return html.replace('</body>', '<script src="/google-login.js" defer></script></body>');
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    // سكربت زرار الدخول بجوجل (نفس النطاق).
    if (request.method === 'GET' && url.pathname === '/google-login.js') {
      return new Response(googleLoginScript(String(env.GOOGLE_CLIENT_ID || '')), {
        headers: { 'content-type': 'application/javascript; charset=utf-8', 'cache-control': 'no-store' },
      });
    }

    // التحقق من توكن جوجل وإنشاء جلسة مالك. عام عن قصد: بيتندّه من الصفحة قبل وجود جلسة.
    if (request.method === 'POST' && url.pathname === '/api/auth/google') {
      try {
        return secureResponse(await handleGoogleAuth(request, env));
      } catch (e) {
        return secureResponse(linkJson({ error: 'google_auth_failed', detail: String((e && e.message) || e).slice(0, 160) }, 500));
      }
    }

    if (request.method === 'POST' && url.pathname === '/api/auth/login-link') {
      let raw = '';
      try {
        const body = await request.clone().json();
        raw = String((body && body.t) || '').trim();
      } catch (e) {
        raw = '';
      }
      if (LINK_RE.test(raw)) {
        let claimed = false;
        try {
          claimed = await claimLink(env, raw);
        } catch (e) {
          // الجدول لسه ما اتعملش أو القاعدة مش جاهزة: نسيب الـhandler الأصلي يتصرف.
          claimed = true;
        }
        if (!claimed) return secureResponse(linkJson({ error: 'invalid or revoked link' }, 401));
        const res = await worker.fetch(request, env, ctx);
        if (res && res.status >= 400) {
          await releaseLink(env, raw).catch(() => {});
        }
        return secureResponse(res);
      }
    }

    // اللقطة الثابتة: لو فيه ملف حديث للمسار ده، بنخدمه بدل ما نضرب D1.
    const snapKey = request.method === 'GET' ? snapshotForPath(url.pathname) : null;
    if (snapKey) {
      const served = await serveFromSnapshot(request, env, ctx, snapKey, url);
      if (served) return secureResponse(served);
    }

    const res = await worker.fetch(request, env, ctx);
    // أي رد ناجح من القاعدة لمسار متغطّي بيتحفظ كلقطة، عشان الفتحة الجاية متلمسش D1.
    // وأي كتابة ناجحة بتلغي اللقطات: الشاشة لازم تشوف اللي اتكتب مش لقطة قبله.
    const runJob = async (job) => {
      if (ctx && typeof ctx.waitUntil === 'function') ctx.waitUntil(job.catch(() => {}));
      else await job.catch(() => {});
    };
    if (snapKey && res && res.status === 200) {
      const copy = res.clone();
      await runJob((async () => { await storeSnapshot(env, snapKey, await copy.json()); })());
    } else if (request.method !== 'GET' && url.pathname.indexOf('/api/') === 0 && res && res.status >= 200 && res.status < 300) {
      await runJob(invalidateSnapshots(env));
    }
    // حقن سكربت الزرار في صفحة الدخول (نفس النطاق، والـCSP بتسمح بيه).
    const ct = String((res && res.headers && res.headers.get('content-type')) || '').toLowerCase();
    if (res && res.status === 200 && ct.indexOf('text/html') === 0 && env.GOOGLE_CLIENT_ID) {
      const html = await res.text();
      return secureResponse(new Response(withGoogleButton(html), { status: res.status, headers: res.headers }));
    }
    return secureResponse(res);
  },

  async scheduled(event, env, ctx) {
    if (worker.scheduled) return worker.scheduled(event, env, ctx);
  },
};
