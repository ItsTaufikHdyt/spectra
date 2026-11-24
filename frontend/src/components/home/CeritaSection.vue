<template>
  <section class="relative isolate flex min-h-[440px] items-end overflow-hidden bg-bontang-ink" aria-labelledby="judul-cerita">
    <img :src="gambar" width="2880" height="1200" :alt="CERITA.alt" loading="lazy" decoding="async" class="absolute inset-0 h-full w-full object-cover" />
    <div class="absolute inset-0" aria-hidden="true" :style="{ background: scrim }"></div>
    <span class="absolute right-4 top-4 z-10 rounded border border-bontang-line bg-bontang-ink/80 px-2 py-1 font-mono text-[11px] font-medium text-bontang-muted sm:right-8">{{ PLACEHOLDER.kreditFoto }}</span>
    <div class="wrap relative z-10 grid w-full items-end gap-8 pb-14 pt-28 lg:grid-cols-[1.3fr_1fr] lg:gap-12 lg:pb-[72px]">
      <div>
        <span class="eyebrow">{{ CERITA.eyebrow }}</span>
        <h2 id="judul-cerita" class="h2 max-w-[16ch] !text-[clamp(30px,4vw,48px)]">{{ CERITA.judul }}</h2>
      </div>
      <div>
        <p class="text-bontang-muted">{{ CERITA.isi }}</p>
        <dl class="mt-5 grid grid-cols-2 gap-4 border-t border-bontang-line pt-4 sm:grid-cols-3">
          <div v-for="r in angka" :key="r.label">
            <dt class="text-xs text-bontang-muted">{{ r.label }}</dt>
            <dd class="mt-0.5 font-mono text-[15px] font-semibold">
              <template v-if="r.nilai !== null">{{ r.nilai }}</template>
              <template v-else><span aria-hidden="true">–</span><span class="sr-only">tidak tersedia</span></template>
            </dd>
          </div>
        </dl>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { CERITA, PLACEHOLDER } from '@/content/homepage';
import { useStatistikStore } from '@/stores/statistikStore';
import { useThemeStore } from '@/stores/themeStore';
import { formatNumber } from '@/utils/format';
import ceritaGelap from '@/assets/homepage/cerita-gelap.webp';
import ceritaTerang from '@/assets/homepage/cerita-terang.webp';

const theme = useThemeStore();
const stat = useStatistikStore();
const gambar = computed(() => (theme.theme === 'terang' ? ceritaTerang : ceritaGelap));
const ink = (a) => `rgb(var(--bontang-ink) / ${a})`;
const scrim = `linear-gradient(0deg, ${ink(0.97)} 0%, ${ink(0.78)} 55%, ${ink(0.5)} 100%)`;
const d = computed(() => stat.data);
const angka = computed(() => [
  { label: 'Kecamatan', nilai: d.value ? formatNumber(d.value.wilayah.kecamatan) : null },
  { label: 'Kelurahan', nilai: d.value ? formatNumber(d.value.wilayah.kelurahan) : null },
  { label: 'Bangunan 3D', nilai: d.value ? formatNumber(d.value.bangunan.di_tile) : null } // bangunan yang tampil di tile
]);
</script>
