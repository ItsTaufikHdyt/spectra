// Uji lapisan dasar (orthofoto, kontur): mati saat dibuka, hanya tile dalam cakupan, kesejajaran ortho vs bangunan 3D,
// FPS diam/memutar, tema dan 360 px. Butuh ./dev.sh dan data-pipeline/processed/{ortho,kontur}/tiles.
//   node frontend/tests/browser/uji_lapisan_dasar.cjs
// Env: PLAYWRIGHT_DIR, CHROME_PATH, APP_URL, SHOT_DIR (bawaan folder hasil/, di-ignore git)
const path = require('path');
const fs = require('fs');
const { execFileSync } = require('child_process');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const SHOT = process.env.SHOT_DIR || path.join(__dirname, 'hasil');
fs.mkdirSync(SHOT, { recursive: true });
const PY = path.join(__dirname, '../../../data-pipeline/.venv/bin/python');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (nama, ok, info = '') => { hasil.push(ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${nama}${info ? '  ' + info : ''}`); };
const CAKUPAN = {
  ortho: JSON.parse(fs.readFileSync(path.join(__dirname, '../../../data-pipeline/processed/ortho/tiles/cakupan.json'))),
  kontur: JSON.parse(fs.readFileSync(path.join(__dirname, '../../../data-pipeline/processed/kontur/tiles/cakupan.json')))
};
// Tile XYZ yang beririsan dengan cakupan pada zoom z (+1 tile toleransi tepi).
const dalamCakupan = (id, z, x, y) => {
  const c = CAKUPAN[id]; const n = 2 ** z;
  const tx = (lon) => Math.floor(((lon + 180) / 360) * n);
  const ty = (lat) => { const r = (lat * Math.PI) / 180; return Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * n); };
  return x >= tx(c.barat) - 1 && x <= tx(c.timur) + 1 && y >= ty(c.utara) - 1 && y <= ty(c.selatan) + 1;
};

let browser;
async function buka({ viewport = { width: 1440, height: 850 }, colorScheme = 'dark' } = {}) {
  const ctx = await browser.newContext({ viewport, colorScheme });
  const page = await ctx.newPage();
  page.req = []; page.err = []; page.gagal = [];
  page.on('request', (r) => { const m = r.url().match(/\/lapisan-dasar\/(ortho|kontur)\/(.+)$/); if (m) page.req.push([m[1], m[2]]); });
  page.on('response', (r) => { if (/\/lapisan-dasar\//.test(r.url()) && r.status() >= 400) page.gagal.push(r.status() + ' ' + r.url()); });
  page.on('pageerror', (e) => page.err.push(String(e)));
  await page.goto(`${URL}/peta?debug=perf`, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__spectraPerf && document.querySelector('[data-uji="lapisan-dasar"]'), null, { timeout: 90000 });
  await sleep(2000);
  return page;
}
const tile = (p, id) => p.req.filter(([i, r]) => i === id && /^\d+\/\d+\/\d+\./.test(r)).map(([, r]) => r.split(/[/.]/).slice(0, 3).map(Number));
const klikDom = (p, sel) => p.evaluate((s) => document.querySelector(s).click(), sel);
// Kamera tegak lurus ke bawah di atas titik (derajat), tinggi h meter.
const atas = (p, lon, lat, h) => p.evaluate(([lon, lat, h]) => { const { viewer } = window.__spectra; const C = viewer.camera.position.constructor;
  viewer.camera.setView({ destination: C.fromDegrees(lon, lat, h), orientation: { heading: 0, pitch: -Math.PI / 2, roll: 0 } }); viewer.scene.requestRender(); }, [lon, lat, h]);
const tungguTile = async (p) => { for (let i = 0; i < 40; i++) { const ok = await p.evaluate(() => { const v = window.__spectra.viewer; v.scene.requestRender(); return v.scene.globe.tilesLoaded && (!window.__spectra.tileset || window.__spectra.tileset.tilesLoaded); }); if (ok) break; await sleep(500); } await sleep(1500); };

(async () => {
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=gl-egl'] });

  // 1. Saat dibuka: tidak ada request ortho/kontur
  const p = await buka();
  cek('dibuka: 0 request /lapisan-dasar/', p.req.length === 0, `${p.req.length}`);
  cek('dibuka: ortho dan kontur mati', (await p.locator('[data-uji="peta-kanvas"]').getAttribute('aria-pressed')) === 'true' && (await p.locator('[data-uji="sakelar-kontur"]').getAttribute('aria-checked')) === 'false');

  // 2. Ortho dan kontur dinyalakan di atas Api Api: hanya tile dalam cakupan, tanpa 4xx
  await atas(p, 117.4900, 0.1306, 900);
  await klikDom(p, '[data-uji="peta-ortho"]');
  await klikDom(p, '[data-uji="sakelar-kontur"]');
  await tungguTile(p);
  for (const id of ['ortho', 'kontur']) {
    const t = tile(p, id);
    const luar = t.filter(([z, x, y]) => !dalamCakupan(id, z, x, y));
    cek(`${id}: tile diminta hanya di dalam cakupan`, t.length > 0 && !luar.length, `${t.length} tile, ${luar.length} di luar`);
  }
  cek('ortho/kontur: tanpa respons 4xx/5xx', !p.gagal.length, p.gagal.slice(0, 3).join('|'));
  const leg = await p.locator('[data-uji="legenda-kontur"]').innerText();
  cek('legenda kontur tampil (interval, indeks, datum)', /Garis tiap 1 m/.test(leg) && /Datum tinggi: belum dicatat/.test(leg), leg.replace(/\s+/g, ' ').slice(0, 80));
  cek('kredit peta menyebut orthofoto (sumber belum dicatat)', /Orthofoto Api Api/.test(await p.content()));
  await p.screenshot({ path: path.join(SHOT, 'lapisan-dasar-gelap-1440.png') });
  await p.locator('[data-uji="alpha-ortho"]').fill('40');
  cek('transparansi ortho mengubah alpha lapisan', await p.evaluate(() => { const L = window.__spectra.viewer.imageryLayers; for (let i = 0; i < L.length; i++) if (/ortho/.test(L.get(i).imageryProvider.url ?? '')) return Math.abs(L.get(i).alpha - 0.6) < 0.01; return false; }));
  await p.locator('[data-uji="alpha-ortho"]').fill('0');

  // 3. Kesejajaran ortho vs bangunan 3D (ortho hanya mencakup Api Api: 3 lokasi di Api Api)
  const LOKASI = [['api-utara', 117.4846, 0.1340], ['api-tengah', 117.4905, 0.1300], ['api-selatan', 117.4960, 0.1262]];
  await klikDom(p, '[data-uji="sakelar-kontur"]'); // kontur dimatikan agar tidak mengganggu korelasi
  const ukur = [];
  const H = 160;
  for (const [nama, lon, lat] of LOKASI) {
    const fA = path.join(SHOT, `sejajar-${nama}-ortho.png`), fB = path.join(SHOT, `sejajar-${nama}-bangunan.png`), fC = path.join(SHOT, `sejajar-${nama}-dasar.png`);
    await atas(p, lon, lat, H); await tungguTile(p);
    await p.locator('main canvas').first().screenshot({ path: fA });
    await klikDom(p, '[data-uji="peta-kanvas"]');
    await p.evaluate(() => document.querySelector('[data-kelurahan="api_api"] [role="switch"]').click());
    await p.waitForFunction(() => document.querySelector('[data-kelurahan="api_api"] [data-uji="status"]')?.textContent.trim() === 'tampil', null, { timeout: 60000 });
    await atas(p, lon, lat, H); await tungguTile(p); await sleep(2000);
    await p.locator('main canvas').first().screenshot({ path: fB });
    await p.evaluate(() => document.querySelector('[data-kelurahan="api_api"] [role="switch"]').click());
    await atas(p, lon, lat, H); await tungguTile(p);
    await p.locator('main canvas').first().screenshot({ path: fC });
    const mpp = await p.evaluate((h) => { const v = window.__spectra.viewer; return (2 * h * Math.tan(v.camera.frustum.fovy / 2)) / v.canvas.clientHeight; }, H);
    const r = JSON.parse(execFileSync(PY, [path.join(__dirname, 'ukur_geser.py'), fA, fB, fC, String(mpp)], { encoding: 'utf8' }));
    ukur.push([nama, r]);
    console.log(`  ${nama}: geser ${r.dx_m.toFixed(2)} m timur, ${r.dy_m.toFixed(2)} m utara (${r.jarak_m.toFixed(2)} m), skor ${r.skor.toFixed(2)}, ${mpp.toFixed(3)} m/px`);
    await klikDom(p, '[data-uji="peta-ortho"]');
  }
  cek('kesejajaran: pergeseran ortho vs bangunan 3D terukur di 3 lokasi', ukur.length === 3 && ukur.every(([, r]) => Number.isFinite(r.jarak_m)));

  // 4. FPS diam = 0 dengan ortho menyala; FPS memutar dengan/tanpa ortho
  await atas(p, 117.4900, 0.1306, 700); await tungguTile(p); await sleep(3000);
  const f = () => p.evaluate(() => window.__spectraPerf().frames);
  const a = await f(); await sleep(5000); const b = await f();
  cek('diam dengan ortho menyala: 0 frame dalam 5 detik', a === b, `${b - a} frame`);
  const putar = () => p.evaluate(() => new Promise((res) => { const v = window.__spectra.viewer; const c = v.camera; const C = c.position.constructor;
    c.setView({ destination: C.fromDegrees(117.4900, 0.1240, 600), orientation: { heading: 0, pitch: -0.6, roll: 0 } });
    const f0 = window.__spectraPerf().frames; const t0 = performance.now();
    const langkah = () => { c.rotate(C.UNIT_Z, 0.004); v.scene.requestRender(); if (performance.now() - t0 < 5000) requestAnimationFrame(langkah); else res((window.__spectraPerf().frames - f0) / 5); };
    requestAnimationFrame(langkah); }));
  const fps = {};
  for (const mode of ['Hemat', 'Seimbang']) {
    await p.evaluate((m) => [...document.querySelectorAll('button')].find((x) => x.textContent.trim() === m)?.click(), mode); await sleep(1000);
    fps[`${mode} + ortho`] = await putar();
    await klikDom(p, '[data-uji="peta-kanvas"]'); await sleep(500);
    fps[`${mode} tanpa ortho`] = await putar();
    await klikDom(p, '[data-uji="peta-ortho"]'); await sleep(500);
  }
  console.log('  FPS memutar:', JSON.stringify(Object.fromEntries(Object.entries(fps).map(([k, v]) => [k, Math.round(v)]))));
  cek('FPS memutar terukur', Object.values(fps).every((v) => v > 0));

  // 5. Mematikan melepas lapisan
  await klikDom(p, '[data-uji="peta-kanvas"]');
  cek('kanvas: lapisan ortho dilepas dari viewer', await p.evaluate(() => { const L = window.__spectra.viewer.imageryLayers; for (let i = 0; i < L.length; i++) if (/ortho/.test(L.get(i).imageryProvider.url ?? '')) return false; return true; }));
  cek('tanpa galat halaman', !p.err.length, p.err.join('|'));
  await p.context().close();

  // 6. Tema terang + 360 px (kontur di atas batas kelurahan terlihat di tangkapan layar)
  for (const [nama, cs, vp] of [['terang-1440', 'light', { width: 1440, height: 850 }], ['gelap-360', 'dark', { width: 360, height: 740 }], ['terang-360', 'light', { width: 360, height: 740 }]]) {
    const t = await buka({ colorScheme: cs, viewport: vp });
    await atas(t, 117.4900, 0.1306, 1600);
    await klikDom(t, '[data-uji="peta-ortho"]'); await klikDom(t, '[data-uji="sakelar-kontur"]');
    await tungguTile(t);
    if (vp.width < 600) { await t.getByRole('button', { name: /panel lapisan/i }).first().click().catch(() => {}); await sleep(600); await t.evaluate(() => document.getElementById('kartu-lapisan-dasar')?.scrollIntoView()); }
    cek(`[${nama}] tanpa gulir horizontal`, !(await t.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)));
    cek(`[${nama}] tanpa 4xx dan galat`, !t.gagal.length && !t.err.length, t.gagal.concat(t.err).slice(0, 2).join('|'));
    await t.screenshot({ path: path.join(SHOT, `lapisan-dasar-${nama}.png`) });
    await t.context().close();
  }

  await browser.close();
  const gagal = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - gagal}/${hasil.length} lulus`);
  process.exit(gagal ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
