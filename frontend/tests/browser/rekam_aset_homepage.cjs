// Rekam aset visual homepage dari aplikasi asli (Chromium headless, GPU nyata). Bisa diulang kapan saja.
//   npm run dev                                   # frontend :3000 (backend tidak wajib)
//   node frontend/tests/browser/rekam_aset_homepage.cjs [hero|cerita|viewer|og|semua]
// Keluaran: frontend/src/assets/homepage/{hero,cerita,viewer}-{gelap,terang}.webp (< 400 KB), hero-anotasi.json,
//           frontend/public/og-image.jpg (1200x630, dari hero gelap).
// Mode tampilan "kualitas" (resolusi native 2x). UI aplikasi disembunyikan lewat CSS di halaman (kode aplikasi tidak diubah).
// Target bangunan berasal dari PostGIS (core.bangunan); skrip memverifikasi lewat pick bahwa bangunan di tengah frame benar-benar
// bertarget ID itu, dan atributnya dibaca dari tile (bukan angka contoh).
// Env: APP_URL (http://localhost:3000), PLAYWRIGHT_DIR, CHROME_PATH, GPU_ARGS=swiftshader.
const fs = require('fs');
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const ROOT = path.resolve(__dirname, '../..');
const OUT = path.join(ROOT, 'src/assets/homepage');
const PUBLIC = path.join(ROOT, 'public');
const TUGAS = process.argv[2] || 'semua';
const BATAS_BYTE = 390 * 1024;
const TEMA = ['gelap', 'terang'];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Target dari PostGIS: SELECT id, st_x/st_y(st_transform(pusat_footprint, 4326)) FROM core.bangunan WHERE id = ...
//  HERO  : bangunan paling dekat ke pusat sebaran bangunan Bontang Kuala (pesisir), tinggi 6,025 m
//  CERITA: bangunan dengan luas tapak terbesar di Bontang Lestari (12.398 m2, tinggi 30,8 m; area industri/PLTU)
const HERO = { id: 'BTG-BLD-021482', lon: 117.506265, lat: 0.135325, jarak: 420, heading: 300, pitch: -35 };
const CERITA = { id: 'BTG-BLD-022464', lon: 117.495574, lat: 0.055056, jarak: 1000, heading: 200, pitch: -28 };

let browser;
async function bukaApp(w, h, dsf, tema, query = '') {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dsf });
  await ctx.addInitScript((t) => { try { localStorage.setItem('spectra.theme', t); } catch {} }, tema);
  await ctx.route('**/api/**', (r) => r.fulfill({ status: 500, contentType: 'text/plain', body: 'x' })); // render tidak bergantung pada backend
  const page = await ctx.newPage(); page.galat = [];
  page.on('pageerror', (e) => page.galat.push(String(e)));
  await page.goto(`${URL}/peta?debug=perf&mode=kualitas${query}`, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__spectra?.tileset, null, { timeout: 120000 });
  await page.addStyleTag({ content: '.cesium-performanceDisplay-defaultContainer { display: none !important; }' });
  await sleep(2000);
  return page;
}

async function sembunyikanUI(page) {
  await page.addStyleTag({ content: `
    #app header, #panel-kiri, #panel-kanan, nav[aria-label="Panel samping"], main > div.pointer-events-none { display: none !important; }
    main { position: fixed !important; inset: 0 !important; border: 0 !important; border-radius: 0 !important; z-index: 50 !important; }` });
  await page.evaluate(() => { window.dispatchEvent(new Event('resize')); const { viewer } = window.__spectra; viewer.resize(); viewer.scene.requestRender(); });
  await sleep(800);
}

async function setKamera(page, v) {
  await page.evaluate((v) => {
    const { viewer } = window.__spectra; const C = viewer.camera.position.constructor; const p = (v.pitch * Math.PI) / 180; const h = (v.heading * Math.PI) / 180;
    const rh = v.jarak * Math.cos(-p);
    const lat = v.lat - (rh * Math.cos(h)) / 111320; const lon = v.lon - (rh * Math.sin(h)) / (111320 * Math.cos((v.lat * Math.PI) / 180));
    viewer.camera.setView({ destination: C.fromDegrees(lon, lat, v.jarak * Math.sin(-p)), orientation: { heading: h, pitch: p, roll: 0 } });
    viewer.scene.requestRender();
  }, v);
  for (let i = 0; i < 120; i++) {
    const ok = await page.evaluate(() => { const { viewer, tileset } = window.__spectra; viewer.scene.requestRender(); return tileset.tilesLoaded && viewer.scene.globe.tilesLoaded; });
    if (ok && i > 5) break; await sleep(500);
  }
  await sleep(2500);
}

const infoKamera = (page) => page.evaluate(() => {
  const c = window.__spectra.viewer.camera; const g = c.positionCartographic; const D = 180 / Math.PI;
  return { lon: g.longitude * D, lat: g.latitude * D, tinggi_m: g.height, heading_derajat: c.heading * D, pitch_derajat: c.pitch * D, fov_vertikal_derajat: c.frustum.fovy * D };
});

// Bangunan di piksel tengah (atau sekitarnya); atribut dibaca dari tile.
const bangunanTengah = (page, targetId) => page.evaluate(async (targetId) => {
  const { viewer } = window.__spectra; const sc = viewer.scene; const cv = sc.canvas;
  const Cesium = await import(performance.getEntriesByType('resource').map((e) => e.name).find((n) => /deps\/cesium\.js/.test(n)));
  const cx = cv.clientWidth / 2, cy = cv.clientHeight / 2; let terakhir = null;
  for (const [dx, dy] of [[0, 0], [0, -12], [0, 12], [-12, 0], [12, 0], [0, -30], [0, 30], [-30, 0], [30, 0], [-30, -30], [30, 30]]) {
    sc.render(); const f = sc.pick(new Cesium.Cartesian2(cx + dx, cy + dy));
    if (f && typeof f.getPropertyIds === 'function') {
      const atribut = {}; for (const k of f.getPropertyIds()) atribut[k] = f.getProperty(k);
      terakhir = { offset_px: [dx, dy], atribut, kelurahan_slug_tile: (f.content?.url ?? '').match(/\/tiles\/([^/]+)\//)?.[1] ?? null };
      if (atribut.id === targetId) return { ...terakhir, cocok: true };
    }
  }
  return { ...(terakhir ?? {}), cocok: false };
}, targetId);

// PNG -> WebP di dalam Chromium (OffscreenCanvas); turunkan mutu sampai < 390 KB.
async function simpanWebp(page, png, berkas) {
  const b64 = png.toString('base64');
  const r = await page.evaluate(async ([b64, batas]) => {
    const bm = await createImageBitmap(await (await fetch(`data:image/png;base64,${b64}`)).blob());
    const c = new OffscreenCanvas(bm.width, bm.height); c.getContext('2d').drawImage(bm, 0, 0);
    for (let q = 0.86; q >= 0.4; q -= 0.06) {
      const blob = await c.convertToBlob({ type: 'image/webp', quality: q });
      if (blob.size < batas || q < 0.45) { const buf = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000)); return { b64: btoa(s), q, w: bm.width, h: bm.height, size: blob.size }; }
    }
  }, [b64, BATAS_BYTE]);
  fs.writeFileSync(path.join(OUT, berkas), Buffer.from(r.b64, 'base64'));
  console.log(`${berkas}: ${r.w}x${r.h}, ${(r.size / 1024).toFixed(0)} KB (mutu ${r.q.toFixed(2)})${r.size >= BATAS_BYTE ? ' MELEBIHI BATAS' : ''}`);
  return r;
}

async function hero() {
  const anotasi = { dibuat_pada: new Date().toISOString(), catatan: 'Dibuat oleh frontend/tests/browser/rekam_aset_homepage.cjs; atribut dari tile, target dari PostGIS.', target: HERO, render: {} };
  for (const tema of TEMA) {
    const page = await bukaApp(1440, 800, 2, tema);
    await page.getByRole('switch', { name: 'Batas kelurahan' }).click(); // garis batas dimatikan untuk hero
    await sembunyikanUI(page);
    await setKamera(page, { lon: HERO.lon, lat: HERO.lat, jarak: HERO.jarak, heading: HERO.heading, pitch: HERO.pitch });
    const b = await bangunanTengah(page, HERO.id);
    if (!b.cocok) throw new Error(`Bangunan di tengah frame bukan ${HERO.id} (pick: ${b.atribut?.id})`);
    anotasi.render[tema] = { berkas: `hero-${tema}.webp`, ukuran_piksel: '2880x1600', kamera: await infoKamera(page) };
    if (tema === TEMA[0]) anotasi.bangunan_di_tengah = { id: b.atribut.id, kelurahan_slug: b.kelurahan_slug_tile, atribut_tile: b.atribut, offset_px_dari_tengah: b.offset_px };
    await simpanWebp(page, await page.screenshot(), `hero-${tema}.webp`);
    if (tema === TEMA[0]) { // og-image 1200x630 (JPEG, kompatibel dengan pratinjau tautan)
      await page.setViewportSize({ width: 1200, height: 630 }); await sleep(1500);
      await page.evaluate(() => { window.dispatchEvent(new Event('resize')); window.__spectra.viewer.scene.requestRender(); }); await sleep(2500);
      fs.writeFileSync(path.join(PUBLIC, 'og-image.jpg'), await page.screenshot({ type: 'jpeg', quality: 82 }));
      console.log('og-image.jpg', (fs.statSync(path.join(PUBLIC, 'og-image.jpg')).size / 1024).toFixed(0), 'KB');
    }
    if (page.galat.length) console.log('galat halaman:', page.galat);
    await page.context().close();
  }
  fs.writeFileSync(path.join(OUT, 'hero-anotasi.json'), JSON.stringify(anotasi, null, 2));
}

async function cerita() {
  for (const tema of TEMA) {
    const page = await bukaApp(1440, 600, 2, tema);
    await page.getByRole('switch', { name: 'Batas kelurahan' }).click();
    await sembunyikanUI(page);
    await setKamera(page, { lon: CERITA.lon, lat: CERITA.lat, jarak: CERITA.jarak, heading: CERITA.heading, pitch: CERITA.pitch });
    await simpanWebp(page, await page.screenshot(), `cerita-${tema}.webp`);
    await page.context().close();
  }
}

async function viewer() {
  for (const tema of TEMA) {
    const page = await bukaApp(1600, 900, 1, tema);
    await setKamera(page, { lon: HERO.lon, lat: HERO.lat, jarak: 260, heading: HERO.heading, pitch: HERO.pitch });
    const b = await bangunanTengah(page, HERO.id);
    if (!b.cocok) throw new Error(`Bangunan di tengah frame bukan ${HERO.id}`);
    const box = await page.locator('#cesiumContainer').boundingBox();
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForSelector('#judul-objek', { timeout: 15000 });
    await sleep(2500); await page.mouse.move(5, 5); await sleep(800);
    await simpanWebp(page, await page.screenshot(), `viewer-${tema}.webp`);
    await page.context().close();
  }
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });
  if (['hero', 'og', 'semua'].includes(TUGAS)) await hero();
  if (['cerita', 'semua'].includes(TUGAS)) await cerita();
  if (['viewer', 'semua'].includes(TUGAS)) await viewer();
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
