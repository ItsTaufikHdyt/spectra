<template>
  <div class="space-y-3">
    <p class="text-body">{{ hasil.label }}</p>

    <div class="rounded-xl bg-bontang-raised p-3">
      <p class="text-[22px] leading-tight font-bold tabular-nums" data-uji="angka-utama">{{ utama }}</p>
      <p class="text-small text-bontang-muted">{{ satuan }} bersinggungan. Dalam kurung: rentang ketidakpastian posisi (zona inti saja – inti, tepi, dan sekitar).</p>
    </div>

    <section aria-label="Rincian zona keyakinan">
      <h4 class="text-small font-semibold text-bontang-muted">Rincian zona, dari {{ utama }}</h4>
      <dl class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5">
        <dt>Inti</dt><dd class="text-right tabular-nums">{{ n(hasil.zona.inti) }}</dd>
        <dt>Tepi</dt><dd class="text-right tabular-nums">{{ n(hasil.zona.tepi) }}</dd>
        <dt>Sekitar (di luar angka utama)</dt><dd class="text-right tabular-nums">{{ n(hasil.zona.sekitar) }}</dd>
      </dl>
      <p class="text-caption text-bontang-muted">{{ CATATAN_RENTANG }}</p>
    </section>

    <section aria-label="Definisi lain">
      <h4 class="text-small font-semibold text-bontang-muted">Definisi lain, dari {{ utama }}</h4>
      <dl class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5">
        <dt>Titik pusat di dalam poligon</dt><dd class="text-right tabular-nums">{{ n(hasil.pusat_di_dalam) }}</dd>
        <template v-if="hasil.persen_minimal_ambang !== null">
          <dt>Tertutup minimal {{ hasil.ambang }}%</dt><dd class="text-right tabular-nums">{{ n(hasil.persen_minimal_ambang) }}</dd>
        </template>
        <dt>Luas poligon bahaya</dt><dd class="text-right tabular-nums">{{ ha(hasil.luas_bahaya_m2) }}</dd>
        <template v-if="hasil.persen_minimal_ambang !== null">
          <dt>Luas tertumpang (objek ≥ {{ hasil.ambang }}%)</dt><dd class="text-right tabular-nums">{{ ha(hasil.luas_tumpang_m2) }}</dd>
          <dt>Luas tapak objek ≥ {{ hasil.ambang }}%</dt><dd class="text-right tabular-nums">{{ ha(hasil.luas_objek_terdampak_m2) }}</dd>
        </template>
      </dl>
      <p class="text-caption text-bontang-muted">{{ CATATAN_RENTANG }}</p>
    </section>

    <section v-if="tingkatAda.length" aria-label="Rincian per wilayah" class="space-y-1">
      <label class="flex items-center justify-between gap-2 text-small font-semibold text-bontang-muted">
        Per wilayah
        <select v-model="tingkat" class="rounded-md border border-bontang-edge bg-bontang-panel px-2 py-1 text-bontang-text">
          <option v-for="t in tingkatAda" :key="t" :value="t">{{ NAMA_TINGKAT[t] }}</option>
        </select>
      </label>
      <div class="max-h-56 overflow-auto" tabindex="0" role="region" aria-label="Tabel per wilayah">
        <table class="w-full text-small">
          <thead>
            <tr class="text-left text-bontang-muted">
              <th class="py-1 pr-2 font-semibold">Wilayah</th>
              <th class="py-1 text-right font-semibold">Bersinggungan (rentang)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(w, i) in hasil.wilayah[tingkatPakai]" :key="i" class="border-t border-bontang-line">
              <td class="py-1 pr-2">{{ namaWilayah(w) }}</td>
              <td class="py-1 text-right tabular-nums whitespace-nowrap">{{ angkaRentang(w.bersinggungan, w.rentang) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="store.objek" aria-label="Daftar objek terdampak" class="space-y-1">
      <h4 class="text-small font-semibold text-bontang-muted">Daftar objek, {{ n(store.objek.total) }} baris (termasuk zona sekitar)</h4>
      <p class="text-caption text-bontang-muted">{{ CATATAN_RENTANG }}</p>
      <ul class="max-h-64 overflow-y-auto rounded-lg border border-bontang-line divide-y divide-bontang-line">
        <li v-for="o in store.objek.objek" :key="o.id">
          <button type="button" class="w-full text-left px-2 py-1.5 hover:bg-bontang-raised" :disabled="o.lon === undefined" @click="store.lihat(o)">
            <span class="block font-medium break-words">{{ o.nama || `Fitur ${o.id}` }}</span>
            <span class="block text-small text-bontang-muted">
              <strong v-if="o.di_tepi">Di tepi, tidak pasti · </strong>Zona {{ o.zona }}<template v-if="o.di_atas_ambang === false"> · di bawah ambang {{ store.objek.ambang }}%</template><template v-if="o.kaitan"> · kaitan bangunan: {{ o.kaitan }}<template v-if="o.id_bangunan"> ({{ o.id_bangunan }})</template></template>
            </span>
          </button>
        </li>
      </ul>
      <p class="text-caption text-bontang-muted">Kaitan: tepat = titik di dalam tapak; perkiraan = bangunan terdekat; tinjau = perlu diperiksa, tidak disorot.</p>
      <div v-if="store.objek.total > store.objek.per_halaman" class="flex items-center justify-between text-small">
        <button type="button" class="rounded-md border border-bontang-edge px-2 py-1 disabled:opacity-50" :disabled="store.objek.halaman <= 1" @click="store.halamanObjek(store.objek.halaman - 1)">Sebelumnya</button>
        <span>Halaman {{ store.objek.halaman }}</span>
        <button type="button" class="rounded-md border border-bontang-edge px-2 py-1 disabled:opacity-50" :disabled="store.objek.halaman * store.objek.per_halaman >= store.objek.total" @click="store.halamanObjek(store.objek.halaman + 1)">Berikutnya</button>
      </div>
    </section>

    <ul v-if="hasil.peringatan?.length" class="rounded-lg border border-bontang-warn p-2 text-small space-y-1" aria-label="Peringatan proses (hanya admin)">
      <li v-for="p in hasil.peringatan" :key="p">{{ p }}</li>
    </ul>

    <Keterangan :sumber="hasil" />
    <p v-if="hasil.catatan_publik_target" class="text-small"><span class="font-semibold text-bontang-muted">Catatan admin (target):</span> {{ hasil.catatan_publik_target }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import Keterangan from './Keterangan.vue';
import { useAnalisisStore } from '@/stores/analisisStore';
import { CATATAN_RENTANG, angkaRentang } from '@/utils/analisis';
import { formatNumber } from '@/utils/format';

const props = defineProps({ hasil: { type: Object, required: true } });
const store = useAnalisisStore();

const NAMA_TINGKAT = { kecamatan: 'Kecamatan', kelurahan: 'Kelurahan', rt: 'RT' };
const n = (v) => formatNumber(v, { maxDigits: 0 });
const ha = (m2) => `${formatNumber((m2 ?? 0) / 10_000, { maxDigits: 2 })} ha`;

const utama = computed(() => angkaRentang(props.hasil.bersinggungan, props.hasil.rentang));
const satuan = computed(() => (props.hasil.jenis_target === 'bangunan' ? 'Bangunan' : 'Objek'));

const tingkat = ref('kelurahan');
const tingkatAda = computed(() => Object.keys(NAMA_TINGKAT).filter((t) => props.hasil.wilayah?.[t]?.length));
const tingkatPakai = computed(() => (tingkatAda.value.includes(tingkat.value) ? tingkat.value : tingkatAda.value[0]));
const namaWilayah = (w) =>
  tingkatPakai.value === 'rt' ? `${w.kelurahan ?? '?'}, RT ${w.rt ?? 'tidak diketahui'}` : (w[tingkatPakai.value] ?? 'Di luar batas wilayah');
</script>
