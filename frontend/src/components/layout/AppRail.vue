<template>
  <nav aria-label="Panel samping" class="hidden md:flex flex-col items-center gap-2 py-2 w-14 shrink-0 rounded-2xl border border-bontang-line bg-bontang-panel">
    <button
      v-for="t in TOMBOL"
      :key="t.id"
      type="button"
      class="relative p-2.5 rounded-xl hover:bg-bontang-raised"
      :class="aktif(t.id) ? 'bg-bontang-raised text-bontang-accent' : 'text-bontang-muted hover:text-bontang-text'"
      :aria-expanded="aktif(t.id)"
      aria-controls="panel-kanan"
      :aria-label="`${aktif(t.id) ? 'Sembunyikan' : 'Tampilkan'} ${t.nama}`"
      :title="t.judul"
      @click="$emit('pilih', t.id)"
    >
      <UiIcon :name="t.id" />
      <span v-if="t.id === 'info' && hasSelection" class="absolute right-1.5 top-1.5 w-2 h-2 rounded-full bg-bontang-accent" aria-hidden="true"></span>
    </button>
  </nav>
</template>

<script setup>
import UiIcon from '@/components/ui/UiIcon.vue';

const props = defineProps({ open: { type: Boolean, required: true }, tab: { type: String, required: true }, hasSelection: { type: Boolean, default: false } });
defineEmits(['pilih']);

// id = nama ikon = id panel di PanelKanan
const TOMBOL = [
  { id: 'info', nama: 'informasi objek dan legenda', judul: 'Informasi objek dan legenda' },
  { id: 'analisis', nama: 'analisis', judul: 'Analisis' },
  { id: 'kondisi', nama: 'kondisi terkini', judul: 'Kondisi terkini' }
];
const aktif = (id) => props.open && props.tab === id;
</script>
