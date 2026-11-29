import { defineStore } from 'pinia';
import { computed, ref, shallowRef } from 'vue';
import { apiAnalisis, unduhCsv } from '@/services/analisisApi';
import {
  SEDANG_DIPERBARUI, judulBanding, judulGabungan, legenda as buatLegenda, pesanPerubahan, petaWarnaBanding, petaWarnaGabungan, petaWarnaProses, tandaHasil
} from '@/utils/analisis';

const KUNCI_TOKEN = 'spectra.analisis.token';
const simpan = (nilai) => {
  try {
    if (nilai) sessionStorage.setItem(KUNCI_TOKEN, nilai);
    else sessionStorage.removeItem(KUNCI_TOKEN);
  } catch {
    // Penyimpanan diblokir: token hanya di memori selama halaman terbuka.
  }
};
const baca = () => {
  try {
    return sessionStorage.getItem(KUNCI_TOKEN) ?? '';
  } catch {
    return '';
  }
};

export const useAnalisisStore = defineStore('analisis', () => {
  const token = ref(baca());
  const admin = computed(() => !!token.value);

  const proses = shallowRef([]);
  const gabungan = shallowRef([]);
  const galatDaftar = ref('');

  const jenis = ref('bahaya'); // 'bahaya' | 'deret_kejadian' | 'multi_bahaya'
  const target = ref('Bangunan 3D');
  const pilihan = ref(null); // id proses atau gabungan
  const ambang = ref('10');
  const modeWarna = ref('zona');

  const hasil = shallowRef(null); // respons ringkasan
  const objek = shallowRef(null); // halaman daftar objek (target lapisan)
  const warna = shallowRef(null); // respons /warna
  const banding = shallowRef(null); // respons /banding yang sedang ditampilkan di peta
  const muat = ref(false);
  const galat = ref('');
  const sorot = ref(null); // ID bangunan yang disorot
  const tujuan = shallowRef(null); // { lon, lat } untuk diterbangi

  const pemberitahuan = ref(''); // mis. hasil ditarik; tampil di peta dan panel
  const generasi = ref(0); // naik saat status hasil berubah, agar kartu bangunan dimuat ulang

  // Nomor urut permintaan: balasan lama (pilihan sudah berganti atau sudah keluar admin) dibuang.
  let urutDaftar = 0;
  let urutHasil = 0;

  const ambangAktif = computed(() => (jenis.value === 'bahaya' ? Number(ambang.value) : (hasil.value?.ambang ?? Number(ambang.value))));
  const peta = computed(() => {
    if (banding.value) return petaWarnaBanding(banding.value.masuk, banding.value.keluar);
    const w = warna.value;
    if (!w?.objek) return null;
    return jenis.value === 'bahaya' ? petaWarnaProses(w.objek, modeWarna.value, w.ambang) : petaWarnaGabungan(jenis.value, w.objek, w.di_bawah_ambang);
  });
  const kelasAda = computed(() => [...new Set(Object.values(warna.value?.objek ?? {}).flatMap((o) => (Array.isArray(o) ? o[2] ?? [] : [])))].sort());
  const legenda = computed(() => {
    if (!peta.value) return null;
    if (banding.value) return buatLegenda('banding');
    return jenis.value === 'bahaya'
      ? buatLegenda(modeWarna.value, { kelas: kelasAda.value, ambang: warna.value.ambang })
      : buatLegenda(jenis.value, { periode: hasil.value?.jumlah_proses, ambang: warna.value.ambang });
  });
  const judul = computed(() => {
    if (banding.value) return judulBanding(banding.value);
    if (!hasil.value) return '';
    if (jenis.value === 'bahaya' || !hasil.value.sumber) return hasil.value.judul ?? '';
    return judulGabungan(hasil.value.jenis, hasil.value.sumber);
  });
  /** Identitas pewarnaan yang sedang menempel di peta (legenda dan chip), atau null. */
  const pewarnaan = computed(() => {
    if (!peta.value && !sorot.value) return null;
    const status = banding.value ? banding.value.status : hasil.value?.status;
    const usang = !banding.value && status === 'terverifikasi' && hasil.value?.utuh === false;
    return {
      judul: judul.value,
      status: usang ? 'Usang' : !status || status === 'terverifikasi' ? '' : status === 'draf' ? 'Draf' : `Status: ${status}`,
      ambang: banding.value ? banding.value.ambang : ambangAktif.value
    };
  });

  const bersihkanHasil = () => {
    urutHasil++;
    hasil.value = objek.value = warna.value = banding.value = tujuan.value = null;
    sorot.value = null;
    galat.value = '';
    muat.value = false;
  };

  const keluar = (pesan = '') => {
    pemberitahuan.value = '';
    generasi.value++;
    token.value = '';
    simpan('');
    urutDaftar++;
    bersihkanHasil();
    pilihan.value = null;
    proses.value = gabungan.value = []; // tidak ada sisa draf di memori
    muatDaftar().then(() => { if (pesan) galatDaftar.value = pesan; });
  };

  /** Panggilan API dengan token; token ditolak -> keluar dari mode admin. */
  const api = async (path, opsi = {}) => {
    try {
      return await apiAnalisis(path, { ...opsi, token: token.value });
    } catch (err) {
      if (token.value && (err.status === 401 || err.status === 403)) keluar('Token admin ditolak; keluar dari mode admin.');
      throw err;
    }
  };

  async function muatDaftar() {
    const urut = ++urutDaftar;
    try {
      const [p, g] = await Promise.all([api('/proses'), api('/gabungan')]);
      if (urut !== urutDaftar) return;
      proses.value = p.proses;
      gabungan.value = g.gabungan;
      galatDaftar.value = '';
    } catch (err) {
      if (urut !== urutDaftar) return;
      proses.value = gabungan.value = []; // jangan tampilkan daftar basi
      galatDaftar.value = err.message;
    }
  }

  /** Muat hasil untuk pilihan saat ini. Hasil lama dikosongkan dulu agar angka/warna lama tidak menempel di judul baru. */
  const muatHasil = async () => {
    bersihkanHasil();
    const id = pilihan.value;
    if (!id) return;
    const urut = urutHasil;
    muat.value = true;
    const masih = () => urut === urutHasil;
    try {
      if (jenis.value === 'bahaya') {
        const r = await api(`/proses/${id}/ringkasan?ambang=${ambang.value}`);
        if (!masih()) return;
        if (r.pengganti) return ganti(r.pengganti);
        hasil.value = r;
        if (r.status === SEDANG_DIPERBARUI || r.bersinggungan === undefined) return;
        if (r.jenis_target === 'bangunan') {
          const w = await api(`/proses/${id}/warna?ambang=${ambang.value}`);
          if (masih()) warna.value = w;
        } else {
          const o = await api(`/proses/${id}/objek?ambang=${ambang.value}`);
          if (masih()) objek.value = o;
        }
      } else {
        const r = await api(`/gabungan/${id}/ringkasan`);
        if (!masih()) return;
        if (r.pengganti) return ganti(r.pengganti);
        hasil.value = r;
        if (r.status === SEDANG_DIPERBARUI) return;
        const w = await api(`/gabungan/${id}/warna`);
        if (!masih()) return;
        if (w.objek) warna.value = w;
        else hasil.value = w; // ditarik di antara dua permintaan
      }
    } catch (err) {
      if (!masih()) return;
      hasil.value = null;
      galat.value = err.message;
    } finally {
      if (masih()) muat.value = false;
    }
  };

  /** Hasil lama sudah punya pengganti terverifikasi: tampilkan yang baru. */
  async function ganti(id) {
    pilihan.value = id;
    generasi.value++;
    await muatDaftar();
    await muatHasil();
    pemberitahuan.value = 'Hasil sebelumnya sudah diganti; menampilkan hasil terbaru yang terverifikasi.';
  }

  /** Periksa ulang status hasil yang sedang tampil (berkala), tanpa mengosongkannya bila tidak berubah. */
  const periksa = async () => {
    const id = banding.value?.proses_id ?? pilihan.value;
    const h = hasil.value;
    if (!id || (!h && !banding.value)) return;
    const urut = urutHasil;
    let r;
    try {
      r = await api(jenis.value === 'bahaya' || banding.value ? `/proses/${id}/ringkasan?ambang=${ambang.value}` : `/gabungan/${id}/ringkasan`);
    } catch (err) {
      if (urut !== urutHasil || err.status !== 404) return; // backend tidak terjangkau: coba lagi nanti
      r = null;
    }
    if (urut !== urutHasil) return;
    if (r?.pengganti) return ganti(r.pengganti);
    const usang = r?.status === 'terverifikasi' && r.utuh === false;
    const statusBerubah = !r || r.status !== (banding.value ? banding.value.status : h.status) || (!banding.value && r.utuh !== h.utuh);
    if (!statusBerubah && (banding.value || tandaHasil(r) === tandaHasil(h))) return;
    const nama = judul.value;
    if (statusBerubah) generasi.value++;
    if (banding.value) bersihkanHasil();
    await muatDaftar();
    await muatHasil();
    if (!statusBerubah) return; // hanya keterangan yang berubah (mis. catatan publik)
    const masihTampil = !!peta.value || hasil.value?.bersinggungan !== undefined || !!hasil.value?.rentang;
    pemberitahuan.value = pesanPerubahan(nama, usang ? 'usang' : r?.status, masihTampil);
  };

  const halamanObjek = async (halaman) => {
    const urut = urutHasil;
    try {
      const o = await api(`/proses/${pilihan.value}/objek?ambang=${ambang.value}&halaman=${halaman}`);
      if (urut === urutHasil) objek.value = o;
    } catch (err) {
      if (urut !== urutHasil) return;
      await muatHasil(); // angka lama tidak boleh bertahan (mungkin sudah ditarik)
      pemberitahuan.value = err.message;
    }
  };

  const pilih = (id) => {
    pilihan.value = id;
    pemberitahuan.value = '';
    return muatHasil();
  };
  const gantiJenis = (j) => {
    jenis.value = j;
    modeWarna.value = 'zona';
    return pilih(null);
  };
  /** Dipanggil saat tab dibuka lagi. Lewat periksa(), agar hasil yang ditarik atau diganti tetap diberitahukan. */
  const segarkan = async () => {
    await muatDaftar();
    if (!pilihan.value || banding.value) return;
    await (hasil.value ? periksa() : muatHasil());
  };
  const hapusPewarnaan = () => (banding.value ? tampilkanBanding(null) : pilih(null));

  const masuk = async (nilai) => {
    await apiAnalisis('/antrean', { token: nilai }); // 401/403/503 dilempar ke formulir
    token.value = nilai;
    simpan(nilai);
    await muatDaftar();
    await muatHasil(); // muat ulang penuh: admin melihat lebih banyak daripada publik
  };

  const unduh = async () => {
    const id = pilihan.value;
    const bahaya = jenis.value === 'bahaya';
    try {
      await unduhCsv(bahaya ? `/proses/${id}/csv?ambang=${ambang.value}` : `/gabungan/${id}/csv`, `analisis-${bahaya ? 'proses' : 'gabungan'}-${id}.csv`, token.value);
    } catch (err) {
      galat.value = err.message;
    }
  };

  const tampilkanBanding = (b) => {
    banding.value = b;
  };
  const lihat = ({ id_bangunan, lon, lat }) => {
    sorot.value = id_bangunan ?? null;
    tujuan.value = { lon, lat };
  };

  return {
    token, admin, proses, gabungan, galatDaftar, jenis, target, pilihan, ambang, modeWarna, hasil, objek, warna, banding, muat, galat, sorot, tujuan,
    peta, legenda, kelasAda, judul, pewarnaan, ambangAktif, pemberitahuan, generasi, periksa, hapusPewarnaan, api, muatDaftar, muatHasil, pilih, gantiJenis, segarkan, halamanObjek, masuk, keluar, unduh, tampilkanBanding, lihat
  };
});
