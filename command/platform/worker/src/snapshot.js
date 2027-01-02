// لقطة قراءة ثابتة (static snapshot): القراءة التقيلة بتتولّد مرة كل دورة في ملف JSON،
// والتطبيق بيقرا الملف بدل ما يضرب D1 في كل فتحة.
//
// ليه الملف ده موجود: حصة D1 المجانية ٥ مليون صف قراءة في اليوم، وبتخلص كل يوم فتوقف
// المنصة كلها. السبب إن كل فتحة صفحة كانت بتعيد استعلامات بتعدّي على جداول كاملة.
//
// القواعد اللي الكود ده بيحترمها:
//  ١) ملف ناقص أو قديم أو بايظ = رجوع للـAPI زي الأول. مفيش شاشة تفضل فاضية.
//  ٢) البيانات العامة بس اللي بتتحط في المستودع العام (أخبار/رصد: عناوين ومصادر وأرقام).
//     أي بيانات داخلية (متابعة، تحليلات، توقعات، أوبس) مكانها KV، مش المستودع العام.
//  ٣) القراءة من الملف مش بتلمس D1 خالص، ووقت التوليد مكتوب جوه الملف عشان ما يبقاش
//     رقم مضلّل من غير تاريخ.

export const SNAPSHOT_REPO = 'elsayedabosama3/mirsad-news';
export const SNAPSHOT_BRANCH = 'main';
export const SNAPSHOT_DIR = 'data/api';

// store: 'file' = ملف في المستودع العام (بيانات عامة)، 'kv' = Workers KV (بيانات داخلية).
// الداخلي (متابعة/تحليلات/توقعات/أوبس) عمره ما بيتكتب في المستودع العام: مسودات
// المراجعة كانت اتشالت منه بقرار المالك، واللقطة مش استثناء.
export const SNAPSHOTS = {
  news: { endpoint: '/api/news', max_age_seconds: 1800, store: 'file' },
  radar: { endpoint: '/api/radar', max_age_seconds: 1800, store: 'file' },
  track: { endpoint: '/api/track', max_age_seconds: 1800, store: 'kv' },
  intel: { endpoint: '/api/intel', max_age_seconds: 1800, store: 'kv' },
  forecast: { endpoint: '/api/forecast', max_age_seconds: 1800, store: 'kv' },
  dashboard: { endpoint: '/api/dashboard', max_age_seconds: 900, store: 'kv' },
  console: { endpoint: '/api/console', max_age_seconds: 900, store: 'kv' },
};

export const snapshotKeys = () => Object.keys(SNAPSHOTS);

export function snapshotForPath(path) {
  for (const key of Object.keys(SNAPSHOTS)) {
    if (SNAPSHOTS[key].endpoint === path) return key;
  }
  return null;
}

export function snapshotUrl(key) {
  return 'https://raw.githubusercontent.com/' + SNAPSHOT_REPO + '/' + SNAPSHOT_BRANCH + '/' + SNAPSHOT_DIR + '/' + key + '.json';
}

const kvKey = (key) => 'snapshot:' + key;
const edgeUrl = (key) => 'https://snapshot.internal/' + key;

// لو الملف لسه ما اتولّدش (404)، مش معنى كده إننا نضرب raw.githubusercontent في كل
// فتحة صفحة. بنسكت ٥ دقايق وبعدها بنحاول تاني. أول توليد بينزل الملف في أقل من نص ساعة.
const FILE_MISS_MS = 5 * 60 * 1000;
let fileMissUntil = 0;
export function __resetSnapshotState() { fileMissUntil = 0; }

const edgeCache = () => (typeof caches !== 'undefined' && caches && caches.default) ? caches.default : null;
const hasKv = (env) => !!(env && env.CACHE_KV && typeof env.CACHE_KV.get === 'function' && typeof env.CACHE_KV.put === 'function');

// الشكل الواحد اللي بيتكتب وبيتقرا: { endpoint, generated_at, body }
// التحقق صارم بالقدر اللي يمنع لقطة غلط إنها تتقدّم على القاعدة: لازم نفس المسار،
// وتاريخ توليد مفهوم، وجسم JSON.
export function parseSnapshot(text, key) {
  const spec = SNAPSHOTS[key];
  if (!spec) return null;
  let raw = null;
  try { raw = JSON.parse(String(text || '')); } catch (_) { return null; }
  if (!raw || typeof raw !== 'object') return null;
  if (String(raw.endpoint || '') !== spec.endpoint) return null;
  const at = Date.parse(String(raw.generated_at || ''));
  if (!Number.isFinite(at)) return null;
  if (!raw.body || typeof raw.body !== 'object') return null;
  return { endpoint: spec.endpoint, generated_at: new Date(at).toISOString(), generated_ms: at, body: raw.body };
}

export function snapshotAgeSeconds(snap, nowMs = Date.now()) {
  if (!snap || !Number.isFinite(snap.generated_ms)) return null;
  return Math.max(0, Math.round((Number(nowMs) - snap.generated_ms) / 1000));
}

// اللقطة بتتخدم بس وهي أحدث من max_age. الأقدم من كده معناها إن التوليد واقف،
// وساعتها بنرجع للـAPI (اللي بيحدّث اللقطة من نفسه بعد الرد).
export function isSnapshotFresh(snap, key, nowMs = Date.now()) {
  const spec = SNAPSHOTS[key];
  if (!spec || !snap) return false;
  const age = snapshotAgeSeconds(snap, nowMs);
  return age != null && age <= Number(spec.max_age_seconds || 0);
}

// القراءة: كاش الحافة → KV (للبيانات الداخلية) → ملف المستودع (للبيانات العامة).
// أي فشل بيرجع null، واللي بيستدعي بيقرر يرجع للقاعدة.
export async function readSnapshot(env, key, opts = {}) {
  const spec = SNAPSHOTS[key];
  if (!spec) return null;
  const nowMs = Number(opts.nowMs) || Date.now();
  const fetcher = opts.fetcher || fetch;
  const cache = opts.cache === undefined ? edgeCache() : opts.cache;

  if (cache && typeof cache.match === 'function') {
    try {
      const hit = await cache.match(new Request(edgeUrl(key)));
      if (hit) {
        const snap = parseSnapshot(await hit.text(), key);
        if (snap) return Object.assign({ source: 'edge' }, snap);
      }
    } catch (_) { /* الكاش اختياري */ }
  }

  if (spec.store === 'kv' && hasKv(env)) {
    try {
      const txt = await env.CACHE_KV.get(kvKey(key));
      const snap = txt ? parseSnapshot(txt, key) : null;
      if (snap) return Object.assign({ source: 'kv' }, snap);
    } catch (_) { /* بنكمل */ }
  }

  if (spec.store === 'file' && nowMs >= fileMissUntil) {
    try {
      const res = await fetcher(snapshotUrl(key), { cf: { cacheTtl: 300, cacheEverything: true } });
      if (res && res.ok) {
        fileMissUntil = 0;
        const snap = parseSnapshot(await res.text(), key);
        if (snap) {
          if (cache && typeof cache.put === 'function') {
            try {
              await cache.put(new Request(edgeUrl(key)), new Response(JSON.stringify({ endpoint: snap.endpoint, generated_at: snap.generated_at, body: snap.body }), {
                headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'public, max-age=86400' },
              }));
            } catch (_) { /* التخزين اختياري */ }
          }
          return Object.assign({ source: 'file' }, snap);
        }
      } else {
        fileMissUntil = nowMs + FILE_MISS_MS;
      }
    } catch (_) { /* بنكمل */ }
  }

  return null;
}

// اللقطة بتتخدم بس لو حديثة؛ لو قديمة بنرجّع null عشان المسار يروح للقاعدة.
export async function readFreshSnapshot(env, key, opts = {}) {
  const snap = await readSnapshot(env, key, opts);
  if (!snap) return null;
  if (!isSnapshotFresh(snap, key, Number(opts.nowMs) || Date.now())) return null;
  return snap;
}

// الكتابة: كاش الحافة دايمًا، وKV لو مربوط وده مخزن اللقطة.
export async function storeSnapshot(env, key, body, generatedAtMs = Date.now(), opts = {}) {
  const spec = SNAPSHOTS[key];
  if (!spec || !body || typeof body !== 'object') return false;
  const at = Number(generatedAtMs);
  const text = JSON.stringify({
    endpoint: spec.endpoint,
    generated_at: new Date(Number.isFinite(at) ? at : Date.now()).toISOString(),
    body,
  });
  const cache = opts.cache === undefined ? edgeCache() : opts.cache;
  if (cache && typeof cache.put === 'function') {
    try {
      await cache.put(new Request(edgeUrl(key)), new Response(text, {
        headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'public, max-age=86400' },
      }));
    } catch (_) { /* الكاش اختياري */ }
  }
  if (spec.store === 'kv' && hasKv(env)) {
    try { await env.CACHE_KV.put(kvKey(key), text, { expirationTtl: 86400 }); } catch (_) { /* اختياري */ }
  }
  return true;
}

// أي كتابة بتلغي اللقطات: الشاشة لازم تشوف اللي اتكتب، مش لقطة قبله.
// الكاش على الحافة بيتشال دايمًا (مجاني)، وKV بيتشال للقطات الداخلية.
export async function invalidateSnapshots(env, opts = {}) {
  const cache = opts.cache === undefined ? edgeCache() : opts.cache;
  const keys = opts.keys || snapshotKeys();
  const out = [];
  for (const key of keys) {
    if (cache && typeof cache.delete === 'function') {
      try { await cache.delete(new Request(edgeUrl(key))); } catch (_) { /* اختياري */ }
    }
    const spec = SNAPSHOTS[key];
    if (spec && spec.store === 'kv' && hasKv(env)) {
      try { await env.CACHE_KV.delete(kvKey(key)); } catch (_) { /* اختياري */ }
    }
    out.push(key);
  }
  return out;
}

// رد من اللقطة: نفس جسم الـAPI بالحرف، ومعاه منين جت ووقت التوليد.
export function snapshotPayload(snap) {
  const age = snapshotAgeSeconds(snap);
  return {
    body: snap.body,
    headers: {
      'x-snapshot': String(snap.source || 'file'),
      'x-snapshot-at': snap.generated_at,
      'x-snapshot-age-seconds': String(age == null ? '' : age),
      'x-d1-rows': '0',
    },
  };
}
