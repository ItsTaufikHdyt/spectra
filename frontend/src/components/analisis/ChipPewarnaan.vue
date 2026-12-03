<template>
  <div class="pointer-events-none flex flex-col items-start gap-1.5">
    <p v-if="store.pewarnaan" data-uji="chip" class="pointer-events-auto flex max-w-full items-start gap-2 rounded-xl border border-bontang-line bg-bontang-panel py-1 pl-3 pr-1 text-small shadow-md">
      <span class="min-w-0 break-words py-0.5">
        <strong>Pewarnaan aktif:</strong> {{ store.pewarnaan.judul }}<strong v-if="store.pewarnaan.status" class="text-bontang-warn"> · {{ store.pewarnaan.status }}</strong> · ambang {{ store.pewarnaan.ambang }}%
      </span>
      <button type="button" class="shrink-0 rounded-lg px-2 py-0.5 font-bold hover:bg-bontang-raised" aria-label="Hapus pewarnaan" title="Hapus pewarnaan" @click="store.hapusPewarnaan()">×</button>
    </p>
    <p v-if="store.pemberitahuan" data-uji="pemberitahuan" class="pointer-events-auto flex max-w-full items-start gap-2 rounded-xl border border-bontang-warn bg-bontang-panel py-1 pl-3 pr-1 text-small shadow-md">
      <span class="min-w-0 break-words py-0.5">{{ store.pemberitahuan }}</span>
      <button type="button" class="shrink-0 rounded-lg px-2 py-0.5 font-bold hover:bg-bontang-raised" aria-label="Tutup pemberitahuan" @click="store.pemberitahuan = ''">×</button>
    </p>
  </div>
</template>

<script setup>
import { useAnalisisStore } from '@/stores/analisisStore';

const store = useAnalisisStore();
</script>
