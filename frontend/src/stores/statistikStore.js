import { defineStore } from 'pinia';
import { ref } from 'vue';
import { ambilApi } from '@/services/api';

// Statistik homepage dari /api/statistik (PostGIS lewat backend). Gagal -> status 'galat'/tersedia=false, tanpa angka cadangan.
export const useStatistikStore = defineStore('statistik', () => {
  const status = ref('idle'); // idle | memuat | siap | galat
  const data = ref(null);
  const galat = ref(null);
  let berjalan = false;

  async function muat() {
    if (berjalan) return;
    berjalan = true;
    if (!data.value) status.value = 'memuat';
    try {
      const j = await ambilApi('/api/statistik');
      if (!j.tersedia) throw new Error(j.galat ?? 'Statistik belum tersedia.');
      data.value = j;
      galat.value = null;
      status.value = 'siap';
    } catch (err) {
      galat.value = err.message;
      if (data.value) data.value = { ...data.value, stale: true };
      else status.value = 'galat';
    } finally {
      berjalan = false;
    }
  }

  return { status, data, galat, muat };
});
