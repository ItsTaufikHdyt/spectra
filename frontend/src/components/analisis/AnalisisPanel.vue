<template>
  <div class="space-y-3 text-body">
    <p v-if="store.pemberitahuan" class="rounded-xl border border-bontang-warn bg-bontang-panel p-2 text-small">{{ store.pemberitahuan }}</p>

    <section v-if="store.banding" aria-label="Mode banding" class="rounded-2xl border-2 border-bontang-warn bg-bontang-panel p-3 space-y-2">
      <h3 class="font-bold text-bontang-warn">Mode banding versi{{ store.pewarnaan?.status ? ` (${store.pewarnaan.status})` : '' }}</h3>
      <p class="text-small">Peta menunjukkan perubahan {{ store.banding.lapisan }} dari proses #{{ store.banding.dibandingkan_dengan }} ke #{{ store.banding.proses_id }}, ambang {{ store.banding.ambang }}%. Angka hasil lain disembunyikan selama banding.</p>
      <button type="button" class="tombol w-full" @click="store.tampilkanBanding(null)">Keluar mode banding</button>
    </section>

    <UiCard v-if="!store.banding" title="Analisis">
      <div class="space-y-3">
        <div v-if="jenisAda.length > 1" role="group" aria-label="Jenis analisis" class="grid grid-cols-3 gap-1 p-1 rounded-lg bg-bontang-ink border border-bontang-line">
          <button
            v-for="j in jenisAda"
            :key="j.id"
            type="button"
            :aria-pressed="store.jenis === j.id"
            class="px-1 py-1.5 rounded-md text-small font-semibold"
            :class="store.jenis === j.id ? 'bg-bontang-accent text-bontang-accent-ink' : 'text-bontang-muted hover:text-bontang-text'"
            @click="store.gantiJenis(j.id)"
          >
            {{ j.label }}
          </button>
        </div>

        <p v-if="store.galatDaftar" role="alert" class="text-small text-bontang-danger">{{ store.galatDaftar }}</p>

        <template v-if="store.jenis === 'bahaya'">
          <label v-if="targets.length > 1" class="block space-y-1">
            <span class="text-small font-semibold text-bontang-muted">Target</span>
            <select :value="store.target" class="isian" @change="gantiTarget($event.target.value)">
              <option v-for="t in targets" :key="t" :value="t">{{ t }}</option>
            </select>
          </label>
          <label class="block space-y-1">
            <span class="text-small font-semibold text-bontang-muted">Bahaya</span>
            <select :value="store.pilihan ?? ''" class="isian disabled:opacity-60" data-uji="pilih-bahaya" :disabled="!kelompok.length" @change="store.pilih(Number($event.target.value) || null)">
              <option value="">{{ kelompok.length ? 'Pilih hasil analisis…' : 'Belum ada hasil analisis' }}</option>
              <optgroup v-for="g in kelompok" :key="g.judul" :label="g.judul">
                <option v-for="p in g.isi" :key="p.id" :value="p.id">{{ labelProses(p) }}</option>
              </optgroup>
            </select>
          </label>
          <details>
            <summary class="cursor-pointer text-small font-semibold text-bontang-muted">Pengaturan lanjutan{{ store.ambang === '10' ? '' : ` (ambang ${store.ambang}%)` }}</summary>
            <fieldset class="space-y-1 pt-1">
            <legend class="text-small font-semibold text-bontang-muted">Ambang tapak tertutup</legend>
            <div class="grid grid-cols-4 gap-1">
              <label v-for="a in AMBANG" :key="a" class="relative cursor-pointer">
                <input v-model="store.ambang" type="radio" name="ambang-analisis" :value="a" class="peer sr-only" @change="store.muatHasil()" />
                <span class="block rounded-md border border-bontang-edge py-1 text-center text-small peer-checked:border-bontang-accent peer-checked:bg-bontang-accent peer-checked:text-bontang-accent-ink peer-focus-visible:ring-2 peer-focus-visible:ring-bontang-accent">{{ a }}%</span>
              </label>
            </div>
            </fieldset>
          </details>
          <p v-if="!kelompok.length && !store.galatDaftar" class="text-small text-bontang-muted">Belum ada hasil analisis terverifikasi. {{ CARA_MENGISI }}</p>
        </template>

        <template v-else>
          <label class="block space-y-1">
            <span class="text-small font-semibold text-bontang-muted">{{ store.jenis === 'deret_kejadian' ? 'Deret kejadian banjir' : 'Profil multi-bahaya' }}</span>
            <select :value="store.pilihan ?? ''" class="isian disabled:opacity-60" data-uji="pilih-gabungan" :disabled="!daftarGabungan.length" @change="store.pilih(Number($event.target.value) || null)">
              <option value="">{{ daftarGabungan.length ? 'Pilih hasil gabungan…' : 'Belum ada hasil gabungan' }}</option>
              <option v-for="g in daftarGabungan" :key="g.id" :value="g.id">{{ labelGabungan(g) }}</option>
            </select>
          </label>
          <p v-if="!daftarGabungan.length && !store.galatDaftar" class="text-small text-bontang-muted">Belum ada hasil gabungan terverifikasi. {{ CARA_MENGISI }}</p>
        </template>
      </div>
    </UiCard>

    <p role="status" class="sr-only">{{ statusSingkat }}</p>
    <section v-if="store.pilihan && !store.banding" :aria-busy="store.muat" data-uji="hasil" class="rounded-2xl border border-bontang-line bg-bontang-panel p-3 space-y-3">
      <p v-if="store.muat && !store.hasil" class="text-bontang-muted">Memuat hasil…</p>
      <p v-if="store.galat" role="alert" class="text-small text-bontang-danger">{{ store.galat }}</p>

      <template v-if="hasil">
        <p v-if="lencana" class="inline-block rounded-full border border-bontang-warn px-2 py-0.5 text-small font-semibold text-bontang-warn">{{ lencana }}</p>
        <h3 class="text-title font-bold break-words">{{ judul }}</h3>

        <p v-if="hasil.status === SEDANG_DIPERBARUI" class="rounded-lg bg-bontang-raised p-3">Sedang diperbarui. Angka dan pewarnaan akan tampil lagi setelah hasil baru diverifikasi.</p>
        <p v-else-if="!lengkap" class="text-bontang-muted">Belum ada angka: proses {{ hasil.status }}.</p>
        <template v-else>
          <p v-if="hasil.sumber_diperbarui" class="rounded-lg border border-bontang-warn p-2 text-small">
            Data sumber diperbarui {{ waktuWita(hasil.sumber_diperbarui) }} — hasil baru menunggu verifikasi.
          </p>

          <label v-if="store.warna && store.jenis === 'bahaya'" class="flex items-center justify-between gap-2 text-small font-semibold text-bontang-muted">
            Warnai menurut
            <select v-model="store.modeWarna" class="rounded-md border border-bontang-edge bg-bontang-panel px-2 py-1 text-bontang-text">
              <option value="zona">Zona keyakinan</option>
              <option value="persen">Persen tapak</option>
              <option v-if="store.kelasAda.length" value="kelas">Kelas bahaya</option>
            </select>
          </label>
          <section v-if="store.legenda" aria-label="Legenda peta" class="text-small space-y-1">
            <h4 class="font-semibold text-bontang-muted">{{ store.legenda.judul }}</h4>
            <ul class="space-y-0.5">
              <li v-for="i in store.legenda.item" :key="i.label" class="flex items-center gap-2">
                <span class="h-3.5 w-3.5 shrink-0 rounded-sm border border-bontang-edge" :style="{ background: i.color ?? warnaBangunan }" aria-hidden="true"></span>
                {{ i.label }}
              </li>
            </ul>
          </section>

          <CatatanTileMati />
          <HasilProses v-if="store.jenis === 'bahaya'" :hasil="hasil" />
          <HasilGabungan v-else :hasil="hasil" />

          <button type="button" class="tombol w-full" @click="store.unduh()">Unduh CSV</button>
        </template>
      </template>
    </section>

    <details class="rounded-2xl border border-bontang-line bg-bontang-panel px-3 py-2" :open="store.admin" @toggle="adminDibuka = $event.target.open">
      <summary class="cursor-pointer font-semibold">Mode admin</summary>
      <AdminPanel v-if="adminDibuka || store.admin" class="pt-2" />
    </details>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import AdminPanel from './AdminPanel.vue';
import HasilGabungan from './HasilGabungan.vue';
import HasilProses from './HasilProses.vue';
import CatatanTileMati from './CatatanTileMati.vue';
import UiCard from '@/components/ui/UiCard.vue';
import { useAnalisisStore } from '@/stores/analisisStore';
import { useThemeStore } from '@/stores/themeStore';
import { AMBANG, GABUNGAN_AKTIF, SEDANG_DIPERBARUI, kelompokBahaya, periodeTeks, statusPilihan, waktuWita } from '@/utils/analisis';
import { getMapColors } from '@/utils/mapColors';

const props = defineProps({ aktif: { type: Boolean, default: false } });
const store = useAnalisisStore();
const themeStore = useThemeStore();
const adminDibuka = ref(false);

const CARA_MENGISI = 'Admin: buka Mode admin, tekan Hitung, lalu Terbitkan.';
const JENIS = [
  { id: 'bahaya', label: 'Satu bahaya' },
  { id: 'deret_kejadian', label: 'Deret banjir' },
  { id: 'multi_bahaya', label: 'Multi-bahaya' }
];

// Deret dan multi-bahaya hanya ditawarkan bila hasilnya ada (admin selalu).
const jenisAda = computed(() => JENIS.filter((j) => j.id === 'bahaya' || (GABUNGAN_AKTIF && (store.admin || store.gabungan.some((g) => g.jenis === j.id)))));
const namaTarget = (p) => p.target ?? (p.judul?.split(' × ')[1] || 'Bangunan 3D');
const targets = computed(() => [...new Set(['Bangunan 3D', ...store.proses.map(namaTarget)])]);
const kelompok = computed(() => kelompokBahaya(store.proses.filter((p) => namaTarget(p) === store.target)));
const daftarGabungan = computed(() => store.gabungan.filter((g) => g.jenis === store.jenis));

const gantiTarget = (t) => {
  store.target = t;
  store.pilih(null);
};

const labelProses = (p) =>
  p.status === SEDANG_DIPERBARUI ? p.judul : `${p.sifat === 'kejadian' ? periodeTeks(p.periode_label, p.periode_parsial) : p.lapisan}${statusPilihan(p)}`;
const labelGabungan = (g) => (g.status === SEDANG_DIPERBARUI ? `Hasil #${g.id} — sedang diperbarui` : `${g.judul} #${g.id} (ambang ${g.ambang}%)${statusPilihan(g)}`);

const hasil = computed(() => store.hasil);
const lengkap = computed(() => (store.jenis === 'bahaya' ? hasil.value?.bersinggungan !== undefined : !!hasil.value?.rentang));
const judul = computed(() => store.judul || (hasil.value.status === SEDANG_DIPERBARUI ? `Hasil #${hasil.value.id}` : ''));
// Hanya satu kalimat yang dibacakan pembaca layar, bukan seluruh panel. Pemberitahuan diumumkan oleh MapOverlay.
const statusSingkat = computed(() => (store.muat ? 'Memuat hasil' : hasil.value ? `Hasil dimuat: ${judul.value}` : ''));
const lencana = computed(() => {
  const s = hasil.value?.status;
  if (s === 'terverifikasi' && hasil.value.utuh === false) return 'Usang — tidak tampil untuk umum';
  if (!s || s === 'terverifikasi' || s === SEDANG_DIPERBARUI) return '';
  return s === 'draf' ? 'Draf — belum diverifikasi' : `Status: ${s} — tidak tampil untuk umum`;
});
const warnaBangunan = computed(() => getMapColors(themeStore.theme).building);

// Tab dibuka (lagi) atau jendela kembali terlihat: hasil bisa sudah ditarik atau diganti.
watch(() => props.aktif, (a) => { if (a) store.segarkan(); }, { immediate: true });
const terlihat = () => { if (!document.hidden && props.aktif) store.muatDaftar(); }; // status hasil diperiksa useAnalisisPeta
document.addEventListener('visibilitychange', terlihat);
onBeforeUnmount(() => document.removeEventListener('visibilitychange', terlihat));
</script>

<style scoped>
.isian {
  width: 100%;
  border-radius: 8px;
  border: 1px solid rgb(var(--bontang-edge));
  background: rgb(var(--bontang-panel));
  color: rgb(var(--bontang-text));
  padding: 6px 8px;
}
.tombol {
  border-radius: 8px;
  border: 1px solid rgb(var(--bontang-edge));
  padding: 6px 12px;
  font-weight: 600;
}
.tombol:hover {
  background: rgb(var(--bontang-raised));
}
</style>
