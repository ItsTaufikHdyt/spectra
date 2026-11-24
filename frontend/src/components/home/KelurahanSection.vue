<template>
  <section id="kelurahan" aria-labelledby="judul-kel" class="pb-16 md:pb-24">
    <div class="wrap">
      <span class="eyebrow">{{ KELURAHAN.eyebrow }}</span>
      <h2 id="judul-kel" class="h2">{{ judul }}</h2>

      <p v-if="stat.status === 'memuat'" role="status" class="mt-10 text-bontang-muted">Memuat daftar kelurahan…</p>
      <div v-else-if="!kolom.length" role="alert" class="mt-10 max-w-[60ch] rounded-xl border border-bontang-edge p-4">
        <p class="font-semibold">Daftar kelurahan tidak tersedia</p>
        <p class="mt-1 text-sm text-bontang-muted">{{ stat.galat ?? 'Data belum dapat dimuat.' }} Anda tetap dapat memilih kelurahan langsung di peta.</p>
        <RouterLink to="/peta" class="mt-3 inline-block font-semibold text-bontang-accent hover:underline">Buka peta →</RouterLink>
      </div>
      <div v-else class="mt-10 grid gap-5 md:grid-cols-3">
        <section v-for="k in kolom" :key="k.nama" class="border-t-2 border-bontang-accent pt-4" :aria-labelledby="`kec-${k.slug}`">
          <div class="flex items-baseline justify-between">
            <h3 :id="`kec-${k.slug}`" class="text-lg font-bold">{{ k.nama }}</h3>
            <span class="font-mono text-xs text-bontang-subtle">{{ k.daftar.length }} kelurahan</span>
          </div>
          <ol class="mt-3">
            <li v-for="x in k.daftar" :key="x.slug">
              <RouterLink :to="{ path: '/peta', query: { kelurahan: x.slug } }" class="group grid min-h-[52px] grid-cols-[28px_1fr_auto_20px] items-center gap-2 rounded-md border-b border-bontang-line px-1.5 hover:bg-bontang-raised" :aria-label="`${x.nama}, ${formatNumber(x.jumlah_bangunan)} bangunan, buka di peta`">
                <span class="font-mono text-xs text-bontang-subtle" aria-hidden="true">{{ String(x.no).padStart(2, '0') }}</span>
                <span class="font-semibold">{{ x.nama }}</span>
                <span class="font-mono text-[13px] text-bontang-muted">{{ formatNumber(x.jumlah_bangunan) }}</span>
                <span class="text-bontang-subtle transition group-hover:translate-x-0.5 group-hover:text-bontang-accent" aria-hidden="true">→</span>
              </RouterLink>
            </li>
          </ol>
        </section>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { KELURAHAN } from '@/content/homepage';
import { useStatistikStore } from '@/stores/statistikStore';
import { formatNumber } from '@/utils/format';

const stat = useStatistikStore();
const judul = computed(() => (stat.data ? `Jelajahi ${stat.data.wilayah.kelurahan} kelurahan.` : KELURAHAN.judul));

// Kelompok per kecamatan dari data (urutan kecamatan mengikuti mockup bila dikenal); penomoran berurutan lintas kolom.
const kolom = computed(() => {
  const daftar = stat.data?.kelurahan ?? [];
  const nama = [...new Set(daftar.map((k) => k.kecamatan))].sort((a, b) => {
    const [i, j] = [KELURAHAN.urutanKecamatan.indexOf(a), KELURAHAN.urutanKecamatan.indexOf(b)];
    return (i < 0 ? 99 : i) - (j < 0 ? 99 : j) || a.localeCompare(b, 'id');
  });
  let no = 0;
  return nama.map((n) => ({
    nama: n,
    slug: n.toLowerCase().replace(/\s+/g, '-'),
    daftar: daftar.filter((k) => k.kecamatan === n).sort((a, b) => b.jumlah_bangunan - a.jumlah_bangunan).map((k) => ({ ...k, no: ++no }))
  }));
});
</script>
