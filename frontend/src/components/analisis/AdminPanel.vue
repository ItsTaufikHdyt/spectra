<template>
  <div class="space-y-3 text-small">
    <form v-if="!store.admin" class="space-y-2" @submit.prevent="masuk">
      <label class="block space-y-1">
        <span class="font-semibold text-bontang-muted">Token admin</span>
        <input v-model="tokenIsian" type="password" autocomplete="off" required class="isian" data-uji="token" />
      </label>
      <button type="submit" class="tombol">Masuk</button>
      <p class="text-bontang-muted">Token disimpan hanya untuk sesi tab ini.</p>
    </form>

    <template v-else>
      <div class="flex items-center justify-between gap-2">
        <p class="font-semibold text-bontang-warn">Mode admin aktif: draf terlihat</p>
        <button type="button" class="tombol" data-uji="keluar" @click="store.keluar()">Keluar</button>
      </div>
      <label class="block space-y-1">
        <span class="font-semibold text-bontang-muted">Nama Anda (dicatat pada keputusan)</span>
        <input v-model.trim="oleh" class="isian" maxlength="100" data-uji="oleh" />
      </label>
    </template>

    <p role="status" class="break-words" :class="gagal ? 'text-bontang-danger' : 'text-bontang-text'">{{ pesan }}</p>

    <template v-if="store.admin">
      <section class="rounded-lg border border-bontang-line p-2 space-y-1" aria-label="Antrean">
        <div class="flex items-center justify-between gap-2">
          <h4 class="font-semibold">Antrean</h4>
          <button type="button" class="tombol" @click="segarkan">Segarkan</button>
        </div>
        <p role="status" :class="jumlahAktif ? 'font-semibold text-bontang-warn' : 'text-bontang-ok'">
          {{ jumlahAktif ? `${jumlahAktif} pekerjaan belum selesai…` : 'Tidak ada pekerjaan yang menunggu.' }}
        </p>
        <ul class="max-h-40 overflow-y-auto space-y-0.5">
          <li v-for="t in barisAntrean" :key="t.id" class="flex items-start justify-between gap-2">
            <span class="min-w-0 break-words">{{ t.nama }}<span v-if="t.galat" class="block text-bontang-danger">{{ t.galat }}</span></span>
            <strong class="shrink-0" :class="t.status === 'gagal' ? 'text-bontang-danger' : t.aktif ? 'text-bontang-warn' : 'text-bontang-muted'">{{ t.status }}</strong>
          </li>
        </ul>
      </section>

      <button type="button" class="tombol w-full" @click="cariData">Cari data baru di geoportal</button>

      <!-- Alur utama: Ambil data -> Hitung -> Lihat -> Terbitkan -->
      <section class="space-y-1" aria-label="Lapisan bahaya">
        <h4 class="font-semibold">Lapisan bahaya</h4>
        <p v-if="!oleh" class="text-bontang-warn">Isi nama Anda dulu agar tombol aktif.</p>
        <ul class="space-y-1">
          <li v-for="b in daftarBahaya" :key="b.lapisan.id" :data-lapisan="b.lapisan.id" class="rounded-lg border border-bontang-line p-2 space-y-1">
            <p class="break-words">{{ b.lapisan.judul }} — <strong>{{ b.status }}</strong></p>
            <div class="flex flex-wrap gap-1">
              <button v-if="b.status === 'belum diambil' && b.lapisan.status_wfs === 'terbit'" type="button" class="tombol" @click="ambil(b.lapisan)">Ambil data</button>
              <button v-if="b.bisaHitung" type="button" class="tombol" :disabled="!oleh" @click="siapkanHitung(b.lapisan)">{{ b.terbit || b.lagi ? 'Hitung ulang' : 'Hitung' }}</button>
              <button v-if="b.draf || b.terbit" type="button" class="tombol" @click="lihat(b.draf ?? b.terbit)">Lihat</button>
              <button v-if="b.draf" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', b.draf.id, 'verifikasi')">Terbitkan</button>
              <button v-if="b.terbit" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', b.terbit.id, 'arsipkan')">Tarik</button>
              <button v-if="b.lagi" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', b.lagi.id, 'verifikasi')">Terbitkan lagi</button>
            </div>
            <ul v-if="b.lain.length" class="space-y-1 border-l-2 border-bontang-line pl-2">
              <li v-for="p in b.lain" :key="p.id" class="space-y-1">
                <p class="break-words">× {{ p.target }} — <strong>{{ p.status === 'diarsipkan' ? 'ditarik' : p.status === 'terverifikasi' ? 'terbit' : p.status }}</strong></p>
                <div class="flex flex-wrap gap-1">
                  <button v-if="p.status === 'draf' || p.status === 'terverifikasi'" type="button" class="tombol" @click="lihat(p)">Lihat</button>
                  <button v-if="p.status === 'draf'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', p.id, 'verifikasi')">Terbitkan</button>
                  <button v-if="p.status === 'terverifikasi'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', p.id, 'arsipkan')">Tarik</button>
                  <button v-if="p.status === 'diarsipkan'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', p.id, 'verifikasi')">Terbitkan lagi</button>
                </div>
              </li>
            </ul>
            <details @toggle="catatan[b.lapisan.id] ??= b.lapisan.catatan_publik ?? ''">
              <summary class="cursor-pointer text-bontang-muted" :aria-label="`Pilihan lain untuk ${b.lapisan.judul}`">⋯ Lainnya</summary>
              <div class="space-y-1 pt-1">
                <button v-if="b.lapisan.versi_id" type="button" class="tombol" @click="ambil(b.lapisan)">Perbarui data</button>
                <label class="block">Catatan publik (tampil di setiap hasil)
                  <textarea v-model="catatan[b.lapisan.id]" rows="2" maxlength="2000" class="isian" data-uji="catatan"></textarea>
                </label>
                <button type="button" class="tombol" :disabled="!oleh" @click="simpanCatatanBaris(b.lapisan.id)">Simpan catatan</button>
              </div>
            </details>
          </li>
        </ul>
      </section>

      <details v-if="bisaDihapus.length" class="rounded-lg border border-bontang-line p-2" data-uji="hapus">
        <summary class="cursor-pointer font-semibold">Hapus hasil analisis ({{ bisaDihapus.length }})</summary>
        <p class="pt-1 text-bontang-muted">Penghapusan permanen. Hasil yang sedang terbit harus ditarik dulu.</p>
        <ul class="max-h-56 overflow-y-auto space-y-1 pt-1">
          <li v-for="p in bisaDihapus" :key="p.id" class="flex items-start justify-between gap-2 rounded-lg border border-bontang-line p-2">
            <span class="min-w-0 break-words">#{{ p.id }} {{ p.lapisan }} × {{ p.target || 'Bangunan 3D' }} — <strong>{{ p.status }}</strong><span class="block text-bontang-muted">dihitung {{ waktuWita(p.waktu_selesai) }}</span></span>
            <button type="button" class="tombol shrink-0 text-bontang-danger" :aria-label="`Hapus hasil #${p.id}`" @click="hapus(p)">Hapus</button>
          </li>
        </ul>
      </details>

      <section v-if="kartu" ref="kartuEl" tabindex="-1" class="rounded-lg border border-bontang-edge p-2 space-y-2" aria-label="Konfirmasi analisis">
        <h4 class="font-semibold">Konfirmasi: {{ kartu.l.judul }}<template v-if="!kartu.hitung"> × {{ kartu.target }}</template></h4>
        <label v-if="kartu.hitung" class="block">Hitung untuk
          <select v-model="targetId" class="isian">
            <option :value="null">Bangunan 3D</option>
            <option v-for="l in lapisanTarget" :key="l.id" :value="l.id">{{ l.judul }}</option>
          </select>
        </label>
        <dl class="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5">
          <dt class="text-bontang-muted">Kategori</dt><dd>{{ kartu.l.kategori }} / {{ kartu.l.subkategori }} ({{ kartu.l.status_kategori }})</dd>
          <dt class="text-bontang-muted">Abstrak</dt><dd>{{ kartu.l.abstrak || 'tanpa abstrak' }}</dd>
          <dt class="text-bontang-muted">Geometri</dt><dd>{{ kartu.l.jenis_geometri ?? 'tidak diketahui' }}</dd>
          <dt class="text-bontang-muted">Jumlah fitur</dt><dd>{{ kartu.l.jumlah_fitur ?? 'belum diambil' }}</dd>
          <dt class="text-bontang-muted">Periode</dt><dd>{{ periodeTeks(kartu.l.periode_label, kartu.l.periode_parsial) ?? 'tidak ada' }}</dd>
          <dt class="text-bontang-muted">Skala</dt><dd>{{ kartu.l.skala ? `1:${formatNumber(kartu.l.skala)}` : 'tidak diketahui' }}</dd>
        </dl>
        <svg v-if="kartu.p" :viewBox="kartu.p.viewbox" class="w-full h-36 rounded bg-bontang-ink" role="img" aria-label="Peta mini cakupan lapisan terhadap batas kelurahan">
          <path v-if="kartu.p.kota" :d="kartu.p.kota" fill="none" class="text-bontang-muted" stroke="currentColor" stroke-width="1" vector-effect="non-scaling-stroke" />
          <path :d="kartu.p.lapisan" class="text-bontang-accent" fill="currentColor" fill-opacity="0.6" stroke="currentColor" vector-effect="non-scaling-stroke" />
        </svg>
        <details v-if="kartu.p">
          <summary class="cursor-pointer">Contoh atribut (teks asli)</summary>
          <pre class="max-h-40 overflow-auto whitespace-pre-wrap break-words" tabindex="0">{{ JSON.stringify(kartu.p.contoh, null, 1) }}</pre>
        </details>
        <p v-if="kartu.hitung">Menekan <strong>Hitung</strong> berarti Anda menyetujui data ini (dan batas wilayah) untuk dipakai. Hasilnya masih draf.</p>
        <div class="flex gap-2">
          <button type="button" class="tombol" :disabled="!oleh" @click="jalankan">{{ kartu.hitung ? 'Hitung' : 'Jalankan' }}</button>
          <button type="button" class="tombol" @click="kartu = null">Batal</button>
        </div>
      </section>

      <details v-if="LANJUTAN_AKTIF" class="rounded-lg border border-bontang-line p-2" data-uji="lanjutan">
        <summary class="cursor-pointer font-semibold">Lanjutan</summary>
        <div class="space-y-3 pt-2">
      <!-- Jalankan proses: selalu lewat kartu konfirmasi -->
      <fieldset class="space-y-2">
        <legend class="font-semibold">Jalankan analisis</legend>
        <label class="block">Bahaya
          <select v-model="bahayaId" class="isian" @change="kartu = null">
            <option :value="null">Pilih…</option>
            <option v-for="l in lapisanBahaya" :key="l.id" :value="l.id">{{ l.judul }} ({{ l.status_kategori }})</option>
          </select>
        </label>
        <label class="block">Target
          <select v-model="targetId" class="isian" @change="kartu = null">
            <option :value="null">Bangunan 3D</option>
            <option v-for="l in lapisanTarget" :key="l.id" :value="l.id">{{ l.judul }} ({{ l.status_kategori }})</option>
          </select>
        </label>
        <button type="button" class="tombol" :disabled="!bahayaId" @click="tinjau">Tinjau sebelum menjalankan</button>
      </fieldset>

      <!-- Proses dan gabungan -->
      <section class="space-y-1" aria-label="Proses">
        <h4 class="font-semibold">Proses</h4>
        <ul class="max-h-72 overflow-y-auto space-y-1">
          <li v-for="p in prosesAktif" :key="p.id" class="rounded-lg border border-bontang-line p-2 space-y-1">
            <p class="break-words">#{{ p.id }} {{ p.judul }}<template v-if="p.periode_label"> ({{ p.periode_label }})</template> — <strong>{{ p.status }}</strong></p>
            <ul v-if="p.peringatan?.length" class="text-bontang-warn"><li v-for="w in p.peringatan" :key="w">{{ w }}</li></ul>
            <div class="flex flex-wrap gap-1">
              <button v-if="p.status === 'draf'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', p.id, 'verifikasi')">Verifikasi</button>
              <button v-if="p.status !== 'diarsipkan'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('proses', p.id, 'arsipkan')">Arsipkan</button>
              <button v-for="lama in pembanding(p)" :key="lama.id" type="button" class="tombol" @click="banding(p.id, lama.id)">Banding dengan #{{ lama.id }}</button>
            </div>
          </li>
        </ul>
      </section>

      <section v-if="hasilBanding" class="rounded-lg border border-bontang-edge p-2 space-y-1" aria-label="Banding versi">
        <h4 class="font-semibold">Banding {{ hasilBanding.lapisan }}: #{{ hasilBanding.proses_id }} dengan #{{ hasilBanding.dibandingkan_dengan }} (ambang {{ hasilBanding.ambang }}%)</h4>
        <p>Bangunan bersinggungan: {{ hasilBanding.jumlah[0] }} → {{ hasilBanding.jumlah[1] }}; masuk {{ hasilBanding.masuk.length }}, keluar {{ hasilBanding.keluar.length }}. Hanya untuk peninjauan.</p>
        <p class="text-bontang-muted">{{ CATATAN_RENTANG }}</p>
        <p v-if="hasilBanding.perubahan_fitur_versi_baru" class="break-words">Fitur versi baru: {{ JSON.stringify(hasilBanding.perubahan_fitur_versi_baru) }}</p>
        <ul class="max-h-32 overflow-y-auto"><li v-for="(v, k) in hasilBanding.per_kelurahan" :key="k">{{ k }}: +{{ v.masuk }} / −{{ v.keluar }}</li></ul>
        <div class="flex gap-2">
          <button type="button" class="tombol" @click="store.tampilkanBanding(hasilBanding)">Tampilkan di peta</button>
          <button type="button" class="tombol" @click="tutupBanding">Tutup</button>
        </div>
      </section>

      <fieldset v-if="GABUNGAN_AKTIF" class="space-y-1">
        <legend class="font-semibold">Gabungan</legend>
        <select v-model="jenisGabungan" class="isian" aria-label="Jenis gabungan">
          <option value="deret_kejadian">Deret kejadian banjir</option>
          <option value="multi_bahaya">Profil multi-bahaya</option>
        </select>
        <label v-for="p in terverifikasiBangunan" :key="p.id" class="flex items-start gap-2">
          <input v-model="dipilih" type="checkbox" :value="p.id" />
          <span class="break-words">#{{ p.id }} {{ p.lapisan }}</span>
        </label>
        <button type="button" class="tombol" :disabled="dipilih.length < 2" @click="buatGabungan">Susun gabungan (ambang {{ store.ambang }}%)</button>
        <ul class="space-y-1">
          <li v-for="g in gabunganAktif" :key="g.id" class="flex flex-wrap items-center gap-1">
            <span>#{{ g.id }} {{ g.judul }} — <strong>{{ g.status }}</strong>{{ g.utuh === false && g.status === 'terverifikasi' ? statusPilihan(g) : '' }}</span>
            <button v-if="g.status === 'draf'" type="button" class="tombol" :disabled="!oleh" @click="putuskan('gabungan', g.id, 'verifikasi')">Verifikasi</button>
            <button type="button" class="tombol" :disabled="!oleh" @click="putuskan('gabungan', g.id, 'arsipkan')">Arsipkan</button>
          </li>
        </ul>
      </fieldset>

      <fieldset class="space-y-1">
        <legend class="font-semibold">Lapisan</legend>
        <select v-model="editId" class="isian" aria-label="Lapisan yang diubah" @change="isiEdit">
          <option :value="null">Pilih lapisan…</option>
          <option v-for="l in lapisan" :key="l.id" :value="l.id">{{ l.judul }} ({{ l.status_kategori }})</option>
        </select>
        <template v-if="edit">
          <label class="block">Catatan publik (tampil di setiap hasil; tidak membatalkan verifikasi)
            <textarea v-model="edit.catatan" rows="3" maxlength="2000" class="isian" data-uji="catatan"></textarea>
          </label>
          <button type="button" class="tombol" :disabled="!oleh" @click="simpanCatatan">Simpan catatan</button>
          <p class="pt-1">Pemetaan atribut (nama kolom sumber). Menyimpan pemetaan membatalkan verifikasi dan mengarsipkan hasil lama.</p>
          <label v-for="k in KOLOM" :key="k" class="block">{{ k }}<input v-model.trim="edit.atribut[k]" class="isian" maxlength="100" /></label>
          <div class="flex flex-wrap gap-1">
            <button type="button" class="tombol" :disabled="!oleh" @click="simpanAtribut">Simpan pemetaan</button>
            <button type="button" class="tombol" :disabled="!oleh" @click="verifikasiLapisan">Verifikasi kategori</button>
            <button type="button" class="tombol" @click="kirim(`/lapisan/${editId}/cek-pembaruan`, undefined, 'Cek pembaruan diantrekan.')">Cek pembaruan</button>
          </div>
          <p class="text-bontang-muted">Arti kode kelas diisi lewat CLI (app.analisis.admin kelas).</p>
        </template>
        <button type="button" class="tombol" @click="kirim('/katalog/sinkron', undefined, 'Sinkron katalog diantrekan.')">Sinkron katalog</button>
      </fieldset>
        </div>
      </details>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { useAnalisisStore } from '@/stores/analisisStore';
import { CATATAN_RENTANG, GABUNGAN_AKTIF, LANJUTAN_AKTIF, barisLapisan, periodeTeks, pesanAmbil, statusPilihan, tugasTeks, waktuWita } from '@/utils/analisis';
import { formatNumber } from '@/utils/format';

const store = useAnalisisStore();
const KOLOM = ['nama', 'kelas', 'tanggal', 'jenis'];

const tokenIsian = ref('');
const oleh = ref('');
const pesan = ref('');
const gagal = ref(false);
const lapisan = ref([]);
const antrean = ref([]);
const bahayaId = ref(null);
const targetId = ref(null);
const kartu = ref(null);
const hasilBanding = ref(null);
const jenisGabungan = ref('deret_kejadian');
const dipilih = ref([]);
const editId = ref(null);
const edit = ref(null);

const lapisanBahaya = computed(() => lapisan.value.filter((l) => l.kategori === 'bahaya'));
const daftarBahaya = computed(() => barisLapisan(lapisan.value, store.proses));
// Yang belum selesai selalu tampil; sisanya 5 terakhir.
const semuaTugas = computed(() => antrean.value.map((t) => ({ id: t.id, galat: t.galat, ...tugasTeks(t, store.proses, lapisan.value) })));
const jumlahAktif = computed(() => semuaTugas.value.filter((t) => t.aktif).length);
const barisAntrean = computed(() => [...semuaTugas.value.filter((t) => t.aktif), ...semuaTugas.value.filter((t) => !t.aktif).slice(0, 5)]);
const bisaDihapus = computed(() => store.proses.filter((p) => ['draf', 'diarsipkan', 'gagal'].includes(p.status)));
const lapisanTarget = computed(() => lapisan.value.filter((l) => l.kategori !== 'bahaya' && l.kategori !== 'wilayah' && l.versi_id));
const prosesAktif = computed(() => store.proses.filter((p) => p.status !== 'diarsipkan'));
const terverifikasiBangunan = computed(() => store.proses.filter((p) => p.status === 'terverifikasi' && p.jenis_target === 'bangunan'));
const gabunganAktif = computed(() => store.gabungan.filter((g) => g.status !== 'diarsipkan'));
// Banding: proses lain atas lapisan bahaya dan target yang sama yang sudah punya angka.
const pembanding = (p) =>
  p.status === 'draf'
    ? store.proses.filter((x) => x.id !== p.id && x.lapisan_id === p.lapisan_id && x.target === p.target && (x.status === 'terverifikasi' || x.id === p.menggantikan_proses_id)).slice(0, 2)
    : [];

const lapor = (teks, galat = false) => {
  pesan.value = teks;
  gagal.value = galat;
};

const segarkan = async () => {
  if (!store.admin) return;
  try {
    const [l, a] = await Promise.all([store.api('/lapisan'), store.api('/antrean')]);
    if (!store.admin) return; // sudah keluar selagi menunggu
    lapisan.value = l.lapisan;
    antrean.value = a.antrean;
    await store.muatDaftar();
  } catch (err) {
    lapor(err.message, true);
  }
};

// Selama ada tugas berjalan/antre sekarang, daftar disegarkan otomatis.
let timer = null;
let hidup = true;
const sibuk = () =>
  antrean.value.some((t) => t.status === 'berjalan' || (t.status === 'antre' && !t.jalankan_setelah)) ||
  store.proses.some((p) => p.status === 'antre' || p.status === 'berjalan');
const jadwalkan = () => {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (store.admin && !document.hidden && sibuk()) await segarkan();
    if (hidup) jadwalkan(); // komponen bisa dilepas selagi menunggu
  }, 3000);
};
jadwalkan();
onBeforeUnmount(() => {
  hidup = false;
  clearTimeout(timer);
});

watch(
  () => store.admin,
  (a) => {
    if (a) return segarkan();
    lapisan.value = antrean.value = dipilih.value = [];
    kartu.value = hasilBanding.value = edit.value = editId.value = bahayaId.value = targetId.value = null;
    lapor('');
  },
  { immediate: true }
);

const masuk = async () => {
  try {
    await store.masuk(tokenIsian.value);
    tokenIsian.value = '';
    lapor('');
  } catch (err) {
    lapor(err.message, true);
  }
};

/** Pantau tugas antrean (jawaban 202) sampai selesai atau gagal. */
const pantau = async (tid) => {
  while (hidup && store.admin) {
    const t = await store.api(`/antrean/${tid}`);
    if (t.status === 'selesai') {
      lapor(`Tugas #${tid} selesai.`);
      return true;
    }
    if (t.status === 'gagal') {
      lapor(`Tugas #${tid} gagal: ${t.galat}`, true);
      return false;
    }
    lapor(`Tugas #${tid} ${t.status}; menunggu proses lain selesai…`);
    await new Promise((r) => setTimeout(r, 2000));
  }
};

const kirim = async (path, body, sukses, method = 'POST') => {
  lapor('Mengirim…');
  try {
    const r = await store.api(path, { method, body });
    lapor(sukses);
    await segarkan();
    if (r.tugas_id) {
      const berhasil = await pantau(r.tugas_id);
      await segarkan();
      return !!berhasil;
    }
    return true;
  } catch (err) {
    lapor(err.message, true);
    return false;
  }
};

const putuskan = async (jenis, id, aksi) => {
  if (!window.confirm(aksi === 'verifikasi' ? `Terbitkan ${jenis} #${id}? Hasilnya akan tampil untuk umum.` : `Tarik ${jenis} #${id}? Hasilnya tidak tampil lagi untuk umum.`)) return;
  await kirim(`/${jenis}/${id}/${aksi}`, aksi === 'verifikasi' ? { oleh: oleh.value } : undefined, aksi === 'verifikasi' ? `${jenis} #${id} dikirim untuk diverifikasi.` : `${jenis} #${id} dikirim untuk diarsipkan.`);
  store.generasi++; // kartu bangunan dimuat ulang sekarang, tidak menunggu pemeriksaan berkala
  await store.muatHasil();
};

const hapus = async (p) => {
  if (!window.confirm(`Hapus permanen hasil #${p.id} (${p.lapisan})? Tidak bisa dibatalkan.`)) return;
  if (store.pilihan === p.id) await store.pilih(null);
  if (store.banding?.proses_id === p.id || store.banding?.dibandingkan_dengan === p.id) tutupBanding();
  if (await kirim(`/proses/${p.id}`, undefined, `Hasil #${p.id} dihapus.`, 'DELETE')) store.generasi++;
};

const catatan = ref({});
const simpanCatatanBaris = (id) => kirim(`/lapisan/${id}`, { oleh: oleh.value, catatan_publik: catatan.value[id] ?? '' }, 'Catatan publik disimpan.', 'PATCH');

/** Ambil isi lapisan dari geoportal. paksa: isinya selalu dibandingkan, tidak hanya tanggal katalog. */
const ambil = async (l) => {
  const sebelum = { ...l };
  if (!(await kirim(`/lapisan/${l.id}/cek-pembaruan`, { paksa: true }, 'Mengambil data dari geoportal…'))) return;
  const sesudah = lapisan.value.find((x) => x.id === l.id);
  if (sesudah) lapor(pesanAmbil(sebelum, sesudah), sesudah.gagal_id !== sebelum.gagal_id);
};
const cariData = async () => {
  const lama = new Set(lapisan.value.map((l) => l.id));
  if (!(await kirim('/katalog/sinkron', undefined, 'Memeriksa katalog geoportal…'))) return;
  const baru = lapisan.value.filter((l) => !lama.has(l.id));
  const bahaya = baru.filter((l) => l.kategori === 'bahaya').length;
  lapor(!baru.length ? 'Tidak ada lapisan baru.' : `${baru.length} lapisan baru (${bahaya} bahaya): ${baru.map((l) => l.judul).join('; ')}`);
};

const kartuEl = ref(null);
const bukaKartu = async (l, target, hitung) => {
  const token = store.token;
  kartu.value = { l, target, hitung, p: null };
  await nextTick();
  kartuEl.value?.focus();
  try {
    const p = await store.api(`/lapisan/${l.id}/pratinjau`);
    if (token === store.token && kartu.value?.l.id === l.id) kartu.value = { ...kartu.value, p };
    lapor('');
  } catch (err) {
    lapor(err.message, true);
  }
};
const tinjau = () =>
  bukaKartu(lapisan.value.find((x) => x.id === bahayaId.value), lapisan.value.find((x) => x.id === targetId.value)?.judul ?? 'Bangunan 3D', false);
const siapkanHitung = (l) => {
  targetId.value = null;
  return bukaKartu(l, 'Bangunan 3D', true);
};

const jalankan = async () => {
  const { l, hitung } = kartu.value;
  if (hitung) {
    // Menyetujui bahan: lapisan ini, target, dan batas wilayah. Urutan antrean menjamin wilayah tersusun sebelum dihitung.
    const target = lapisan.value.find((y) => y.id === targetId.value);
    for (const x of [l, ...(target ? [target] : []), ...lapisan.value.filter((y) => y.kategori === 'wilayah')].filter((y) => y.status_kategori !== 'terverifikasi')) {
      if (!(await kirim(`/lapisan/${x.id}`, { oleh: oleh.value, verifikasi: true }, `${x.judul} disetujui.`, 'PATCH'))) return;
    }
  }
  const bahaya = hitung ? l.id : bahayaId.value;
  if (await kirim('/proses', { oleh: oleh.value, bahaya, target: targetId.value }, 'Perhitungan diantrekan.')) kartu.value = null;
};

/** Tampilkan hasil (draf atau terbit) di panel dan peta. */
const lihat = async (p) => {
  store.target = p.target || 'Bangunan 3D';
  await store.gantiJenis('bahaya');
  await store.pilih(p.id);
  document.querySelector('[data-uji="hasil"]')?.scrollIntoView({ block: 'start' });
};

const banding = async (baru, lama) => {
  const token = store.token;
  try {
    const b = await store.api(`/proses/${baru}/banding/${lama}?ambang=${store.ambang}`);
    if (token !== store.token) return; // sudah keluar selagi menunggu
    const p = store.proses.find((x) => x.id === baru);
    hasilBanding.value = { ...b, status: p?.status, lapisan: p?.lapisan };
    lapor('');
  } catch (err) {
    lapor(err.message, true);
  }
};
const tutupBanding = () => {
  hasilBanding.value = null;
  store.tampilkanBanding(null);
};

const buatGabungan = () => kirim('/gabungan', { jenis: jenisGabungan.value, proses_ids: dipilih.value, ambang: Number(store.ambang) }, 'Gabungan diantrekan.');

const isiEdit = () => {
  const l = lapisan.value.find((x) => x.id === editId.value);
  edit.value = l ? { catatan: l.catatan_publik ?? '', atribut: Object.fromEntries(KOLOM.map((k) => [k, l.pemetaan_atribut?.[k] ?? ''])) } : null;
};
const patch = (isi, sukses) => kirim(`/lapisan/${editId.value}`, { oleh: oleh.value, ...isi }, sukses, 'PATCH');
const simpanCatatan = () => patch({ catatan_publik: edit.value.catatan }, 'Catatan publik disimpan.');
const simpanAtribut = () => patch({ pemetaan_atribut: Object.fromEntries(Object.entries(edit.value.atribut).filter(([, v]) => v)) }, 'Pemetaan disimpan; kategori kembali usulan.');
const verifikasiLapisan = () => patch({ verifikasi: true }, 'Kategori lapisan diverifikasi.');
</script>

<style scoped>
.isian {
  display: block;
  width: 100%;
  border-radius: 8px;
  border: 1px solid rgb(var(--bontang-edge));
  background: rgb(var(--bontang-panel));
  color: rgb(var(--bontang-text));
  padding: 4px 8px;
}
.tombol {
  border-radius: 8px;
  border: 1px solid rgb(var(--bontang-edge));
  padding: 4px 10px;
  font-weight: 600;
}
.tombol:hover:not(:disabled) {
  background: rgb(var(--bontang-raised));
}
.tombol:disabled {
  opacity: 0.5;
}
</style>
