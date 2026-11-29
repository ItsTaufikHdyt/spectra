<template>
  <section aria-labelledby="judul-profil" class="space-y-2">
    <h3 id="judul-profil" class="text-small font-semibold text-bontang-muted">Profil bahaya</h3>
    <p v-if="store.banding" class="text-small">Mode banding versi aktif: angka hasil lain disembunyikan.</p>
    <p v-else-if="galat" role="alert" class="text-small text-bontang-danger">{{ galat }}</p>
    <p v-else-if="!data" class="text-small text-bontang-muted">Memuat profil…</p>
    <template v-else>
      <p v-if="basi" class="text-small text-bontang-warn">Belum dapat diperiksa ulang; ini data yang diambil sebelumnya.</p>
      <p v-if="!data.jumlah_analisis" class="text-small">Belum ada analisis terverifikasi untuk bangunan.</p>
      <p v-else-if="!data.bahaya.length" class="text-small">Tidak tercatat pada {{ data.jumlah_analisis }} analisis yang tersedia. Ini bukan pernyataan bebas bahaya.</p>
      <p v-if="periodeBanjir.length" class="text-small">
        <span class="font-semibold">Periode pendataan banjir yang mengenainya:</span> {{ periodeBanjir.join(', ') }}
      </p>
      <p v-for="j in data.diperbarui" :key="j" class="rounded-lg bg-bontang-raised p-2 text-small">{{ j }}: sedang diperbarui.</p>

      <article v-for="b in data.bahaya" :key="b.proses_id" class="rounded-lg border border-bontang-line p-2 space-y-1">
        <p v-if="b.status !== 'terverifikasi'" class="text-small font-semibold text-bontang-warn">Draf — belum diverifikasi</p>
        <h4 class="font-semibold break-words">{{ b.judul }}</h4>
        <p class="text-small">
          {{ ZONA[b.zona] }}<template v-if="b.zona !== 'sekitar'"> · {{ posisiAmbang(b.persen, store.ambangAktif) }}</template><template v-if="b.kelas?.length"> · kelas {{ b.kelas.join(', ') }}</template>
        </p>
        <details>
          <summary class="cursor-pointer text-small text-bontang-accent">Sumber dan ketelitian</summary>
          <Keterangan :sumber="b" class="pt-1" />
        </details>
        <p v-if="b.catatan_publik" class="text-small">Catatan admin: {{ b.catatan_publik }}</p>
      </article>

      <div v-if="data.fasilitas.length" class="space-y-1">
        <h4 class="text-small font-semibold text-bontang-muted">Fasilitas terkait</h4>
        <ul class="text-small">
          <li v-for="(f, i) in data.fasilitas" :key="i">{{ f.nama || 'Tanpa nama' }} — {{ f.lapisan }} (kaitan {{ f.kaitan }})</li>
        </ul>
      </div>
      <p class="text-caption text-bontang-muted">Hasil per bangunan bersifat indikatif, bukan hasil survei lapangan.</p>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import Keterangan from './Keterangan.vue';
import { useAnalisisStore } from '@/stores/analisisStore';
import { periodeTeks, posisiAmbang } from '@/utils/analisis';

const props = defineProps({ id: { type: String, required: true } });
const store = useAnalisisStore();
const data = ref(null);
const galat = ref('');

const ZONA = { inti: 'Zona inti', tepi: 'Zona tepi', sekitar: 'Zona sekitar (hanya dalam jarak toleransi, tidak bersinggungan)' };
const periodeBanjir = computed(() =>
  (data.value?.bahaya ?? [])
    .filter((b) => b.subkategori === 'banjir' && b.sifat === 'kejadian' && b.zona !== 'sekitar')
    .map((b) => periodeTeks(b.periode_label, b.periode_parsial))
    .sort()
);

const basi = ref(false);
let urut = 0;
/** kosongkan=false: muat ulang diam-diam; isi lama tetap tampil sampai jawaban baru tiba. */
const muat = async (kosongkan) => {
  const u = ++urut;
  if (kosongkan) {
    data.value = null;
    galat.value = '';
    basi.value = false;
  }
  try {
    const r = await store.api(`/bangunan/${props.id}`);
    if (u !== urut) return;
    data.value = r;
    galat.value = '';
    basi.value = false;
  } catch (err) {
    if (u !== urut) return;
    if (data.value) basi.value = true;
    else galat.value = err.message;
  }
};
// Masuk/keluar admin atau status hasil berubah: muat ulang agar draf atau hasil yang ditarik tidak tertinggal di kartu.
watch([() => store.token, () => store.generasi], () => muat(true), { immediate: true });

// Hasil mana pun bisa ditarik kapan saja, juga yang tidak sedang dipilih: periksa ulang berkala dan saat jendela terlihat.
const berkala = () => { if (!document.hidden) muat(false); };
const timer = setInterval(berkala, 30_000);
document.addEventListener('visibilitychange', berkala);
onBeforeUnmount(() => {
  clearInterval(timer);
  document.removeEventListener('visibilitychange', berkala);
});
</script>
