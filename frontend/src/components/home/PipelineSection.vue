<template>
  <section id="data" aria-labelledby="judul-data" class="py-16 md:py-24">
    <div class="wrap">
      <span class="eyebrow">{{ PIPELINE.eyebrow }}</span>
      <h2 id="judul-data" class="h2">{{ PIPELINE.judul }}</h2>
      <p class="mt-3.5 max-w-[60ch] text-bontang-muted">{{ PIPELINE.lead }}</p>

      <ol class="mt-11 grid rounded-2xl border border-bontang-line bg-bontang-panel md:grid-cols-2 lg:grid-cols-4">
        <li v-for="(s, i) in langkah" :key="s.judul" class="relative px-6 py-7" :class="[i > 0 ? 'border-t border-dashed border-bontang-line md:border-t-0' : '', i % 2 === 1 ? 'md:border-l md:border-dashed md:border-bontang-line' : '', i >= 2 ? 'md:border-t md:border-dashed' : '', i >= 1 ? 'lg:border-l lg:border-dashed lg:border-t-0' : '']">
          <span class="font-mono text-xs text-bontang-subtle">{{ String(i + 1).padStart(2, '0') }}</span>
          <h3 class="mt-1.5 text-[17px] font-bold">{{ s.judul }}</h3>
          <p class="mt-[18px] font-mono text-[32px] font-semibold leading-tight tracking-tight" :class="s.sorot ? 'text-bontang-accent' : ''">
            <template v-if="s.nilai !== null">{{ s.nilai }}</template>
            <template v-else><span aria-hidden="true">–</span><span class="sr-only">tidak tersedia</span></template>
          </p>
          <p class="mt-1 text-[13px] text-bontang-muted">{{ s.ket }}</p>
        </li>
      </ol>
      <p class="mt-3.5 font-mono text-[13px] text-bontang-subtle">
        <template v-if="d">Sumber: registri ID resmi, batch {{ d.data.batch_id.join(', ') }} · diterbitkan {{ tanggalWita(d.data.diterbitkan_utc) }} · {{ formatNumber(d.bangunan.di_luar_batas_kelurahan) }} bangunan berada di luar batas kelurahan</template>
        <template v-else-if="stat.status === 'memuat'">Memuat angka dari basis data…</template>
        <template v-else>Angka tidak tersedia: {{ stat.galat }}</template>
      </p>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { PIPELINE } from '@/content/homepage';
import { useStatistikStore } from '@/stores/statistikStore';
import { formatNumber } from '@/utils/format';
import { tanggalWita } from '@/utils/terkini';

const stat = useStatistikStore();
const d = computed(() => stat.data);
const nilai = computed(() => (d.value ? [d.value.sumber_citygml.berkas, d.value.bangunan.terbaca, d.value.bangunan.ber_id, d.value.bangunan.di_tile].map((n) => formatNumber(n)) : [null, null, null, null]));
const langkah = computed(() => PIPELINE.langkah.map((s, i) => ({ ...s, nilai: nilai.value[i] })));
</script>
