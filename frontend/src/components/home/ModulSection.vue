<template>
  <section id="modul" aria-labelledby="judul-modul" class="py-16 md:py-24">
    <div class="wrap">
      <span class="eyebrow">{{ MODUL.eyebrow }}</span>
      <h2 id="judul-modul" class="h2">{{ MODUL.judul }}</h2>

      <div class="mt-10 grid gap-5 lg:grid-cols-12">
        <article class="flex flex-col overflow-hidden rounded-2xl border border-bontang-line bg-bontang-panel lg:col-span-7">
          <div class="aspect-video border-b border-bontang-line bg-bontang-raised">
            <img :src="viewer" width="1600" height="900" :alt="MODUL.twin.alt" loading="lazy" decoding="async" class="h-full w-full object-cover" />
          </div>
          <div class="px-7 pb-7 pt-6">
            <h3 class="text-[22px] font-bold">{{ MODUL.twin.judul }}</h3>
            <p class="mt-2 text-bontang-muted">{{ MODUL.twin.isi }}</p>
            <ul class="mb-5 mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm">
              <li v-for="c in MODUL.twin.cek" :key="c" class="flex items-center gap-2">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" class="shrink-0 text-bontang-ok" aria-hidden="true"><path d="M5 12l5 5 9-10" /></svg>{{ c }}
              </li>
            </ul>
            <RouterLink to="/peta" class="inline-flex items-center gap-1.5 font-semibold text-bontang-accent hover:underline hover:underline-offset-4">{{ MODUL.twin.tautan }}</RouterLink>
          </div>
        </article>

        <div class="grid gap-5 lg:col-span-5 lg:grid-rows-[1fr_auto]">
          <article class="grid items-center overflow-hidden rounded-2xl border border-bontang-line bg-bontang-panel sm:grid-cols-[1fr_150px]">
            <div class="px-7 py-6">
              <h3 class="text-[22px] font-bold">{{ MODUL.geoportal.judul }}</h3>
              <p class="mt-2 text-bontang-muted">{{ MODUL.geoportal.isi }}</p>
              <RouterLink :to="{ path: '/peta', query: { panel: 'lapisan' } }" class="mt-5 inline-flex items-center gap-1.5 font-semibold text-bontang-accent hover:underline hover:underline-offset-4">{{ MODUL.geoportal.tautan }}</RouterLink>
            </div>
            <svg class="hidden p-5 pl-0 sm:block" viewBox="0 0 130 130" aria-hidden="true">
              <g stroke-width="1.4">
                <path d="M65 92 L118 70 L65 48 L12 70 Z" style="fill: rgb(var(--bontang-raised)); stroke: rgb(var(--bontang-edge))" />
                <path d="M65 74 L118 52 L65 30 L12 52 Z" style="fill: rgb(var(--bontang-panel)); stroke: rgb(var(--bontang-edge))" />
                <path d="M65 56 L118 34 L65 12 L12 34 Z" style="fill: rgb(var(--bontang-accent) / 0.22); stroke: rgb(var(--bontang-accent))" />
              </g>
              <text x="65" y="118" text-anchor="middle" font-family="IBM Plex Mono" font-size="10" style="fill: rgb(var(--bontang-subtle))">WFS · CSW</text>
            </svg>
          </article>

          <article class="rounded-2xl border border-bontang-line bg-bontang-panel px-7 py-6">
            <div class="flex items-center justify-between gap-3">
              <h3 class="text-[22px] font-bold">{{ MODUL.banjir.judul }}</h3>
              <span class="whitespace-nowrap rounded-full border border-bontang-warn/45 px-2.5 py-1 font-mono text-[11px] font-semibold uppercase tracking-wide text-bontang-warn">{{ MODUL.banjir.status }}</span>
            </div>
            <p class="mt-2 text-bontang-muted">{{ MODUL.banjir.isi }}</p>
            <ol class="relative mt-5 grid grid-cols-2 gap-y-4 sm:grid-cols-4">
              <li v-for="f in MODUL.banjir.fase" :key="f.kode" class="relative pr-2">
                <i class="relative block h-4 w-4 rounded-full border-2" :class="f.berikut ? 'border-bontang-warn bg-bontang-warn' : 'border-bontang-edge bg-bontang-panel'" aria-hidden="true"></i>
                <b class="mt-2.5 block font-mono text-xs font-semibold" :class="f.berikut ? 'text-bontang-warn' : 'text-bontang-muted'">{{ f.kode }}</b>
                <span class="mt-0.5 block text-[13px] leading-snug">{{ f.teks }}</span>
              </li>
            </ol>
          </article>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { MODUL } from '@/content/homepage';
import { useThemeStore } from '@/stores/themeStore';
import viewerGelap from '@/assets/homepage/viewer-gelap.webp';
import viewerTerang from '@/assets/homepage/viewer-terang.webp';

const theme = useThemeStore();
const viewer = computed(() => (theme.theme === 'terang' ? viewerTerang : viewerGelap));
</script>
