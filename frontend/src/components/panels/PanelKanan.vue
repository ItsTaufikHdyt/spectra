<template>
  <div class="space-y-3">
    <!-- Isi: info peta/objek, Analisis, Kondisi Terkini, dipilih lewat rail. Tab hanya untuk < 768 px (rail disembunyikan). -->
    <div role="tablist" aria-label="Isi panel kanan" class="grid grid-cols-3 gap-1 p-1 rounded-xl border border-bontang-line bg-bontang-panel md:hidden" @keydown="geser">
      <button
        v-for="t in TAB"
        :id="`tab-${t.id}`"
        :key="t.id"
        ref="tabEls"
        type="button"
        role="tab"
        :aria-selected="tab === t.id"
        :aria-controls="`isi-${t.id}`"
        :tabindex="tab === t.id ? 0 : -1"
        class="px-1 py-1.5 rounded-lg text-small font-semibold"
        :class="tab === t.id ? 'bg-bontang-accent text-bontang-accent-ink' : 'text-bontang-muted hover:text-bontang-text'"
        @click="tab = t.id"
      >
        {{ t.label }}
      </button>
    </div>

    <!-- Layar sempit: laci menutupi chip di peta, jadi ditampilkan juga di sini. -->
    <ChipPewarnaan v-if="tab !== 'analisis'" class="xl:hidden" />

    <div v-show="tab === 'info'" id="isi-info" role="tabpanel" aria-labelledby="tab-info" class="space-y-3">
      <MapLegend />
      <div class="rounded-2xl border border-bontang-line bg-bontang-panel">
        <ObjectInfoPanel />
      </div>
    </div>
    <div v-show="tab === 'analisis'" id="isi-analisis" role="tabpanel" aria-labelledby="tab-analisis">
      <!-- dimuat saat pertama dibuka, lalu dipertahankan agar isian formulir tidak hilang -->
      <AnalisisPanel v-if="analisisDibuka" :aktif="open && tab === 'analisis'" />
    </div>
    <div v-if="tab === 'kondisi'" id="isi-kondisi" role="tabpanel" aria-labelledby="tab-kondisi">
      <KondisiTerkini v-if="open" />
    </div>
  </div>
</template>

<script setup>
import { nextTick, ref, watch } from 'vue';
import MapLegend from '@/components/map/MapLegend.vue';
import ObjectInfoPanel from '@/components/panels/ObjectInfoPanel.vue';
import ChipPewarnaan from '@/components/analisis/ChipPewarnaan.vue';
import AnalisisPanel from '@/components/analisis/AnalisisPanel.vue';
import KondisiTerkini from '@/components/terkini/KondisiTerkini.vue';
import { useObjectStore } from '@/stores/objectStore';

defineProps({ open: { type: Boolean, required: true } });
const TAB = [
  { id: 'info', label: 'Peta dan objek' },
  { id: 'analisis', label: 'Analisis' },
  { id: 'kondisi', label: 'Kondisi terkini' }
];
const tab = defineModel('tab', { type: String, required: true });
const tabEls = ref([]);
const analisisDibuka = ref(false);
watch(tab, (t) => { if (t === 'analisis') analisisDibuka.value = true; });

const objectStore = useObjectStore();
watch(() => objectStore.selectedObject, (obj) => { if (obj) tab.value = 'info'; });

// Panah kiri/kanan, Home, End memindahkan tab (pola WAI-ARIA tabs).
const geser = (e) => {
  const i = TAB.findIndex((t) => t.id === tab.value);
  const k = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TAB.length - 1 }[e.key];
  if (k === undefined) return;
  e.preventDefault();
  tab.value = TAB[(k + TAB.length) % TAB.length].id;
  nextTick(() => tabEls.value.find((el) => el.id === `tab-${tab.value}`)?.focus());
};
</script>
