// Uji panel Analisis terhadap backend sungguhan berisi data uji (siapkan_data_uji_analisis.py). Lihat README.md.
//   APP_URL=http://localhost:3001 DATA=data.json TOKEN_FILE=token SHOT_DIR=... node frontend/tests/browser/uji_analisis.cjs
// Env tambahan: PLAYWRIGHT_DIR, CHROME_PATH, GPU_ARGS=swiftshader, GPU_BUSY, TANPA_FPS=1.
const fs = require('fs');
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3001';
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const D = JSON.parse(fs.readFileSync(process.env.DATA));
const TOKEN = fs.readFileSync(process.env.TOKEN_FILE, 'utf8').trim();
const SHOT = process.env.SHOT_DIR || path.join(__dirname, 'hasil');
const GPU_BUSY = process.env.GPU_BUSY || '/sys/class/drm/card1/device/gpu_busy_percent';
fs.mkdirSync(SHOT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (nama, ok, info = '') => { hasil.push(!!ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${nama}${info ? '  ' + info : ''}`); };

let browser;
async function buka(w, h, tema, mode = 'seimbang') {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, acceptDownloads: true });
  await ctx.addInitScript((t) => { try { localStorage.setItem('spectra.theme', t); } catch {} }, tema);
  const page = await ctx.newPage();
  page.log = { galat: [], url: [], badan: [], konsol: [] };
  page.on('pageerror', (e) => page.log.galat.push(String(e)));
  page.on('console', (m) => page.log.konsol.push(m.text()));
  page.on('request', (r) => page.log.url.push(r.url()));
  page.on('response', async (r) => { if (r.url().includes('/api/analisis')) page.log.badan.push(`${r.status()} ${r.url()} ${await r.text().catch(() => '')}`); });
  page.on('dialog', (d) => d.accept());
  await page.goto(`${URL}/peta?debug=perf&mode=${mode}`, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__spectra?.tileset, null, { timeout: 90000 });
  await sleep(2500);
  await page.evaluate(() => { for (const d of document.querySelectorAll('body > div')) if (d.style.position === 'fixed') d.remove(); });
  return page;
}
const bukaAnalisis = async (p) => {
  if (!(await p.locator('#panel-kanan').isVisible())) {
    const tombol = p.getByRole('button', { name: /Tampilkan (informasi objek|panel informasi)/ });
    await tombol.filter({ visible: true }).first().click();
  }
  await p.getByRole('tab', { name: 'Analisis' }).click();
  await sleep(1200);
};
const pilih = async (p, uji, nilai) => { await p.locator(`[data-uji="${uji}"]`).selectOption(String(nilai)); await sleep(2500); };
const panel = (p) => p.locator('#isi-analisis').innerText();
// true hanya bila gaya analisis aktif (gaya tema terang juga punya evaluateColor, tetapi berbasis conditions).
const warnaGaya = (p) => p.evaluate(() => !!window.__spectra.tileset.style?.color?.evaluateColor && !window.__spectra.tileset.style.style?.color?.conditions);

async function kontras(p, akar) {
  return p.evaluate((akar) => {
    const kanal = (s) => (s.match(/[\d.]+/g) || []).map(Number);
    const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
    const latar = (el) => { for (let e = el; e; e = e.parentElement) { const c = kanal(getComputedStyle(e).backgroundColor); if (c.length && c[3] !== 0) return c; } return [255, 255, 255]; };
    const buruk = [];
    for (const el of document.querySelector(akar).querySelectorAll('*')) {
      if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || el.closest('option, .sr-only, [disabled]') || !el.getClientRects().length) continue;
      const [a, b] = [lum(kanal(getComputedStyle(el).color)), lum(latar(el))].sort((x, y) => y - x);
      const k = (a + 0.05) / (b + 0.05);
      if (k < 4.5) buruk.push(`${k.toFixed(2)} "${el.textContent.trim().slice(0, 40)}"`);
    }
    return buruk;
  }, akar);
}

const gpu = () => { try { return Number(fs.readFileSync(GPU_BUSY, 'utf8')); } catch { return null; } };
async function ukur(p, putar) {
  if (putar) {
    p.evaluate(({ lon, lat }) => new Promise((res) => {
      const { viewer } = window.__spectra; const C = viewer.camera.position.constructor; const t0 = performance.now(); const R = 700; const pt = -35 * Math.PI / 180; const rh = R * Math.cos(-pt);
      const f = (t) => { const e = t - t0; if (e > 10000) return res(); const h = (e / 10000) * 2 * Math.PI;
        viewer.camera.setView({ destination: C.fromDegrees(lon - (rh * Math.sin(h)) / 111320, lat - (rh * Math.cos(h)) / 111320, R * Math.sin(-pt)), orientation: { heading: h, pitch: pt, roll: 0 } }); requestAnimationFrame(f); };
      requestAnimationFrame(f);
    }), { lon: D.pusat[0], lat: D.pusat[1] });
  }
  const f0 = await p.evaluate(() => window.__spectraPerf().frames); const t0 = Date.now(); const s = [];
  while (Date.now() - t0 < 10000) { s.push(gpu()); await sleep(500); }
  const f1 = await p.evaluate(() => window.__spectraPerf().frames);
  return { fps: +((f1 - f0) / ((Date.now() - t0) / 1000)).toFixed(1), gpu: s.some((x) => x == null) ? null : +(s.reduce((a, b) => a + b, 0) / s.length).toFixed(1) };
}
const dekat = async (p, R = 700, pitch = -35) => {
  await p.evaluate(({ lon, lat, R, pitch }) => {
    const { viewer } = window.__spectra; const C = viewer.camera.position.constructor; const pt = pitch * Math.PI / 180;
    viewer.camera.setView({ destination: C.fromDegrees(lon, lat - (R * Math.cos(-pt)) / 111320, R * Math.sin(-pt)), orientation: { heading: 0, pitch: pt, roll: 0 } }); viewer.scene.requestRender();
  }, { lon: D.pusat[0], lat: D.pusat[1], R, pitch });
  for (let i = 0; i < 60; i++) { if (await p.evaluate(() => { window.__spectra.viewer.scene.requestRender(); return window.__spectra.tileset.tilesLoaded; })) break; await sleep(500); }
  await sleep(1500);
};

(async () => {
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });

  // ---- publik, kedua tema ----
  for (const tema of ['terang', 'gelap']) {
    const p = await buka(1440, 900, tema);
    await bukaAnalisis(p);
    await pilih(p, 'pilih-bahaya', D.banjir_contoh);
    await dekat(p);
    let t = await panel(p);
    cek(`[${tema}] judul "Analisis: <bahaya> × Bangunan 3D"`, /Analisis: Banjir Kota Bontang Tahun 2024 × Bangunan 3D/.test(t));
    const utama = await p.locator('[data-uji="angka-utama"]').first().innerText();
    cek(`[${tema}] angka utama bersama rentang`, /^[\d.]+ \([\d.]+–[\d.]+\)$/.test(utama), utama);
    cek(`[${tema}] keterangan wajib lengkap`, ['Sumber', 'Periode pendataan', 'Skala', 'Metode', 'Waktu', 'indikatif', D.catatan].every((x) => t.includes(x)));
    cek(`[${tema}] pewarnaan aktif lewat evaluator (tanpa ekspresi daftar ID)`, await warnaGaya(p));
    cek(`[${tema}] publik: tanpa lencana draf atau tombol admin`, !/Draf —|Verifikasi|Arsipkan/.test(t));
    cek(`[${tema}] kontras teks panel >= 4,5:1`, !(await kontras(p, '#panel-kanan')).length, (await kontras(p, '#panel-kanan')).slice(0, 6).join(' | '));
    await p.screenshot({ path: path.join(SHOT, `publik-${tema}-1440.png`) });
    const [unduhan] = await Promise.all([p.waitForEvent('download'), p.getByRole('button', { name: 'Unduh CSV' }).click()]);
    const csv = fs.readFileSync(await unduhan.path(), 'utf8');
    cek(`[${tema}] unduh CSV`, csv.startsWith('id,zona,persen') && csv.includes('catatan_publik'), unduhan.suggestedFilename());

    await p.locator('#isi-analisis').getByText('50%', { exact: true }).click(); await sleep(2500);
    cek(`[${tema}] ambang 50% mengubah definisi persen; angka utama tetap`, (await panel(p)).includes('Tertutup minimal 50%') && (await p.locator('[data-uji="angka-utama"]').first().innerText()) === utama);

    // T1: pada setiap ambang, tidak ada fitur tile yang bersinggungan berwarna asli
    await dekat(p, 700);
    for (const a of [1, 10, 25, 50]) {
      await p.locator('#isi-analisis').getByText(`${a}%`, { exact: true }).click(); await sleep(2500);
      const r = await p.evaluate(async ([id, a]) => {
        const w = (await (await fetch(`/api/analisis/proses/${id}/warna?ambang=${a}`)).json()).objek;
        const asli = window.__spectra.tileset.style.color.evaluateColor({ getProperty: () => 'tidak-ada' }, window.__spectra.viewer.scene.backgroundColor.clone()).toCssHexString();
        let kena = 0, salah = 0, bawah = 0;
        for (const tile of window.__spectra.tileset._selectedTiles) {
          for (let i = 0; i < (tile.content.featuresLength || 0); i++) {
            const f = tile.content.getFeature(i); const o = w[f.getProperty('id')];
            if (!o || o[0] === 'sekitar') continue;
            kena++; const hex = f.color.toCssHexString();
            if (hex === asli) salah++;
            if (o[1] < a - 1e-9) { bawah++; if (hex.toUpperCase() !== '#2563EB') salah++; }
          }
        }
        return { kena, salah, bawah };
      }, [D.banjir_contoh, a]);
      cek(`[${tema}] T1 ambang ${a}%: semua fitur bersinggungan berwarna`, r.kena > 100 && r.salah === 0, JSON.stringify(r));
    }
    await p.locator('#isi-analisis').getByText('10%', { exact: true }).click(); await sleep(2500);
    const chip = await p.locator('main [data-uji="chip"]').innerText();
    cek(`[${tema}] chip di peta: judul dan ambang`, /Pewarnaan aktif: Analisis: Banjir Kota Bontang Tahun 2024 × Bangunan 3D/.test(chip) && chip.includes('ambang 10%'), chip);

    // kartu bangunan: klik tengah layar pada bangunan zona inti
    await p.getByRole('radio', { name: '10%' }).check({ force: true }); await sleep(2500);
    await dekat(p, 90, -89);
    const b = await p.locator('#cesiumContainer').boundingBox();
    const fitur = await p.evaluate(([x, y]) => {
      const f = window.__spectra.viewer.scene.pick({ x, y });
      return f?.getProperty ? { id: f.getProperty('id'), warna: f.color.toCssHexString().toUpperCase() } : null;
    }, [b.width / 2, b.height / 2]);
    cek(`[${tema}] fitur bangunan di peta berwarna zona inti`, fitur?.id === D.bangunan && fitur.warna === '#9F1239', JSON.stringify(fitur));
    let ada = false;
    for (const [dx, dy] of [[0, 0], [8, 0], [0, 8], [-8, 0], [0, -8], [20, 20], [-20, -20]]) {
      await p.mouse.click(b.x + b.width / 2 + dx, b.y + b.height / 2 + dy); await sleep(1800);
      if (await p.locator('#judul-profil').count()) { ada = true; break; }
    }
    const kartu = ada ? await p.locator('#panel-kanan').innerText() : '';
    cek(`[${tema}] klik bangunan: profil bahaya, periode banjir, zona, catatan indikatif`, ada && /Periode pendataan banjir yang mengenainya:/.test(kartu) && /Zona (inti|tepi) · [\d,]+% tapak — di (atas|bawah) ambang 10%/.test(kartu) && /indikatif/.test(kartu));
    cek(`[${tema}] legenda memuat judul hasil dan ambang`, /Analisis: Banjir Kota Bontang Tahun 2024 × Bangunan 3D · ambang 10% — Zona keyakinan/.test(kartu));
    await p.screenshot({ path: path.join(SHOT, `kartu-bangunan-${tema}-1440.png`) });
    cek(`[${tema}] kontras kartu bangunan >= 4,5:1`, ada && !(await kontras(p, '#judul-profil')).length);

    // deret kejadian dan multi-bahaya
    await bukaAnalisis(p);
    await p.getByRole('button', { name: 'Deret banjir' }).click(); await sleep(500);
    await pilih(p, 'pilih-gabungan', D.gabungan.deret_kejadian); await dekat(p, 1500);
    t = await panel(p);
    cek(`[${tema}] deret: legenda 0/1/2–3/4+ dari 7 periode`, t.includes('dari 7 periode pendataan') && ['Tidak bersinggungan (warna asli)', 'di bawah ambang 10%', '2–3', '4+'].every((x) => t.includes(x)));
    cek(`[${tema}] deret: angka berentang`, /[\d.]+ \([\d.]+–[\d.]+\) bangunan, minimal 1 periode/.test(t));
    cek(`[${tema}] deret: kontras`, !(await kontras(p, '#panel-kanan')).length, (await kontras(p, '#panel-kanan')).slice(0, 6).join(' | '));
    await p.screenshot({ path: path.join(SHOT, `deret-${tema}-1440.png`) });
    await p.getByRole('button', { name: 'Multi-bahaya' }).click(); await sleep(500);
    await pilih(p, 'pilih-gabungan', D.gabungan.multi_bahaya);
    t = await panel(p);
    cek(`[${tema}] multi-bahaya: profil bukan skor; karhutla = kebakaran hutan dan lahan`, t.includes('bukan skor') && t.includes('Area rawan kebakaran hutan dan lahan') && !/karhutla/i.test(t));

    // fasilitas
    await p.getByRole('button', { name: 'Satu bahaya' }).click();
    await p.getByLabel('Target').selectOption('Sebaran Posyandu di Kota Bontang'); await sleep(400);
    await pilih(p, 'pilih-bahaya', D.fasilitas);
    t = await panel(p);
    cek(`[${tema}] target fasilitas: daftar + status kaitan; label area rawan karhutla`, /kaitan bangunan: (tepat|perkiraan|tinjau)/.test(t) && t.includes('area rawan kebakaran hutan dan lahan'));
    await p.locator('#isi-analisis li button', { hasText: /\(BTG-BLD-\d{6}\)/ }).first().click(); await sleep(3000);
    cek(`[${tema}] klik fasilitas menyorot bangunan`, await warnaGaya(p));
    await p.screenshot({ path: path.join(SHOT, `fasilitas-${tema}-1440.png`) });

    // sedang diperbarui
    await p.getByLabel('Target').selectOption('Sebaran Klinik di Kota Bontang'); await sleep(400);
    await pilih(p, 'pilih-bahaya', D.ditarik);
    t = await panel(p);
    cek(`[${tema}] hasil ditarik: "Sedang diperbarui" tanpa angka dan tanpa warna`, t.includes('Sedang diperbarui') && !(await p.locator('[data-uji="angka-utama"]').count()) && !(await warnaGaya(p)));
    await p.screenshot({ path: path.join(SHOT, `diperbarui-${tema}-1440.png`) });

    // network: draf tidak pernah sampai ke browser publik
    const badan = p.log.badan.join('\n');
    const bocor = new RegExp(`"id": ?${D.draf}[,}]|"status": ?"draf"|/proses/${D.draf}/|"id": ?${D.gabungan.draf},`);
    cek(`[${tema}] network publik: tidak ada draf`, !bocor.test(badan) && p.log.badan.length > 10, `${p.log.badan.length} respons`);
    const langsung = await p.evaluate(async (d) => Promise.all([`/proses/${d.draf}/ringkasan`, `/proses/${d.draf}/warna`, `/gabungan/${d.gabungan.draf}/warna`].map(async (u) => (await fetch('/api/analisis' + u)).status)), D);
    cek(`[${tema}] permintaan langsung ke draf = 404`, langsung.every((s) => s === 404), langsung.join(','));
    cek(`[${tema}] browser tidak memanggil geoportal`, !p.log.url.some((u) => u.includes('geoportal.bontangkota')));
    cek(`[${tema}] tanpa galat halaman`, !p.log.galat.length, p.log.galat.join('|'));
    await p.context().close();
  }

  // ---- keyboard ----
  {
    const p = await buka(1440, 900, 'terang');
    await p.getByRole('button', { name: /Tampilkan informasi objek/ }).focus(); await p.keyboard.press('Enter'); await sleep(500);
    await p.getByRole('tab', { name: 'Peta dan objek' }).focus(); await p.keyboard.press('ArrowRight'); await sleep(1200);
    cek('keyboard: panah membuka tab Analisis', (await p.getByRole('tab', { name: 'Analisis' }).getAttribute('aria-selected')) === 'true');
    const fokus = () => p.evaluate(() => { const e = document.activeElement; return `${e.tagName}:${e.getAttribute('data-uji') || e.type || ''}:${e.textContent.trim().slice(0, 20)}`; });
    const jalan = async (re, maks = 40) => { for (let i = 0; i < maks; i++) { await p.keyboard.press('Tab'); if (re.test(await fokus())) return true; } return false; };
    cek('keyboard: Tab mencapai pilihan bahaya', await jalan(/SELECT:pilih-bahaya/));
    await p.locator('[data-uji="pilih-bahaya"]').selectOption(String(D.banjir_contoh)); await sleep(2500);
    cek('keyboard: Tab mencapai ambang (radio)', await jalan(/INPUT:radio/));
    await p.keyboard.press('ArrowRight'); await sleep(1500);
    cek('keyboard: panah mengganti ambang', await p.getByRole('radio', { name: '25%' }).isChecked());
    cek('keyboard: Tab mencapai Unduh CSV', await jalan(/BUTTON.*Unduh CSV/, 60));
    cek('keyboard: fokus terlihat', await p.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== 'none'));
    await p.context().close();
  }

  // ---- admin, kedua tema ----
  for (const tema of ['terang', 'gelap']) {
    const p = await buka(1440, 900, tema);
    await bukaAnalisis(p);
    await p.getByText('Mode admin', { exact: true }).click(); await sleep(400);
    await p.locator('[data-uji="token"]').fill('x'.repeat(40)); await p.getByRole('button', { name: 'Masuk' }).click(); await sleep(1200);
    cek(`[${tema}] token salah ditolak`, (await panel(p)).includes('Token admin salah'));
    await p.locator('[data-uji="token"]').fill(TOKEN); await p.getByRole('button', { name: 'Masuk' }).click(); await sleep(3000);
    let t = await panel(p);
    cek(`[${tema}] admin melihat draf dan antrean`, t.includes(`#${D.draf} `) && t.includes('Antrean'));
    await p.locator('[data-uji="oleh"]').fill('Uji Browser');
    await p.getByLabel('Target').first().selectOption('Sebaran Klinik di Kota Bontang'); await sleep(400);
    await pilih(p, 'pilih-bahaya', D.draf);
    cek(`[${tema}] hasil draf berlabel "Draf — belum diverifikasi"`, (await panel(p)).includes('Draf — belum diverifikasi'));
    const lapisanBahaya = p.getByRole('group', { name: 'Jalankan analisis' }).getByLabel('Bahaya');
    const nilai = await lapisanBahaya.locator('option', { hasText: 'Tahun 2024' }).getAttribute('value');
    await lapisanBahaya.selectOption(nilai);
    await p.getByRole('button', { name: 'Tinjau sebelum menjalankan' }).click(); await sleep(3000);
    const konfirmasi = await p.getByRole('region', { name: 'Konfirmasi analisis' }).innerText();
    cek(`[${tema}] kartu konfirmasi lengkap + peta mini`, ['Kategori', 'Abstrak', 'Geometri', 'Jumlah fitur', 'Periode', 'Skala', 'Contoh atribut'].every((x) => konfirmasi.includes(x)) && (await p.locator('[aria-label="Konfirmasi analisis"] svg path').count()) > 0);
    await p.getByRole('region', { name: 'Konfirmasi analisis' }).scrollIntoViewIfNeeded();
    await p.screenshot({ path: path.join(SHOT, `admin-${tema}-1440.png`) });
    cek(`[${tema}] kontras mode admin >= 4,5:1`, !(await kontras(p, '#panel-kanan')).length, (await kontras(p, '#panel-kanan')).slice(0, 6).join(' | '));
    cek(`[${tema}] token tidak ada di URL, konsol, localStorage`, !p.log.url.some((u) => u.includes(TOKEN)) && !p.log.konsol.some((x) => x.includes(TOKEN)) && !(await p.evaluate((t) => JSON.stringify(localStorage).includes(t) || location.href.includes(t), TOKEN)));
    cek(`[${tema}] token hanya di sessionStorage`, await p.evaluate((t) => sessionStorage.getItem('spectra.analisis.token') === t, TOKEN));
    await p.locator('[data-uji="keluar"]').click(); await sleep(2500);
    t = await panel(p);
    cek(`[${tema}] keluar: token terhapus, draf hilang dari layar dan peta`, !(await p.evaluate(() => sessionStorage.getItem('spectra.analisis.token'))) && !t.includes('Draf —') && !t.includes(`#${D.draf} `) && !(await warnaGaya(p)));
    cek(`[${tema}] admin: tanpa galat halaman`, !p.log.galat.length, p.log.galat.join('|'));
    await p.context().close();
  }

  // ---- HP 360 px ----
  for (const tema of ['terang', 'gelap']) {
    const p = await buka(360, 780, tema);
    await bukaAnalisis(p);
    await pilih(p, 'pilih-bahaya', D.banjir_contoh);
    const lebar = await p.evaluate(() => ({ halaman: document.documentElement.scrollWidth, panel: [document.getElementById('panel-kanan').scrollWidth, document.getElementById('panel-kanan').clientWidth] }));
    cek(`[${tema}] 360 px: tanpa geser mendatar`, lebar.halaman <= 360 && lebar.panel[0] <= lebar.panel[1], JSON.stringify(lebar));
    await p.screenshot({ path: path.join(SHOT, `publik-${tema}-360.png`) });
    await p.getByRole('button', { name: 'Deret banjir' }).click(); await sleep(400);
    await pilih(p, 'pilih-gabungan', D.gabungan.deret_kejadian);
    await p.screenshot({ path: path.join(SHOT, `deret-${tema}-360.png`) });
    await p.getByText('Mode admin', { exact: true }).click(); await sleep(300);
    await p.locator('[data-uji="token"]').fill(TOKEN); await p.getByRole('button', { name: 'Masuk' }).click(); await sleep(3000);
    await p.locator('[data-uji="keluar"]').scrollIntoViewIfNeeded();
    cek(`[${tema}] 360 px mode admin: tanpa geser mendatar`, await p.evaluate(() => { const e = document.getElementById('panel-kanan'); return e.scrollWidth <= e.clientWidth; }));
    await p.screenshot({ path: path.join(SHOT, `admin-${tema}-360.png`) });
    await p.getByRole('tab', { name: 'Peta dan objek' }).click();
    await p.context().close();
  }

  // ---- FPS: tanpa vs dengan pewarnaan 3.000+ bangunan ----
  if (!process.env.TANPA_FPS) {
    for (const mode of ['hemat', 'seimbang']) {
      const p = await buka(1400, 850, 'terang', mode);
      await dekat(p); await sleep(3000);
      const tutup = await ukur(p, false);
      cek(`[${mode}] diam, panel tertutup: 0 fps`, tutup.fps === 0, `${tutup.fps}`);
      await bukaAnalisis(p); await dekat(p); await sleep(3000);
      const dasar = { diam: await ukur(p, false), putar: await ukur(p, true) };
      await dekat(p);
      await pilih(p, 'pilih-bahaya', D.karhutla); await sleep(6000); await dekat(p); await sleep(3000);
      const warna = { diam: await ukur(p, false), putar: await ukur(p, true) };
      console.log(`FPS ${mode} (${D.jumlah_warna} objek): tanpa ${JSON.stringify(dasar)} | dengan ${JSON.stringify(warna)}`);
      cek(`[${mode}] FPS memutar tidak turun > 5% dari tanpa pewarnaan`, warna.putar.fps >= dasar.putar.fps * 0.95, `${dasar.putar.fps} -> ${warna.putar.fps}`);
      cek(`[${mode}] diam, panel analisis terbuka: 0 fps`, dasar.diam.fps === 0, `${dasar.diam.fps}`);
      cek(`[${mode}] diam, pewarnaan aktif: 0 fps`, warna.diam.fps === 0, `${warna.diam.fps}`);
      await p.context().close();
    }
  }

  // ---- banding, pengganti, dan penarikan saat halaman terbuka (MENGUBAH data uji: siapkan ulang untuk putaran berikutnya) ----
  {
    const api = async (u, body, method = 'POST') => (await fetch(`${URL}/api/analisis${u}`, { method: body === null ? 'GET' : method, headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' }, body: body === null ? undefined : JSON.stringify(body) })).json();
    const lapisan = (await api('/lapisan', null)).lapisan;
    const l2024 = lapisan.find((l) => /Tahun 2024/.test(l.judul)).id;
    const baru = (await api('/proses', { oleh: 'uji', bahaya: l2024 })).id;
    for (let i = 0; i < 60; i++) { if ((await api(`/proses/${baru}/ringkasan`, null)).status === 'draf') break; await sleep(2000); }

    const p = await buka(1440, 900, 'terang');
    await bukaAnalisis(p);
    await pilih(p, 'pilih-bahaya', D.banjir_contoh);
    await p.getByText('Mode admin', { exact: true }).click(); await p.locator('[data-uji="token"]').fill(TOKEN); await p.getByRole('button', { name: 'Masuk' }).click(); await sleep(3000);
    await p.getByRole('button', { name: `Banding dengan #${D.banjir_contoh}` }).click(); await sleep(2000);
    await p.getByRole('button', { name: 'Tampilkan di peta' }).click(); await sleep(2000);
    const t = await panel(p);
    const chipBanding = await p.locator('main [data-uji="chip"]').innerText();
    cek('banding: spanduk eksplisit, angka hasil lain disembunyikan, chip "Banding" berstatus Draf', /Mode banding versi \(Draf\)/.test(t) && !(await p.locator('[data-uji="angka-utama"]').count()) && /Banding versi/.test(chipBanding) && /Draf/.test(chipBanding), chipBanding);
    await p.screenshot({ path: path.join(SHOT, 'banding-terang-1440.png') });
    await p.getByRole('button', { name: 'Keluar mode banding' }).click(); await sleep(1500);
    cek('banding: keluar mengembalikan hasil', (await p.locator('[data-uji="angka-utama"]').count()) > 0);
    await p.locator('[data-uji="keluar"]').click(); await sleep(2500);

    // pengganti: publik melihat hasil lama, panel ditutup, lalu pengganti diverifikasi
    await pilih(p, 'pilih-bahaya', D.banjir_contoh);
    await p.getByRole('button', { name: /Sembunyikan informasi/ }).first().click(); await sleep(500);
    cek('panel ditutup: chip tetap terlihat', await p.locator('main [data-uji="chip"]').isVisible());
    await api(`/proses/${baru}/verifikasi`, { oleh: 'uji' });
    await sleep(36000);
    const info = await p.locator('main [data-uji="pemberitahuan"]').innerText().catch(() => '');
    cek('pengganti terverifikasi: hasil baru dipakai dalam satu periode periksa', /menampilkan hasil terbaru/.test(info) && (await warnaGaya(p)), info);

    // penarikan: seketika di API, warna hilang pada pemeriksaan berikutnya
    const r = await fetch(`${URL}/api/analisis/proses/${baru}/arsipkan`, { method: 'POST', headers: { Authorization: `Bearer ${TOKEN}` } });
    cek('penarikan berlaku seketika (200, bukan antrean)', r.status === 200 && (await fetch(`${URL}/api/analisis/proses/${baru}/warna`)).status === 404, `${r.status}`);
    await sleep(36000);
    const info2 = await p.locator('main [data-uji="pemberitahuan"]').innerText().catch(() => '');
    cek('hasil ditarik saat panel tertutup: warna dan chip hilang, ada pemberitahuan', !(await warnaGaya(p)) && !(await p.locator('main [data-uji="chip"]').count()) && /ditarik atau sedang diperbarui/.test(info2), info2);
    await p.screenshot({ path: path.join(SHOT, 'ditarik-terang-1440.png') });
    cek('tanpa galat halaman', !p.log.galat.length, p.log.galat.join('|'));
    await p.context().close();

    // × pada chip menghapus pewarnaan
    const q = await buka(390, 780, 'gelap');
    await bukaAnalisis(q); await pilih(q, 'pilih-bahaya', D.karhutla); await sleep(3000);
    await q.getByRole('tab', { name: 'Peta dan objek' }).click(); await sleep(500);
    cek('HP: chip terlihat di laci saat pindah tab', await q.locator('#panel-kanan [data-uji="chip"]').isVisible());
    await q.screenshot({ path: path.join(SHOT, 'chip-gelap-390.png') });
    await q.locator('#panel-kanan [data-uji="chip"]').getByRole('button', { name: 'Hapus pewarnaan' }).click(); await sleep(1500);
    cek('× pada chip menghapus pewarnaan', !(await warnaGaya(q)) && !(await q.locator('[data-uji="chip"]').count()));
    await q.context().close();
  }

  await browser.close();
  const gagal = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - gagal}/${hasil.length} lulus`);
  process.exit(gagal ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
