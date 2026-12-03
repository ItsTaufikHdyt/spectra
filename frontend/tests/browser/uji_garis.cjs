// Uji gaya garis vektor (batas kelurahan, RT, sungai): warna kustom dan label. Butuh dev server :3000.
//   node frontend/tests/browser/uji_garis.cjs
const path = require('path');
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const SHOT = process.env.SHOT_DIR || path.join(__dirname, 'hasil');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (n, ok, info = '') => { hasil.push(ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${n}${info ? '  ' + info : ''}`); };

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=gl-egl'] });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage(); const err = [];
  p.on('pageerror', (e) => err.push(String(e)));
  await p.goto(`${URL}/peta?debug=perf`, { waitUntil: 'load' });
  await p.waitForFunction(() => window.__spectra && document.querySelector('[data-uji="gaya-kelurahan"]'), null, { timeout: 90000 });
  await sleep(3000);
  const ds = (nama) => p.evaluate((n) => { const D = window.__spectra.viewer.dataSources; for (let i = 0; i < D.length; i++) if (D.get(i).name === n) { const s = D.get(i); return { show: s.show, n: s.entities.values.length, warna: s.entities.values[0]?.polyline?.material?.color?.getValue()?.toCssHexString?.() }; } return null; }, nama);

  cek('label mati saat dibuka (tanpa datasource label)', !(await ds('vektor-label-kelurahan')));
  await p.locator('[data-uji="label-kelurahan-cek"]').check(); await sleep(1500);
  const lk = await ds('vektor-label-kelurahan');
  cek('label kelurahan: satu per nama, tampil', lk?.show && lk.n >= 15 && lk.n <= 16, JSON.stringify(lk));
  await p.locator('[data-uji="warna-kelurahan"]').evaluate((e) => { e.value = '#ff00aa'; e.dispatchEvent(new Event('input', { bubbles: true })); }); await sleep(800);
  cek('warna kustom diterapkan ke garis', (await ds('vektor-kelurahan'))?.warna === '#ff00aa', (await ds('vektor-kelurahan'))?.warna);
  await p.locator('[data-uji="label-sungai-cek"]').check(); await sleep(1500);
  const ls = await ds('vektor-label-sungai');
  cek('label sungai/drainase tampil', ls?.show && ls.n === 5, JSON.stringify(ls));
  await p.locator('[data-uji="tebal-kelurahan"]').fill('5'); await p.locator('[data-uji="bentuk-kelurahan-putus"]').click(); await sleep(800);
  const gb = await p.evaluate(() => { const D = window.__spectra.viewer.dataSources; for (let i = 0; i < D.length; i++) if (D.get(i).name === 'vektor-kelurahan') { const pl = D.get(i).entities.values[0].polyline; return { w: pl.width.getValue(), dash: pl.material instanceof window.__spectra.Cesium.PolylineDashMaterialProperty }; } return null; });
  cek('tebal 5 px dan bentuk putus-putus diterapkan', gb?.w === 5 && gb.dash, JSON.stringify(gb));
  await p.evaluate(() => { const { viewer: v, Cesium: C } = window.__spectra; v.camera.setView({ destination: C.Cartesian3.fromDegrees(117.48, 0.12, 9000) }); v.scene.requestRender(); });
  await sleep(4000);
  await p.screenshot({ path: path.join(SHOT, 'garis-label-warna.png') });
  await p.reload({ waitUntil: 'load' });
  await p.waitForFunction(() => document.querySelector('[data-uji="warna-kelurahan"]'), null, { timeout: 90000 });
  cek('pilihan warna, tebal, bentuk, label bertahan setelah muat ulang', (await p.locator('[data-uji="warna-kelurahan"]').inputValue()) === '#ff00aa' && (await p.locator('[data-uji="tebal-kelurahan"]').inputValue()) === '5' && (await p.locator('[data-uji="bentuk-kelurahan-putus"]').getAttribute('aria-pressed')) === 'true' && (await p.locator('[data-uji="label-kelurahan-cek"]').isChecked()));
  await p.getByRole('button', { name: 'Gaya bawaan' }).first().click(); await sleep(500);
  cek('Gaya bawaan mengembalikan warna, tebal, bentuk', (await p.locator('[data-uji="warna-kelurahan"]').inputValue()) !== '#ff00aa' && (await p.locator('[data-uji="tebal-kelurahan"]').inputValue()) === '2.5' && (await p.locator('[data-uji="bentuk-kelurahan-penuh"]').getAttribute('aria-pressed')) === 'true');
  await p.locator('[data-uji="label-kelurahan-cek"]').uncheck(); await p.locator('[data-uji="label-sungai-cek"]').uncheck();
  cek('tanpa galat', !err.length, err.join('|'));
  await browser.close();
  const g = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - g}/${hasil.length} lulus`);
  process.exit(g ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
