<template>
  <section id="sumber" aria-labelledby="judul-sumber" class="pb-16 md:pb-24">
    <div class="wrap">
      <span class="eyebrow">{{ SUMBER.eyebrow }}</span>
      <h2 id="judul-sumber" class="h2">{{ SUMBER.judul }}</h2>
      <dl class="mt-8 border-t border-bontang-line">
        <div v-for="r in SUMBER.baris" :key="r.nama" class="grid gap-0.5 border-b border-bontang-line py-4 text-[15px] md:grid-cols-[1.1fr_1.6fr_0.8fr] md:gap-6">
          <dt class="font-semibold">{{ r.nama }}<span v-if="r.draf" class="ml-2 font-mono text-[11px] font-medium text-bontang-warn">DRAF</span></dt>
          <dd class="text-bontang-muted">{{ r.isi }}</dd>
          <dd class="font-mono text-xs text-bontang-subtle md:text-right">{{ r.lisensi }}</dd>
        </div>
      </dl>
    </div>
  </section>
</template>

<script setup>
import { SUMBER } from '@/content/homepage';
</script>
