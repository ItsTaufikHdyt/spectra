<template>
  <div class="space-y-4" data-uji="lapisan-dasar">
    <!-- Orthofoto lokal di atas peta dasar -->
    <section aria-labelledby="ld-ortho" class="space-y-2">
      <h4 id="ld-ortho" class="m-0 text-small font-semibold text-bontang-muted">Orthofoto</h4>
      <div role="group" aria-labelledby="ld-ortho" class="grid grid-cols-2 gap-1 p-1 rounded-lg bg-bontang-ink border border-bontang-line">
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
        Foto udara 5 cm, saat ini hanya Kelurahan Api Api.
        <span v-if="ortho.status === 'memuat'">Memuat…</span>
        <span v-else-if="ortho.status === 'galat'" class="text-bontang-danger">Gagal dimuat.</span>
      </p>
      <Geser v-if="ortho.nyala" label="Transparansi orthofoto" uji="alpha-ortho" :alpha="ortho.alpha" @ubah="aturAlpha('ortho', $event)" />
    </section>

    <!-- Relief 3D (terrain DTM) -->
    <section class="space-y-2">
      <Sakelar id="ld-relief" judul="Relief 3D (DTM)" uji="sakelar-relief" :nyala="relief.nyala" :status="relief.status" @tukar="tukarRelief">
        Permukaan tanah 3D; bangunan Api Api ikut naik ke tanah. Arahkan kursor untuk membaca ketinggian.
      </Sakelar>
      <template v-if="relief.nyala">
        <label class="flex items-center gap-2 text-small">
          <span class="shrink-0">Pembesaran vertikal</span>
          <input type="range" min="1" max="5" step="0.5" class="w-full" :value="relief.skala" aria-label="Pembesaran vertikal" data-uji="skala-relief" @input="aturSkalaVertikal(Number($event.target.value))" />
          <span class="w-9 text-right tabular-nums">{{ relief.skala }}×</span>
        </label>
        <p class="m-0 text-caption text-bontang-muted" data-uji="legenda-relief">
          Elevasi tanah (DTM) · relatif muka laut · datum belum dikonfirmasi · cakupan: Kelurahan Api Api
        </p>
      </template>
    </section>

    <!-- Garis kontur (imagery: menempel di relief bila menyala) -->
    <section class="space-y-2">
      <Sakelar id="ld-kontur" judul="Garis kontur" uji="sakelar-kontur" :nyala="kontur.nyala" :status="kontur.status" @tukar="tukar('kontur')">
        Dari DTM 1 m (dihaluskan 4 m), tampil saat dekat.
      </Sakelar>
      <template v-if="kontur.nyala">
        <Geser label="Transparansi kontur" uji="alpha-kontur" :alpha="kontur.alpha" @ubah="aturAlpha('kontur', $event)" />
        <dl v-if="kontur.cakupan" class="m-0 grid grid-cols-[auto_1fr] items-center gap-x-2 gap-y-1 text-small" data-uji="legenda-kontur">
          <dt><span class="block w-6 h-0.5 rounded bg-[#F59E0B] opacity-70" aria-hidden="true"></span></dt>
          <dd class="m-0">Garis tiap {{ kontur.cakupan.interval_m }} m</dd>
          <dt><span class="block w-6 h-1 rounded bg-[#F59E0B]" aria-hidden="true"></span></dt>
          <dd class="m-0">Garis indeks tiap {{ kontur.cakupan.indeks_tiap_m }} m (berlabel saat dekat)</dd>
        </dl>
      </template>
    </section>

    <!-- Tint elevasi (hipsometrik) -->
    <section class="space-y-2">
      <Sakelar id="ld-tint" judul="Warna elevasi" uji="sakelar-tint" :nyala="tint.nyala" :status="tint.status" @tukar="tukar('tint')">
        Warna menurut ketinggian tanah, dengan bayangan relief.
      </Sakelar>
      <template v-if="tint.nyala">
        <Geser label="Transparansi warna elevasi" uji="alpha-tint" :alpha="tint.alpha" @ubah="aturAlpha('tint', $event)" />
        <div v-if="tint.cakupan" class="space-y-1 text-small" data-uji="legenda-tint">
          <div class="h-3 rounded" :style="{ background: gradien }" aria-hidden="true"></div>
          <div class="relative h-4 text-caption tabular-nums">
            <span v-for="t in tint.cakupan.legenda" :key="t.m" class="absolute -translate-x-1/2 first:translate-x-0 last:-translate-x-full" :style="{ left: t.p * 100 + '%' }">{{ t.m }}</span>
          </div>
          <p class="m-0 text-caption text-bontang-muted">Meter, relatif muka laut. Skala diregangkan di 0–3 m (pesisir rendah). Datum tinggi belum dikonfirmasi.</p>
        </div>
      </template>
    </section>
    <p class="m-0 text-caption text-bontang-muted">Sumber dan tahun orthofoto serta DTM: belum dicatat.</p>
  </div>
</template>

<script setup>
import { computed, h } from 'vue';
import { useLapisanDasar } from '@/composables/useLapisanDasar';
import { use3DTiles } from '@/composables/use3DTiles';

const PILIHAN = [{ id: 'kanvas', label: 'Kanvas' }, { id: 'ortho', label: 'Ortho Bontang' }];
const { keadaan, nyalakanLapisan, matikanLapisan, aturAlpha, nyalakanRelief, matikanRelief, aturSkalaVertikal } = useLapisanDasar();
const { aturVarianDtm } = use3DTiles();
const ortho = computed(() => keadaan.value.ortho);
const kontur = computed(() => keadaan.value.kontur);
const tint = computed(() => keadaan.value.tint);
const relief = computed(() => keadaan.value.relief);
// Legenda memakai posisi palet (p) dari cakupan.json: 0-3 m diregangkan seperti pada tile.
const gradien = computed(() => `linear-gradient(to right, ${(tint.value.cakupan?.legenda ?? []).map((t) => `${t.warna} ${t.p * 100}%`).join(', ')})`);

const tukar = (id) => (keadaan.value[id].nyala ? matikanLapisan(id) : nyalakanLapisan(id));
const tukarRelief = async () => {
  if (relief.value.nyala) {
    matikanRelief();
    aturVarianDtm(false);
  } else if (await nyalakanRelief()) aturVarianDtm(true);
};

const persen = (alpha) => Math.round((1 - alpha) * 100);
const Geser = (p, { emit }) =>
  h('label', { class: 'flex items-center gap-2 text-small' }, [
    h('span', { class: 'shrink-0' }, 'Transparansi'),
    h('input', { type: 'range', min: 0, max: 100, class: 'w-full', value: persen(p.alpha), 'aria-label': p.label, 'data-uji': p.uji, onInput: (e) => emit('ubah', 1 - e.target.value / 100) }),
    h('span', { class: 'w-9 text-right tabular-nums' }, `${persen(p.alpha)}%`)
  ]);
Geser.props = ['label', 'uji', 'alpha'];
Geser.emits = ['ubah'];

const Sakelar = (p, { emit, slots }) =>
  h('div', { class: 'flex items-start justify-between gap-3' }, [
    h('div', [
      h('p', { id: p.id, class: 'm-0 font-medium' }, p.judul),
      h('p', { class: 'm-0 text-caption text-bontang-muted' }, [
        slots.default?.(),
        p.status === 'memuat' ? ' Memuat…' : p.status === 'galat' ? h('span', { class: 'text-bontang-danger' }, ' Gagal dimuat.') : null
      ])
    ]),
    h('button', {
      type: 'button', role: 'switch', 'aria-checked': String(p.nyala), 'aria-labelledby': p.id, 'data-uji': p.uji,
      class: ['relative mt-0.5 w-9 h-5 shrink-0 rounded-full border motion-safe:transition-colors', p.nyala ? 'bg-bontang-accent border-bontang-accent' : 'bg-bontang-ink border-bontang-edge'],
      onClick: () => emit('tukar')
    }, [h('span', { 'aria-hidden': 'true', class: ['absolute top-0.5 left-0.5 w-3.5 h-3.5 rounded-full motion-safe:transition-transform', p.nyala ? 'translate-x-4 bg-bontang-accent-ink' : 'bg-bontang-muted'] })])
  ]);
Sakelar.props = ['id', 'judul', 'uji', 'nyala', 'status'];
Sakelar.emits = ['tukar'];
</script>
