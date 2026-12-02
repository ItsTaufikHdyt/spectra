<template>
  <div class="space-y-3" data-uji="aset3d">
    <p class="m-0 text-small text-bontang-muted" data-uji="ringkasan-aset" aria-live="polite">
      {{ jumlahTampil }} dari {{ kelurahanList.length }} kelurahan tampil<template v-if="kemajuan"> · memuat {{ kemajuan.selesai }}/{{ kemajuan.total }}…</template>
    </p>
    <div v-if="kemajuan" class="h-1.5 rounded-full bg-bontang-ink overflow-hidden" role="progressbar" aria-label="Kemajuan memuat" :aria-valuenow="kemajuan.selesai" :aria-valuemax="kemajuan.total">
      <div class="h-full bg-bontang-accent motion-safe:transition-[width]" :style="{ width: `${(kemajuan.selesai / kemajuan.total) * 100}%` }"></div>
    </div>

    <div class="grid grid-cols-2 gap-2">
      <button type="button" class="aset-btn" data-uji="nyalakan-semua" :disabled="!kelurahanList.length || !!kemajuan" @click="nyalakanSemua">Nyalakan semua</button>
      <button type="button" class="aset-btn" data-uji="matikan-semua" :disabled="!jumlahAda" @click="matikanSemua">Matikan semua</button>
    </div>
    <button v-if="bisaPulihkan" type="button" class="aset-btn w-full" data-uji="pulihkan" @click="pulihkanPilihan">
      Pulihkan pilihan terakhir ({{ pilihanTersimpan().length }} kelurahan)
    </button>
    <button type="button" class="aset-btn w-full" :disabled="!kelurahanList.length" @click="zoomToKota">Tampilkan seluruh kota</button>

    <div v-if="kelurahanList.length" class="space-y-2">
      <label class="sr-only" for="cari-aset">Cari kelurahan</label>
      <input id="cari-aset" v-model="cari" type="search" placeholder="Cari kelurahan" class="w-full px-3 py-1.5 rounded-lg bg-bontang-ink border border-bontang-edge text-small placeholder:text-bontang-subtle" />
      <label class="flex items-center gap-2 text-small"><input v-model="hanyaMuat" type="checkbox" /> Hanya yang dimuat</label>

      <section v-for="g in kelompok" :key="g.kecamatan" :aria-label="g.kecamatan ? `Kecamatan ${g.kecamatan}` : 'Kelurahan'">
        <h4 v-if="g.kecamatan" class="m-0 mb-1 text-small font-semibold text-bontang-muted">Kecamatan {{ g.kecamatan }}</h4>
        <ul class="rounded-lg border border-bontang-line divide-y divide-bontang-line">
          <li v-for="k in g.isi" :key="k.slug" class="flex items-start gap-2 p-2" :data-kelurahan="k.slug">
            <button
              type="button"
              role="switch"
              :aria-checked="status(k.slug) === 'tampil'"
              :aria-label="`Bangunan 3D ${k.nama}`"
              :title="k.nama"
              class="relative mt-0.5 w-9 h-5 shrink-0 rounded-full border motion-safe:transition-colors"
              :class="status(k.slug) === 'tampil' || status(k.slug) === 'memuat' ? 'bg-bontang-accent border-bontang-accent' : 'bg-bontang-ink border-bontang-edge'"
              @click="status(k.slug) === 'mati' || status(k.slug) === 'galat' ? nyalakan(k.slug) : matikan(k.slug)"
            >
              <span class="absolute top-0.5 left-0.5 w-3.5 h-3.5 rounded-full motion-safe:transition-transform" :class="status(k.slug) !== 'mati' && status(k.slug) !== 'galat' ? 'translate-x-4 bg-bontang-accent-ink' : 'bg-bontang-muted'" aria-hidden="true"></span>
            </button>
            <div class="min-w-0 flex-1">
              <p class="m-0 font-medium leading-snug line-clamp-2 break-words" :title="k.nama">{{ k.nama }}</p>
              <p class="m-0 text-caption text-bontang-muted">
                <span v-if="k.jumlah !== null" class="tabular-nums">{{ formatNumber(k.jumlah) }} bangunan · </span>
                <span :class="status(k.slug) === 'galat' ? 'text-bontang-danger' : ''" data-uji="status">{{ NAMA_STATUS[status(k.slug)] }}</span>
                <button v-if="status(k.slug) === 'galat'" type="button" class="ml-1 underline" :aria-label="`Coba lagi ${k.nama}`" @click="nyalakan(k.slug)">coba lagi</button>
              </p>
            </div>
            <button type="button" class="shrink-0 rounded-md px-2 py-0.5 text-small hover:bg-bontang-raised" :aria-label="`Lihat ${k.nama} di peta`" :title="`Lihat ${k.nama}`" @click="flyToKelurahan(k.slug)">Lihat</button>
          </li>
        </ul>
      </section>
      <p v-if="!kelompok.length" class="m-0 text-small text-bontang-muted">Tidak ada kelurahan yang cocok.</p>
    </div>
    <p v-else-if="loadError" class="m-0 text-small text-bontang-danger">Daftar kelurahan gagal dibaca: {{ loadError }}</p>
    <p v-else class="m-0 text-small text-bontang-muted">Membaca daftar kelurahan…</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { use3DTiles } from '@/composables/use3DTiles';
import { useStatistikStore } from '@/stores/statistikStore';
import { kelompokKelurahan } from '@/utils/aset3d';
import { formatNumber } from '@/utils/format';

const NAMA_STATUS = { mati: 'mati', memuat: 'memuat…', tampil: 'tampil', galat: 'galat' };
const t = use3DTiles();
const { kelurahanList, loadError, statusKel, kemajuan, nyalakan, matikan, nyalakanSemua, matikanSemua, pulihkanPilihan, pilihanTersimpan, flyToKelurahan, zoomToKota } = t;
const statistik = useStatistikStore();
onMounted(() => statistik.muat()); // jumlah bangunan dan kecamatan; gagal -> tanpa angka, daftar tetap jalan

const cari = ref('');
const hanyaMuat = ref(false);
const status = (slug) => statusKel.value[slug] ?? 'mati';
const jumlahTampil = computed(() => Object.values(statusKel.value).filter((v) => v === 'tampil').length);
const jumlahAda = computed(() => Object.keys(statusKel.value).length);
const bisaPulihkan = computed(() => !jumlahAda.value && !kemajuan.value && kelurahanList.value.length > 0 && pilihanTersimpan().some((s) => kelurahanList.value.some((k) => k.slug === s)));

const kelompok = computed(() => {
  const q = cari.value.trim().toLowerCase();
  return kelompokKelurahan(kelurahanList.value, statistik.data?.kelurahan ?? [])
    .map((g) => ({ ...g, isi: g.isi.filter((k) => (!q || k.nama.toLowerCase().includes(q)) && (!hanyaMuat.value || status(k.slug) !== 'mati')) }))
    .filter((g) => g.isi.length);
});
</script>

<style scoped>
.aset-btn {
  padding: 0.5rem 0.75rem;
  border-radius: 0.5rem;
  border: 1px solid rgb(var(--bontang-edge));
  font-weight: 500;
}
.aset-btn:hover:not(:disabled) {
  background: rgb(var(--bontang-raised));
}
.aset-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
