<template>
  <div class="space-y-3" data-uji="aset3d">
    <div role="tablist" aria-label="Jenis aset" class="grid grid-cols-3 gap-1 p-1 rounded-lg bg-bontang-ink border border-bontang-line">
      <button
        v-for="t in TAB"
        :key="t.id"
        type="button"
        role="tab"
        :aria-selected="tab === t.id"
        :data-uji="`tab-${t.id}`"
        class="px-2 py-1 rounded-md text-small font-medium"
        :class="tab === t.id ? 'bg-bontang-raised text-bontang-text ring-1 ring-inset ring-bontang-accent' : 'text-bontang-muted hover:text-bontang-text'"
        @click="tab = t.id"
      >
        {{ t.label }}
      </button>
    </div>
    <p v-if="tab === 'jalan'" class="m-0 text-small text-bontang-muted" data-uji="jalan-kosong">Belum ada data jalan 3D. Saat ini hanya bangunan yang tersedia.</p>
    <template v-else>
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
            <UiSwitch
              :nyala="status(k.slug) === 'tampil' || status(k.slug) === 'memuat'"
              :aria-label="`Bangunan 3D ${k.nama}`"
              :title="k.nama"
              class="mt-0.5"
              @click="status(k.slug) === 'mati' || status(k.slug) === 'galat' ? nyalakan(k.slug) : matikan(k.slug)"
            />
            <div class="min-w-0 flex-1">
              <p class="m-0 font-medium leading-snug line-clamp-2 break-words" :title="k.nama">{{ k.nama }}</p>
              <p class="m-0 text-caption text-bontang-muted">
                <span v-if="k.jumlah !== null" class="tabular-nums">{{ formatNumber(k.jumlah) }} bangunan · </span>
                <span :class="status(k.slug) === 'galat' ? 'text-bontang-danger' : ''" data-uji="status">{{ NAMA_STATUS[status(k.slug)] }}</span>
                <button v-if="status(k.slug) === 'galat'" type="button" class="ml-1 underline" :aria-label="`Coba lagi ${k.nama}`" @click="nyalakan(k.slug)">coba lagi</button>
              </p>
            </div>
            <button type="button" class="shrink-0 grid place-items-center w-7 h-7 rounded-md text-bontang-muted hover:text-bontang-text hover:bg-bontang-raised" :aria-label="`Fokus ke ${k.nama} di peta`" :title="`Fokus ke ${k.nama}`" data-uji="fokus" @click="flyToKelurahan(k.slug)">
              <svg viewBox="0 0 16 16" class="w-4 h-4" aria-hidden="true"><circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="1.5" /><circle cx="8" cy="8" r="1.8" fill="currentColor" /></svg>
            </button>
          </li>
        </ul>
      </section>
      <p v-if="!kelompok.length" class="m-0 text-small text-bontang-muted">Tidak ada kelurahan yang cocok.</p>
    </div>
    <p v-else-if="loadError" class="m-0 text-small text-bontang-danger">Daftar kelurahan gagal dibaca: {{ loadError }}</p>
    <p v-else class="m-0 text-small text-bontang-muted">Membaca daftar kelurahan…</p>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { use3DTiles } from '@/composables/use3DTiles';
import { useStatistikStore } from '@/stores/statistikStore';
import { kelompokKelurahan } from '@/utils/aset3d';
import { formatNumber } from '@/utils/format';
import UiSwitch from '@/components/ui/UiSwitch.vue';

// shortcut: tab Jalan kosong sampai ada data jalan 3D; Semua = Bangunan selama itu.
const TAB = [{ id: 'semua', label: 'Semua' }, { id: 'bangunan', label: 'Bangunan' }, { id: 'jalan', label: 'Jalan' }];
const tab = ref('semua');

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
