<template>
  <div class="space-y-3 text-body">
    <!-- Peta dasar -->
    <UiCard id="kartu-lapisan-dasar" title="Peta dasar" collapsible>
      <div role="group" aria-label="Peta dasar" class="grid grid-cols-2 gap-1 p-1 rounded-lg bg-bontang-ink border border-bontang-line">
        <button
          v-for="b in BASEMAP_CHOICES"
          :key="b.id"
          type="button"
          :aria-pressed="themeStore.basemapMode === b.id"
          class="px-2 py-1.5 rounded-md font-medium"
          :class="
            themeStore.basemapMode === b.id
              ? 'bg-bontang-raised text-bontang-text ring-1 ring-inset ring-bontang-accent'
              : 'text-bontang-muted hover:text-bontang-text'
          "
          @click="themeStore.setBasemapMode(b.id)"
        >
          {{ b.label }}
        </button>
      </div>
      <!-- Orthofoto, relief DTM, kontur, warna elevasi lokal (semua mati saat dibuka) -->
      <div class="mt-4 pt-4 border-t border-bontang-line"><LapisanDasarPanel /></div>
    </UiCard>

    <!-- Mode tampilan: Hemat / Seimbang / Kualitas -->
    <UiCard title="Mode tampilan" collapsible><DisplaySettings /></UiCard>

    <!-- Bangunan 3D dimuat per kelurahan (lazy), dinyalakan pengguna -->
    <UiCard id="kartu-aset3d" title="Aset 3D" collapsible><Aset3dPanel /></UiCard>

    <!-- Lapisan -->
    <UiCard title="Lapisan" collapsible>
      <ul class="rounded-lg border border-bontang-line divide-y divide-bontang-line">
        <li v-for="row in LAYER_ROWS" :key="row.id" class="flex items-start justify-between gap-3 p-3">
          <div>
            <p :id="`label-${row.id}`" class="font-medium">{{ row.label }}</p>
            <p class="text-small text-bontang-muted">{{ row.note }}</p>
            <p v-if="rowError(row.id)" class="mt-1 text-small text-bontang-danger">Gagal dimuat: {{ rowError(row.id) }}</p>
          </div>
          <button
            type="button"
            role="switch"
            :aria-checked="mapStore[row.flag]"
            :aria-labelledby="`label-${row.id}`"
            class="relative mt-0.5 w-9 h-5 shrink-0 rounded-full border motion-safe:transition-colors"
            :class="mapStore[row.flag] ? 'bg-bontang-accent border-bontang-accent' : 'bg-bontang-ink border-bontang-edge'"
            @click="mapStore[row.flag] = !mapStore[row.flag]"
          >
            <span
              class="absolute top-0.5 left-0.5 w-3.5 h-3.5 rounded-full motion-safe:transition-transform"
              :class="mapStore[row.flag] ? 'translate-x-4 bg-bontang-accent-ink' : 'bg-bontang-muted'"
              aria-hidden="true"
            ></span>
          </button>
        </li>
        <!-- Data belum ada di proyek: tampilkan status, bukan toggle palsu. -->
        <li v-for="item in UPCOMING_LAYERS" :key="item.label" class="flex items-start justify-between gap-3 p-3">
          <div>
            <p class="font-medium text-bontang-muted">{{ item.label }}</p>
            <p class="text-small text-bontang-subtle">{{ item.note }}</p>
          </div>
          <span class="shrink-0 px-2 py-0.5 rounded-full border border-bontang-line text-caption text-bontang-muted">Segera hadir</span>
        </li>
      </ul>
    </UiCard>

    <!-- Layer dari geoportal (WFS/CSW lewat backend) -->
    <UiCard id="kartu-geoportal" title="Data geoportal" collapsible><GeoportalPanel /></UiCard>

    <!-- Simulasi: daftar dari registry src/simulations/ -->
    <UiCard title="Simulasi" collapsible><SimulationPanel /></UiCard>
  </div>
</template>

<script setup>
import { useMapStore } from '@/stores/mapStore';
import { useThemeStore } from '@/stores/themeStore';
import { BASEMAPS } from '@/config/basemaps';
import { BASEMAP_AUTO } from '@/utils/theme';
import { useVectorLayers } from '@/composables/useVectorLayers';
import SimulationPanel from '@/components/simulation/SimulationPanel.vue';
import GeoportalPanel from '@/components/panels/GeoportalPanel.vue';
import Aset3dPanel from '@/components/panels/Aset3dPanel.vue';
import LapisanDasarPanel from '@/components/panels/LapisanDasarPanel.vue';
import UiCard from '@/components/ui/UiCard.vue';
import DisplaySettings from '@/components/panels/DisplaySettings.vue';

// 'Otomatis' mengikuti tema; pilihan manual tersimpan dan tidak tertimpa saat tema berganti.
const BASEMAP_CHOICES = [{ id: BASEMAP_AUTO, label: 'Otomatis' }, ...BASEMAPS.map(({ id, label }) => ({ id, label }))];

// Toggle layer; `flag` = nama state di mapStore.
const LAYER_ROWS = [
  { id: 'kelurahan', flag: 'isKelurahanActive', label: 'Batas kelurahan', note: 'Garis tebal.' },
  { id: 'rt', flag: 'isRtActive', label: 'Batas RT', note: 'Termasuk RT di pulau. Dimuat saat dinyalakan.' },
  { id: 'sungai', flag: 'isSungaiActive', label: 'Sungai dan drainase', note: 'Sungai biru; drainase hijau toska.' }
];

const UPCOMING_LAYERS = [
  { label: 'Terrain DTM', note: 'Model elevasi 1 m untuk medan 3D.' },
  { label: 'Orthophoto', note: 'Foto udara resolusi 5 cm.' }
];

const themeStore = useThemeStore();
const mapStore = useMapStore();
const { layerErrors } = useVectorLayers();

const rowError = (id) => layerErrors.value[id];
</script>
