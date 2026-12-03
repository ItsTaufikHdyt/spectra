import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bacaPilihan, simpanPilihan, kelompokKelurahan, kelurahanTerdampak, kelurahanDiTitik } from './aset3d.js';

const mem = () => { const m = {}; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; } }; };
const daftar = [
  { slug: 'api_api', name: 'Api Api', region: [2.0504, 0.00209, 2.0508, 0.00247] },
  { slug: 'kanaan', name: 'Kanaan', region: [0, 0, 0.001, 0.001] }
];

test('pilihan: simpan, baca, rusak, dan storage gagal', () => {
  const s = mem();
  simpanPilihan(['a', 'b'], s);
  assert.deepEqual(bacaPilihan(s), ['a', 'b']);
  s.setItem('spectra.aset3d.pilihan', '{rusak');
  assert.deepEqual(bacaPilihan(s), []);
  assert.deepEqual(bacaPilihan({ getItem() { throw new Error('x'); } }), []);
  const buta = { get localStorage() { throw new Error('x'); } };
  assert.deepEqual(bacaPilihan(), bacaPilihan());
  assert.doesNotThrow(() => simpanPilihan(['a'], { setItem() { throw new Error('x'); } }));
});

test('kelompok per kecamatan; tanpa statistik satu kelompok tanpa judul', () => {
  const g = kelompokKelurahan(daftar, [{ slug: 'kanaan', nama: 'Kanaan', kecamatan: 'Bontang Barat', jumlah_bangunan: 5 }]);
  assert.equal(g[0].kecamatan, 'Bontang Barat');
  assert.equal(g[0].isi[0].jumlah, 5);
  assert.equal(g[1].kecamatan, '');
  assert.equal(kelompokKelurahan(daftar).length, 1);
});

test('kelurahan terdampak cocok walau ejaan beda', () => {
  const hasil = { wilayah: { kelurahan: [{ kelurahan: 'Api-api', bersinggungan: 3 }, { kelurahan: 'Kanaan', bersinggungan: 0 }] } };
  assert.deepEqual(kelurahanTerdampak(hasil, daftar), ['api_api']);
  assert.deepEqual(kelurahanTerdampak({}, daftar), []);
});

test('kelurahan di titik', () => {
  const d = 180 / Math.PI;
  assert.equal(kelurahanDiTitik(daftar, 2.0506 * d, 0.0023 * d), 'api_api');
  assert.equal(kelurahanDiTitik(daftar, 100, 10), null);
});
