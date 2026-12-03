import * as Cesium from 'cesium';
import { effectScope, shallowRef, watch } from 'vue';
import { requestRender, viewer } from './useCesium';
import { useThemeStore } from '@/stores/themeStore';

/**
 * Lapisan dasar lokal: orthofoto, garis kontur, tint elevasi (imagery, otomatis menempel di terrain) dan Relief 3D (DTM) (tile XYZ dari data-pipeline/processed/, dilayani di /lapisan-dasar/…).
 * Keduanya MATI saat dibuka: cakupan.json dan tile baru diminta setelah dinyalakan. Rectangle cakupan + min/max level
 * membuat Cesium tidak meminta tile di luar data. ImageryLayer disimpan di variabel modul biasa (BUKAN ref/reactive).
 */
export const LAPISAN = {
  ortho: { url: '/lapisan-dasar/ortho', ext: 'webp', minLevel: 12, kredit: 'Orthofoto Api Api 5 cm: sumber dan tahun belum dicatat' },
  kontur: { url: '/lapisan-dasar/kontur', ext: 'png', minLevel: 16, kredit: 'Kontur dari DTM 1 m Api Api: sumber dan tahun belum dicatat' },
  tint: { url: '/lapisan-dasar/dem', ext: 'webp', minLevel: 12, kredit: 'Elevasi tanah (DTM) 1 m Api Api: sumber dan tahun belum dicatat' }
};
const REDUP_GELAP = 0.8; // ortho sedikit diredupkan di tema gelap agar panel tetap terbaca

const lapisan = {}; // id -> Cesium.ImageryLayer
/** id -> { nyala, alpha, status: 'mati'|'memuat'|'tampil'|'galat', cakupan } — selalu diganti utuh. */
const keadaan = shallowRef({
  ortho: { nyala: false, alpha: 1, status: 'mati', cakupan: null },
  kontur: { nyala: false, alpha: 0.9, status: 'mati', cakupan: null },
  tint: { nyala: false, alpha: 0.7, status: 'mati', cakupan: null },
  relief: { nyala: false, status: 'mati', skala: 1, cakupan: null }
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

/** Ortho di atas peta dasar, lalu tint, lalu kontur paling atas (juga setelah peta dasar diganti). */
export const naikkanLapisanDasar = () => {
  if (!hidup()) return;
  for (const id of ['ortho', 'tint', 'kontur']) if (lapisan[id]) viewer.value.imageryLayers.raiseToTop(lapisan[id]);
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

const TERRAIN = '/lapisan-dasar/terrain';
let reliefGen = 0;
/**
 * Relief 3D: terrain quantized-mesh DTM Api Api (CTB, relatif muka laut tanpa koreksi geoid; di luar cakupan 0).
 * Imagery (peta dasar, ortho, kontur, tint) otomatis menempel di permukaannya. Pertukaran varian bangunan _dtm
 * dilakukan pemanggil (use3DTiles().aturVarianDtm) agar modul ini tidak bergantung pada siklus hidup tileset.
 */
export const nyalakanRelief = async () => {
  if (!hidup() || keadaan.value.relief.nyala) return false;
  const gen = ++reliefGen;
  ubah('relief', { nyala: true, status: 'memuat' });
  try {
    const [provider, cakupan] = await Promise.all([
      Cesium.CesiumTerrainProvider.fromUrl(TERRAIN, { requestVertexNormals: true }),
      fetch(`${TERRAIN}/cakupan.json`).then((r) => (r.ok ? r.json() : null))
    ]);
    if (!hidup() || gen !== reliefGen) return false;
    viewer.value.terrainProvider = provider;
    viewer.value.scene.verticalExaggeration = keadaan.value.relief.skala;
    ubah('relief', { status: 'tampil', cakupan });
    requestRender();
    return true;
  } catch (err) {
    console.warn('[useLapisanDasar] relief:', err.message);
    ubah('relief', { nyala: false, status: 'galat' });
    return false;
  }
};

export const matikanRelief = () => {
  reliefGen++;
  if (hidup()) {
    viewer.value.terrainProvider = new Cesium.EllipsoidTerrainProvider();
    viewer.value.scene.verticalExaggeration = 1;
  }
  ubah('relief', { nyala: false, status: 'mati' });
  requestRender();
};

/** Pembesaran vertikal 1x-5x (scene.verticalExaggeration; terrain dan bangunan ikut). */
export const aturSkalaVertikal = (k) => {
  ubah('relief', { skala: k });
  if (hidup() && keadaan.value.relief.nyala) {
    viewer.value.scene.verticalExaggeration = k;
    requestRender();
  }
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
  if (keadaan.value.relief.nyala) matikanRelief();
  ubah('relief', { skala: 1 });
  scope?.stop();
  scope = null;
};

if (import.meta.hot) import.meta.hot.dispose(releaseLapisanDasar);

export const useLapisanDasar = () => ({ keadaan, nyalakanLapisan, matikanLapisan, aturAlpha, nyalakanRelief, matikanRelief, aturSkalaVertikal });
