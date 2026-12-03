<template>
  <p v-if="perlu" data-uji="catatan-tile-mati" class="rounded-lg border border-bontang-warn bg-bontang-raised p-2 text-small">
    {{ pesan }}
    <button type="button" class="mt-1 block rounded-md border border-bontang-edge px-2 py-1 font-semibold hover:bg-bontang-panel" @click="nyalakan">
      {{ terdampak.length ? 'Nyalakan kelurahan terdampak' : 'Nyalakan semua kelurahan' }}
    </button>
  </p>
</template>

<script setup>
import { computed } from 'vue';
import { use3DTiles } from '@/composables/use3DTiles';
import { useAnalisisStore } from '@/stores/analisisStore';
import { useStatistikStore } from '@/stores/statistikStore';
import { kelurahanTerdampak } from '@/utils/aset3d';

// Angka analisis dihitung di server dan tidak bergantung pada tile; ini hanya soal apa yang terlihat di peta.
const store = useAnalisisStore();
const { kelurahanList, statusKel, nyalakanBanyak } = use3DTiles();
const statistik = useStatistikStore();

const terdampak = computed(() => kelurahanTerdampak(store.hasil, kelurahanList.value, statistik.data?.kelurahan ?? []));
const mati = computed(() => {
  const target = terdampak.value.length ? terdampak.value : kelurahanList.value.map((k) => k.slug);
  return target.filter((s) => statusKel.value[s] !== 'tampil');
});
const perlu = computed(() => !!store.peta && kelurahanList.value.length > 0 && (terdampak.value.length ? mati.value.length > 0 : !Object.keys(statusKel.value).length));
const pesan = computed(() =>
  terdampak.value.length
    ? `Bangunan berwarna di ${mati.value.length} kelurahan belum tampil di peta karena kelurahannya belum dinyalakan. Angka di atas tidak terpengaruh.`
    : 'Bangunan berwarna belum tampil di peta karena belum ada kelurahan yang dinyalakan. Angka di atas tidak terpengaruh.'
);
const nyalakan = () => nyalakanBanyak(mati.value);
</script>
