import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  WARNA, angkaRentang, barisLapisan, pesanAmbil, tugasTeks, judulGabungan, judulBanding, keterangan, kelompokBahaya, legenda, namaBahaya, pesanPerubahan, statusPilihan, petaWarnaGabungan, petaWarnaProses, posisiAmbang, warnaAnalisis
} from './analisis.js';

test('angka selalu bersama rentangnya, format id-ID', () => {
  assert.equal(angkaRentang(3069, [2122, 4288]), '3.069 (2.122–4.288)');
  assert.equal(angkaRentang(0, [0, 0]), '0 (0–0)');
  assert.equal(angkaRentang(null, [1, 2]), null);
  assert.equal(angkaRentang(5, undefined), null); // tanpa rentang tidak ditampilkan
});

const objek = { a: ['inti', 80, []], b: ['tepi', 15, []], c: ['sekitar', 0, []] };

test('mode zona membedakan inti, tepi, sekitar', () => {
  const m = petaWarnaProses(objek, 'zona');
  assert.deepEqual([m.get('a'), m.get('b'), m.get('c')], [WARNA.zona.inti, WARNA.zona.tepi, WARNA.zona.sekitar]);
});

test('mode persen: sekitar tetap dibedakan, bukan dianggap persen kecil', () => {
  const m = petaWarnaProses(objek, 'persen');
  assert.deepEqual([m.get('a'), m.get('b'), m.get('c')], [WARNA.persen[3], WARNA.persen[1], WARNA.zona.sekitar]);
});

test('mode kelas: kelas tertinggi menang', () => {
  const m = petaWarnaProses({ a: ['inti', 50, ['rendah', 'sedang']], b: ['tepi', 5, ['rendah']] }, 'kelas');
  assert.equal(m.get('a'), WARNA.kelas.sedang);
  assert.equal(m.get('b'), WARNA.kelas.rendah);
});

test('deret kejadian: 1, 2–3, 4+ dari N periode; multi-bahaya 1, 2, 3', () => {
  const d = petaWarnaGabungan('deret_kejadian', { a: 1, b: 3, c: 4, d: 7 });
  assert.deepEqual(['a', 'b', 'c', 'd'].map((k) => d.get(k)), [WARNA.jumlah[0], WARNA.jumlah[1], WARNA.jumlah[2], WARNA.jumlah[2]]);
  assert.equal(petaWarnaGabungan('multi_bahaya', { a: 2 }).get('a'), WARNA.jumlah[1]);
  const l = legenda('deret_kejadian', { periode: 7 });
  assert.equal(l.judul, 'Jumlah periode terdampak, dari 7 periode pendataan');
  assert.deepEqual(legenda('deret_kejadian', { periode: 7, ambang: 10 }).item.map((i) => i.label), ['Tidak bersinggungan (warna asli)', 'Bersinggungan, di bawah ambang 10%', '1', '2–3', '4+']);
  assert.deepEqual(legenda('multi_bahaya', { ambang: 25 }).item.map((i) => i.label), ['Tidak bersinggungan (warna asli)', 'Bersinggungan, di bawah ambang 25%', '1', '2', '3']);
});

test('legenda zona tidak menyebut aman', () => {
  const teks = JSON.stringify([legenda('zona'), legenda('persen'), legenda('kelas', { kelas: ['sedang'] })]);
  assert.ok(!/aman/i.test(teks));
});

test('sorotan menang atas pewarnaan; ID di luar daftar = tanpa warna', () => {
  const a = { peta: new Map([['x', '#111111']]), sorot: 'y' };
  assert.equal(warnaAnalisis('x', a), '#111111');
  assert.equal(warnaAnalisis('y', a), WARNA.sorot);
  assert.equal(warnaAnalisis('z', a), null);
});

test('karhutla selalu kebakaran hutan dan lahan', () => {
  assert.equal(namaBahaya('karhutla'), 'Area rawan kebakaran hutan dan lahan');
});

test('pengelompokan bahaya: banjir kejadian terurut periode, zona terpisah', () => {
  const p = (id, subkategori, sifat, periode_label) => ({ id, subkategori, sifat, periode_label, status: 'terverifikasi', lapisan: `L${id}`, jenis_target: 'bangunan' });
  const g = kelompokBahaya([p(1, 'banjir', 'kejadian', '2024'), p(2, 'karhutla', 'zona', null), p(3, 'banjir', 'kejadian', '2021'),
    { id: 4, status: 'sedang diperbarui', judul: 'Analisis: X × Bangunan 3D' }]);
  assert.deepEqual(g.map((x) => [x.judul, x.isi.map((i) => i.id)]), [
    ['Banjir tercatat (per periode pendataan)', [3, 1]], ['Kebakaran hutan dan lahan', [2]], ['Sedang diperbarui', [4]]
  ]);
});

test('keterangan wajib: sumber, periode pendataan (parsial), skala, metode, waktu, indikatif, catatan', () => {
  const k = Object.fromEntries(keterangan({
    lapisan: 'Banjir awal 2026', periode_label: 'awal 2026', periode_parsial: true, skala: 25000, toleransi_m: 12.5, versi_metode: '3',
    versi_hash: 'abcdef0123456789', waktu_ambil: '2026-11-27T02:00:00+00:00', waktu_selesai: '2026-11-27T03:00:00+00:00', catatan_publik: 'Catatan X'
  }));
  assert.match(k.Sumber, /Banjir awal 2026.*geoportal.*abcdef012345/);
  assert.equal(k['Periode pendataan'], 'awal 2026 (parsial)');
  assert.equal(k.Skala, '1:25.000');
  assert.match(k.Metode, /±12,5 m/);
  assert.match(k.Waktu, /27 Nov.*2026.*WITA/);
  assert.match(k.Ketelitian, /indikatif/);
  assert.equal(k['Catatan admin'], 'Catatan X');
  const z = Object.fromEntries(keterangan({ lapisan: 'Zona', skala: null }));
  assert.equal(z['Periode pendataan'], 'tidak ada (peta zona)');
  assert.equal(z.Skala, 'tidak diketahui');
  assert.ok(!('Catatan admin' in z));
});

test('T1: pada ambang 1/10/25/50 tidak ada yang bersinggungan berwarna asli, di semua mode', () => {
  const o = {};
  [0, 0.5, 5, 9.96, 10, 24, 25, 49, 50, 100].forEach((p, i) => { o[`b${i}`] = [i % 2 ? 'tepi' : 'inti', p, i % 3 ? ['sedang'] : []]; });
  for (const ambang of [1, 10, 25, 50]) {
    for (const mode of ['zona', 'persen', 'kelas']) {
      const m = petaWarnaProses(o, mode, ambang);
      for (const [id, [, persen]] of Object.entries(o)) {
        assert.ok(m.get(id), `${mode} ${ambang}% ${id} tanpa warna`);
        assert.equal(m.get(id) === WARNA.bawah, persen < ambang, `${mode} ${ambang}% persen ${persen}`);
      }
      assert.ok(legenda(mode, { ambang, kelas: ['sedang'] }).item.some((i) => i.label === `Bersinggungan, di bawah ambang ${ambang}%` && i.color === WARNA.bawah));
    }
  }
  const g = petaWarnaGabungan('deret_kejadian', { a: 2 }, ['b']);
  assert.deepEqual([g.get('a'), g.get('b')], [WARNA.jumlah[1], WARNA.bawah]);
});

test('legenda persen hanya memuat kelompok di atas ambang', () => {
  const label = (a) => legenda('persen', { ambang: a }).item.map((i) => i.label).filter((l) => l.includes('tertutup'));
  assert.deepEqual(label(1), ['1–10% tertutup', '10–25% tertutup', '25–50% tertutup', '50% ke atas tertutup']);
  assert.deepEqual(label(25), ['25–50% tertutup', '50% ke atas tertutup']);
});

test('posisi terhadap ambang tidak membulatkan ke atas', () => {
  assert.equal(posisiAmbang(9.96, 10), '9,9% tapak — di bawah ambang 10%');
  assert.equal(posisiAmbang(10, 10), '10% tapak — di atas ambang 10%');
});

test('judul gabungan memuat nama lapisan dan target', () => {
  assert.equal(judulGabungan('multi_bahaya', [{ lapisan: 'Banjir 2024' }, { lapisan: 'Rawan X' }]), 'Analisis: Banjir 2024 + Rawan X × Bangunan 3D');
  assert.equal(judulGabungan('deret_kejadian', [{ lapisan: 'Banjir 2019' }, { lapisan: 'Banjir 2021' }, { lapisan: 'Banjir 2022' }]),
    'Analisis: Banjir 2019 s.d. Banjir 2022 (3 periode pendataan) × Bangunan 3D');
});

test('pesan perubahan status: tidak mengaku menghapus warna yang masih tampil bagi admin', () => {
  assert.equal(pesanPerubahan('Analisis: X', 'terverifikasi', true), 'Status hasil berubah: Analisis: X kini terverifikasi.');
  assert.equal(pesanPerubahan('Analisis: X', 'diarsipkan', true), 'Status hasil berubah: Analisis: X kini diarsipkan.');
  assert.equal(pesanPerubahan('Analisis: X', 'sedang diperbarui', false), 'Analisis: X: hasil ditarik atau sedang diperbarui. Pewarnaan dihapus.');
  assert.equal(pesanPerubahan('Analisis: X', undefined, false), 'Analisis: X: hasil ditarik atau sedang diperbarui. Pewarnaan dihapus.');
});

test('label status pilihan menandai gabungan usang bagi admin', () => {
  assert.equal(statusPilihan({ status: 'terverifikasi' }), '');
  assert.equal(statusPilihan({ status: 'terverifikasi', utuh: true }), '');
  assert.equal(statusPilihan({ status: 'terverifikasi', utuh: false }), ' — usang: ada proses yang tidak lagi terverifikasi');
  assert.equal(statusPilihan({ status: 'draf', utuh: false }), ' — draf');
  assert.equal(statusPilihan({ status: 'sedang diperbarui' }), '');
});

test('judul banding menyebut nama lapisan', () => {
  assert.equal(judulBanding({ lapisan: 'Banjir 2024', dibandingkan_dengan: 1, proses_id: 2 }), 'Banding versi Banjir 2024: proses #1 → #2');
});

test('daftar admin: satu status per lapisan bahaya (Hitung, Lihat, Terbitkan)', () => {
  const l = (id, tambah = {}) => ({ id, kategori: 'bahaya', judul: `L${id}`, versi_id: 1, status_wfs: 'terbit', berkelas: false, kelas: null, ...tambah });
  const p = (id, lapisan_id, status, jenis_target = 'bangunan') => ({ id, lapisan_id, status, jenis_target });
  const hasil = barisLapisan(
    [l(1), l(2), l(3), l(4), l(5), l(6, { berkelas: true }), l(7, { versi_id: null }), { id: 8, kategori: 'wilayah' }],
    [p(10, 2, 'antre'), p(11, 3, 'draf'), p(12, 3, 'terverifikasi'), p(13, 4, 'terverifikasi'), p(14, 5, 'gagal'), p(15, 1, 'draf', 'lapisan'), p(16, 1, 'diarsipkan')]
  );
  assert.deepEqual(hasil.map((b) => [b.lapisan.id, b.status, b.draf?.id ?? null, b.terbit?.id ?? null, b.bisaHitung]), [
    [1, 'belum dihitung', null, null, true],
    [2, 'sedang dihitung', null, null, false],
    [3, 'draf', 11, 12, false],
    [4, 'terbit', null, 13, true],
    [5, 'gagal dihitung', null, null, true],
    [6, 'perlu arti kelas', null, null, false],
    [7, 'belum diambil', null, null, false]
  ]);
});

test('setelah ditarik: label "ditarik"; Terbitkan lagi hanya untuk yang ditarik sendiri', () => {
  const l = { id: 1, kategori: 'bahaya', versi_id: 1, berkelas: false };
  const p = (id, tambah) => ({ id, lapisan_id: 1, jenis_target: 'bangunan', status: 'diarsipkan', waktu_verifikasi: '2026-11-29', ditarik_manual: false, ...tambah });
  const baris = (...proses) => { const [b] = barisLapisan([l], proses); return [b.status, b.lagi?.id ?? null]; };
  assert.deepEqual(baris(p(1, { ditarik_manual: true })), ['ditarik', 1]);
  assert.deepEqual(baris(p(1)), ['ditarik', null]); // pengaturan berubah atau digantikan
  assert.deepEqual(baris(p(1, { waktu_verifikasi: null, ditarik_manual: true })), ['belum dihitung', null]); // draf dibuang
  assert.deepEqual(baris(p(1, { ditarik_manual: true }), p(2, { status: 'draf' })), ['draf', null]);
});

test('antrean ditulis dengan bahasa yang bisa dipantau', () => {
  const proses = [{ id: 7, lapisan: 'Banjir 2024' }];
  const lapisan = [{ id: 3, judul: 'Batas Kelurahan' }];
  assert.deepEqual(tugasTeks({ jenis_tugas: 'hitung', parameter: { proses_id: 7 }, status: 'berjalan' }, proses, lapisan), { nama: 'Menghitung Banjir 2024', status: 'sedang dikerjakan', aktif: true });
  assert.deepEqual(tugasTeks({ jenis_tugas: 'cek', parameter: { lapisan_id: 3 }, status: 'antre' }, proses, lapisan), { nama: 'Cek pembaruan Batas Kelurahan', status: 'menunggu', aktif: true });
  assert.equal(tugasTeks({ jenis_tugas: 'cek', parameter: {}, status: 'antre', jalankan_setelah: '2999-01-01T00:00:00Z' }).status, 'terjadwal');
  assert.equal(tugasTeks({ jenis_tugas: 'baru', parameter: {}, status: 'gagal' }).nama, 'baru');
});

test('hasil fasilitas ikut tampil di bawah lapisan bahayanya', () => {
  const l = { id: 1, kategori: 'bahaya', versi_id: 1 };
  const p = (id, status, tambah) => ({ id, lapisan_id: 1, jenis_target: 'lapisan', status, ...tambah });
  const [b] = barisLapisan([l], [p(1, 'draf'), p(2, 'terverifikasi'), p(3, 'diarsipkan'), p(4, 'diarsipkan', { ditarik_manual: true, waktu_verifikasi: 'x' })]);
  assert.deepEqual(b.lain.map((x) => x.id), [1, 2, 4]);
  assert.equal(b.status, 'belum dihitung');
});

test('hasil Ambil/Perbarui data dilaporkan jujur', () => {
  const a = { versi_id: 5, gagal_id: null, versi_ditahan_id: null };
  assert.match(pesanAmbil(a, a), /Tidak ada perubahan/);
  assert.match(pesanAmbil(a, { ...a, versi_id: 6 }), /Data baru diambil.*draf/);
  assert.match(pesanAmbil({ ...a, versi_id: null }, { ...a, versi_id: 6 }), /Data diambil/);
  assert.match(pesanAmbil(a, { ...a, gagal_id: 2 }), /gagal/);
  assert.match(pesanAmbil(a, { ...a, versi_ditahan_id: 9 }), /ditahan/);
});
