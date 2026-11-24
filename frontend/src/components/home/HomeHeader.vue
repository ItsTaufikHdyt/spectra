<template>
  <header class="sticky top-0 z-50 border-b border-bontang-line bg-bontang-ink/95">
    <a href="#konten" class="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-bontang-accent focus:px-3 focus:py-2 focus:text-bontang-accent-ink">Lewati ke konten</a>
    <div class="wrap flex h-[68px] items-center gap-4 lg:gap-8">
      <a href="#beranda" class="flex items-center gap-3 rounded-lg" aria-label="spectra, beranda">
        <span class="grid h-[38px] w-[38px] shrink-0 place-items-center rounded-lg border border-dashed border-bontang-edge font-mono text-[9px] font-semibold text-bontang-subtle" aria-hidden="true">{{ PLACEHOLDER.logo }}</span>
        <span>
          <b class="block text-lg font-extrabold leading-tight tracking-tight">{{ MERK.nama }}</b>
          <small class="hidden text-xs text-bontang-muted sm:block">{{ MERK.sub }}</small>
        </span>
      </a>

      <nav aria-label="Navigasi utama" class="hidden gap-1 md:flex">
        <a v-for="n in NAV" :key="n.href" :href="n.href" class="rounded-lg px-3 py-2 text-sm font-medium text-bontang-muted hover:bg-bontang-raised hover:text-bontang-text">{{ n.label }}</a>
      </nav>

      <div class="ml-auto flex items-center gap-2">
        <button
          type="button"
          class="grid h-11 w-11 place-items-center rounded-full border border-bontang-line bg-bontang-panel text-bontang-muted hover:border-bontang-edge hover:text-bontang-text"
          :aria-label="gelap ? 'Ganti ke mode terang' : 'Ganti ke mode gelap'"
          :title="gelap ? 'Ganti ke mode terang' : 'Ganti ke mode gelap'"
          @click="themeStore.setPreference(gelap ? 'terang' : 'gelap')"
        >
          <svg v-if="gelap" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
          <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>
        </button>
        <RouterLink to="/peta" class="btn btn-primary hidden !min-h-11 !px-[18px] !text-sm sm:inline-flex">Masuk ke peta</RouterLink>
        <button
          type="button"
          class="grid h-11 w-11 place-items-center rounded-full border border-bontang-line bg-bontang-panel text-bontang-muted hover:text-bontang-text md:hidden"
          :aria-expanded="menu"
          aria-controls="menu-mobil"
          :aria-label="menu ? 'Tutup menu' : 'Buka menu'"
          @click="menu = !menu"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path v-if="!menu" d="M4 7h16M4 12h16M4 17h16" /><path v-else d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </div>
    </div>

    <nav v-if="menu" id="menu-mobil" aria-label="Navigasi utama (menu)" class="border-t border-bontang-line bg-bontang-panel md:hidden" @keydown.esc="menu = false">
      <ul class="wrap py-2">
        <li v-for="n in NAV" :key="n.href"><a :href="n.href" class="block rounded-lg px-3 py-3 text-bontang-text hover:bg-bontang-raised" @click="menu = false">{{ n.label }}</a></li>
        <li><RouterLink to="/peta" class="block rounded-lg px-3 py-3 font-semibold text-bontang-accent hover:bg-bontang-raised">Masuk ke peta</RouterLink></li>
      </ul>
    </nav>
  </header>
</template>

<script setup>
import { computed, ref } from 'vue';
import { useThemeStore } from '@/stores/themeStore';
import { MERK, NAV, PLACEHOLDER } from '@/content/homepage';

const themeStore = useThemeStore();
const gelap = computed(() => themeStore.theme === 'gelap');
const menu = ref(false);
</script>
