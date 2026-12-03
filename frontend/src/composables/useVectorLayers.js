import * as Cesium from 'cesium';
import { effectScope, shallowRef, watch } from 'vue';
import { requestRender, viewer } from './useCesium';
import { useMapStore } from '@/stores/mapStore';
import { useThemeStore } from '@/stores/themeStore';
import { getMapColors } from '@/utils/mapColors';

/**
 * Layer vektor batas kelurahan, batas RT, dan sungai.
 *
 * Sumber: GeoJSON hasil ETL (data-pipeline/processed/geojson/, sudah WGS84) yang disalin ke
 * frontend/public/geojson/ oleh data-pipeline/scripts/sync_geojson.py.
 * shortcut: GeoJSON dimuat utuh di browser (±2,9 MB total). Ganti ke GeoServer WMS/WFS atau
 * vector tiles bila data membesar / backend tersedia (AGENTS.md §3.2, PRD Milestone 4).
 *
 * Semua garis (termasuk batas polygon) digambar sebagai polyline clamp-to-ground:
 * outline polygon Cesium tidak didukung saat di-clamp dan lebarnya terbatas 1 px.
 * classificationType TERRAIN -> garis tidak "menempel" di dinding/atap bangunan 3D.
 */
export const VECTOR_LAYERS = Object.freeze([
  { key: 'kelurahan', flag: 'isKelurahanActive', label: 'batas kelurahan', url: '/geojson/batas-kelurahan.norm.geojson' },
  { key: 'rt', flag: 'isRtActive', label: 'batas RT', url: '/geojson/batas-rt.norm.geojson' },
  { key: 'sungai', flag: 'isSungaiActive', label: 'sungai', url: '/geojson/sungai_ln.wgs84.geojson' }
]);

/** Fitur bernama "Drainase …" digambar beda (kategori belum diputuskan; data tidak diubah). */
export const isDrainase = (props) => String(props?.nama ?? '').startsWith('Drainase');

// Warna mengikuti tema (utils/mapColors.js), kecuali pengguna memilih warna sendiri (mapStore.warnaGaris).
export const TEBAL_BAWAAN = { kelurahan: 2.5, rt: 1.25, sungai: 3 };
const STYLE = {
  kelurahan: (_props, colors) => ({ color: colors.kelurahan, width: TEBAL_BAWAAN.kelurahan }),
  rt: (_props, colors) => ({ color: colors.rt, width: TEBAL_BAWAAN.rt }),
  sungai: (props, colors) =>
    isDrainase(props) ? { color: colors.drainase, width: 2 } : { color: colors.sungai, width: TEBAL_BAWAAN.sungai }
};
/** Gaya akhir: warna (tema/pilihan), tebal pilihan (drainase ikut diskala relatif), bentuk garis. */
const gaya = (key, props, colors) => {
  const s = STYLE[key](props, colors);
  const t = useMapStore().tebalGaris[key];
  return { ...s, width: t ? (s.width * t) / TEBAL_BAWAAN[key] : s.width, bentuk: useMapStore().bentukGaris[key] ?? 'penuh' };
};
// Pola garis putus (16 bit): panjang ruas dalam piksel layar.
const POLA = { putus: { dashLength: 16, dashPattern: 0b1111111100000000 }, titik: { dashLength: 8, dashPattern: 0b1111000011110000 } };

const currentColors = () => {
  const pilihan = Object.fromEntries(Object.entries(useMapStore().warnaGaris).filter(([, v]) => v));
  return { ...getMapColors(useThemeStore().theme), ...pilihan };
};

// Label: teks per fitur dan jarak tampil maksimum (m) agar label RT tidak menumpuk saat kamera jauh.
const LABEL = {
  kelurahan: { teks: (p) => p.wadmkd ?? p.namobj, font: '600 28px sans-serif', jarak: 40000 },
  rt: { teks: (p) => (p.rt ? `RT ${p.rt}` : null), font: '24px sans-serif', jarak: 2500 },
  sungai: { teks: (p) => p.nama, font: 'italic 26px sans-serif', jarak: 10000 }
};
/** Titik label: pusat cincin/garis terpanjang (rata-rata verteks untuk poligon, verteks tengah untuk garis). */
const titikLabel = (geometry) => {
  const garis = linesOf(geometry).filter((l) => Array.isArray(l) && l.length > 1);
  if (!garis.length) return null;
  const l = garis.reduce((a, b) => (b.length > a.length ? b : a));
  if (geometry.type.includes('Polygon')) {
    const n = l.length - 1;
    return [l.slice(0, n).reduce((s, p) => s + p[0], 0) / n, l.slice(0, n).reduce((s, p) => s + p[1], 0) / n];
  }
  return l[Math.floor(l.length / 2)];
};
const labelSources = new Map(); // key -> CustomDataSource label
const geojsonCache = new Map(); // key -> GeoJSON (untuk label tanpa unduh ulang)


// ---------------------------------------------------------------------------
// State tingkat modul. Objek Cesium di Map biasa (BUKAN ref/reactive).
// ---------------------------------------------------------------------------
const sources = new Map(); // key -> CustomDataSource
const loading = new Map(); // key -> Promise
const materials = new Map(); // css -> ColorMaterialProperty (satu per warna -> batch ground polyline lebih sedikit)
/** { [key]: pesan error } — hanya teks, aman di shallowRef. */
const layerErrors = shallowRef({});
let scope = null; // effectScope terpisah dari siklus hidup komponen
let generation = 0; // membatalkan pemuatan yang masih berjalan saat release

const isViewerAlive = () => !!viewer.value && !viewer.value.isDestroyed();

const setError = (key, message) => {
  const next = { ...layerErrors.value };
  if (message) next[key] = message;
  else delete next[key];
  layerErrors.value = next;
};

/** Daftar garis [[lon, lat], ...] dari geometri GeoJSON (ring polygon = garis batas). */
const linesOf = (geometry) => {
  switch (geometry?.type) {
    case 'LineString':
      return [geometry.coordinates];
    case 'MultiLineString':
    case 'Polygon':
      return geometry.coordinates;
    case 'MultiPolygon':
      return geometry.coordinates.flat();
    default:
      return [];
  }
};

const material = (css, bentuk = 'penuh') => {
  const k = `${css}|${bentuk}`;
  if (!materials.has(k)) {
    const color = Cesium.Color.fromCssColorString(css);
    materials.set(k, POLA[bentuk] ? new Cesium.PolylineDashMaterialProperty({ color, gapColor: Cesium.Color.TRANSPARENT, ...POLA[bentuk] }) : new Cesium.ColorMaterialProperty(color));
  }
  return materials.get(k);
};

const buildSource = (key, geojson) => {
  const source = new Cesium.CustomDataSource(`vektor-${key}`);
  const colors = currentColors();
  for (const feature of geojson?.features ?? []) {
    const { color, width, bentuk } = gaya(key, feature.properties, colors);
    for (const line of linesOf(feature.geometry)) {
      if (!Array.isArray(line) || line.length < 2) continue;
      source.entities.add({
        polyline: {
          positions: Cesium.Cartesian3.fromDegreesArray(line.flatMap(([lon, lat]) => [lon, lat])),
          width,
          material: material(color, bentuk),
          clampToGround: true,
          classificationType: Cesium.ClassificationType.TERRAIN
        },
        properties: feature.properties ?? {}
      });
    }
  }
  return source;
};

/** Terapkan warna tema aktif pada semua entity yang sudah dibuat (ganti tema tanpa memuat ulang data). */
const restyleAll = () => {
  const colors = currentColors();
  const now = Cesium.JulianDate.now();
  for (const [key, source] of sources) {
    for (const entity of source.entities.values) {
      const props = entity.properties?.getValue(now) ?? {};
      const { color, width, bentuk } = gaya(key, props, colors);
      if (entity.polyline) {
        entity.polyline.material = material(color, bentuk);
        entity.polyline.width = width;
      }
    }
  }
  requestRender();
};

/** Muat satu layer sekali (lazy); pemanggilan berikutnya memakai hasil yang sama. */
const ensureLayer = (layer) => {
  if (sources.has(layer.key)) return Promise.resolve(sources.get(layer.key));
  if (loading.has(layer.key)) return loading.get(layer.key);

  const gen = generation;
  const v = viewer.value;
  const promise = (async () => {
    try {
      const geojson = await Cesium.Resource.fetchJson({ url: layer.url });
      if (gen !== generation || !v || v.isDestroyed()) return null;
      geojsonCache.set(layer.key, geojson);
      const source = buildSource(layer.key, geojson);
      await v.dataSources.add(source);
      if (gen !== generation) {
        // release dipanggil selama add: source belum tercatat, lepas di sini.
        if (!v.isDestroyed()) v.dataSources.remove(source, true);
        return null;
      }
      sources.set(layer.key, source);
      setError(layer.key, null);
      return source;
    } catch (err) {
      if (gen !== generation) return null;
      console.warn(`[useVectorLayers] Gagal memuat ${layer.label}:`, err);
      // Dev server mengembalikan index.html untuk path tak dikenal -> JSON gagal di-parse.
      setError(layer.key, `File ${layer.url} tidak terbaca. Jalankan data-pipeline/scripts/sync_geojson.py.`);
      return null;
    } finally {
      if (loading.get(layer.key) === promise) loading.delete(layer.key);
    }
  })();
  loading.set(layer.key, promise);
  return promise;
};

const buildLabels = (key, geojson) => {
  const source = new Cesium.CustomDataSource(`vektor-label-${key}`);
  const { teks, font, jarak } = LABEL[key];
  const sudah = new Set(); // satu label per nama (kelurahan multi-bagian / ruas sungai)
  for (const f of geojson?.features ?? []) {
    const t = teks(f.properties ?? {});
    const p = t && titikLabel(f.geometry);
    if (!p || (key !== 'rt' && sudah.has(t))) continue;
    sudah.add(t);
    source.entities.add({
      position: Cesium.Cartesian3.fromDegrees(p[0], p[1]),
      label: {
        // Teks putih di atas latar gelap semi-transparan: terbaca di peta dasar terang, gelap, satelit, dan ortho.
        // Font 2x lalu skala 0,5 agar tetap tajam saat resolusi render < 100% (mode Hemat).
        text: t, font, scale: 0.5, fillColor: Cesium.Color.WHITE, style: Cesium.LabelStyle.FILL,
        showBackground: true, backgroundColor: Cesium.Color.fromCssColorString('#0D1820').withAlpha(0.72), backgroundPadding: new Cesium.Cartesian2(12, 6), heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
        disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, jarak)
      }
    });
  }
  return source;
};

/** Label tampil bila layer menyala DAN label dicentang. Dibuat sekali dari GeoJSON yang sudah dimuat. */
const applyLabel = async (layer, store) => {
  const mau = !!store[layer.flag] && !!store.labelGaris[layer.key];
  let src = labelSources.get(layer.key);
  if (mau && !src) {
    const gen = generation;
    if (!(await ensureLayer(layer)) || gen !== generation || !isViewerAlive()) return;
    src = labelSources.get(layer.key);
    if (!src) {
      src = buildLabels(layer.key, geojsonCache.get(layer.key));
      labelSources.set(layer.key, src);
      await viewer.value.dataSources.add(src);
    }
  }
  if (src) src.show = !!store[layer.flag] && !!store.labelGaris[layer.key];
  requestRender();
};

const applyVisibility = async (layer, visible, store) => {
  applyLabel(layer, store);
  if (!visible) {
    const source = sources.get(layer.key);
    if (source) source.show = false;
    requestRender();
    return;
  }
  const source = await ensureLayer(layer);
  // Toggle bisa saja dimatikan lagi selama pemuatan.
  if (source) source.show = !!store[layer.flag];
  requestRender(); // source baru / toggle tidak memicu render otomatis
};

/**
 * Lepas SEMUA resource modul. Idempoten. Panggil sebelum unload3DTiles()/destroyViewer().
 */
export const releaseVectorLayers = () => {
  generation++;
  scope?.stop();
  scope = null;
  for (const source of [...sources.values(), ...labelSources.values()]) {
    if (isViewerAlive()) viewer.value.dataSources.remove(source, true);
    else source.entities.removeAll();
  }
  sources.clear();
  labelSources.clear();
  geojsonCache.clear();
  loading.clear();
  materials.clear();
  requestRender();
  layerErrors.value = {};
};

if (import.meta.hot) {
  import.meta.hot.dispose(releaseVectorLayers);
}

export function useVectorLayers() {
  const mapStore = useMapStore();
  const themeStore = useThemeStore();

  /** Mulai sinkronisasi toggle -> layer. Aman dipanggil ulang. */
  const startVectorLayers = () => {
    if (scope || !isViewerAlive()) return;
    // effectScope(true) = detached: watcher tidak ikut berhenti bersama komponen pemanggil.
    scope = effectScope(true);
    scope.run(() => {
      watch(() => themeStore.theme, restyleAll);
      watch(() => [{ ...mapStore.warnaGaris }, { ...mapStore.tebalGaris }, { ...mapStore.bentukGaris }], restyleAll);
      for (const layer of VECTOR_LAYERS) watch(() => mapStore.labelGaris[layer.key], () => applyLabel(layer, mapStore));
      for (const layer of VECTOR_LAYERS) {
        watch(
          () => mapStore[layer.flag],
          (visible) => applyVisibility(layer, visible, mapStore),
          { immediate: true }
        );
      }
    });
  };

  return { layerErrors, startVectorLayers, releaseVectorLayers };
}
