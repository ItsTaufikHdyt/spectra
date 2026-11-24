<template>
  <section id="beranda" aria-labelledby="judul-hero" class="relative isolate overflow-hidden bg-bontang-ink" :style="{ minHeight: 'clamp(680px, calc(100vh - 68px), 920px)' }">
    <img :src="gambar" width="2880" height="1600" :alt="HERO.alt" fetchpriority="high" decoding="async" class="absolute inset-0 h-full w-full object-cover" />
    <!-- Scrim memakai token tema (latar = --bontang-ink), jadi teks selalu kontras terhadap render di kedua tema -->
    <div class="absolute inset-0 hidden lg:block" aria-hidden="true" :style="{ background: scrimLebar }"></div>
    <div class="absolute inset-0 lg:hidden" aria-hidden="true" :style="{ background: scrimSempit }"></div>

    <svg class="pointer-events-none absolute inset-0 h-full w-full opacity-60" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <g fill="none" stroke-width="1.2" style="stroke: rgb(var(--bontang-accent) / 0.16)">
        <path d="M-40 700 C 180 640, 320 720, 520 660 S 900 560, 1120 620 S 1400 700, 1500 650" />
        <path d="M-40 740 C 200 690, 340 770, 540 710 S 920 610, 1140 670 S 1420 750, 1500 700" />
        <path d="M-40 780 C 220 740, 360 820, 560 760 S 940 660, 1160 720 S 1440 800, 1500 750" />
        <path d="M-40 160 C 160 210, 300 120, 470 170 S 760 260, 980 200 S 1300 120, 1500 180" />
        <path d="M-40 120 C 170 170, 310 80, 480 130 S 780 220, 1000 160 S 1310 80, 1500 140" />
      </g>
    </svg>
    <div class="pointer-events-none absolute inset-3 border border-bontang-line sm:inset-5" aria-hidden="true"></div>

    <!-- Penanda bangunan di tengah gambar (ID dan atribut dari tile, direkam skrip rekam_aset_homepage) -->
    <svg v-if="anotasi" class="pointer-events-none absolute inset-0 hidden h-full w-full lg:block" aria-hidden="true">
      <line x1="50%" y1="50%" x2="62%" y2="30%" style="stroke: rgb(var(--bontang-warn))" stroke-width="1.2" />
      <circle cx="50%" cy="50%" r="10" fill="none" style="stroke: rgb(var(--bontang-warn) / 0.5)" />
      <circle cx="50%" cy="50%" r="4" style="fill: rgb(var(--bontang-warn))" />
    </svg>
    <aside v-if="anotasi" class="absolute left-[62%] top-[30%] z-10 hidden w-[300px] -translate-y-1/2 rounded border border-bontang-line border-l-2 border-l-bontang-warn bg-bontang-ink/95 px-4 py-3.5 lg:block" aria-label="Anotasi bangunan di tengah gambar">
      <p class="font-mono text-sm font-semibold text-bontang-warn">{{ anotasi.id }}</p>
      <dl class="mt-2.5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
        <dt class="text-bontang-muted">Kelurahan</dt><dd class="text-right font-mono">{{ anotasi.kelurahan }}</dd>
        <dt class="text-bontang-muted">Tinggi</dt><dd class="text-right font-mono">{{ anotasi.tinggi }} m</dd>
        <dt class="text-bontang-muted">Luas tapak</dt><dd class="text-right font-mono">{{ anotasi.luas }} m²</dd>
        <dt class="text-bontang-muted">Model</dt><dd class="text-right font-mono">LOD2</dd>
      </dl>
    </aside>

    <div class="wrap relative z-10 flex min-h-[inherit] items-end pb-32 pt-20 sm:pb-28">
      <div class="max-w-[600px]">
        <span class="inline-flex items-center gap-2 rounded-full border border-bontang-line bg-bontang-ink/60 px-3 py-1.5 text-[13px] font-medium">
          <i class="h-[7px] w-[7px] rounded-full bg-bontang-ok shadow-[0_0_0_4px_rgb(var(--bontang-ok)/0.18)]" aria-hidden="true"></i>{{ HERO.badge }}
        </span>
        <h1 id="judul-hero" class="mb-5 mt-5 max-w-[15ch] text-[clamp(36px,5vw,64px)] font-extrabold leading-[1.05] tracking-tight">
          {{ HERO.judul[0] }}<em class="not-italic text-bontang-accent">{{ HERO.judul[1] }}</em>{{ HERO.judul[2] }}
        </h1>
        <p class="max-w-[60ch] text-lg text-bontang-muted">{{ HERO.lead }}</p>
        <div class="mt-8 flex flex-wrap gap-3">
          <RouterLink to="/peta" class="btn btn-primary w-full justify-center sm:w-auto">
            {{ HERO.ctaUtama }}
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          </RouterLink>
          <a :href="GEOPORTAL_URL" class="btn btn-ghost w-full justify-center sm:w-auto" rel="noopener">{{ HERO.ctaSekunder }}</a>
        </div>

        <ul class="mt-11 grid max-w-[520px] grid-cols-3 border-t border-bontang-line" aria-label="Ringkasan data">
          <li v-for="(r, i) in ringkas" :key="r.label" class="pr-3 pt-4 sm:pr-8" :class="i < 2 ? 'mr-3 border-r border-bontang-line sm:mr-8' : ''">
            <b class="block font-mono text-[22px] font-semibold leading-tight tracking-tight sm:text-[30px]" :class="r.sorot ? 'text-bontang-warn' : ''">
              <template v-if="r.nilai !== null">{{ r.nilai }}</template>
              <template v-else><span aria-hidden="true">–</span><span class="sr-only">tidak tersedia</span></template>
            </b>
            <span class="text-[13px] text-bontang-muted">{{ r.label }}</span>
          </li>
        </ul>
      </div>
    </div>

    <div class="absolute inset-x-0 bottom-9 z-10 font-mono text-xs font-medium text-bontang-muted">
      <div class="wrap flex flex-wrap items-center gap-x-7 gap-y-1">
        <span v-if="pusat" :title="`Pusat gambar: bangunan ${anotasi?.id}`">Pusat gambar {{ pusat }}</span>
        <span class="hidden items-center gap-1.5 sm:flex" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24"><path d="M12 2 L19 21 L12 16 L5 21 Z" fill="currentColor" /></svg>U</span>
        <a href="#kondisi" class="ml-auto hidden rounded px-1 hover:text-bontang-text md:inline">Gulir untuk menjelajah ↓</a>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted } from 'vue';
import { GEOPORTAL_URL, HERO } from '@/content/homepage';
import { useStatistikStore } from '@/stores/statistikStore';
import { useThemeStore } from '@/stores/themeStore';
import { formatCoord } from '@/utils/coords';
import { formatNumber } from '@/utils/format';
import { slugToName } from '@/utils/tileMeta';
import heroGelap from '@/assets/homepage/hero-gelap.webp';
import heroTerang from '@/assets/homepage/hero-terang.webp';
import dataAnotasi from '@/assets/homepage/hero-anotasi.json';

const theme = useThemeStore();
const stat = useStatistikStore();
const gambar = computed(() => (theme.theme === 'terang' ? heroTerang : heroGelap));
onMounted(() => stat.muat());

const ink = (a) => `rgb(var(--bontang-ink) / ${a})`;
// Pekat sampai ±52% (lebar kolom teks), lalu memudar agar render terlihat di kanan; angka dipilih dari pengukuran kontras (uji_homepage.cjs).
const scrimLebar = `linear-gradient(90deg, ${ink(0.97)} 0%, ${ink(0.94)} 52%, ${ink(0.3)} 80%, ${ink(0.45)} 100%), linear-gradient(0deg, ${ink(1)} 0%, ${ink(0)} 30%)`;
const scrimSempit = `linear-gradient(0deg, ${ink(1)} 0%, ${ink(0.95)} 50%, ${ink(0.86)} 100%)`;

// Bangunan di tengah gambar: atribut apa adanya dari tile (direkam saat render dibuat).
const anotasi = computed(() => {
  const b = dataAnotasi.bangunan_di_tengah;
  const a = b?.atribut_tile;
  if (!a) return null;
  return {
    id: a.id,
    kelurahan: slugToName(b.kelurahan_slug ?? ''),
    tinggi: Number(a.tinggi).toLocaleString('id-ID', { minimumFractionDigits: 1, maximumFractionDigits: 1 }),
    luas: Number(a.luas_tapak).toLocaleString('id-ID', { maximumFractionDigits: 0 })
  };
});
const pusat = computed(() => (dataAnotasi.target ? formatCoord(dataAnotasi.target.lat, dataAnotasi.target.lon) : ''));

const d = computed(() => stat.data);
const ringkas = computed(() => [
  { label: 'bangunan ber-ID resmi', nilai: d.value ? formatNumber(d.value.bangunan.ber_id) : null, sorot: true },
  { label: 'kelurahan', nilai: d.value ? formatNumber(d.value.wilayah.kelurahan) : null },
  { label: 'lapisan data', nilai: d.value ? formatNumber(d.value.lapisan_aktif.total) : null }
]);
</script>
