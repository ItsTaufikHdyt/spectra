<template>
  <section id="kondisi" aria-labelledby="judul-kondisi" class="border-b border-bontang-line bg-bontang-panel">
    <div class="wrap">
      <div class="flex flex-wrap items-center gap-x-4 gap-y-1 pt-[18px]">
        <h2 id="judul-kondisi" class="inline-flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.12em]">
          <i class="h-2 w-2 rounded-full" :class="adaData ? 'bg-bontang-ok' : 'bg-bontang-subtle'" aria-hidden="true"></i>Kondisi terkini
        </h2>
        <span v-if="terbaru" class="font-mono text-xs text-bontang-subtle">diperbarui {{ jamWita(terbaru) }}</span>
        <RouterLink to="/peta" class="ml-auto text-sm font-semibold text-bontang-accent hover:underline">Lihat di peta →</RouterLink>
      </div>

      <div class="grid sm:grid-cols-2 lg:grid-cols-4">
        <article v-for="(c, i) in sel" :key="c.kunci" class="grid grid-cols-[1fr_auto] items-start gap-x-3 gap-y-1 border-t border-bontang-line py-5 sm:px-6 lg:border-t-0" :class="[i === 0 ? 'border-t-0 sm:pl-0' : '', i === 1 ? 'sm:border-l sm:border-t-0 lg:pr-6' : '', i === 2 ? 'sm:pl-0 lg:border-l lg:pl-6' : '', i === 3 ? 'sm:border-l lg:border-l' : '']">
          <h3 class="col-start-1 text-[13px] font-normal text-bontang-muted">{{ c.judul }}</h3>
          <template v-if="c.status === 'siap'">
            <p class="col-start-1 font-mono text-[26px] font-semibold leading-tight">{{ c.nilai }} <small class="text-sm font-medium text-bontang-muted">{{ c.satuan }}</small></p>
            <p class="col-start-1 text-[13px] text-bontang-muted">{{ c.detail }}</p>
          </template>
          <p v-else-if="c.status === 'memuat'" role="status" class="col-start-1 font-mono text-[26px] font-semibold leading-tight text-bontang-subtle">…<span class="sr-only">memuat</span></p>
          <template v-else>
            <p class="col-start-1 text-base font-semibold">{{ c.status === 'belum' ? 'Belum dikonfigurasi' : 'Tidak tersedia' }}</p>
            <p class="col-start-1 text-[13px] text-bontang-muted">{{ c.detail }}</p>
          </template>
          <span class="col-start-1 mt-2 flex flex-wrap items-center gap-1.5">
            <a :href="c.url" target="_blank" rel="noopener noreferrer" class="rounded border border-bontang-line px-1.5 py-0.5 font-mono text-[11px] font-medium text-bontang-subtle hover:text-bontang-text">{{ c.sumber }}</a>
            <span v-if="c.lama" class="rounded border border-bontang-warn px-1.5 py-0.5 text-[11px] font-medium text-bontang-warn">data lama</span>
          </span>
          <div class="col-start-2 row-span-4 row-start-1 text-bontang-muted" aria-hidden="true">
            <svg v-if="c.kunci === 'gempa'" width="64" height="64" viewBox="0 0 64 64"><circle cx="32" cy="32" r="22" fill="none" style="stroke: rgb(var(--bontang-line))" /><circle cx="32" cy="32" r="13" fill="none" style="stroke: rgb(var(--bontang-line))" /><circle cx="32" cy="32" r="3" style="fill: rgb(var(--bontang-accent))" /></svg>
            <IkonCuaca v-else-if="c.kunci === 'cuaca'" :cuaca="c.cuaca" :waktu-lokal="c.waktuLokal" ukuran="w-14 h-14" />
            <svg v-else-if="c.kunci === 'laut'" width="72" height="48" viewBox="0 0 72 48"><polyline v-if="c.garis" :points="c.garis" fill="none" stroke-width="2" style="stroke: rgb(var(--bontang-accent))" /><line x1="0" y1="46" x2="72" y2="46" style="stroke: rgb(var(--bontang-line))" /></svg>
            <svg v-else width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M12 3c1 3 4 5 4 9a4 4 0 0 1-8 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 0-8z" /></svg>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from 'vue';
import IkonCuaca from '@/components/terkini/IkonCuaca.vue';
import { startTerkini, stopTerkini } from '@/composables/useTerkini';
import { useTerkiniStore } from '@/stores/terkiniStore';
import { formatNumber } from '@/utils/format';
import { jamLokal, jamWita, mataAngin, slotCuaca, tanggalJamWita } from '@/utils/terkini';

// Polling hanya selama beranda terpasang; berhenti saat tab tersembunyi. Tidak menyentuh Cesium.
onMounted(startTerkini);
onBeforeUnmount(stopTerkini);

const store = useTerkiniStore();
const n1 = (v) => (v == null ? '–' : v.toLocaleString('id-ID', { maximumFractionDigits: 1 }));

// Status sel: memuat | siap | belum (belum dikonfigurasi) | galat
const dasar = (kunci, judul, sumber, url) => {
  const st = store.sumber[kunci];
  const d = st.data;
  let status = 'siap';
  if (st.status === 'idle' || st.status === 'memuat') status = 'memuat';
  else if (d?.dikonfigurasi === false) status = 'belum';
  else if (!d || d.tersedia === false) status = 'galat';
  return { kunci, judul, sumber: d?.sumber ?? sumber, url: d?.url_sumber ?? url, status, lama: !!d?.stale && status === 'siap', d, detail: status === 'galat' ? (st.galat ?? d?.galat ?? '') : status === 'belum' ? 'Kunci NASA FIRMS belum diisi di backend.' : '' };
};

const sel = computed(() => {
  const g = dasar('gempa', 'Gempa terbaru', 'BMKG', 'https://data.bmkg.go.id/gempabumi/');
  if (g.status === 'siap') { const t = g.d.terbaru; Object.assign(g, { nilai: `M${n1(t.magnitudo)}`, satuan: `· ${formatNumber(t.kedalaman_km)} km`, detail: `${t.wilayah} · ${formatNumber(t.jarak_km)} km dari pusat Bontang · ${tanggalJamWita(t.waktu_utc)}` }); }

  const c = dasar('cuaca', 'Cuaca', 'BMKG', 'https://data.bmkg.go.id/prakiraan-cuaca/');
  if (c.status === 'siap') {
    const s = slotCuaca(c.d.jam).sekarang;
    Object.assign(c, { judul: `Cuaca · ${c.d.kelurahan.nama}`, nilai: `${s.suhu_c}°`, satuan: s.cuaca.toLowerCase(), cuaca: s.cuaca, waktuLokal: s.waktu_lokal,
      detail: `Lembap ${s.kelembapan}% · angin ${n1(s.angin_kmj)} km/j dari ${mataAngin(s.angin_derajat)} · perkiraan ${jamLokal(s.waktu_lokal)} WITA` });
  }

  const l = dasar('laut', 'Gelombang · Selat Makassar', 'Open-Meteo (CC BY 4.0)', 'https://open-meteo.com/en/docs/marine-weather-api');
  if (l.status === 'siap') {
    const t = l.d.titik.find((x) => x.id === store.titikLaut && x.tersedia) ?? l.d.titik.find((x) => x.tersedia);
    if (!t) Object.assign(l, { status: 'galat', detail: 'Data gelombang tidak tersedia untuk titik ini.' });
    else {
      const h = t.jam.slice(0, 13).map((x) => x.tinggi_m).filter((v) => v != null);
      const [lo, hi] = [Math.min(...h), Math.max(...h)];
      Object.assign(l, { nilai: n1(t.jam[0].tinggi_m), satuan: 'm', detail: `Tertinggi ${n1(hi)} m dalam 12 jam ke depan · titik ±13 km lepas pantai`,
        garis: h.length > 1 ? h.map((v, i) => `${Math.round((i / (h.length - 1)) * 72)},${Math.round(40 - (hi === lo ? 0.5 : (v - lo) / (hi - lo)) * 34)}`).join(' ') : null });
    }
  }

  const p = dasar('hotspot', 'Titik panas · 24 jam', 'NASA FIRMS', 'https://firms.modaps.eosdis.nasa.gov/');
  if (p.status === 'siap') Object.assign(p, { nilai: formatNumber(p.d.jumlah_24jam), satuan: 'titik', detail: `Area Bontang + 20 km · ${formatNumber(p.d.jumlah_total)} titik dalam ${p.d.hari} hari` });
  return [g, c, l, p];
});

const adaData = computed(() => sel.value.some((c) => c.status === 'siap'));
const terbaru = computed(() => Object.values(store.sumber).map((s) => s.data?.diambil_pada).filter(Boolean).sort().at(-1) ?? null);
</script>
