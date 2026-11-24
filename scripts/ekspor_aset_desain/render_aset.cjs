// Paket aset desain homepage, bagian RENDER: hero, per kelurahan, tangkapan UI. Chromium headless dengan GPU nyata.
//   ./dev.sh                                    # frontend :3000 + backend :8100 harus jalan
//   data-pipeline/.venv/bin/python scripts/ekspor_aset_desain/siapkan_kamera.py   # -> kamera.json
//   node scripts/ekspor_aset_desain/render_aset.cjs [hero|kelurahan|ui|semua] [--keluar DIR]
// Env: APP_URL (http://localhost:3000), PLAYWRIGHT_DIR, CHROME_PATH, GPU_ARGS=swiftshader.
// Mode tampilan "kualitas" dipakai agar resolusi native (devicePixelRatio 2) dan detail tertinggi. Atribusi basemap (Esri/OSM) dibiarkan tampil.
const fs = require('fs');
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const args = process.argv.slice(2);
const KELUAR = args.includes('--keluar') ? args[args.indexOf('--keluar') + 1] : '/mnt/itstaufikhdyt/Programming/Design/spectra/aset-spectra';
const REPO = path.resolve(__dirname, '../..');
if (path.resolve(KELUAR) === REPO || path.resolve(KELUAR).startsWith(REPO + path.sep)) { console.error('--keluar tidak boleh di dalam repo: skrip ini hanya membaca repo dan menulis paket di luarnya'); process.exit(1); }
const TUGAS = args.find((a) => ['hero', 'kelurahan', 'ui', 'semua'].includes(a)) || 'semua';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const KAM = JSON.parse(fs.readFileSync(path.join(KELUAR, 'kamera.json'), 'utf8'));
const TEMA = ['gelap', 'terang'];

let browser;
async function bukaApp(w, h, dsf, tema) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dsf });
  await ctx.addInitScript((t) => { try { localStorage.setItem('spectra.theme', t); } catch {} }, tema);
  const page = await ctx.newPage(); page.galat = [];
  page.on('pageerror', (e) => page.galat.push(String(e)));
  await page.goto(`${URL}/peta?debug=perf&mode=kualitas`, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__spectra?.tileset, null, { timeout: 120000 });
  await sleep(2000);
  await page.addStyleTag({ content: '.cesium-performanceDisplay-defaultContainer { display: none !important; }' }); // tampilan FPS bawaan Cesium (dari ?debug=perf)
  return page;
}

// Sembunyikan UI aplikasi (hanya lewat CSS di halaman; kode aplikasi tidak diubah) dan jadikan peta layar penuh tanpa sudut.
async function sembunyikanUI(page) {
  await page.addStyleTag({ content: `
    #app header, #panel-kiri, #panel-kanan, nav[aria-label="Panel samping"], main > div.pointer-events-none { display: none !important; }
    main { position: fixed !important; inset: 0 !important; border: 0 !important; border-radius: 0 !important; z-index: 50 !important; }` });
  await page.evaluate(() => { window.dispatchEvent(new Event('resize')); const { viewer } = window.__spectra; viewer.resize(); viewer.scene.requestRender(); });
  await sleep(800);
}

async function setKamera(page, v) {
  await page.evaluate((v) => {
    const { viewer } = window.__spectra; const C = viewer.camera.position.constructor; const p = (v.pitch_derajat * Math.PI) / 180; const h = (v.heading_derajat * Math.PI) / 180;
    const rh = v.jarak_kamera_m * Math.cos(-p);
    const lat = v.lat - (rh * Math.cos(h)) / 111320; const lon = v.lon - (rh * Math.sin(h)) / (111320 * Math.cos((v.lat * Math.PI) / 180));
    viewer.camera.setView({ destination: C.fromDegrees(lon, lat, v.jarak_kamera_m * Math.sin(-p)), orientation: { heading: h, pitch: p, roll: 0 } });
    viewer.scene.requestRender();
  }, v);
  for (let i = 0; i < 120; i++) { // tileset 3D dan imagery globe selesai
    const ok = await page.evaluate(() => { const { viewer, tileset } = window.__spectra; viewer.scene.requestRender(); return tileset.tilesLoaded && viewer.scene.globe.tilesLoaded; });
    if (ok && i > 5) break; await sleep(500);
  }
  await sleep(2500);
}

const infoKamera = (page) => page.evaluate(() => {
  const c = window.__spectra.viewer.camera; const g = c.positionCartographic; const D = 180 / Math.PI;
  return { lon: g.longitude * D, lat: g.latitude * D, tinggi_m: g.height, heading_derajat: c.heading * D, pitch_derajat: c.pitch * D, roll_derajat: c.roll * D,
           fov_vertikal_derajat: c.frustum.fovy * D, resolusi: `${window.__spectra.viewer.scene.canvas.width}x${window.__spectra.viewer.scene.canvas.height}` };
});

// Bangunan di tengah frame: pick di piksel tengah; bila meleset, cari spiral kecil di sekitarnya.
async function bangunanTengah(page, targetId) {
  return page.evaluate(async (targetId) => {
    const { viewer } = window.__spectra; const sc = viewer.scene; const cv = sc.canvas;
    const Cesium = await import(performance.getEntriesByType('resource').map((e) => e.name).find((n) => /deps\/cesium\.js/.test(n)));
    const cx = cv.clientWidth / 2, cy = cv.clientHeight / 2; const hasil = [];
    for (const [dx, dy] of [[0, 0], [0, -12], [0, 12], [-12, 0], [12, 0], [0, -30], [0, 30], [-30, 0], [30, 0], [-30, -30], [30, 30]]) {
      sc.render(); const f = sc.pick(new Cesium.Cartesian2(cx + dx, cy + dy));
      if (f && typeof f.getPropertyIds === 'function') {
        const atr = {}; for (const k of f.getPropertyIds()) atr[k] = f.getProperty(k);
        hasil.push({ offset_px: [dx, dy], atribut_tile: atr });
        if (atr.id === targetId) break;
      }
    }
    return hasil;
  }, targetId);
}

async function hero() {
  const t = KAM.hero; const anotasi = { dibuat_pada: new Date().toISOString(), target_postgis: t, render: {} };
  for (const tema of TEMA) {
    const page = await bukaApp(1440, 800, 2, tema);
    await page.getByRole('switch', { name: 'Batas kelurahan' }).click(); // garis batas dimatikan untuk hero
    await sembunyikanUI(page);
    await setKamera(page, t);
    const pick = await bangunanTengah(page, t.id);
    const ketemu = pick.find((p) => p.atribut_tile.id === t.id);
    anotasi.render[tema] = { berkas: `hero-${tema}.png`, ukuran_piksel: '2880x1600', kamera: await infoKamera(page), bangunan_di_tengah: ketemu ? { terkonfirmasi_pick: true, offset_px_dari_tengah: ketemu.offset_px, atribut_tile: ketemu.atribut_tile } : { terkonfirmasi_pick: false, pick_terdekat: pick[0] ?? null } };
    if (tema === TEMA[0]) { // posisi layar bangunan target (untuk anotasi), dalam piksel gambar akhir
      anotasi.posisi_target_piksel = await page.evaluate(async (t) => {
        const { viewer } = window.__spectra; const Cesium = await import(performance.getEntriesByType('resource').map((e) => e.name).find((n) => /deps\/cesium\.js/.test(n)));
        const p = viewer.scene.cartesianToCanvasCoordinates(Cesium.Cartesian3.fromDegrees(t.lon, t.lat, t.tinggi_m / 2)); const dpr = window.devicePixelRatio;
        return p ? { x: Math.round(p.x * dpr), y: Math.round(p.y * dpr), catatan: 'titik tengah footprint pada setengah tinggi bangunan, piksel gambar 2880x1600' } : null;
      }, t);
    }
    await page.screenshot({ path: path.join(KELUAR, `hero-${tema}.png`) });
    console.log('hero', tema, anotasi.render[tema].bangunan_di_tengah.terkonfirmasi_pick ? 'bangunan terkonfirmasi' : 'PICK TIDAK COCOK', page.galat.length ? page.galat : '');
    await page.context().close();
  }
  fs.writeFileSync(path.join(KELUAR, 'hero-anotasi.json'), JSON.stringify(anotasi, null, 2));
}

async function kelurahan() {
  fs.mkdirSync(path.join(KELUAR, 'kelurahan'), { recursive: true });
  for (const tema of TEMA) {
    const page = await bukaApp(1200, 800, 1, tema);
    await sembunyikanUI(page);
    for (const [slug, v] of Object.entries(KAM.kelurahan)) {
      await setKamera(page, v);
      await page.screenshot({ path: path.join(KELUAR, 'kelurahan', `${slug}-${tema}.png`) });
      console.log('kelurahan', slug, tema);
    }
    if (page.galat.length) console.log('galat halaman:', page.galat);
    await page.context().close();
  }
}

async function ui() {
  const t = KAM.hero;
  for (const tema of TEMA) {
    const page = await bukaApp(1440, 900, 2, tema);
    await setKamera(page, { ...t, jarak_kamera_m: 260 });
    await bangunanTengah(page, t.id); // pastikan tile fitur siap di-pick
    const box = await page.locator('#cesiumContainer').boundingBox();
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForSelector('#judul-objek', { timeout: 15000 });
    await sleep(2500); await page.mouse.move(5, 5); await sleep(800);
    const id = await page.locator('#judul-objek').innerText();
    await page.screenshot({ path: path.join(KELUAR, `ui-viewer-${tema}.png`) });
    console.log('ui', tema, 'terpilih:', id, page.galat.length ? page.galat : '');
    await page.context().close();
  }
}

(async () => {
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });
  if (TUGAS === 'hero' || TUGAS === 'semua') await hero();
  if (TUGAS === 'ui' || TUGAS === 'semua') await ui();
  if (TUGAS === 'kelurahan' || TUGAS === 'semua') await kelurahan();
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
