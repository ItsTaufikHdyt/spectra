// Uji panel Aset 3D: bangunan 3D tidak dimuat saat dibuka, dinyalakan/dimatikan per kelurahan, dan terintegrasi.
//   node frontend/tests/browser/uji_aset3d.cjs     (butuh ./dev.sh; backend dipakai untuk jumlah bangunan dan kecamatan)
// Env: PLAYWRIGHT_DIR, CHROME_PATH, APP_URL, GPU_ARGS=swiftshader, SHOT_DIR (bawaan folder hasil/, di-ignore git)
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const SHOT = process.env.SHOT_DIR || path.join(__dirname, 'hasil');
require('fs').mkdirSync(SHOT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (nama, ok, info = '') => { hasil.push(ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${nama}${info ? '  ' + info : ''}`); };

let browser;
async function buka(query = '', { viewport = { width: 1440, height: 850 }, colorScheme = 'dark', init } = {}) {
  const ctx = await browser.newContext({ viewport, colorScheme });
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.tiles = []; page.err = [];
  page.on('request', (r) => { const m = r.url().match(/\/tiles\/(.+)$/); if (m) page.tiles.push(m[1].split('?')[0]); });
  page.on('pageerror', (e) => page.err.push(String(e)));
  const t0 = Date.now();
  await page.goto(`${URL}/peta${query}`, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__spectraPerf && document.querySelector('[data-uji="aset3d"] li[data-kelurahan]') , null, { timeout: 90000 });
  page.muatMs = Date.now() - t0;
  await sleep(2500);
  return page;
}
const jumlahTileset = (p) => p.evaluate(() => { const c = window.__spectra.viewer.scene.primitives; let n = 0; for (let i = 0; i < c.length; i++) if (c.get(i).tilesLoaded !== undefined) n++; return n; });
const ringkasan = (p) => p.locator('[data-uji="ringkasan-aset"]').innerText();
const baris = (p, slug) => p.locator(`[data-kelurahan="${slug}"]`);
const status = (p, slug) => baris(p, slug).locator('[data-uji="status"]').innerText();
const tunggu = (p, slug, st, ms = 60000) => p.waitForFunction(([s, v]) => document.querySelector(`[data-kelurahan="${s}"] [data-uji="status"]`)?.textContent.trim() === v, [slug, st], { timeout: ms });
const nonMaster = (p) => p.tiles.filter((t) => t !== 'master-tileset.json');

(async () => {
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });

  // 1. Saat dibuka: tidak ada tileset, tidak ada request /tiles/ selain master
  let p = await buka('?debug=perf');
  cek('dibuka: hanya master-tileset.json dibaca dari /tiles/', nonMaster(p).length === 0 && p.tiles.includes('master-tileset.json'), `${p.tiles.length} request: ${nonMaster(p).slice(0, 3)}`);
  cek('dibuka: 0 tileset di scene', (await jumlahTileset(p)) === 0);
  cek('dibuka: ringkasan "0 dari 15 kelurahan tampil"', /^0 dari 15 kelurahan tampil/.test(await ringkasan(p)), await ringkasan(p));
  cek('dibuka: petunjuk peta tampil dengan tombol', (await p.locator('[data-uji="petunjuk-aset"]').count()) === 1 && (await p.getByRole('button', { name: 'Buka panel Aset 3D' }).count()) === 1);
  cek('dibuka: peta dasar dan kontrol tetap normal', (await p.getByRole('button', { name: 'Perbesar' }).count()) === 1);
  await p.waitForFunction(() => document.querySelectorAll('[data-uji="aset3d"] h4').length > 0, null, { timeout: 15000 }).catch(() => {});
  cek('dibuka: dikelompokkan per kecamatan (3 judul)', (await p.locator('[data-uji="aset3d"] h4').count()) === 3, await p.locator('[data-uji="aset3d"] h4').allInnerTexts().then((t) => t.join(' | ')));
  cek('dibuka: baris menampilkan jumlah bangunan', /bangunan/.test(await baris(p, 'api_api').innerText()), (await baris(p, 'api_api').innerText()).replace(/\s+/g, ' '));
  const nama = await baris(p, 'tanjung_laut_indah').locator('p.line-clamp-2').getAttribute('title');
  cek('nama lengkap di tooltip dan aria-label sakelar', nama === 'Tanjung Laut Indah' && (await baris(p, 'tanjung_laut_indah').getByRole('switch').getAttribute('aria-label')) === 'Bangunan 3D Tanjung Laut Indah');
  cek('dibuka: tanpa galat halaman', !p.err.length, p.err.join('|'));
  console.log(`  waktu muat awal /peta sampai daftar siap: ${p.muatMs} ms`);
  await p.screenshot({ path: path.join(SHOT, 'aset3d-gelap-1440.png') });

  // 2. Nyalakan satu kelurahan
  await baris(p, 'api_api').getByRole('switch').click();
  await tunggu(p, 'api_api', 'tampil');
  const tAtas = nonMaster(p);
  cek('1 kelurahan: hanya request /tiles/api_api/', tAtas.length > 0 && tAtas.every((t) => t.startsWith('api_api/')), `${tAtas.length} request`);
  cek('1 kelurahan: 1 tileset di scene', (await jumlahTileset(p)) === 1);
  cek('1 kelurahan: ringkasan "1 dari 15" dan petunjuk hilang', /^1 dari 15/.test(await ringkasan(p)) && (await p.locator('[data-uji="petunjuk-aset"]').count()) === 0);

  // 3. Matikan: tileset dilepas dan destroy
  const hancur = await p.evaluate(() => { const c = window.__spectra.viewer.scene.primitives; for (let i = 0; i < c.length; i++) if (c.get(i).tilesLoaded !== undefined) { window.__ts = c.get(i); } return !!window.__ts; });
  await baris(p, 'api_api').getByRole('switch').click();
  await sleep(500);
  cek('dimatikan: tileset keluar dari scene dan di-destroy()', hancur && (await jumlahTileset(p)) === 0 && (await p.evaluate(() => window.__ts.isDestroyed())));
  cek('dimatikan: status "mati" dan petunjuk kembali', (await status(p, 'api_api')) === 'mati' && (await p.locator('[data-uji="petunjuk-aset"]').count()) === 1);

  // 4. Tombol petunjuk membuka panel (panel kiri ditutup dulu)
  await p.getByRole('button', { name: /Sembunyikan panel lapisan|Tampilkan panel lapisan/ }).first().click().catch(() => {});

  // 5. Nyalakan semua / matikan semua
  await p.locator('[data-uji="nyalakan-semua"]').click();
  await p.waitForFunction(() => /^15 dari 15/.test(document.querySelector('[data-uji="ringkasan-aset"]').textContent.trim()), null, { timeout: 120000 });
  cek('nyalakan semua: 15 tileset di scene', (await jumlahTileset(p)) === 15);
  await p.screenshot({ path: path.join(SHOT, 'aset3d-semua-gelap-1440.png') });
  await p.locator('[data-uji="matikan-semua"]').click();
  await sleep(800);
  cek('matikan semua: 0 tileset, ringkasan 0', (await jumlahTileset(p)) === 0 && /^0 dari 15/.test(await ringkasan(p)));

  // 6. Pilihan diingat, tetapi tidak dimuat otomatis
  await baris(p, 'kanaan').getByRole('switch').click(); await tunggu(p, 'kanaan', 'tampil');
  await baris(p, 'guntung').getByRole('switch').click(); await tunggu(p, 'guntung', 'tampil');
  await p.context().close();
  const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 850 } });
  await (async () => { const q = await ctx2.newPage(); await q.goto(`${URL}/peta`); await q.evaluate(() => localStorage.setItem('spectra.aset3d.pilihan', JSON.stringify(['kanaan', 'guntung']))); await q.close(); })();
  const q = await ctx2.newPage(); q.tiles = []; q.err = [];
  q.on('request', (r) => { const m = r.url().match(/\/tiles\/(.+)$/); if (m) q.tiles.push(m[1].split('?')[0]); });
  q.on('pageerror', (e) => q.err.push(String(e)));
  await q.goto(`${URL}/peta?debug=perf`, { waitUntil: 'load' });
  await q.waitForFunction(() => window.__spectraPerf && document.querySelector('[data-uji="pulihkan"]'), null, { timeout: 90000 });
  await sleep(2500);
  cek('dibuka ulang: pilihan tidak dimuat otomatis', nonMaster(q).length === 0 && (await jumlahTileset(q)) === 0);
  cek('dibuka ulang: tombol "Pulihkan pilihan terakhir (2 kelurahan)"', /\(2 kelurahan\)/.test(await q.locator('[data-uji="pulihkan"]').innerText()));
  await q.locator('[data-uji="pulihkan"]').click();
  await tunggu(q, 'kanaan', 'tampil'); await tunggu(q, 'guntung', 'tampil');
  cek('pulihkan: tepat 2 kelurahan menyala', (await jumlahTileset(q)) === 2 && /^2 dari 15/.test(await ringkasan(q)));
  // localStorage diblokir: tetap jalan dengan daftar kosong
  await q.context().close();
  const bl = await buka('?debug=perf', { init: "Object.defineProperty(window, 'localStorage', { get() { throw new Error('diblokir'); } });" });
  cek('localStorage diblokir: panel tetap jalan tanpa galat', (await bl.locator('[data-uji="pulihkan"]').count()) === 0 && !bl.err.length, bl.err.join('|'));
  await bl.context().close();

  // 7. ?kelurahan=<slug>: hanya kelurahan itu
  const k = await buka('?debug=perf&kelurahan=kanaan');
  await tunggu(k, 'kanaan', 'tampil');
  const tk = nonMaster(k);
  cek('?kelurahan=kanaan: hanya kanaan menyala dan hanya request kanaan', (await jumlahTileset(k)) === 1 && tk.length > 0 && tk.every((t) => t.startsWith('kanaan/')), `${tk.length} request`);
  cek('?kelurahan=kanaan: petunjuk tidak tampil', (await k.locator('[data-uji="petunjuk-aset"]').count()) === 0);

  // 8. Pencarian kelurahan menyalakan lalu terbang
  await k.getByRole('combobox', { name: 'Cari kelurahan' }).fill('Loktuan');
  await k.getByRole('option', { name: /Loktuan/ }).first().click();
  await tunggu(k, 'loktuan', 'tampil');
  cek('pencarian kelurahan: kelurahan itu menyala', (await jumlahTileset(k)) === 2);

  // 9. Klik bangunan memunculkan atribut
  await sleep(6000);
  const b = await k.locator('main canvas').first().boundingBox();
  let kena = false;
  for (const [dx, dy] of [[0, 0], [60, 40], [-60, 40], [90, -30], [-90, -30], [0, 90], [0, -90], [140, 60], [-140, 60]]) {
    await k.mouse.click(b.x + b.width / 2 + dx, b.y + b.height / 2 + dy); await sleep(900);
    if (await k.getByRole('heading', { name: /BTG-BLD-\d{6}/ }).count()) { kena = true; break; }
  }
  cek('klik bangunan pada kelurahan yang dinyalakan menampilkan atribut', kena);
  await k.screenshot({ path: path.join(SHOT, 'aset3d-klik-gelap-1440.png') });

  // 10. FPS diam = 0 setelah semuanya selesai dimuat
  const diam = () => k.evaluate(() => ({ frame: window.__spectraPerf().frames }));
  await sleep(10000);
  const a1 = await diam(); await sleep(5000); const a2 = await diam();
  cek('diam: 0 frame dalam 5 detik setelah pemuatan selesai', a2.frame === a1.frame, `${a2.frame - a1.frame} frame`);
  cek('tanpa galat halaman (alur lengkap)', !k.err.length, k.err.join('|'));
  await k.context().close();

  // 11. Tema terang + HP 360 px, tangkapan layar
  for (const [nm, cs, vp] of [['terang-1440', 'light', { width: 1440, height: 850 }], ['gelap-360', 'dark', { width: 360, height: 740 }], ['terang-360', 'light', { width: 360, height: 740 }]]) {
    const t = await buka('?debug=perf&kelurahan=kanaan', { colorScheme: cs, viewport: vp });
    if (vp.width < 600) {
      await t.getByRole('button', { name: /panel lapisan/i }).first().click().catch(() => {});
      await sleep(600);
    }
    await tunggu(t, 'kanaan', 'tampil').catch(() => {});
    const lebih = await t.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    cek(`[${nm}] tanpa gulir horizontal halaman`, !lebih);
    await t.screenshot({ path: path.join(SHOT, `aset3d-${nm}.png`) });
    await t.context().close();
  }

  // 12. Analisis: catatan bila bangunan berwarna belum tampil karena kelurahannya mati + tombol menyalakan
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 850 } });
    const a = await ctx.newPage(); a.err = [];
    a.on('pageerror', (e) => a.err.push(String(e)));
    const proses = { id: 1, status: 'terverifikasi', judul: 'Analisis: Banjir uji × Bangunan 3D', label: 'Bangunan di area genangan', jenis_target: 'bangunan', subkategori: 'banjir', sifat: 'kejadian', periode_label: '2024', lapisan: 'Banjir uji', skala: 25000, toleransi_m: 12.5, versi_metode: '3' };
    const angka = { ambang: 10, bersinggungan: 3, rentang: [2, 4], zona: { inti: 2, tepi: 1, sekitar: 1 }, pusat_di_dalam: 2, persen_minimal_ambang: 3, luas_bahaya_m2: 1000, luas_tumpang_m2: 500, luas_objek_terdampak_m2: 600, wilayah: { kecamatan: [], kelurahan: [{ kelurahan: 'Kanaan', bersinggungan: 2, rentang: [1, 3] }], rt: [] } };
    await a.route('**/api/analisis/**', (r) => { const u = r.request().url(); r.fulfill({ json: /ringkasan/.test(u) ? { ...proses, ...angka } : /warna/.test(u) ? { objek: { 'BTG-BLD-000001': ['inti', 90, []] } } : /gabungan/.test(u) ? { gabungan: [] } : { proses: [proses] } }); });
    await a.goto(`${URL}/peta?debug=perf`, { waitUntil: 'load' });
    await a.waitForFunction(() => document.querySelector('[data-uji="aset3d"] li[data-kelurahan]'), null, { timeout: 90000 });
    await a.getByRole('button', { name: 'Tampilkan analisis' }).click(); await sleep(800);
    await a.locator('[data-uji="pilih-bahaya"]').selectOption('1'); await sleep(1500);
    cek('analisis: catatan "belum tampil" dan tombol "Nyalakan kelurahan terdampak"', (await a.locator('[data-uji="catatan-tile-mati"]').count()) === 1 && (await a.getByRole('button', { name: 'Nyalakan kelurahan terdampak' }).count()) === 1);
    await a.getByRole('button', { name: 'Nyalakan kelurahan terdampak' }).click();
    await tunggu(a, 'kanaan', 'tampil');
    await sleep(500);
    cek('analisis: tombol menyalakan hanya kelurahan terdampak dan catatan hilang', (await jumlahTileset(a)) === 1 && (await a.locator('[data-uji="catatan-tile-mati"]').count()) === 0);
    cek('analisis: tanpa galat halaman', !a.err.length, a.err.join('|'));
    await ctx.close();
  }

  await browser.close();
  const gagal = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - gagal}/${hasil.length} lulus`);
  process.exit(gagal ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
