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

      <section v-if="kartu" ref="kartuEl" tabindex="-1" class="rounded-lg border border-bontang-edge p-2 space-y-2" aria-label="Konfirmasi analisis">
        <h4 class="font-semibold">Konfirmasi: {{ kartu.l.judul }} × {{ kartu.target }}</h4>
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
        <div class="flex gap-2">
          <button type="button" class="tombol" :disabled="!oleh" @click="jalankan">Jalankan</button>
          <button type="button" class="tombol" @click="kartu = null">Batal</button>
        </div>
      </section>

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

      <fieldset class="space-y-1">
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

      <section class="space-y-1" aria-label="Antrean">
        <h4 class="font-semibold">Antrean</h4>
        <ul class="max-h-40 overflow-y-auto">
          <li v-for="t in antrean.slice(0, 30)" :key="t.id" class="break-words">#{{ t.id }} {{ t.jenis_tugas }} — {{ t.status }}<span v-if="t.galat" class="text-bontang-danger">: {{ t.galat }}</span></li>
        </ul>
        <button type="button" class="tombol" @click="segarkan">Segarkan</button>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { useAnalisisStore } from '@/stores/analisisStore';
import { CATATAN_RENTANG, periodeTeks, statusPilihan } from '@/utils/analisis';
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
    if (t.status === 'selesai') return lapor(`Tugas #${tid} selesai.`);
    if (t.status === 'gagal') return lapor(`Tugas #${tid} gagal: ${t.galat}`, true);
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
      await pantau(r.tugas_id);
      await segarkan();
    }
    return true;
  } catch (err) {
    lapor(err.message, true);
    return false;
  }
};

const putuskan = async (jenis, id, aksi) => {
  if (!window.confirm(`${aksi === 'verifikasi' ? 'Verifikasi' : 'Arsipkan'} ${jenis} #${id}? ${aksi === 'verifikasi' ? 'Hasilnya akan tampil untuk umum.' : 'Hasilnya ditarik dari umum.'}`)) return;
  await kirim(`/${jenis}/${id}/${aksi}`, aksi === 'verifikasi' ? { oleh: oleh.value } : undefined, aksi === 'verifikasi' ? `${jenis} #${id} dikirim untuk diverifikasi.` : `${jenis} #${id} dikirim untuk diarsipkan.`);
  store.generasi++; // kartu bangunan dimuat ulang sekarang, tidak menunggu pemeriksaan berkala
  await store.muatHasil();
};

const kartuEl = ref(null);
const tinjau = async () => {
  const l = lapisan.value.find((x) => x.id === bahayaId.value);
  const target = lapisan.value.find((x) => x.id === targetId.value)?.judul ?? 'Bangunan 3D';
  const token = store.token;
  kartu.value = { l, target, p: null };
  await nextTick();
  kartuEl.value?.focus();
  try {
    const p = await store.api(`/lapisan/${l.id}/pratinjau`);
    if (token === store.token && kartu.value?.l.id === l.id) kartu.value = { l, target, p };
    lapor('');
  } catch (err) {
    lapor(err.message, true);
  }
};

const jalankan = async () => {
  if (await kirim('/proses', { oleh: oleh.value, bahaya: bahayaId.value, target: targetId.value }, 'Proses diantrekan.')) kartu.value = null;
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
