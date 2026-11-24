<template>
  <footer class="border-t border-bontang-line bg-bontang-panel pb-8 pt-12 text-sm">
    <div class="wrap">
      <div class="flex flex-wrap justify-between gap-8">
        <div class="flex items-center gap-3">
          <span class="grid h-[38px] w-[38px] shrink-0 place-items-center rounded-lg border border-dashed border-bontang-edge font-mono text-[9px] font-semibold text-bontang-subtle" aria-hidden="true">{{ PLACEHOLDER.logo }}</span>
          <span>
            <b class="block text-[15px] font-bold leading-tight">Dikelola oleh {{ PLACEHOLDER.instansi }}</b>
            <small class="text-xs text-bontang-muted">Pemerintah Kota Bontang · <span class="font-mono">{{ PLACEHOLDER.email }}</span></small>
          </span>
        </div>
        <nav aria-label="Tautan footer" class="flex flex-wrap gap-6 text-bontang-muted">
          <a v-for="t in FOOTER.tautan" :key="t.label" :href="t.href" class="hover:text-bontang-text">{{ t.label }}</a>
        </nav>
      </div>
      <div class="mt-8 flex flex-wrap justify-between gap-4 border-t border-bontang-line pt-5 text-[13px] text-bontang-subtle">
        <span>{{ FOOTER.catatan }} Kredit render: {{ PLACEHOLDER.kreditFoto.replace('Render: ', '') }}.</span>
        <span class="font-mono">© {{ tahun }}</span>
      </div>
    </div>
  </footer>
</template>

<script setup>
import { FOOTER, PLACEHOLDER } from '@/content/homepage';

const tahun = new Date().getFullYear();
</script>
