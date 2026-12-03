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
import { useVectorLayers } from '@/composables/useVectorLayers';

// `flag` = nama state di mapStore.
const VEKTOR = [
  { id: 'kelurahan', flag: 'isKelurahanActive', label: 'Batas kelurahan', note: 'Garis tebal.' },
  { id: 'rt', flag: 'isRtActive', label: 'Batas RT', note: 'Termasuk RT di pulau. Dimuat saat dinyalakan.' },
  { id: 'sungai', flag: 'isSungaiActive', label: 'Sungai dan drainase', note: 'Sungai biru; drainase hijau toska.' }
];
const { layerErrors } = useVectorLayers();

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
