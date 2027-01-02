// اختبار: اللقطة الثابتة (static snapshot).
// الهدف: القراءة تروح على ملف متولّد بدل D1، والقاعدة ترجع تبقى المرجع لو الملف
// ناقص أو قديم أو بايظ. مفيش شاشة تفضل فاضية في أي حالة.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  SNAPSHOTS, snapshotForPath, parseSnapshot, snapshotAgeSeconds, isSnapshotFresh,
  readSnapshot, readFreshSnapshot, storeSnapshot, invalidateSnapshots, snapshotPayload, snapshotUrl,
  __resetSnapshotState,
} from '../src/snapshot.js';
import { buildNewsCounts, attachThreadItems } from '../../scripts/snapshot-export.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const results = [];
const check = (name, cond, extra) => results.push((cond ? 'PASS ' : 'FAIL ') + name + (extra ? '  [' + extra + ']' : ''));

const NOW = Date.parse('2027-01-02T10:00:00Z');
const snapText = (over) => JSON.stringify(Object.assign({
  endpoint: '/api/news',
  generated_at: '2027-01-02T09:50:00Z',
  body: { counts: { items: 5 }, items: [], sources: [], threads: [] },
}, over || {}));

// ---------- شكل اللقطة ----------
check('news mapped to /api/news', snapshotForPath('/api/news') === 'news');
check('radar mapped to /api/radar', snapshotForPath('/api/radar') === 'radar');
check('unknown path is not snapshotted', snapshotForPath('/api/me') === null);
check('only public content goes to the repo file', (() => {
  const files = Object.keys(SNAPSHOTS).filter((k) => SNAPSHOTS[k].store === 'file').sort();
  return files.length === 2 && files[0] === 'news' && files[1] === 'radar';
})());
check('internal endpoints are KV-backed, never a public file', (() => {
  const internal = ['track', 'intel', 'forecast', 'dashboard', 'console'];
  return internal.every((k) => SNAPSHOTS[k] && SNAPSHOTS[k].store === 'kv');
})());

check('valid snapshot parses', !!parseSnapshot(snapText(), 'news'));
check('wrong endpoint rejected', parseSnapshot(snapText({ endpoint: '/api/radar' }), 'news') === null);
check('missing generated_at rejected', parseSnapshot(snapText({ generated_at: '' }), 'news') === null);
check('bad json rejected', parseSnapshot('{oops', 'news') === null);
check('missing body rejected', parseSnapshot(snapText({ body: null }), 'news') === null);
check('unknown key rejected', parseSnapshot(snapText(), 'nope') === null);

// ---------- الحداثة ----------
const snap = parseSnapshot(snapText(), 'news');
check('age computed in seconds', snapshotAgeSeconds(snap, NOW) === 600, String(snapshotAgeSeconds(snap, NOW)));
check('fresh within max age', isSnapshotFresh(snap, 'news', NOW) === true);
check('stale past max age', isSnapshotFresh(snap, 'news', NOW + 31 * 60000) === false);
check('age never negative (clock skew)', snapshotAgeSeconds(snap, Date.parse('2027-01-02T09:00:00Z')) === 0);

// ---------- القراءة ----------
const mkCache = () => {
  const store = new Map();
  return {
    store,
    async match(req) { const v = store.get(req.url); return v == null ? undefined : new Response(v); },
    async put(req, res) { store.set(req.url, await res.text()); },
    async delete(req) { return store.delete(req.url); },
  };
};

const okFetch = (body) => async () => new Response(body, { status: 200 });

{
  __resetSnapshotState();
  const cache = mkCache();
  const got = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: okFetch(snapText()) });
  check('reads from the static file when the cache is cold', got && got.source === 'file' && got.body.counts.items === 5);
  check('file read warms the edge cache', cache.store.has('https://snapshot.internal/news'));
  const second = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: okFetch(snapText({ body: { counts: { items: 99 } } })) });
  check('second read comes from the edge cache', second && second.source === 'edge' && second.body.counts.items === 5);
}

{
  __resetSnapshotState();
  const cache = mkCache();
  const missing = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: async () => new Response('nope', { status: 404 }) });
  check('missing file returns null (caller falls back to the API)', missing === null);
  // بعد 404 مبنضربش raw في كل فتحة: محاولة تانية في نفس الدقايق مش بتعمل طلب شبكة.
  let calls = 0;
  const again = await readSnapshot({}, 'news', { nowMs: NOW + 60000, cache, fetcher: async () => { calls++; return new Response(snapText(), { status: 200 }); } });
  check('a missing file is not re-fetched on every request', again === null && calls === 0);
  __resetSnapshotState();
  const broken = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: async () => { throw new Error('network'); } });
  check('network failure returns null', broken === null);
  __resetSnapshotState();
  const bad = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: okFetch('not json') });
  check('broken file returns null', bad === null);
}

{
  // الملف القديم موجود لكن عمره أكبر من الحد: المسار لازم يرجع للقاعدة.
  __resetSnapshotState();
  const cache = mkCache();
  const stale = await readFreshSnapshot({}, 'news', { nowMs: NOW + 60 * 60000, cache, fetcher: okFetch(snapText()) });
  check('stale file is not served (falls back to D1)', stale === null);
  const fresh = await readFreshSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: okFetch(snapText()) });
  check('fresh file is served', !!fresh);
}

// ---------- الكتابة والإلغاء ----------
{
  const cache = mkCache();
  const wrote = await storeSnapshot({}, 'news', { counts: { items: 7 } }, NOW, { cache });
  check('write-through stores a snapshot', wrote === true && cache.store.size === 1);
  const back = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: async () => new Response('', { status: 500 }) });
  check('write-through is what gets served next', back && back.body.counts.items === 7);
  const cleared = await invalidateSnapshots({}, { cache });
  check('invalidate clears every snapshot key', cleared.length === Object.keys(SNAPSHOTS).length && cache.store.size === 0);
  const after = await readSnapshot({}, 'news', { nowMs: NOW, cache, fetcher: async () => new Response('', { status: 500 }) });
  check('after invalidate there is no snapshot', after === null);
}

check('snapshot payload carries provenance', (() => {
  const p = snapshotPayload(Object.assign({ source: 'file' }, snap));
  return p.headers['x-snapshot'] === 'file' && p.headers['x-snapshot-at'] === '2027-01-02T09:50:00.000Z' && p.headers['x-d1-rows'] === '0';
})());

// ---------- KV للبيانات الداخلية ----------
{
  const kv = new Map();
  const env = { CACHE_KV: {
    async get(k) { return kv.has(k) ? kv.get(k) : null; },
    async put(k, v) { kv.set(k, v); },
    async delete(k) { kv.delete(k); },
  } };
  const cache = mkCache();
  const trackText = JSON.stringify({ endpoint: '/api/track', generated_at: '2027-01-02T09:55:00Z', body: { runs: [] } });
  await storeSnapshot(env, 'track', { runs: [] }, Date.parse('2027-01-02T09:55:00Z'), { cache });
  check('internal snapshot is written to KV, not to a repo file', kv.has('snapshot:track') && !kv.has('snapshot:news'));
  const got = await readSnapshot(env, 'track', { nowMs: NOW, cache: null, fetcher: async () => new Response('', { status: 500 }) });
  check('internal snapshot is read back from KV', got && got.source === 'kv' && Array.isArray(got.body.runs));
  check('kv payload validates like the file one', !!parseSnapshot(trackText, 'track'));
  await invalidateSnapshots(env, { cache, keys: ['track'] });
  check('invalidate removes the KV entry too', !kv.has('snapshot:track'));
}
check('snapshot url points at the public repo data/api', snapshotUrl('news').indexOf('/data/api/news.json') > 0);

// ---------- مولّد اللقطة ----------
check('counts built from the aggregate cache', (() => {
  const c = buildNewsCounts({ news_items: 200, news_today: 10, news_excluded: 5, news_with_body: 50, threads: 8, sources_ok: 30, sources_bad: 2, stats_at: 'x' });
  return c && c.items === 200 && c.body_pct === 25 && c.sources_bad === 2;
})());
check('counts are null when the cache is empty (no fake zeros)', buildNewsCounts({}) === null);
check('thread items attach at most 8 per thread', (() => {
  const threads = [{ id: 1 }, { id: 2 }];
  const rows = [];
  for (let i = 0; i < 12; i++) rows.push({ thread_id: 1, title: 't' + i });
  const out = attachThreadItems(threads, rows);
  return out[0].items.length === 8 && out[1].items.length === 0;
})());

// ---------- الربط في طبقة الأمان (entry.js) ----------
const src = fs.readFileSync(path.resolve(here, '..', 'src', 'entry.js'), 'utf8');
check('entry.js imports the snapshot layer', src.indexOf("from './snapshot.js'") > 0);
check('snapshot is served before the worker touches D1',
  src.indexOf('await serveFromSnapshot(request') > 0 &&
  src.indexOf('await serveFromSnapshot(request') < src.lastIndexOf('const res = await worker.fetch(request, env, ctx);'));
check('serving a snapshot still requires a valid session (no auth bypass)',
  src.indexOf("url.origin + '/api/me'") > 0 && src.indexOf('sessionLooksValid') > 0);
check('successful D1 responses are written through as snapshots', src.indexOf('storeSnapshot(env, snapKey') > 0);
check('writes invalidate the snapshots', src.indexOf('invalidateSnapshots(env)') > 0);
check('entry.js still delegates the cron unchanged', src.indexOf('worker.scheduled(event, env, ctx)') > 0);

// ---------- مولّد اللقطة: العدّادات الرخيصة ----------
const gen = fs.readFileSync(path.resolve(here, '..', '..', 'scripts', 'snapshot-export.mjs'), 'utf8');
check('generator creates the per-source counter triggers', gen.indexOf('news_items_stats_ai') > 0 && gen.indexOf('news_items_stats_au') > 0);
check('generator backfills the counters only when empty', gen.indexOf('SELECT count(*) AS n FROM source_stats') > 0);
check('generator reads counts from the aggregate cache, not full scans', gen.indexOf("SELECT key, n, computed_at FROM stat_cache") > 0);
check('generator keeps the full-scan query only as a fallback', gen.indexOf('news_counts_cache_fallback') > 0);
check('generator never writes an internal endpoint', gen.indexOf('/api/track') < 0 && gen.indexOf('/api/intel') < 0);

const wf = fs.readFileSync(path.resolve(here, '..', '..', '..', '..', '.github', 'workflows', 'd1-snapshot.yml'), 'utf8');
check('snapshot workflow runs every 30 minutes', wf.indexOf("cron: '*/30 * * * *'") > 0);
check('snapshot workflow can be dispatched manually', wf.indexOf('workflow_dispatch') > 0);
check('snapshot workflow has contents: write', wf.indexOf('contents: write') > 0);
check('snapshot workflow generates from aggregate counters (script, not raw dumps)', wf.indexOf('snapshot-export.mjs') > 0);

const fails = results.filter((r) => r.startsWith('FAIL'));
console.log(results.join('\n'));
console.log('\n' + (results.length - fails.length) + '/' + results.length + ' passed');
if (fails.length) process.exit(1);
