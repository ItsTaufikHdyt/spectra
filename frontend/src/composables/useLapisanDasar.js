import * as Cesium from 'cesium';
import { effectScope, shallowRef, watch } from 'vue';
import { requestRender, viewer } from './useCesium';
import { useThemeStore } from '@/stores/themeStore';

/**
 * Lapisan dasar lokal: orthofoto dan kontur (tile XYZ dari data-pipeline/processed/, dilayani di /lapisan-dasar/…).
 * Keduanya MATI saat dibuka: cakupan.json dan tile baru diminta setelah dinyalakan. Rectangle cakupan + min/max level
 * membuat Cesium tidak meminta tile di luar data. ImageryLayer disimpan di variabel modul biasa (BUKAN ref/reactive).
 */
export const LAPISAN = {
  ortho: { url: '/lapisan-dasar/ortho', ext: 'webp', minLevel: 12, kredit: 'Orthofoto Api Api 5 cm: sumber dan tahun belum dicatat' },
  kontur: { url: '/lapisan-dasar/kontur', ext: 'png', minLevel: 16, kredit: 'Kontur dari DEM 1 m Api Api: sumber dan tahun belum dicatat' }
};
const REDUP_GELAP = 0.8; // ortho sedikit diredupkan di tema gelap agar panel tetap terbaca

const lapisan = {}; // id -> Cesium.ImageryLayer
/** id -> { nyala, alpha, status: 'mati'|'memuat'|'tampil'|'galat', cakupan } — selalu diganti utuh. */
const keadaan = shallowRef({
  ortho: { nyala: false, alpha: 1, status: 'mati', cakupan: null },
  kontur: { nyala: false, alpha: 0.9, status: 'mati', cakupan: null }
});
let scope = null;

const hidup = () => !!viewer.value && !viewer.value.isDestroyed();
const ubah = (id, perubahan) => (keadaan.value = { ...keadaan.value, [id]: { ...keadaan.value[id], ...perubahan } });

const terapkanGaya = () => {
  const gelap = useThemeStore().theme === 'gelap';
  if (lapisan.ortho) lapisan.ortho.brightness = gelap ? REDUP_GELAP : 1;
  for (const [id, l] of Object.entries(lapisan)) l.alpha = keadaan.value[id].alpha;
  requestRender();
};

/** Ortho di atas peta dasar, kontur di atas ortho (juga setelah peta dasar diganti). */
export const naikkanLapisanDasar = () => {
  if (!hidup()) return;
  for (const id of ['ortho', 'kontur']) if (lapisan[id]) viewer.value.imageryLayers.raiseToTop(lapisan[id]);
};

const buat = async (id) => {
  const def = LAPISAN[id];
  const res = await fetch(`${def.url}/cakupan.json`);
  if (!res.ok) throw new Error(`cakupan ${id} tidak tersedia (HTTP ${res.status})`);
  const c = await res.json();
  const maxLevel = Number(String(c.zoom).split('-')[1]);
  const provider = new Cesium.UrlTemplateImageryProvider({
    url: `${def.url}/{z}/{x}/{y}.${def.ext}`,
    rectangle: Cesium.Rectangle.fromDegrees(c.barat, c.selatan, c.timur, c.utara),
    minimumLevel: def.minLevel,
    maximumLevel: maxLevel,
    credit: new Cesium.Credit(def.kredit)
  });
  return { layer: new Cesium.ImageryLayer(provider), cakupan: c };
};

export const nyalakanLapisan = async (id) => {
  if (!hidup() || keadaan.value[id].nyala) return;
  ubah(id, { nyala: true, status: 'memuat' });
  try {
    const { layer, cakupan } = await buat(id);
    if (!hidup() || !keadaan.value[id].nyala) return; // dimatikan selama memuat
    viewer.value.imageryLayers.add(layer);
    lapisan[id] = layer;
    naikkanLapisanDasar();
    ubah(id, { status: 'tampil', cakupan });
    mulaiPengamat();
    terapkanGaya();
  } catch (err) {
    console.warn(`[useLapisanDasar] ${id}:`, err.message);
    ubah(id, { nyala: false, status: 'galat' });
  }
};

export const matikanLapisan = (id) => {
  const l = lapisan[id];
  delete lapisan[id];
  if (l && hidup()) viewer.value.imageryLayers.remove(l, true); // destroy: tile imagery dilepas dari GPU
  ubah(id, { nyala: false, status: 'mati' });
  requestRender();
};

export const aturAlpha = (id, alpha) => {
  ubah(id, { alpha });
  if (lapisan[id]) {
    lapisan[id].alpha = alpha;
    requestRender();
  }
};

const mulaiPengamat = () => {
  if (scope) return;
  scope = effectScope(true);
  scope.run(() => watch(() => useThemeStore().theme, terapkanGaya));
};

/** Lepas semua lapisan dan pengamat. Idempoten; dipanggil sebelum destroyViewer(). */
export const releaseLapisanDasar = () => {
  for (const id of Object.keys(lapisan)) matikanLapisan(id);
  scope?.stop();
  scope = null;
};

if (import.meta.hot) import.meta.hot.dispose(releaseLapisanDasar);

export const useLapisanDasar = () => ({ keadaan, nyalakanLapisan, matikanLapisan, aturAlpha });
