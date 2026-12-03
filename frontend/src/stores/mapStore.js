import { defineStore } from 'pinia';
import { ref, watch } from 'vue';

const KUNCI_GARIS = 'spectra.garis';
const bacaGaris = () => { try { return JSON.parse(localStorage.getItem(KUNCI_GARIS)) ?? {}; } catch { return {}; } };

// Pilihan peta dasar dan tema ada di themeStore (stores/themeStore.js).
export const useMapStore = defineStore('map', () => {
  const is3DTilesActive = ref(true);
  // Layer vektor (composables/useVectorLayers.js). RT mati default: 1,9 MB, dimuat saat dinyalakan.
  const isKelurahanActive = ref(true);
  const isRtActive = ref(false);
  const isSungaiActive = ref(true);
  // Gaya garis vektor pilihan pengguna (disimpan di localStorage). Warna null = warna bawaan tema.
  const simpanan = bacaGaris();
  const warnaGaris = ref({ kelurahan: null, rt: null, sungai: null, drainase: null, ...simpanan.warna });
  const labelGaris = ref({ kelurahan: false, rt: false, sungai: false, ...simpanan.label });
  // Tebal (px; null = bawaan) dan bentuk ('penuh' | 'putus' | 'titik') per layer; sungai berlaku juga untuk drainase.
  const tebalGaris = ref({ kelurahan: null, rt: null, sungai: null, ...simpanan.tebal });
  const bentukGaris = ref({ kelurahan: 'penuh', rt: 'penuh', sungai: 'penuh', ...simpanan.bentuk });
  watch([warnaGaris, labelGaris, tebalGaris, bentukGaris], () => {
    try { localStorage.setItem(KUNCI_GARIS, JSON.stringify({ warna: warnaGaris.value, label: labelGaris.value, tebal: tebalGaris.value, bentuk: bentukGaris.value })); } catch { /* mode privat */ }
  }, { deep: true });

  return {
    is3DTilesActive,
    isKelurahanActive,
    isRtActive,
    isSungaiActive,
    warnaGaris,
    labelGaris,
    tebalGaris,
    bentukGaris
  };
});
