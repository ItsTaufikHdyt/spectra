// Uji homepage "/" dan transisi ke "/peta" di Chromium headless. Lihat README.md di folder ini.
//   node frontend/tests/browser/uji_homepage.cjs                       # dev server :3000
//   APP_URL=http://localhost:4173 node frontend/tests/browser/uji_homepage.cjs   # build produksi (vite preview)
// Disarankan juga terhadap build produksi (`npm run build && npm run preview` dengan SPECTRA_API_URL ke backend baru, uji "tanpa Cesium").
// Butuh backend dengan /api/statistik dan /api/terkini (PostGIS dev hidup). Env: APP_URL (http://localhost:3000), SHOT_DIR, PLAYWRIGHT_DIR, CHROME_PATH.
const fs = require('fs');
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const SHOT = process.env.SHOT_DIR || require('path').join(__dirname, 'hasil'); // tangkapan layar uji: folder di-ignore git (bukan docs/)
require('fs').mkdirSync(SHOT, { recursive: true });
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (nama, ok, info = '') => { hasil.push(!!ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${nama}${info ? '  ' + info : ''}`); };
const DILARANG = /\/cesium\/|Cesium|\/tiles\/|\.glb|tileset|arcgisonline|openstreetmap|bmkg\.go\.id|open-meteo|firms\.modaps|nasa\.gov|googleapis|gstatic|googleusercontent/i;

let browser;
async function buka(tema, { w = 1440, h = 900, reducedMotion, path: p = '/', tunggu = true } = {}) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion });
  // tema awal hanya di kunjungan pertama konteks (agar pilihan yang diubah pengguna tidak ditimpa saat navigasi)
  await ctx.addInitScript((t) => { try { if (!sessionStorage.getItem('__tema_awal')) { localStorage.setItem('spectra.theme', t); sessionStorage.setItem('__tema_awal', '1'); } } catch {} }, tema);
  const page = await ctx.newPage(); page.err = []; page.req = [];
  page.on('pageerror', (e) => page.err.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/uniform3fv|Failed to load resource/.test(m.text())) page.err.push(m.text()); });
  page.on('request', (r) => page.req.push(r.url()));
  await page.addInitScript(() => { window.__lcp = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({ type: 'largest-contentful-paint', buffered: true }); });
  await page.goto(`${URL}${p}`, { waitUntil: 'load' });
  if (tunggu) await page.waitForFunction(() => /diperbarui \d\d:\d\d WITA/.test(document.body.innerText) && !/Memuat daftar|Memuat angka/.test(document.body.innerText), null, { timeout: 40000 }).catch(() => {});
  await sleep(1200);
  return page;
}

// Kontras teks dengan latar solid (menelusuri induk). Teks di atas gambar diuji terpisah (kontrasTeksDiAtasRender).
const kontrasSolid = (page, selektor) => page.evaluate((sel) => {
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const [r, g, b, a = 1] = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return { r, g, b, a }; };
  const mix = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
  const lum = ({ r, g, b }) => [r, g, b].map((u) => { u /= 255; return u <= 0.03928 ? u / 12.92 : ((u + 0.055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const bg = (el) => { const pile = []; for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { pile.push(c); if (c.a === 1) break; } } let r = { r: 255, g: 255, b: 255, a: 1 }; for (const c of pile.reverse()) r = mix(c, r); return r; };
  const gagal = []; let n = 0;
  for (const raiz of document.querySelectorAll(sel)) {
    const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
    for (let t; (t = w.nextNode());) {
      const el = t.parentElement; if (!t.nodeValue.trim() || !el.offsetParent || el.closest('.sr-only')) continue;
      const b = bg(el); const fg = mix(parse(getComputedStyle(el).color), b); const [x, y] = [lum(fg), lum(b)].sort((p, q) => q - p);
      const k = (x + 0.05) / (y + 0.05); n++; if (k < 4.5) gagal.push(`${k.toFixed(2)} "${t.nodeValue.trim().slice(0, 28)}"`);
    }
  }
  return { n, gagal: [...new Set(gagal)].slice(0, 6) };
}, selektor);

// Teks di atas render: warna teks asli vs piksel di belakangnya (teks dibuat transparan lalu difoto); ambil persentil ke-5 terburuk.
async function kontrasTeksDiAtasRender(page) {
  await page.evaluate(() => window.scrollTo(0, 0)); await sleep(500);
  const teks = await page.evaluate(() => {
    const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); const [r, g, b] = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [r, g, b]; };
    const out = [];
    for (const raiz of document.querySelectorAll('#beranda')) {
      const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
      for (let t; (t = w.nextNode());) {
        const el = t.parentElement; if (!t.nodeValue.trim() || el.closest('.sr-only') || !el.offsetParent) continue;
        const r = document.createRange(); r.selectNodeContents(t);
        for (const q of r.getClientRects()) if (q.width > 2 && q.height > 2 && q.top >= 0 && q.bottom <= innerHeight) out.push({ x: q.x, y: q.y, w: q.width, h: q.height, warna: parse(getComputedStyle(el).color), teks: t.nodeValue.trim().slice(0, 24) });
      }
    }
    return out;
  });
  await page.addStyleTag({ content: '#beranda * { color: transparent !important; text-shadow: none !important; } #beranda svg text { fill: transparent !important; }' });
  await sleep(300);
  const png = (await page.screenshot()).toString('base64');
  return page.evaluate(async ([teks, b64]) => {
    const bm = await createImageBitmap(await (await fetch(`data:image/png;base64,${b64}`)).blob());
    const c = new OffscreenCanvas(bm.width, bm.height); const g = c.getContext('2d'); g.drawImage(bm, 0, 0);
    const lin = (u) => { u /= 255; return u <= 0.03928 ? u / 12.92 : ((u + 0.055) / 1.055) ** 2.4; };
    const L = (r, gg, b) => 0.2126 * lin(r) + 0.7152 * lin(gg) + 0.0722 * lin(b);
    const gagal = []; let n = 0; const s = bm.width / innerWidth;
    for (const t of teks) {
      const d = g.getImageData(Math.floor(t.x * s), Math.floor(t.y * s), Math.max(1, Math.ceil(t.w * s)), Math.max(1, Math.ceil(t.h * s))).data;
      const lt = L(...t.warna); const ks = [];
      for (let i = 0; i < d.length; i += 4 * 3) { const lb = L(d[i], d[i + 1], d[i + 2]); ks.push((Math.max(lt, lb) + 0.05) / (Math.min(lt, lb) + 0.05)); }
      ks.sort((a, b) => a - b); const p5 = ks[Math.floor(ks.length * 0.05)]; n++;
      if (p5 < 4.5) gagal.push(`${p5.toFixed(2)} "${t.teks}"`);
    }
    return { n, gagal: [...new Set(gagal)].slice(0, 6) };
  }, [teks, png]);
}

(async () => {
  browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });
  let api;

  for (const tema of ['gelap', 'terang']) {
    const p = await buka(tema);
    const luar = p.req.filter((u) => (DILARANG.test(u) && !/\/src\/utils\/cesiumLoader\.js/.test(u)) || !u.startsWith(URL)); // pemuat kecil di dev bukan Cesium
    cek(`[${tema}] "/" tanpa request Cesium, tile 3D, atau host luar`, luar.length === 0, luar.slice(0, 3).join(' '));
    cek(`[${tema}] "/" hanya memanggil /api/statistik dan /api/terkini lewat backend`, p.req.filter((u) => /\/api\//.test(u)).every((u) => /\/api\/(statistik|terkini\/)/.test(u)) && p.req.some((u) => /\/api\/statistik/.test(u)));
    const t = await p.locator('body').innerText();
    if (tema === 'gelap') {
      api = await (await p.request.get(`${URL}/api/statistik`)).json();
      const fmt = (n) => n.toLocaleString('id-ID');
      cek('angka hero, pipeline, dan cerita = /api/statistik', [api.bangunan.ber_id, api.sumber_citygml.berkas, api.bangunan.terbaca, api.bangunan.di_tile].every((n) => t.includes(fmt(n))), `ber_id ${api.bangunan.ber_id}, berkas ${api.sumber_citygml.berkas}, terbaca ${api.bangunan.terbaca}, tile ${api.bangunan.di_tile}`);
      cek('pipeline sesuai laporan impor resmi (31 / 51.888 / 51.873 / 51.816)', api.sumber_citygml.berkas === 31 && api.bangunan.terbaca === 51888 && api.bangunan.ber_id === 51873 && api.bangunan.di_tile === 51816);
      const sisa = t.match(/x\.xxx|ILUSTRASI|Ilustrasi AI|Data contoh|0xxxxx|x,x m|googleusercontent/i);
      cek('tanpa penanda mockup (x.xxx, ILUSTRASI AI, Data contoh, 0xxxxx)', !sisa, sisa ? sisa[0] : '');
      const jumlahKel = await p.locator('#kelurahan a[href^="/peta?kelurahan="]').count();
      const jumlahAngka = (await p.locator('#kelurahan a span.font-mono.text-\\[13px\\]').allInnerTexts()).map((s) => Number(s.replace(/\./g, '')));
      cek('15 kelurahan tertaut, jumlah bangunan = API', jumlahKel === 15 && jumlahAngka.reduce((a, b) => a + b, 0) === api.kelurahan.reduce((a, k) => a + k.jumlah_bangunan, 0), `${jumlahKel} tautan, total ${jumlahAngka.reduce((a, b) => a + b, 0)}`);
      const kec = await p.locator('#kelurahan h3').allInnerTexts();
      cek('kecamatan dan jumlah kelurahan sesuai data (Utara 6, Selatan 6, Barat 3)', JSON.stringify(kec) === JSON.stringify(['Bontang Utara', 'Bontang Selatan', 'Bontang Barat']) && /6 kelurahan[\s\S]*6 kelurahan[\s\S]*3 kelurahan/.test(await p.locator('#kelurahan').innerText()));
      cek('kondisi terkini: empat kartu bersumber dengan data asli', /Gempa terbaru[\s\S]*M\d/.test(t) && /Cuaca · /.test(t) && /Gelombang/.test(t) && /Titik panas/.test(t) && (await p.locator('#kondisi a[href^="http"]').count()) === 4 && !/Memuat/.test(await p.locator('#kondisi').innerText()));
      cek('placeholder LOGO, [Nama Instansi], [email] masih ditandai jelas', /\[Nama Instansi\]/.test(t) && /\[email\]/.test(t) && (await p.locator('text=LOGO').count()) >= 2);
      // heading: satu h1, tidak ada lompatan tingkat
      const h = await p.evaluate(() => [...document.querySelectorAll('h1,h2,h3,h4')].map((e) => +e.tagName[1]));
      cek('urutan heading: satu h1, tanpa lompatan tingkat', h.filter((x) => x === 1).length === 1 && h.every((x, i) => i === 0 || x - h[i - 1] <= 1), h.join(''));
      cek('semua gambar punya alt dan dimensi', (await p.evaluate(() => [...document.images].filter((i) => !i.hasAttribute('alt') || !i.width).length)) === 0);
      cek('meta title, description, og:image', /spectra/.test(await p.title()) && !!(await p.locator('meta[name=description]').getAttribute('content')) && /og-image/.test(await p.locator('meta[property="og:image"]').getAttribute('content')) && (await p.request.get(`${URL}/og-image.jpg`)).ok());
      const lcp = await p.evaluate(() => Math.round(window.__lcp));
      cek('LCP desktop tercatat (informasi)', lcp > 0, `${lcp} ms`);
    }
    const k1 = await kontrasSolid(p, 'header, #kondisi, #modul, #data, #kelurahan, #sumber, footer');
    cek(`[${tema}] kontras teks bagian ber-latar solid >= 4,5:1`, k1.gagal.length === 0, `${k1.n} teks${k1.gagal.length ? '; rendah: ' + k1.gagal.join(' | ') : ''}`);
    const k2 = await kontrasTeksDiAtasRender(p);
    cek(`[${tema}] kontras teks di atas render hero >= 4,5:1 (persentil 5 terburuk)`, k2.gagal.length === 0, `${k2.n} teks${k2.gagal.length ? '; rendah: ' + k2.gagal.join(' | ') : ''}`);
    await p.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 100)); } window.scrollTo(0, 0); });
    await sleep(800); await p.screenshot({ path: path.join(SHOT, `homepage_${tema}.png`), fullPage: true });
    cek(`[${tema}] tanpa galat konsol/halaman`, !p.err.length, p.err.join('|'));
    await p.context().close();
  }

  // Gambar render tema ikut tema (hanya satu hero dimuat per tema)
  {
    const p = await buka('terang');
    const heroSrc = await p.locator('#beranda img').getAttribute('src');
    cek('hero terang memakai render terang', /hero-terang/.test(heroSrc), heroSrc);
    await p.getByRole('button', { name: 'Ganti ke mode gelap' }).click(); await sleep(500);
    cek('toggle tema: data-theme gelap, tersimpan, hero ganti render', (await p.evaluate(() => document.documentElement.dataset.theme)) === 'gelap' && (await p.evaluate(() => localStorage.getItem('spectra.theme'))) === 'gelap' && /hero-gelap/.test(await p.locator('#beranda img').getAttribute('src')));
    await p.getByRole('link', { name: 'Masuk ke peta' }).first().click();
    await p.waitForFunction(() => document.querySelector('#cesiumContainer canvas'), null, { timeout: 60000 });
    cek('tema tersinkron ke /peta (tetap gelap)', (await p.evaluate(() => document.documentElement.dataset.theme)) === 'gelap' && p.url().endsWith('/peta'));
    cek('Cesium baru diminta setelah masuk /peta', p.req.some((u) => /Cesium\.js/.test(u)));
    await p.goto(`${URL}/`, { waitUntil: 'load' }); await sleep(800);
    cek('kembali ke beranda: tema tetap gelap', (await p.evaluate(() => document.documentElement.dataset.theme)) === 'gelap');
    await p.context().close();
  }

  // Klik "Masuk ke Digital Twin" dari hero
  {
    const p = await buka('gelap', { tunggu: false });
    await p.getByRole('link', { name: 'Masuk ke Digital Twin' }).click();
    await p.waitForFunction(() => document.querySelector('#cesiumContainer canvas'), null, { timeout: 60000 });
    await sleep(8000);
    cek('"Masuk ke Digital Twin" -> /peta normal (kanvas, header, tanpa galat)', p.url().endsWith('/peta') && (await p.locator('header').count()) > 0 && !p.err.length, p.err.join('|'));
    await p.context().close();
  }

  // /peta?kelurahan=<slug> menerbangkan kamera ke kelurahan yang benar (3 kelurahan) + ?panel=lapisan
  {
    const geo = await (await (await browser.newContext()).request.get(`${URL}/geojson/batas-kelurahan.norm.geojson`)).json().catch(() => null);
    const bbox = (slug) => { const f = geo.features.find((x) => x.properties.slug === slug); const xs = [], ys = []; const w = (c) => (typeof c[0] === 'number' ? (xs.push(c[0]), ys.push(c[1])) : c.forEach(w)); w(f.geometry.coordinates); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
    const posisi = {};
    for (const slug of ['bontang_kuala', 'loktuan', 'satimpo']) {
      const p = await buka('terang', { path: `/peta?kelurahan=${slug}&debug=perf`, tunggu: false });
      await p.waitForFunction(() => window.__spectra?.tileset, null, { timeout: 90000 });
      await sleep(9000);
      const c = await p.evaluate(() => { const g = window.__spectra.viewer.camera.positionCartographic; return { lon: g.longitude * 57.29578, lat: g.latitude * 57.29578, h: g.height }; });
      posisi[slug] = c; const b = bbox(slug); const m = 0.012;
      cek(`/peta?kelurahan=${slug}: kamera terbang ke kelurahan itu`, c.lon > b[0] - m && c.lon < b[2] + m && c.lat > b[1] - m && c.lat < b[3] + m && c.h < 6000, `kamera ${c.lon.toFixed(4)}, ${c.lat.toFixed(4)}, tinggi ${Math.round(c.h)} m`);
      await p.context().close();
    }
    cek('posisi kamera tiga kelurahan berbeda', new Set(Object.values(posisi).map((c) => `${c.lon.toFixed(2)},${c.lat.toFixed(2)}`)).size === 3);
    // dari tautan homepage
    const p = await buka('gelap');
    await p.locator('#kelurahan a[href="/peta?kelurahan=loktuan"]').click();
    await p.waitForFunction(() => document.querySelector('#cesiumContainer canvas'), null, { timeout: 60000 });
    cek('tautan kelurahan di homepage membuka /peta?kelurahan=loktuan', p.url().endsWith('/peta?kelurahan=loktuan'));
    await p.context().close();
    const q = await buka('terang', { path: '/peta?panel=lapisan', tunggu: false, w: 1024, h: 768 });
    await q.waitForSelector('#kartu-geoportal', { timeout: 60000 }); await sleep(1500);
    cek('/peta?panel=lapisan: panel kiri terbuka dan kartu geoportal terlihat', (await q.locator('#panel-kiri').isVisible()) && (await q.locator('#kartu-geoportal').isVisible()));
    await q.context().close();
  }

  // HP 360 px, gerak dikurangi
  {
    const p = await buka('gelap', { w: 360, h: 740, reducedMotion: 'reduce' });
    cek('360 px: tanpa scroll horizontal', await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await p.getByRole('button', { name: 'Buka menu' }).click();
    cek('360 px: menu mobil bisa dibuka (aria-expanded) dan memuat tautan', (await p.getByRole('button', { name: 'Tutup menu' }).getAttribute('aria-expanded')) === 'true' && (await p.locator('#menu-mobil a').count()) >= 5);
    await p.keyboard.press('Escape'); await p.getByRole('button', { name: 'Tutup menu' }).focus(); await p.keyboard.press('Enter');
    cek('prefers-reduced-motion: scroll halus dimatikan', (await p.evaluate(() => getComputedStyle(document.documentElement).scrollBehavior)) === 'auto');
    const k = await kontrasTeksDiAtasRender(p);
    cek('360 px: kontras teks di atas render hero >= 4,5:1', k.gagal.length === 0, `${k.n} teks${k.gagal.length ? '; rendah: ' + k.gagal.join(' | ') : ''}`);
    cek('360 px: tanpa galat', !p.err.length, p.err.join('|'));
    await p.context().close();
  }

  await browser.close();
  const gagal = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - gagal}/${hasil.length} lulus`);
  process.exit(gagal ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
