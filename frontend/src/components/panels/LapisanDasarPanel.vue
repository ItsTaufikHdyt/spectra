<template>
  <div class="space-y-4" data-uji="lapisan-dasar">
    <!-- Peta dasar: kanvas (peta dasar di kartu "Peta dasar") atau orthofoto lokal di atasnya -->
    <section aria-labelledby="ld-peta" class="space-y-2">
      <h4 id="ld-peta" class="m-0 text-small font-semibold text-bontang-muted">Peta dasar</h4>
      <div role="group" aria-labelledby="ld-peta" class="grid grid-cols-2 gap-1 p-1 rounded-lg bg-bontang-ink border border-bontang-line">
        <button
          v-for="p in PILIHAN"
          :key="p.id"
          type="button"
          :aria-pressed="(p.id === 'ortho') === ortho.nyala"
          :data-uji="`peta-${p.id}`"
          class="px-2 py-1.5 rounded-md font-medium"
          :class="(p.id === 'ortho') === ortho.nyala ? 'bg-bontang-raised text-bontang-text ring-1 ring-inset ring-bontang-accent' : 'text-bontang-muted hover:text-bontang-text'"
          @click="p.id === 'ortho' ? nyalakanLapisan('ortho') : matikanLapisan('ortho')"
        >
          {{ p.label }}
        </button>
      </div>
      <p class="m-0 text-caption text-bontang-muted">
        Ortho Bontang: foto udara 5 cm, saat ini hanya Kelurahan Api Api.
        <span v-if="ortho.status === 'memuat'">Memuat…</span>
        <span v-else-if="ortho.status === 'galat'" class="text-bontang-danger">Gagal dimuat.</span>
      </p>
      <label v-if="ortho.nyala" class="flex items-center gap-2 text-small">
        <span class="shrink-0">Transparansi</span>
        <input type="range" min="0" max="100" class="w-full" :value="Math.round((1 - ortho.alpha) * 100)" aria-label="Transparansi orthofoto" data-uji="alpha-ortho" @input="aturAlpha('ortho', 1 - $event.target.value / 100)" />
        <span class="w-9 text-right tabular-nums">{{ Math.round((1 - ortho.alpha) * 100) }}%</span>
      </label>
    </section>

    <!-- Kontur -->
    <section aria-labelledby="ld-kontur" class="space-y-2">
      <div class="flex items-start justify-between gap-3">
        <div>
          <p id="ld-kontur" class="m-0 font-medium">Kontur</p>
          <p class="m-0 text-caption text-bontang-muted">
            Dari DEM 1 m, hanya Api Api.
            <span v-if="kontur.status === 'memuat'">Memuat…</span>
            <span v-else-if="kontur.status === 'galat'" class="text-bontang-danger">Gagal dimuat.</span>
          </p>
        </div>
        <button
          type="button"
          role="switch"
          :aria-checked="kontur.nyala"
          aria-labelledby="ld-kontur"
          data-uji="sakelar-kontur"
          class="relative mt-0.5 w-9 h-5 shrink-0 rounded-full border motion-safe:transition-colors"
          :class="kontur.nyala ? 'bg-bontang-accent border-bontang-accent' : 'bg-bontang-ink border-bontang-edge'"
          @click="kontur.nyala ? matikanLapisan('kontur') : nyalakanLapisan('kontur')"
        >
          <span class="absolute top-0.5 left-0.5 w-3.5 h-3.5 rounded-full motion-safe:transition-transform" :class="kontur.nyala ? 'translate-x-4 bg-bontang-accent-ink' : 'bg-bontang-muted'" aria-hidden="true"></span>
        </button>
      </div>
      <template v-if="kontur.nyala">
        <label class="flex items-center gap-2 text-small">
          <span class="shrink-0">Transparansi</span>
          <input type="range" min="0" max="100" class="w-full" :value="Math.round((1 - kontur.alpha) * 100)" aria-label="Transparansi kontur" @input="aturAlpha('kontur', 1 - $event.target.value / 100)" />
          <span class="w-9 text-right tabular-nums">{{ Math.round((1 - kontur.alpha) * 100) }}%</span>
        </label>
        <dl v-if="kontur.cakupan" class="m-0 grid grid-cols-[auto_1fr] items-center gap-x-2 gap-y-1 text-small" data-uji="legenda-kontur">
          <dt><span class="block w-6 h-0.5 rounded bg-[#F59E0B] opacity-70" aria-hidden="true"></span></dt>
          <dd class="m-0">Garis tiap {{ kontur.cakupan.interval_m }} m</dd>
          <dt><span class="block w-6 h-1 rounded bg-[#F59E0B]" aria-hidden="true"></span></dt>
          <dd class="m-0">Garis indeks tiap {{ kontur.cakupan.indeks_tiap_m }} m (berlabel saat dekat)</dd>
          <dd class="col-span-2 m-0 text-caption text-bontang-muted">
            Elevasi {{ kontur.cakupan.elevasi_min }}–{{ kontur.cakupan.elevasi_maks }} m. Datum tinggi: {{ kontur.cakupan.datum_tinggi }}. Dihaluskan ke 4 m sebelum dikonturkan.
          </dd>
        </dl>
      </template>
    </section>
    <p class="m-0 text-caption text-bontang-muted">Sumber dan tahun orthofoto serta DEM: belum dicatat.</p>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import { useLapisanDasar } from '@/composables/useLapisanDasar';

const PILIHAN = [{ id: 'kanvas', label: 'Kanvas' }, { id: 'ortho', label: 'Ortho Bontang' }];
const { keadaan, nyalakanLapisan, matikanLapisan, aturAlpha } = useLapisanDasar();
const ortho = computed(() => keadaan.value.ortho);
const kontur = computed(() => keadaan.value.kontur);
</script>
