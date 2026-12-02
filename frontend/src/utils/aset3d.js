// Helper murni panel "Aset 3D": pengelompokan, penyimpanan pilihan, kelurahan terdampak analisis.
const KUNCI = 'spectra.aset3d.pilihan';
const norm = (s) => String(s ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');

/** Pilihan terakhir dari localStorage; gagal/rusak -> []. */
export const bacaPilihan = (storage) => {
  try {
    const v = JSON.parse((storage ?? globalThis.localStorage).getItem(KUNCI)); // akses localStorage sendiri bisa melempar
    return Array.isArray(v) ? v.filter((s) => typeof s === 'string') : [];
  } catch {
    return [];
  }
};

export const simpanPilihan = (slugs, storage) => {
  try {
    (storage ?? globalThis.localStorage).setItem(KUNCI, JSON.stringify(slugs));
  } catch {
    // diblokir: pilihan tidak diingat, aplikasi tetap jalan
  }
};

/**
 * Kelompokkan daftar kelurahan per kecamatan. `statistik` = [{slug, nama, kecamatan, jumlah_bangunan}] (boleh kosong).
 * Tanpa data kecamatan semua masuk satu kelompok tanpa judul.
 */
export const kelompokKelurahan = (daftar, statistik = []) => {
  const info = new Map(statistik.map((s) => [s.slug, s]));
  const grup = new Map();
  for (const k of daftar) {
    const s = info.get(k.slug);
    const kecamatan = s?.kecamatan ?? '';
    if (!grup.has(kecamatan)) grup.set(kecamatan, []);
    grup.get(kecamatan).push({ ...k, nama: s?.nama ?? k.name, jumlah: s?.jumlah_bangunan ?? null });
  }
  return [...grup.entries()]
    .sort(([a], [b]) => (a === '' ? 1 : b === '' ? -1 : a.localeCompare(b, 'id')))
    .map(([kecamatan, isi]) => ({ kecamatan, isi: isi.sort((a, b) => a.nama.localeCompare(b.nama, 'id')) }));
};

/** Slug kelurahan yang punya bangunan bersinggungan di hasil analisis (cocokkan nama tanpa tanda baca). */
export const kelurahanTerdampak = (hasil, daftar, statistik = []) => {
  const baris = hasil?.wilayah?.kelurahan ?? [];
  const alias = new Map();
  for (const k of daftar) alias.set(norm(k.name), k.slug);
  for (const s of statistik) alias.set(norm(s.nama), s.slug);
  return [...new Set(baris.filter((w) => (w.bersinggungan ?? 0) > 0).map((w) => alias.get(norm(w.kelurahan))).filter(Boolean))];
};

/** Slug kelurahan yang kotak regionnya memuat titik (derajat); null bila tak ada. */
export const kelurahanDiTitik = (daftar, lon, lat) => {
  const rad = Math.PI / 180;
  const x = lon * rad;
  const y = lat * rad;
  return daftar.find(({ region: [w, s, e, n] }) => x >= w && x <= e && y >= s && y <= n)?.slug ?? null;
};
