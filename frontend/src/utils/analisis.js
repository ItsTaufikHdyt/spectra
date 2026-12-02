// Helper murni (tanpa Vue/Cesium/DOM) untuk panel Analisis: angka, warna peta, legenda, keterangan. Diuji `npm test`.
import { formatNumber } from './format.js';

export const AMBANG = ['1', '10', '25', '50'];
/** Deret banjir dan multi-bahaya disembunyikan dulu (keputusan pemilik 2026-11-29): fokus satu bahaya. */
export const GABUNGAN_AKTIF = false;
/** Bagian "Lanjutan" panel admin (form manual, daftar proses, banding, pemetaan) disembunyikan (keputusan pemilik 2026-11-29). */
export const LANJUTAN_AKTIF = false;
export const SEDANG_DIPERBARUI = 'sedang diperbarui';

/** Warna peta DAN legenda (satu sumber). Cesium mengalikannya dengan material bangunan, jadi di peta sedikit lebih gelap. */
export const WARNA = Object.freeze({
  zona: Object.freeze({ inti: '#9F1239', tepi: '#F43F5E', sekitar: '#FECDD3' }), // pekat / sedang / pucat
  persen: Object.freeze(['#C4B5FD', '#8B5CF6', '#6D28D9', '#4C1D95']), // <10, 10–25, 25–50, >=50 %
  jumlah: Object.freeze(['#FDA4AF', '#E11D48', '#7F1D1D']),
  kelas: Object.freeze({ rendah: '#FDBA74', sedang: '#EA580C', tinggi: '#9A3412', lain: '#0E7490' }),
  banding: Object.freeze({ masuk: '#E11D48', keluar: '#2563EB' }),
  bawah: '#2563EB', // bersinggungan tetapi di bawah ambang
  sorot: '#22D3EE'
});

const angka = (n) => formatNumber(n, { maxDigits: 0 });

/** "3.069 (2.122–4.288)". Tanpa nilai atau tanpa rentang -> null (tidak ditampilkan sama sekali). */
export function angkaRentang(nilai, rentang) {
  if (angka(nilai) === null || !rentang || angka(rentang[0]) === null || angka(rentang[1]) === null) return null;
  return `${angka(nilai)} (${angka(rentang[0])}–${angka(rentang[1])})`;
}

const NAMA_BAHAYA = { banjir: 'Banjir', karhutla: 'Area rawan kebakaran hutan dan lahan', longsor: 'Tanah longsor' };
export const namaBahaya = (sub) => NAMA_BAHAYA[sub] ?? sub ?? 'Bahaya lain';

const URUT_KELAS = ['rendah', 'sedang', 'tinggi'];
const warnaKelas = (nama) => WARNA.kelas[String(nama).toLowerCase()] ?? WARNA.kelas.lain;
const kelasTertinggi = (daftar) =>
  [...daftar].sort((a, b) => URUT_KELAS.indexOf(String(b).toLowerCase()) - URUT_KELAS.indexOf(String(a).toLowerCase()))[0];

const binPersen = (p) => WARNA.persen[p >= 50 ? 3 : p >= 25 ? 2 : p >= 10 ? 1 : 0];

export const diBawahAmbang = (persen, ambang) => persen != null && ambang != null && persen < ambang - 1e-9;

/** Persen dibulatkan ke BAWAH agar 9,96% tidak terbaca "10%" saat disebut di bawah ambang 10%. */
export const posisiAmbang = (persen, ambang) =>
  `${formatNumber(Math.floor(persen * 10 + 1e-7) / 10, { maxDigits: 1 })}% tapak — di ${diBawahAmbang(persen, ambang) ? 'bawah' : 'atas'} ambang ${ambang}%`;

/**
 * objek = {id: [zona, persen, [kelas]]} dari /warna (SEMUA objek). Setiap yang bersinggungan mendapat warna:
 * di bawah ambang = warna tersendiri. Zona "sekitar" (tidak bersinggungan) selalu berwarna sendiri.
 */
export function petaWarnaProses(objek, mode = 'zona', ambang = null) {
  const m = new Map();
  for (const [id, [zona, persen, kelas]] of Object.entries(objek)) {
    if (zona === 'sekitar') m.set(id, WARNA.zona.sekitar);
    else if (diBawahAmbang(persen, ambang)) m.set(id, WARNA.bawah);
    else if (mode === 'persen') m.set(id, binPersen(persen ?? 0));
    else if (mode === 'kelas') m.set(id, kelas?.length ? warnaKelas(kelasTertinggi(kelas)) : WARNA.kelas.lain);
    else m.set(id, WARNA.zona[zona]);
  }
  return m;
}

/** objek = {id: jumlah periode/bahaya yang mencapai ambang}; bawah = bersinggungan tetapi tidak satu pun mencapainya. */
export function petaWarnaGabungan(jenis, objek, bawah = []) {
  const m = new Map(bawah.map((id) => [id, WARNA.bawah]));
  for (const [id, n] of Object.entries(objek)) {
    if (n > 0) m.set(id, WARNA.jumlah[jenis === 'deret_kejadian' ? (n >= 4 ? 2 : n >= 2 ? 1 : 0) : Math.min(n, 3) - 1]);
  }
  return m;
}

export function petaWarnaBanding(masuk, keluar) {
  return new Map([...masuk.map((id) => [id, WARNA.banding.masuk]), ...keluar.map((id) => [id, WARNA.banding.keluar])]);
}

/** Dipakai penyusun gaya tileset: warna satu bangunan, atau null (biarkan warna tema). */
export const warnaAnalisis = (id, { peta, sorot }) => (sorot && id === sorot ? WARNA.sorot : (peta.get(id) ?? null));

const ASLI = (label) => ({ label, color: null }); // null = warna bangunan asli
const kotak = (label, color) => ({ label, color });
const TIDAK = ASLI('Tidak bersinggungan (warna asli)');
const BIN_PERSEN = [[10, '10%'], [25, '10–25%'], [50, '25–50%'], [Infinity, '50% ke atas']];

/** { judul, item: [{ label, color }] } untuk mode 'zona'|'persen'|'kelas'|'deret_kejadian'|'multi_bahaya'|'banding'. */
export function legenda(mode, { periode, kelas = [], ambang } = {}) {
  if (mode === 'banding') {
    return {
      judul: 'Perubahan antar versi',
      item: [kotak('Masuk', WARNA.banding.masuk), kotak('Keluar', WARNA.banding.keluar), ASLI('Warna asli: tidak berubah (bukan berarti tidak terkena)')]
    };
  }
  const sekitar = kotak('Sekitar: tidak bersinggungan, dalam jarak toleransi', WARNA.zona.sekitar);
  const bawah = kotak(`Bersinggungan, di bawah ambang ${ambang}%`, WARNA.bawah);
  if (mode === 'zona') {
    return { judul: 'Zona keyakinan', item: [kotak('Inti: tetap kena walau poligon disusutkan', WARNA.zona.inti), kotak('Tepi: kena poligon asli saja', WARNA.zona.tepi), bawah, sekitar, TIDAK] };
  }
  if (mode === 'persen') {
    const bin = BIN_PERSEN.map(([atas, label], i) => ({ atas, i, label: i === 0 ? `${ambang ?? 0}–10%` : label })).filter((b) => ambang == null || b.atas > ambang);
    return { judul: 'Persen tapak tertutup', item: [...bin.map((b) => kotak(`${b.label} tertutup`, WARNA.persen[b.i])), bawah, sekitar, TIDAK] };
  }
  if (mode === 'kelas') {
    return { judul: 'Kelas bahaya (tertinggi)', item: [...kelas.map((k) => kotak(k, warnaKelas(k))), kotak('Kelas tidak tercatat', WARNA.kelas.lain), bawah, sekitar, TIDAK] };
  }
  const deret = mode === 'deret_kejadian';
  return {
    judul: deret ? `Jumlah periode terdampak, dari ${periode} periode pendataan` : 'Jumlah bahaya per bangunan (profil, bukan skor)',
    item: [TIDAK, bawah, ...(deret ? ['1', '2–3', '4+'] : ['1', '2', '3']).map((l, i) => kotak(l, WARNA.jumlah[i]))]
  };
}

export const CATATAN_RENTANG = 'Rentang ketidakpastian hanya untuk jumlah bangunan; angka lain dihitung dari poligon asli.';

/** Judul hasil gabungan: nama lapisan bahaya x target. sumber terurut menurut periode. */
export function judulGabungan(jenis, sumber) {
  const nama = sumber.map((s) => s.lapisan);
  const bahaya = jenis === 'deret_kejadian' ? `${nama[0]} s.d. ${nama.at(-1)} (${nama.length} periode pendataan)` : nama.join(' + ');
  return `Analisis: ${bahaya} × Bangunan 3D`;
}

const URUT_GRUP = [
  ['banjir:kejadian', 'Banjir tercatat (per periode pendataan)'], ['banjir:zona', 'Rawan banjir'], ['karhutla:zona', 'Kebakaran hutan dan lahan'],
  ['longsor:zona', 'Rawan tanah longsor'], ['lain', 'Bahaya lain'], ['diperbarui', 'Sedang diperbarui']
];

/** Kelompokkan hasil proses untuk daftar pilihan. */
export function kelompokBahaya(proses) {
  const grup = new Map(URUT_GRUP.map(([k, judul]) => [k, { judul, isi: [] }]));
  for (const p of proses) {
    const k = p.status === SEDANG_DIPERBARUI ? 'diperbarui' : `${p.subkategori}:${p.sifat}`;
    grup.get(grup.has(k) ? k : 'lain').isi.push(p);
  }
  for (const g of grup.values()) g.isi.sort((a, b) => String(a.periode_label ?? a.lapisan ?? '').localeCompare(String(b.periode_label ?? b.lapisan ?? '')));
  return [...grup.values()].filter((g) => g.isi.length);
}

export const judulBanding = (b) => `Banding versi ${b.lapisan}: proses #${b.dibandingkan_dengan} → #${b.proses_id}`;

/** Akhiran status di daftar pilihan; gabungan "usang" hanya terlihat admin (publik menerimanya sebagai sedang diperbarui). */
export const statusPilihan = (x) =>
  x.status === 'terverifikasi' && x.utuh === false ? ' — usang: ada proses yang tidak lagi terverifikasi'
    : x.status === 'terverifikasi' || x.status === SEDANG_DIPERBARUI ? '' : ` — ${x.status}`;

export function pesanPerubahan(nama, status, masihTampil) {
  if (status === 'terverifikasi') return `Status hasil berubah: ${nama} kini terverifikasi.`;
  if (masihTampil) return `Status hasil berubah: ${nama} kini ${status}.`; // admin: angka dan warna tetap tampil
  return `${nama}: hasil ditarik atau sedang diperbarui. Pewarnaan dihapus.`;
}

/** Bagian hasil yang bila berubah mengharuskan muat ulang pada pemeriksaan berkala. */
export const tandaHasil = (r) =>
  JSON.stringify([r.status, r.utuh, r.catatan_publik, r.sumber_diperbarui, r.sumber?.map((s) => [s.catatan_publik, s.sumber_diperbarui])]);

/** Satu baris per lapisan bahaya untuk daftar admin "Hitung → Lihat → Terbitkan" (target bangunan saja). */
export function barisLapisan(lapisan, proses) {
  return lapisan.filter((l) => l.kategori === 'bahaya').map((l) => {
    const milik = proses.filter((p) => p.lapisan_id === l.id && p.jenis_target === 'bangunan');
    const cari = (...status) => milik.find((p) => status.includes(p.status)) ?? null;
    const [draf, terbit, jalan] = [cari('draf'), cari('terverifikasi'), cari('antre', 'berjalan')];
    // diarsipkan setelah pernah terbit = "ditarik"; hanya yang ditarik admin sendiri yang bisa diterbitkan lagi
    const arsip = draf || terbit || jalan ? [] : milik.filter((p) => p.status === 'diarsipkan' && p.waktu_verifikasi);
    const lagi = arsip.find((p) => p.ditarik_manual) ?? null;
    const halangan = !l.versi_id ? 'belum diambil' : l.berkelas && !l.kelas ? 'perlu arti kelas' : null;
    const status = halangan ?? (jalan ? 'sedang dihitung' : draf ? 'draf' : terbit ? 'terbit' : cari('gagal') ? 'gagal dihitung' : arsip.length ? 'ditarik' : 'belum dihitung');
    // hasil untuk target lain (fasilitas, jalan) ditampilkan di bawah baris bahayanya
    const lain = proses.filter((p) => p.lapisan_id === l.id && p.jenis_target === 'lapisan'
      && (p.status !== 'diarsipkan' || (p.ditarik_manual && p.waktu_verifikasi)));
    return { lapisan: l, status, draf, terbit, lain, lagi: halangan ? null : lagi, bisaHitung: !halangan && !jalan && !draf };
  });
}

const NAMA_TUGAS = {
  hitung: 'Menghitung', cek: 'Cek pembaruan', sinkron: 'Sinkron katalog', cek_semua: 'Cek semua lapisan', wilayah: 'Menyusun wilayah',
  gabungan: 'Menyusun gabungan', admin: 'Keputusan admin', kaitan: 'Mengaitkan fasilitas'
};
const STATUS_TUGAS = { antre: 'menunggu', berjalan: 'sedang dikerjakan', selesai: 'selesai', gagal: 'gagal' };

/** Satu baris antrean: { nama, status, aktif }. Tugas yang dijadwalkan nanti tidak dihitung aktif. */
export function tugasTeks(t, proses = [], lapisan = []) {
  const p = t.parameter ?? {};
  const objek = proses.find((x) => x.id === p.proses_id)?.lapisan ?? lapisan.find((x) => x.id === p.lapisan_id)?.judul;
  const terjadwal = t.status === 'antre' && !!t.jalankan_setelah && new Date(t.jalankan_setelah) > new Date();
  return {
    nama: [NAMA_TUGAS[t.jenis_tugas] ?? t.jenis_tugas, objek].filter(Boolean).join(' '),
    status: terjadwal ? 'terjadwal' : (STATUS_TUGAS[t.status] ?? t.status),
    aktif: !terjadwal && (t.status === 'antre' || t.status === 'berjalan')
  };
}

/** Pesan setelah "Ambil/Perbarui data", dari keadaan lapisan sebelum dan sesudahnya. */
export function pesanAmbil(sebelum, sesudah) {
  if (sesudah.gagal_id !== sebelum.gagal_id) return 'Pengambilan gagal (data dari geoportal tidak lengkap atau kosong). Data lama tetap dipakai.';
  if (sesudah.versi_ditahan_id !== sebelum.versi_ditahan_id) return 'Data baru ditahan karena jumlah fiturnya turun drastis. Data lama tetap dipakai.';
  if (sesudah.versi_id === sebelum.versi_id) return 'Tidak ada perubahan data.';
  return sebelum.versi_id ? 'Data baru diambil. Hasil yang sudah terbit dihitung ulang sebagai draf.' : 'Data diambil. Sekarang bisa dihitung.';
}

export const periodeTeks = (label, parsial) => (!label ? null : parsial && !label.includes('parsial') ? `${label} (parsial)` : label);

const WAKTU = new Intl.DateTimeFormat('id-ID', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Makassar' });
export const waktuWita = (iso) => (iso ? `${WAKTU.format(new Date(iso))} WITA` : 'tidak diketahui');

/** Baris [label, nilai] keterangan wajib setiap hasil. */
export function keterangan(s) {
  const skala = s.skala ? `1:${angka(s.skala)}` : 'tidak diketahui';
  return [
    ['Sumber', `${s.lapisan}, geoportal Kota Bontang${s.versi_hash ? ` (versi ${s.versi_hash.slice(0, 12)})` : ''}`],
    ['Periode pendataan', periodeTeks(s.periode_label, s.periode_parsial) ?? (s.sifat === 'kejadian' ? 'tidak diketahui' : 'tidak ada (peta zona)')],
    ['Skala', skala],
    ['Metode', `Tumpang susun poligon dengan tapak objek; toleransi posisi ±${s.toleransi_m != null ? formatNumber(s.toleransi_m) : '?'} m; metode versi ${s.versi_metode ?? '?'}`],
    ['Waktu', `Data diambil ${waktuWita(s.waktu_ambil)}; dihitung ${waktuWita(s.waktu_selesai)}`],
    ['Ketelitian', `Berdasarkan poligon geoportal skala ${skala}; per bangunan bersifat indikatif, bukan hasil survei lapangan.`],
    ...(s.catatan_publik ? [['Catatan admin', s.catatan_publik]] : [])
  ];
}
