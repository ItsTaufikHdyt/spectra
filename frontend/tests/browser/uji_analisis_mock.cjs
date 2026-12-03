// Perilaku panel Analisis dan kartu bangunan dengan API PALSU (tanpa backend/basis data): kartu dimuat ulang, banding,
// pesan status bagi admin, satu wilayah pengumuman pembaca layar, gabungan usang. Butuh dev server (APP_URL) dan GPU.
const HOME = process.env.HOME;
const { chromium } = require(process.env.PLAYWRIGHT_DIR || `${HOME}/.npm/_npx/e41f203b7505f1fb/node_modules/playwright`);
const CHROME = process.env.CHROME_PATH || `${HOME}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`;
const URL = process.env.APP_URL || 'http://localhost:3000';
const ARGS = process.env.GPU_ARGS === 'swiftshader' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-gl=angle', '--use-angle=gl-egl'];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hasil = [];
const cek = (nama, ok, info = '') => { hasil.push(!!ok); console.log(`${ok ? 'LULUS' : 'GAGAL'}  ${nama}${info ? '  ' + info : ''}`); };

const JUDUL = 'Analisis: Banjir uji × Bangunan 3D';
const dasar = { lapisan_id: 9, lapisan: 'Banjir uji', target: null, judul: JUDUL, label: 'Bangunan di area genangan tercatat (periode 2024)', jenis_target: 'bangunan', subkategori: 'banjir', sifat: 'kejadian', periode_label: '2024', skala: 25000, toleransi_m: 12.5, versi_metode: '3' };
const angka = { ambang: 10, bersinggungan: 3, rentang: [2, 4], zona: { inti: 2, tepi: 1, sekitar: 1 }, pusat_di_dalam: 2, persen_minimal_ambang: 3, luas_bahaya_m2: 1000, luas_tumpang_m2: 500, luas_objek_terdampak_m2: 600, wilayah: { kecamatan: [], kelurahan: [], rt: [] } };
const keadaan = { kartu: 'ada', status: 'terverifikasi', tunda: 0 };
const tulis = []; // permintaan tulis admin, berurutan
const lapisanUji = (id, kategori, judul) => ({ id, kategori, judul, subkategori: 'banjir', status_kategori: 'usulan', versi_id: 1, berkelas: false, kelas: null, skala: 25000, jenis_geometri: 'poligon', jumlah_fitur: 2 });

async function palsu(route) {
  const req = route.request();
  const u = new globalThis.URL(req.url()).pathname.replace('/api/analisis', '');
  const admin = !!req.headers().authorization;
  const proses = [{ ...dasar, id: 1, status: keadaan.status }, ...(admin ? [{ ...dasar, id: 2, status: 'draf' }] : [])];
  let json;
  if (u === '/antrean') json = { antrean: [] };
  else if (u === '/lapisan') json = { lapisan: [lapisanUji(9, 'bahaya', 'Banjir uji'), lapisanUji(10, 'bahaya', 'Banjir baru'), lapisanUji(3, 'wilayah', 'Batas uji')] };
  else if (/^\/lapisan\/\d+\/pratinjau$/.test(u)) json = { viewbox: '0 0 1 1', lapisan: '', kota: null, contoh: [] };
  else if (req.method() === 'DELETE') { tulis.push(`DELETE ${u}`); json = { status: 'dihapus' }; }
  else if (req.method() === 'POST' && (u === '/katalog/sinkron' || u.endsWith('/cek-pembaruan'))) { tulis.push(`POST ${u} ${req.postData() ?? ''}`); json = { status: 'antre' }; }
  else if (req.method() === 'PATCH' || (req.method() === 'POST' && u === '/proses')) { tulis.push(`${req.method()} ${u} ${req.postData()}`); json = { id: 7, status: 'antre' }; }
  else if (u === '/proses') json = { proses };
  else if (u === '/gabungan') json = { gabungan: admin ? [{ id: 5, jenis: 'deret_kejadian', judul: 'Deret kejadian banjir', ambang: 10, status: 'terverifikasi', utuh: false }] : [] };
  else if (u === '/proses/1/ringkasan') json = { ...dasar, ...angka, id: 1, status: keadaan.status };
  else if (u === '/proses/2/ringkasan') json = { ...dasar, ...angka, id: 2, status: 'draf' };
  else if (u === '/proses/1/warna' || u === '/proses/2/warna') json = { ambang: 10, objek: { 'BTG-BLD-000001': ['inti', 90, []] } };
  else if (u === '/proses/2/banding/1') json = { proses_id: 2, dibandingkan_dengan: 1, ambang: 10, jumlah: [1, 1], masuk: ['BTG-BLD-000001'], keluar: [], per_kelurahan: {}, perubahan_fitur_versi_baru: null };
  else if (/^\/proses\/\d+\/arsipkan$/.test(u)) json = { status: 'diarsipkan' };
  else if (u.startsWith('/bangunan/')) {
    if (keadaan.tunda) await sleep(keadaan.tunda);
    const ada = keadaan.kartu === 'ada';
    json = { id: u.split('/')[2], fasilitas: [], jumlah_analisis: ada ? 1 : 0, diperbarui: ada ? [] : [JUDUL],
      bahaya: ada ? [{ ...dasar, proses_id: 1, status: 'terverifikasi', zona: 'inti', persen: 100, kelas: [] }] : [] };
  } else return route.fulfill({ status: 404, json: { detail: 'tidak ada' } });
  return route.fulfill({ json });
}

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--ignore-gpu-blocklist', ...ARGS] });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.route('**/api/**', (r) => (r.request().url().includes('/api/analisis') ? palsu(r) : r.fulfill({ status: 500, contentType: 'text/plain', body: 'x' })));
  const page = await ctx.newPage();
  const galat = [];
  page.on('pageerror', (e) => galat.push(String(e)));
  page.on('dialog', (d) => d.accept());
  await page.goto(`${URL}/peta?debug=perf`, { waitUntil: 'load' });
  await page.waitForFunction(() => { const b = document.querySelector('[data-uji="nyalakan-semua"]'); return b && !b.disabled; }, null, { timeout: 60000 }); await page.evaluate(() => document.querySelector('[data-uji="nyalakan-semua"]').click()); // bangunan tidak dimuat otomatis: nyalakan semua kelurahan
  await page.waitForFunction(() => window.__spectra?.tileset, null, { timeout: 90000 });
  await sleep(2000);
  await page.evaluate(() => { for (const d of document.querySelectorAll('body > div')) if (d.style.position === 'fixed') d.remove(); });
  const terlihat = () => page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  const kartu = () => page.locator('section[aria-labelledby="judul-profil"]').innerText();

  // pilih satu bangunan: panel kanan dibuka dulu agar ukuran peta tetap, lalu klik dari tengah ke luar
  await page.getByRole('button', { name: /Tampilkan informasi objek/ }).click();
  await page.evaluate(() => { const { viewer } = window.__spectra; const C = viewer.camera.position.constructor; const pt = (-40 * Math.PI) / 180;
    viewer.camera.setView({ destination: C.fromDegrees(117.4808, 0.1627 - (130 * Math.cos(-pt)) / 111320, 130 * Math.sin(-pt)), orientation: { heading: 0, pitch: pt, roll: 0 } }); viewer.scene.requestRender(); });
  for (let i = 0; i < 40; i++) { if (await page.evaluate(() => { window.__spectra.viewer.scene.requestRender(); return window.__spectra.tileset.tilesLoaded; })) break; await sleep(500); }
  await sleep(1500);
  const b = await page.locator('#cesiumContainer').boundingBox();
  const titik = [];
  for (let x = b.x + 90; x < b.x + b.width - 90; x += 45) for (let y = b.y + 150; y < b.y + b.height - 60; y += 45) titik.push([x, y]);
  titik.sort((p, q) => Math.hypot(p[0] - b.x - b.width / 2, p[1] - b.y - b.height / 2) - Math.hypot(q[0] - b.x - b.width / 2, q[1] - b.y - b.height / 2));
  let ada = false;
  for (const [x, y] of titik.slice(0, 60)) {
    await page.mouse.click(x, y); await sleep(900);
    if (await page.locator('#judul-profil').count()) { ada = true; break; }
  }
  cek('bangunan terpilih menampilkan profil', ada && (await kartu()).includes('100% tapak'));

  // M1: tanpa pilihan analisis apa pun, kartu tetap dimuat ulang
  keadaan.kartu = 'ditarik';
  await terlihat(); await sleep(2000);
  let t = await kartu();
  cek('M1: kartu dimuat ulang saat jendela kembali terlihat', t.includes('sedang diperbarui') && !t.includes('100% tapak'), t.replace(/\s+/g, ' ').slice(0, 90));
  keadaan.kartu = 'ada';
  await sleep(33000);
  t = await kartu();
  cek('M1: kartu dimuat ulang berkala (30 s)', t.includes('100% tapak'), t.replace(/\s+/g, ' ').slice(0, 90));
  keadaan.tunda = 2000;
  await terlihat(); await sleep(500);
  cek('M1: kartu tidak dikosongkan selama muat ulang', (await kartu()).includes('100% tapak'));
  keadaan.tunda = 0; await sleep(2500);

  // admin: gabungan usang, banding, pesan perubahan status
  await page.getByRole('button', { name: 'Tampilkan analisis' }).click(); await sleep(1000);
  await page.getByText('Mode admin', { exact: true }).click();
  await page.locator('[data-uji="token"]').fill('x'.repeat(40));
  await page.getByRole('button', { name: 'Masuk' }).click(); await sleep(2000);
  // alur utama: Hitung -> Lihat -> Terbitkan
  const baris = (id) => page.locator(`#isi-analisis [data-lapisan="${id}"]`);
  const b9 = await baris(9).innerText();
  cek('admin: lapisan dengan draf menawarkan Lihat dan Terbitkan', b9.includes('draf') && b9.includes('Lihat') && b9.includes('Terbitkan'), b9.replace(/\s+/g, ' '));
  await page.locator('[data-uji="oleh"]').fill('uji');
  await baris(10).getByRole('button', { name: 'Hitung' }).click(); await sleep(800);
  await page.getByRole('region', { name: 'Konfirmasi analisis' }).getByRole('button', { name: 'Hitung' }).click(); await sleep(1500);
  cek('Hitung: menyetujui lapisan dan batas wilayah, lalu menghitung', tulis.length === 3 && tulis[0].startsWith('PATCH /lapisan/10 ') && tulis[1].startsWith('PATCH /lapisan/3 ') && tulis[2].startsWith('POST /proses ') && tulis[2].includes('"bahaya":10') && tulis[2].includes('"target":null'), tulis.join(' | '));
  await baris(9).getByRole('button', { name: 'Lihat' }).click(); await sleep(1500);
  cek('Lihat: hasil draf tampil berlabel', (await page.locator('#isi-analisis [data-uji="hasil"]').innerText()).includes('Draf'));

  await page.locator('[data-uji="hapus"] > summary').click();
  await page.getByRole('button', { name: 'Hapus hasil #2' }).click(); await sleep(1200);
  cek('admin: hapus hasil draf mengirim DELETE; yang terbit tidak ditawarkan', tulis.includes('DELETE /proses/2') && !(await page.getByRole('button', { name: 'Hapus hasil #1' }).count()));

  cek('deret dan multi-bahaya disembunyikan', !(await page.getByRole('button', { name: /Deret banjir|Multi-bahaya/ }).count()));

  cek('lanjutan (banding, pemetaan, daftar proses) disembunyikan', !(await page.locator('[data-uji="lanjutan"]').count()));
  tulis.length = 0;
  await page.getByRole('button', { name: 'Cari data baru di geoportal' }).click(); await sleep(1500);
  await baris(10).getByText('⋯ Lainnya').click();
  await baris(10).getByRole('button', { name: 'Perbarui data' }).click(); await sleep(2000);
  cek('cari data baru dan perbarui data (paksa) lewat tombol utama', tulis.some((x) => x.startsWith('POST /katalog/sinkron')) && tulis.some((x) => x.startsWith('POST /lapisan/10/cek-pembaruan') && x.includes('"paksa":true')), tulis.join(' | '));
  cek('perbarui tanpa perubahan dilaporkan', (await page.locator('#isi-analisis').innerText()).includes('Tidak ada perubahan data'));

  // keputusan admin dari panel langsung memuat ulang kartu (tidak menunggu 30 s)
  keadaan.kartu = 'ditarik';
  await baris(9).getByRole('button', { name: 'Tarik' }).click(); await sleep(1500);
  t = await page.locator('section[aria-labelledby="judul-profil"]').textContent();
  cek('admin: setelah mengarsipkan, kartu langsung dimuat ulang', t.includes('sedang diperbarui') && !t.includes('100% tapak'), t.replace(/\s+/g, ' ').slice(0, 90));
  keadaan.kartu = 'ada';

  await page.locator('[data-uji="pilih-bahaya"]').selectOption('1'); await sleep(1500);
  keadaan.status = 'diarsipkan';
  await terlihat(); await sleep(3000);
  const info = await page.locator('main [data-uji="pemberitahuan"]').innerText().catch(() => '');
  cek('admin: arsip yang masih tampil tidak disebut "dihapus"', info.includes('kini diarsipkan') && !info.includes('dihapus'), info.replace(/\s+/g, ' '));
  const diumumkan = await page.evaluate(() => [...document.querySelectorAll('[role="status"], [aria-live], [role="alert"]')].filter((e) => e.textContent.includes('kini diarsipkan')).length);
  cek('pemberitahuan diumumkan tepat sekali ke pembaca layar', diumumkan === 1, `${diumumkan} wilayah`);

  cek('tanpa galat halaman', !galat.length, galat.join('|'));
  await browser.close();
  const gagal = hasil.filter((x) => !x).length;
  console.log(`\n${hasil.length - gagal}/${hasil.length} lulus`);
  process.exit(gagal ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
