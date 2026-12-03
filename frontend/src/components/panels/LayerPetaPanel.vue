<template>
  <ul class="m-0 p-0 list-none rounded-lg border border-bontang-line divide-y divide-bontang-line" data-uji="layer-peta">
    <li class="p-3 space-y-1">
      <div class="flex items-start justify-between gap-3">
        <p id="lp-bangunan" class="m-0 font-medium">Bangunan</p>
        <UiSwitch :nyala="mapStore.is3DTilesActive" aria-labelledby="lp-bangunan" data-uji="sakelar-bangunan" @click="mapStore.is3DTilesActive = !mapStore.is3DTilesActive" />
      </div>
      <p class="m-0 text-caption text-bontang-muted" data-uji="ket-bangunan">
        <template v-if="jumlahDimuat">{{ jumlahDimuat }} kelurahan dimuat · tampilkan/sembunyikan</template>
        <template v-else>0 kelurahan dimuat · <a href="#kartu-aset3d" class="underline" @click.prevent="keAset3d">pilih di Aset 3D</a></template>
      </p>
    </li>
    <li class="p-3 space-y-1">
      <div class="flex items-start justify-between gap-3">
        <p id="lp-jalan" class="m-0 font-medium text-bontang-muted">Jalan</p>
        <UiSwitch :nyala="false" disabled aria-labelledby="lp-jalan" data-uji="sakelar-jalan" />
      </div>
      <p class="m-0 text-caption text-bontang-muted">Belum ada data jalan 3D.</p>
    </li>
    <li class="p-3 space-y-2">
      <div class="flex items-start justify-between gap-3">
        <div>
          <p id="lp-relief" class="m-0 font-medium">Terrain (DTM)</p>
          <p class="m-0 text-caption text-bontang-muted">
            Relief 3D; bangunan Api Api ikut naik ke tanah.
            <span v-if="relief.status === 'memuat'">Memuat…</span>
            <span v-else-if="relief.status === 'galat'" class="text-bontang-danger">Gagal dimuat.</span>
          </p>
        </div>
        <UiSwitch :nyala="relief.nyala" aria-labelledby="lp-relief" data-uji="sakelar-relief" @click="tukarRelief" />
      </div>
      <template v-if="relief.nyala">
        <label class="flex items-center gap-2 text-small">
          <span class="shrink-0">Pembesaran vertikal</span>
          <input type="range" min="1" max="5" step="0.5" class="w-full" :value="relief.skala" aria-label="Pembesaran vertikal" data-uji="skala-relief" @input="aturSkalaVertikal(Number($event.target.value))" />
          <span class="w-9 text-right tabular-nums">{{ relief.skala }}×</span>
        </label>
        <p class="m-0 text-caption text-bontang-muted" data-uji="legenda-relief">cakupan: Kelurahan Api Api · relatif muka laut · datum belum dikonfirmasi</p>
      </template>
    </li>
    <!-- Batas dan sungai (GeoJSON kecil, dimuat saat dinyalakan) -->
    <li v-for="row in VEKTOR" :key="row.id" class="p-3 space-y-1">
      <div class="flex items-start justify-between gap-3">
        <p :id="`label-${row.id}`" class="m-0 font-medium">{{ row.label }}</p>
        <UiSwitch :nyala="mapStore[row.flag]" :aria-labelledby="`label-${row.id}`" :data-uji="`sakelar-${row.id}`" @click="mapStore[row.flag] = !mapStore[row.flag]" />
      </div>
      <p class="m-0 text-caption text-bontang-muted">{{ row.note }}</p>
      <div v-if="mapStore[row.flag]" class="flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 text-small" :data-uji="`gaya-${row.id}`">
        <label v-for="w in row.warna" :key="w.id" class="flex items-center gap-1.5">
          <input type="color" class="w-6 h-6 p-0 rounded border border-bontang-muted bg-transparent cursor-pointer" :value="warna(w.id)" :aria-label="`Warna ${w.label}`" :data-uji="`warna-${w.id}`" @input="mapStore.warnaGaris = { ...mapStore.warnaGaris, [w.id]: $event.target.value }" />
          <span>{{ w.label }}</span>
        </label>
        <label class="flex items-center gap-1.5">
          <input type="checkbox" :checked="mapStore.labelGaris[row.id]" :data-uji="`label-${row.id}-cek`" @change="mapStore.labelGaris = { ...mapStore.labelGaris, [row.id]: $event.target.checked }" />
          Label
        </label>
        <button v-if="row.warna.some((w) => mapStore.warnaGaris[w.id]) || mapStore.tebalGaris[row.id] || mapStore.bentukGaris[row.id] !== 'penuh'" type="button" class="underline text-bontang-muted hover:text-bontang-text" @click="setelUlang(row)">Gaya bawaan</button>
        <label class="flex items-center gap-2 w-full">
          <span class="shrink-0">Tebal</span>
          <input type="range" min="0.5" max="8" step="0.5" class="w-full" :value="tebal(row.id)" :aria-label="`Tebal garis ${row.label}`" :data-uji="`tebal-${row.id}`" @input="mapStore.tebalGaris = { ...mapStore.tebalGaris, [row.id]: Number($event.target.value) }" />
          <span class="w-12 text-right tabular-nums">{{ tebal(row.id) }} px</span>
        </label>
        <div role="group" :aria-label="`Bentuk garis ${row.label}`" class="grid grid-cols-3 gap-1 w-full p-1 rounded-lg bg-bontang-ink border border-bontang-line">
          <button
            v-for="b in BENTUK"
            :key="b.id"
            type="button"
            :aria-pressed="mapStore.bentukGaris[row.id] === b.id"
            :aria-label="b.label"
            :title="b.label"
            :data-uji="`bentuk-${row.id}-${b.id}`"
            class="flex items-center justify-center py-1.5 rounded-md"
            :class="mapStore.bentukGaris[row.id] === b.id ? 'bg-bontang-raised text-bontang-text ring-1 ring-inset ring-bontang-accent' : 'text-bontang-muted hover:text-bontang-text'"
            @click="mapStore.bentukGaris = { ...mapStore.bentukGaris, [row.id]: b.id }"
          >
            <svg viewBox="0 0 40 6" class="w-10 h-1.5" aria-hidden="true"><line x1="1" y1="3" x2="39" y2="3" stroke="currentColor" stroke-width="2.5" :stroke-dasharray="b.dash" stroke-linecap="round" /></svg>
          </button>
        </div>
      </div>
      <p v-if="layerErrors[row.id]" class="m-0 text-caption text-bontang-danger">Gagal dimuat: {{ layerErrors[row.id] }}</p>
    </li>
  </ul>
</template>

<script setup>
import { computed } from 'vue';
import { useMapStore } from '@/stores/mapStore';
import { useLapisanDasar } from '@/composables/useLapisanDasar';
import { use3DTiles } from '@/composables/use3DTiles';
import UiSwitch from '@/components/ui/UiSwitch.vue';
import { TEBAL_BAWAAN, useVectorLayers } from '@/composables/useVectorLayers';
import { useThemeStore } from '@/stores/themeStore';
import { getMapColors } from '@/utils/mapColors';

// `flag` = nama state di mapStore.
const VEKTOR = [
  { id: 'kelurahan', flag: 'isKelurahanActive', label: 'Batas kelurahan', note: 'Garis tebal; label nama kelurahan.', warna: [{ id: 'kelurahan', label: 'Garis' }] },
  { id: 'rt', flag: 'isRtActive', label: 'Batas RT', note: 'Termasuk RT di pulau. Dimuat saat dinyalakan; label tampil saat dekat.', warna: [{ id: 'rt', label: 'Garis' }] },
  { id: 'sungai', flag: 'isSungaiActive', label: 'Sungai dan drainase', note: 'Label nama sungai/drainase.', warna: [{ id: 'sungai', label: 'Sungai' }, { id: 'drainase', label: 'Drainase' }] }
];
const { layerErrors } = useVectorLayers();
const themeStore = useThemeStore();
// Warna yang ditampilkan pemilih: pilihan pengguna, atau warna bawaan tema.
const warna = (id) => mapStore.warnaGaris[id] ?? getMapColors(themeStore.theme)[id];
const setelUlang = (row) => {
  mapStore.warnaGaris = { ...mapStore.warnaGaris, ...Object.fromEntries(row.warna.map((w) => [w.id, null])) };
  mapStore.tebalGaris = { ...mapStore.tebalGaris, [row.id]: null };
  mapStore.bentukGaris = { ...mapStore.bentukGaris, [row.id]: 'penuh' };
};
const tebal = (id) => mapStore.tebalGaris[id] ?? TEBAL_BAWAAN[id];
const BENTUK = [{ id: 'penuh', label: 'Garis penuh', dash: '' }, { id: 'putus', label: 'Garis putus-putus', dash: '7 4' }, { id: 'titik', label: 'Garis titik-titik', dash: '0.1 4.5' }];

const mapStore = useMapStore();
const { keadaan, nyalakanRelief, matikanRelief, aturSkalaVertikal } = useLapisanDasar();
const { statusKel, aturVarianDtm } = use3DTiles();
const relief = computed(() => keadaan.value.relief);
// Sakelar Bangunan hanya menampilkan/menyembunyikan yang sudah dimuat (tidak mengunduh apa pun).
const jumlahDimuat = computed(() => Object.values(statusKel.value).filter((s) => s === 'tampil').length);

const tukarRelief = async () => {
  if (relief.value.nyala) {
    matikanRelief();
    aturVarianDtm(false);
  } else if (await nyalakanRelief()) aturVarianDtm(true);
};
const keAset3d = () => {
  const k = document.getElementById('kartu-aset3d');
  k?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  k?.querySelector('button')?.focus({ preventScroll: true });
};
</script>
