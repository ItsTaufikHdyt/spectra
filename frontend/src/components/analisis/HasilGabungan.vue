<template>
  <div class="space-y-3">
    <p class="text-body">
      <template v-if="deret">Bangunan di area genangan tercatat, dari {{ hasil.jumlah_proses }} periode pendataan.</template>
      <template v-else>Profil bahaya per bangunan. Ini profil, bukan skor atau indeks risiko.</template>
      Ambang: tapak tertutup minimal {{ hasil.ambang }}%.
    </p>

    <section aria-label="Jumlah bangunan" class="rounded-xl bg-bontang-raised p-3 space-y-1">
      <p v-for="m in hasil.rentang.minimal" :key="m.minimal">
        <span class="text-title font-bold tabular-nums" data-uji="angka-utama">{{ angkaRentang(m.nilai, [m.bawah, m.atas]) }}</span>
        <span class="text-small"> bangunan, minimal {{ m.minimal }} {{ deret ? 'periode' : 'jenis bahaya' }}</span>
      </p>
      <p class="text-caption text-bontang-muted">Dalam kurung: nilai terendah dan tertinggi dari tiga hitungan: hanya zona inti yang mencapai ambang; poligon asli (angka utama); yang mencapai ambang ditambah zona sekitar.</p>
    </section>

    <section aria-label="Kombinasi" class="space-y-1">
      <h4 class="text-small font-semibold text-bontang-muted">{{ deret ? 'Kombinasi periode' : 'Kombinasi bahaya' }}</h4>
      <div class="max-h-56 overflow-auto" tabindex="0" role="region" aria-label="Tabel kombinasi">
        <table class="w-full text-small">
          <thead>
            <tr class="text-left text-bontang-muted">
              <th class="py-1 pr-2 font-semibold">Persis</th>
              <th class="py-1 text-right font-semibold">Bangunan (rentang)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="k in hasil.rentang.kombinasi" :key="k.kombinasi.join('|')" class="border-t border-bontang-line">
              <td class="py-1 pr-2">{{ k.kombinasi.map((x) => (deret ? x : namaBahaya(x))).join(' + ') }}</td>
              <td class="py-1 text-right tabular-nums whitespace-nowrap">{{ angkaRentang(k.nilai, [k.bawah, k.atas]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <p class="text-caption text-bontang-muted">Rentang kombinasi dihitung seragam per hitungan; bukan batas pasti untuk tiap bangunan.</p>

    <section aria-label="Sumber tiap lapisan" class="space-y-2">
      <h4 class="text-small font-semibold text-bontang-muted">{{ deret ? 'Periode pendataan' : 'Lapisan' }}</h4>
      <details v-for="s in hasil.sumber" :key="s.id" class="rounded-lg border border-bontang-line px-2 py-1" :open="!!s.catatan_publik">
        <summary class="cursor-pointer">
          {{ deret ? periodeTeks(s.periode_label, s.periode_parsial) : namaBahaya(s.subkategori) }}: {{ s.lapisan }}
        </summary>
        <p v-if="s.sumber_diperbarui" class="text-small text-bontang-warn">Data sumber diperbarui {{ waktuWita(s.sumber_diperbarui) }} — hasil baru menunggu verifikasi.</p>
        <Keterangan :sumber="s" class="pt-1" />
      </details>
      <p class="text-small">Per bangunan bersifat indikatif, bukan hasil survei lapangan. Digabung {{ waktuWita(hasil.waktu_dibuat) }}.</p>
    </section>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import Keterangan from './Keterangan.vue';
import { angkaRentang, namaBahaya, periodeTeks, waktuWita } from '@/utils/analisis';

const props = defineProps({ hasil: { type: Object, required: true } });
const deret = computed(() => props.hasil.jenis === 'deret_kejadian');
</script>
