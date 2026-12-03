<template>
  <div class="space-y-4" data-uji="lapisan-dasar">
    <!-- Peta dasar bergambar. Mode 'Otomatis' (bawaan) = pilihan yang sesuai tema disorot, dengan catatan. -->
    <div role="group" aria-label="Peta dasar" class="grid grid-cols-4 gap-2">
      <button
        v-for="b in PILIHAN"
        :key="b.id"
        type="button"
        :aria-pressed="aktif === b.id"
        :data-uji="`basemap-${b.id}`"
        class="group flex flex-col items-center gap-1 text-caption font-medium min-w-0"
        @click="themeStore.setBasemapMode(b.id)"
      >
        <span
          class="block w-full aspect-square rounded-lg overflow-hidden border-2 bg-bontang-ink"
          :class="aktif === b.id ? 'border-bontang-accent ring-2 ring-bontang-accent/40' : 'border-bontang-line group-hover:border-bontang-muted'"
        >
          <img :src="b.gambar" alt="" loading="lazy" decoding="async" class="w-full h-full object-cover" />
        </span>
        <span :class="aktif === b.id ? 'text-bontang-text' : 'text-bontang-muted'">{{ b.label }}</span>
      </button>
    </div>
    <p v-if="otomatis" class="m-0 -mt-2 text-caption text-bontang-muted">Mengikuti tema. Pilih untuk mengunci peta dasar.</p>

    <!-- Overlay Bontang: data lokal, semua MATI saat dibuka -->
    <section aria-labelledby="ld-overlay" class="space-y-2">
      <h3 id="ld-overlay" class="m-0 text-small font-semibold text-bontang-muted">Overlay Bontang</h3>
      <ul class="m-0 p-0 list-none rounded-lg border border-bontang-line divide-y divide-bontang-line">
        <li v-for="o in OVERLAY" :key="o.id" class="p-3 space-y-2">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p :id="`ld-${o.id}`" class="m-0 font-medium">{{ o.label }}</p>
              <p class="m-0 text-caption text-bontang-muted">
                {{ o.ket }}
                <span v-if="keadaan[o.id].status === 'memuat'">Memuat…</span>
                <span v-else-if="keadaan[o.id].status === 'galat'" class="text-bontang-danger">Gagal dimuat.</span>
              </p>
            </div>
            <UiSwitch :nyala="keadaan[o.id].nyala" :aria-labelledby="`ld-${o.id}`" :data-uji="`sakelar-${o.id}`" @click="tukar(o.id)" />
          </div>
          <dl v-if="o.id === 'kontur' && keadaan.kontur.nyala && keadaan.kontur.cakupan" class="m-0 grid grid-cols-[auto_1fr] items-center gap-x-2 gap-y-1 text-small" data-uji="legenda-kontur">
            <dt><span class="block w-6 h-0.5 rounded bg-[#F59E0B] opacity-70" aria-hidden="true"></span></dt>
            <dd class="m-0">Garis tiap {{ keadaan.kontur.cakupan.interval_m }} m</dd>
            <dt><span class="block w-6 h-1 rounded bg-[#F59E0B]" aria-hidden="true"></span></dt>
            <dd class="m-0">Garis indeks tiap {{ keadaan.kontur.cakupan.indeks_tiap_m }} m (berlabel saat dekat)</dd>
          </dl>
          <div v-if="o.id === 'tint' && keadaan.tint.nyala && keadaan.tint.cakupan" class="space-y-1 text-small" data-uji="legenda-tint">
            <div class="h-3 rounded" :style="{ background: gradien }" aria-hidden="true"></div>
            <div class="relative h-4 text-caption tabular-nums">
              <span v-for="t in keadaan.tint.cakupan.legenda" :key="t.m" class="absolute -translate-x-1/2 first:translate-x-0 last:-translate-x-full" :style="{ left: t.p * 100 + '%' }">{{ t.m }}</span>
            </div>
            <p class="m-0 text-caption text-bontang-muted">Meter, relatif muka laut. Skala diregangkan di 0–3 m (pesisir rendah). Datum tinggi belum dikonfirmasi.</p>
          </div>
        </li>
      </ul>
      <label v-if="adaOverlay" class="flex items-center gap-2 text-small">
        <span class="shrink-0">Transparansi overlay</span>
        <input type="range" min="0" max="100" class="w-full" :value="transparansi" aria-label="Transparansi overlay" data-uji="alpha-overlay" @input="aturOverlay($event.target.value)" />
        <span class="w-9 text-right tabular-nums">{{ transparansi }}%</span>
      </label>
      <p class="m-0 text-caption text-bontang-muted">Cakupan: Kelurahan Api Api. Sumber dan tahun orthofoto serta DTM: belum dicatat.</p>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import { useThemeStore } from '@/stores/themeStore';
import { BASEMAPS } from '@/config/basemaps';
import { BASEMAP_AUTO } from '@/utils/theme';
import { useLapisanDasar } from '@/composables/useLapisanDasar';
import UiSwitch from '@/components/ui/UiSwitch.vue';

// Pratinjau = satu tile asli penyedia di atas Bontang (z14), dari layanan yang sama dengan peta dasarnya.
const Z = 14, X = 13539, Y = 8186;
const gambar = (b) => (b.kind === 'osm' ? `${b.url}${Z}/${X}/${Y}.png` : `${b.url}/tile/${Z}/${Y}/${X}`);
const LABEL = { terang: 'Terang', gelap: 'Gelap', satelit: 'Satelit', osm: 'OSM' };
const PILIHAN = BASEMAPS.map((b) => ({ id: b.id, label: LABEL[b.id] ?? b.label, gambar: gambar(b) }));
const OVERLAY = [
  { id: 'ortho', label: 'Orthophoto', ket: 'Foto udara 5 cm.' },
  { id: 'kontur', label: 'Garis kontur', ket: 'Dari DTM 1 m, tampil saat dekat.' },
  { id: 'tint', label: 'Tint elevasi', ket: 'Warna menurut ketinggian tanah.' }
];

const themeStore = useThemeStore();
const { keadaan: k, nyalakanLapisan, matikanLapisan, aturAlpha } = useLapisanDasar();
const keadaan = computed(() => k.value);
const otomatis = computed(() => themeStore.basemapMode === BASEMAP_AUTO);
const aktif = computed(() => (otomatis.value ? (themeStore.theme === 'gelap' ? 'gelap' : 'terang') : themeStore.basemapMode));
const adaOverlay = computed(() => OVERLAY.some((o) => keadaan.value[o.id].nyala));
const transparansi = ref(0);
const tukar = async (id) => {
  if (keadaan.value[id].nyala) return matikanLapisan(id);
  await nyalakanLapisan(id);
  aturAlpha(id, 1 - transparansi.value / 100);
};
const aturOverlay = (v) => {
  transparansi.value = Number(v);
  for (const o of OVERLAY) aturAlpha(o.id, 1 - transparansi.value / 100);
};
const gradien = computed(() => `linear-gradient(to right, ${(keadaan.value.tint.cakupan?.legenda ?? []).map((t) => `${t.warna} ${t.p * 100}%`).join(', ')})`);
</script>
