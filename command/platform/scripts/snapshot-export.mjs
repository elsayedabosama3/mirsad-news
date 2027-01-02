#!/usr/bin/env node
// توليد اللقطات الثابتة (data/api/*.json) من D1، للقراءة من غير ما نضرب القاعدة.
//
// ليه سكربت مش ووركفلو SQL بس: لازم نفس شكل رد الـAPI بالحرف، والعدّادات المتجمّعة
// (stat_cache / source_stats) هي اللي بتغذّي الملف — مش تمريرة على الجداول الكاملة.
//
// قواعد صارمة:
//  ١) أي استعلام بيفشل (ومنها حد الحصة اليومي) = السكربت بيخرج بصفر من غير ما يكتب ملف
//     ناقص. الملف القديم بيفضل زي ما هو، والووركر بيرجع للـAPI لو الملف قديم.
//  ٢) كل ملف بيسجّل rows_read اللي اتقرأت في التوليد، عشان القياس يبقى برقم مش بتخمين.
//  ٣) البيانات العامة بس هي اللي بتتكتب هنا. الداخلي مكانه KV (snapshot.js في الووركر).

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ACCOUNT_ID = process.env.CF_ACCOUNT_ID || 'e4f656a59c1a3a202978a47f955b15b4';
const DB_ID = process.env.CF_D1_DATABASE_ID || 'ffb2ca2a-a4cb-4de9-a9ef-2758fcfc34d7';
const TOKEN = process.env.CLOUDFLARE_API_TOKEN || process.env.CF_ANALYTICS_TOKEN || '';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..', '..', '..');
// مكان الكتابة قابل للتغيير من الووركفلو: بنولّد في /tmp الأول عشان أي إعادة محاولة
// للدفع ما تضيّعش النتيجة (نفس درس gold-readings).
const OUT_DIR = process.env.SNAPSHOT_OUT_DIR || path.join(ROOT, 'data', 'api');

let ROWS_READ = 0;

async function q(sql) {
  if (!TOKEN) throw new Error('token_missing: CLOUDFLARE_API_TOKEN مش موجود');
  const res = await fetch(
    'https://api.cloudflare.com/client/v4/accounts/' + ACCOUNT_ID + '/d1/database/' + DB_ID + '/query',
    {
      method: 'POST',
      headers: { authorization: 'Bearer ' + TOKEN, 'content-type': 'application/json' },
      body: JSON.stringify({ sql }),
    }
  );
  const text = await res.text();
  let body = null;
  try { body = JSON.parse(text); } catch (_) { /* تحت */ }
  if (!res.ok || !body || body.success === false) {
    const msg = (body && body.errors && body.errors.map((e) => e && e.message).join('; ')) || text.slice(0, 200);
    throw new Error('d1_query_failed HTTP ' + res.status + ': ' + msg);
  }
  const first = Array.isArray(body.result) ? body.result[0] : body.result;
  const rows = (first && first.results) || [];
  const read = Number(first && first.meta && first.meta.rows_read);
  if (Number.isFinite(read)) ROWS_READ += read;
  return rows;
}

// ---------- أخبار ----------
// عدّاد مواد لكل مصدر: بيتعمل ويتحدّث هنا (مش في الووركر) عشان التوليد نفسه ما يعدّيش
// على news_items (~٢٦ ألف صف) كل نص ساعة. الـtrigger بيتحدّث مع كل كتابة، والتعبئة
// الأولى مرة واحدة بس (لما الجدول يبقى فاضي).
async function ensureSourceStats() {
  await q('CREATE TABLE IF NOT EXISTS source_stats (source_id INTEGER PRIMARY KEY, items INTEGER NOT NULL DEFAULT 0, with_body INTEGER NOT NULL DEFAULT 0, updated_at TEXT)');
  await q("CREATE TRIGGER IF NOT EXISTS news_items_stats_ai AFTER INSERT ON news_items BEGIN " +
    "INSERT INTO source_stats (source_id, items, with_body, updated_at) VALUES (NEW.source_id, 1, " +
    "CASE WHEN NEW.body IS NOT NULL AND NEW.body <> '' THEN 1 ELSE 0 END, datetime('now')) " +
    "ON CONFLICT(source_id) DO UPDATE SET items = source_stats.items + 1, " +
    "with_body = source_stats.with_body + excluded.with_body, updated_at = excluded.updated_at; END");
  await q("CREATE TRIGGER IF NOT EXISTS news_items_stats_ad AFTER DELETE ON news_items BEGIN " +
    "UPDATE source_stats SET items = max(0, items - 1), " +
    "with_body = max(0, with_body - (CASE WHEN OLD.body IS NOT NULL AND OLD.body <> '' THEN 1 ELSE 0 END)), " +
    "updated_at = datetime('now') WHERE source_id = OLD.source_id; END");
  await q("CREATE TRIGGER IF NOT EXISTS news_items_stats_au AFTER UPDATE OF source_id, body ON news_items BEGIN " +
    "UPDATE source_stats SET items = max(0, items - 1), " +
    "with_body = max(0, with_body - (CASE WHEN OLD.body IS NOT NULL AND OLD.body <> '' THEN 1 ELSE 0 END)), " +
    "updated_at = datetime('now') WHERE source_id = OLD.source_id; " +
    "INSERT INTO source_stats (source_id, items, with_body, updated_at) VALUES (NEW.source_id, 1, " +
    "CASE WHEN NEW.body IS NOT NULL AND NEW.body <> '' THEN 1 ELSE 0 END, datetime('now')) " +
    "ON CONFLICT(source_id) DO UPDATE SET items = source_stats.items + 1, " +
    "with_body = source_stats.with_body + excluded.with_body, updated_at = excluded.updated_at; END");
  const n = await q('SELECT count(*) AS n FROM source_stats');
  if (!Number((n[0] || {}).n)) {
    await q("INSERT OR REPLACE INTO source_stats (source_id, items, with_body, updated_at) " +
      "SELECT source_id, count(*), COALESCE(sum(CASE WHEN body IS NOT NULL AND body <> '' THEN 1 ELSE 0 END), 0), datetime('now') " +
      "FROM news_items WHERE source_id IS NOT NULL GROUP BY source_id");
  }
}

const NEWS_SOURCES = (withStats) =>
  withStats
    ? `SELECT s.id, s.name, s.url, n.last_fetch_at, n.last_ok_at, n.last_count, n.last_error,
              COALESCE(ss.items, 0) AS items, COALESCE(ss.with_body, 0) AS items_with_body
         FROM sources s
         LEFT JOIN news_sources n ON n.feed_url = s.url
         LEFT JOIN source_stats ss ON ss.source_id = s.id
        WHERE s.active = 1 ORDER BY s.name`
    : `SELECT s.id, s.name, s.url, n.last_fetch_at, n.last_ok_at, n.last_count, n.last_error,
              COALESCE(g.items, 0) AS items, COALESCE(g.with_body, 0) AS items_with_body
         FROM sources s
         LEFT JOIN news_sources n ON n.feed_url = s.url
         LEFT JOIN (SELECT source_id, count(*) AS items,
                           sum(CASE WHEN body IS NOT NULL AND body <> '' THEN 1 ELSE 0 END) AS with_body
                      FROM news_items GROUP BY source_id) g ON g.source_id = s.id
        WHERE s.active = 1 ORDER BY s.name`;

const NEWS_ITEMS =
  "SELECT id, source_name, title, link, published_at, fetched_at, thread_id FROM news_items WHERE excluded IS NULL ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT 60";

const NEWS_THREADS =
  'SELECT id, title, item_count, source_count, importance, importance_reason, first_seen, last_seen FROM threads WHERE item_count >= 2 ORDER BY importance DESC, last_seen DESC LIMIT 25';

export function buildNewsCounts(cache) {
  const n = (k) => (cache && cache[k] != null ? Number(cache[k]) : null);
  if (!cache || n('news_items') == null) return null;
  return {
    items: n('news_items'),
    today: n('news_today'),
    excluded: n('news_excluded'),
    with_body: n('news_with_body'),
    threads: n('threads'),
    sources_ok: n('sources_ok'),
    sources_bad: n('sources_bad'),
    body_pct: Math.round((1000 * Number(cache.news_with_body || 0)) / Math.max(1, Number(cache.news_items || 0))) / 10,
    counts_at: cache.stats_at || null,
  };
}

export function attachThreadItems(threads, rows, per = 8) {
  const by = {};
  for (const r of rows || []) (by[r.thread_id] = by[r.thread_id] || []).push(r);
  return (threads || []).map((t) => Object.assign({}, t, { items: (by[t.id] || []).slice(0, per) }));
}

async function buildNews(nowIso) {
  let sources;
  try {
    await ensureSourceStats();
    sources = await q(NEWS_SOURCES(true));
  } catch (e) {
    // source_stats لسه ما اتعملش (أول تشغيل قبل أي فتحة للوحة) — بنرجع للاستعلام القديم.
    console.error('news_sources_stats_fallback: ' + String(e.message || e).slice(0, 160));
    sources = await q(NEWS_SOURCES(false));
  }
  const items = await q(NEWS_ITEMS);
  const threads = await q(NEWS_THREADS);
  let threadRows = [];
  if (threads.length) {
    const ids = threads.map((t) => t.id).join(',');
    threadRows = await q(
      'SELECT thread_id, source_name, source_url, title, published_at, added_at FROM thread_items ' +
      'WHERE thread_id IN (' + ids + ') ORDER BY added_at DESC'
    );
  }
  let counts = null;
  try {
    const rows = await q('SELECT key, n, computed_at FROM stat_cache');
    const cache = {};
    for (const r of rows) {
      cache[r.key] = Number(r.n) || 0;
      if (!cache.stats_at || String(r.computed_at) > cache.stats_at) cache.stats_at = String(r.computed_at);
    }
    counts = buildNewsCounts(cache);
  } catch (e) {
    console.error('news_counts_cache_fallback: ' + String(e.message || e).slice(0, 160));
  }
  if (!counts) {
    // مسار احتياطي نادر: تمريرة واحدة على news_items. بيحصل مرة في اليوم تقريباً.
    const c = await q(
      `SELECT COALESCE(sum(CASE WHEN excluded IS NULL THEN 1 ELSE 0 END), 0) AS items,
              COALESCE(sum(CASE WHEN excluded IS NULL AND fetched_at >= datetime('now','-1 day') THEN 1 ELSE 0 END), 0) AS today,
              COALESCE(sum(CASE WHEN excluded IS NOT NULL THEN 1 ELSE 0 END), 0) AS excluded,
              COALESCE(sum(CASE WHEN excluded IS NULL AND body IS NOT NULL AND length(body) > 40 THEN 1 ELSE 0 END), 0) AS with_body
         FROM news_items`
    );
    const small = await q(
      "SELECT (SELECT count(*) FROM threads) AS threads, (SELECT count(*) FROM news_sources WHERE last_error IS NULL) AS sources_ok, (SELECT count(*) FROM news_sources WHERE last_error IS NOT NULL) AS sources_bad"
    );
    const base = c[0] || {};
    const s = small[0] || {};
    counts = {
      items: Number(base.items) || 0,
      today: Number(base.today) || 0,
      excluded: Number(base.excluded) || 0,
      with_body: Number(base.with_body) || 0,
      threads: Number(s.threads) || 0,
      sources_ok: Number(s.sources_ok) || 0,
      sources_bad: Number(s.sources_bad) || 0,
      body_pct: Math.round((1000 * Number(base.with_body || 0)) / Math.max(1, Number(base.items || 0))) / 10,
      counts_at: null,
    };
  }
  return { generated_at: nowIso, counts, sources, items, threads: attachThreadItems(threads, threadRows) };
}

// ---------- رصد ----------
const RADAR_ITEMS = (fromCheckLatest) =>
  `SELECT i.id, i.item_id, i.platform, i.state, i.publisher, i.title, i.published_at, i.url,
          i.fetched_at, i.track_state, i.track_reason, i.material_kind, i.track_due_at, i.track_owner,
          i.source_audio_at, i.audio_reused,
          COALESCE(c.n, 0) AS claims, COALESCE(e.n, 0) AS evidence, k.last_check AS last_check
     FROM intake i
     LEFT JOIN (SELECT item_id, count(*) AS n FROM claims GROUP BY item_id) c ON c.item_id = i.item_id
     LEFT JOIN (SELECT c2.item_id AS item_id, count(*) AS n
                  FROM claim_evidence ev JOIN claims c2 ON c2.id = ev.claim_id
                 GROUP BY c2.item_id) e ON e.item_id = i.item_id
     LEFT JOIN (SELECT item_id, max(checked_at) AS last_check FROM ${fromCheckLatest ? 'check_latest' : 'item_checks'} WHERE item_id IS NOT NULL GROUP BY item_id) k ON k.item_id = i.item_id
    ORDER BY i.id DESC LIMIT 100`;

async function buildRadar(nowIso) {
  const counts = { intake: 0, claims: 0 };
  try {
    const rows = await q("SELECT key, n FROM stat_cache WHERE key IN ('intake','claims')");
    for (const r of rows) counts[r.key] = Number(r.n) || 0;
  } catch (e) {
    const rows = await q('SELECT (SELECT count(*) FROM intake) AS intake, (SELECT count(*) FROM claims) AS claims');
    counts.intake = Number((rows[0] || {}).intake) || 0;
    counts.claims = Number((rows[0] || {}).claims) || 0;
  }
  let items;
  try {
    items = await q(RADAR_ITEMS(true));
  } catch (_) {
    items = await q(RADAR_ITEMS(false));
  }
  return { counts, items };
}

// ---------- تشغيل ----------
function writeSnapshot(key, endpoint, body) {
  const file = path.join(OUT_DIR, key + '.json');
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const payload = { endpoint, generated_at: new Date().toISOString(), body };
  fs.writeFileSync(file, JSON.stringify(payload, null, 1) + '\n', 'utf8');
  console.log(key + ': wrote ' + file + ' (rows_read so far ' + ROWS_READ + ')');
}

async function main() {
  // تشخيص بلا أسرار: وجود التوكن وطوله بس، عشان الفشل يبان من اللوج على طول.
  console.log('token: ' + (TOKEN ? TOKEN.length + ' characters' : 'MISSING (CLOUDFLARE_API_TOKEN)'));
  console.log('out_dir: ' + OUT_DIR);
  if (!TOKEN) {
    console.log('skip: CLOUDFLARE_API_TOKEN مش موجود — مفيش توليد ومفيش كتابة');
    return 0;
  }
  const nowIso = new Date().toISOString();
  const targets = [
    ['news', '/api/news', () => buildNews(nowIso)],
    ['radar', '/api/radar', () => buildRadar(nowIso)],
  ];
  let failed = 0;
  for (const [key, endpoint, build] of targets) {
    const before = ROWS_READ;
    try {
      const body = await build();
      writeSnapshot(key, endpoint, body);
      console.log(key + ': rows_read=' + (ROWS_READ - before));
    } catch (e) {
      failed++;
      // فشل استعلام واحد ما بيكتبش ملف ناقص: الملف القديم بيفضل، والووركر بيرجع للـAPI.
      console.error(key + ': skipped — ' + String((e && e.message) || e).slice(0, 240));
    }
  }
  console.log('total rows_read=' + ROWS_READ + ' failed=' + failed);
  // الخروج بصفر مقصود: فشل الحصة مش فشل بناء. الملف القديم بيفضل مكانه.
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then((c) => process.exit(c)).catch((e) => {
    console.error('snapshot-export crashed: ' + String((e && e.message) || e).slice(0, 300));
    process.exit(1);
  });
}
