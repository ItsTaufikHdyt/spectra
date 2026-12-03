import * as Cesium from 'cesium';
import { effectScope, shallowRef, watch } from 'vue';
import { requestRender, viewer } from './useCesium';
import { currentProfile } from './useRenderQuality';
import { useMapStore } from '@/stores/mapStore';
import { useObjectStore } from '@/stores/objectStore';
import { useRemoteLayerStore } from '@/stores/remoteLayerStore';
import { useSettingsStore } from '@/stores/settingsStore';
import { describeRemotePick } from './useRemoteLayers';
import { parseContentUrl, pickFirst, readFeatureProperties, slugToName } from '@/utils/tileMeta';
import { useThemeStore } from '@/stores/themeStore';
import { getMapColors } from '@/utils/mapColors';
import { attachTileset, clearHighlight, detachTileset, highlightFeature } from './tilesetStyle';
import { bacaPilihan, kelurahanDiTitik, simpanPilihan } from '@/utils/aset3d';

/** Master tileset 15 kelurahan (04_build_master.py). Hanya dibaca untuk daftar kelurahan; tiap kelurahan dimuat sendiri saat dinyalakan. */
export const MASTER_TILESET_URL = '/tiles/master-tileset.json';

const MB = 1024 * 1024;

/**
 * Parameter performa Cesium 1.146.
 *  - cacheBytes 512 MB, cullWithChildrenBounds, cullRequestsWhileMoving, foveatedScreenSpaceError
 *    SUDAH default di 1.146; ditulis eksplisit agar tidak berubah diam-diam saat upgrade.
 *  - Yang benar-benar mengubah perilaku: maximumScreenSpaceError 24 (default 16),
 *    skipLevelOfDetail true (default false), maximumCacheOverflowBytes 256 MB (default 512 MB).
 *  - dynamicScreenSpaceError true (default, ditulis eksplisit): menurunkan detail tile jauh/horizon.
 *  - preloadFlightDestinations false (default true): tidak memuat tile tujuan terbang saat kamera
 *    bergerak; aplikasi ini hanya terbang ke kelurahan yang tilenya dimuat saat tiba.
 *  - maximumScreenSpaceError di sini hanya nilai awal; nilai yang berlaku mengikuti "Mode tampilan"
 *    (utils/displayModes.js -> useRenderQuality.js).
 */
export const TILESET_OPTIONS = Object.freeze({
  maximumScreenSpaceError: 24,
  cacheBytes: 512 * MB,
  maximumCacheOverflowBytes: 256 * MB,
  cullWithChildrenBounds: true,
  cullRequestsWhileMoving: true,
  foveatedScreenSpaceError: true,
  dynamicScreenSpaceError: true,
  preloadWhenHidden: false,
  preloadFlightDestinations: false,
  preferLeaves: false,
  skipLevelOfDetail: true
});

// Ikhtisar kelurahan (LOD kasar sisi klien) — lihat buildKelurahanOverview().
const OVERVIEW_ID_PREFIX = 'ikhtisar-kelurahan:';
// Warna mengikuti tema (utils/mapColors.js); sorotan fitur diatur oleh composables/tilesetStyle.js.
const themeColors = () => getMapColors(useThemeStore().theme);
const css = (hex) => Cesium.Color.fromCssColorString(hex);
// Nominal tinggi layar untuk memperkirakan jarak hilangnya bangunan (piksel).
const NOMINAL_SCREEN_HEIGHT = 1080;

// Kandidat nama properti metadata (jika suatu saat tile membawa EXT_structural_metadata).
// Kandidat nama/tinggi ada di services/buildingAttributes.js (ATTRIBUTE_KEYS).
const ID_KEYS = ['id', 'gml_id', 'gmlId', 'identifier', 'objectid'];

// ---------------------------------------------------------------------------
// State tingkat modul — instance tunggal yang dipakai bersama antar komponen.
// Objek Cesium disimpan di shallowRef / variabel biasa (BUKAN ref/reactive).
// ---------------------------------------------------------------------------
/** slug -> Cesium3DTileset yang sedang ada di scene (Map biasa, BUKAN reaktif). */
const tilesets = new Map();
// Kelurahan yang punya varian bangunan di atas DTM (/tiles/<slug>_dtm/, data-pipeline ekspor.py --dasar-dtm).
// shortcut: daftar tetap, ganti dengan daftar dari master/cakupan bila DTM kelurahan lain ditambahkan.
export const VARIAN_DTM = new Set(['api_api']);
let pakaiDtm = false; // Relief 3D menyala: varian _dtm dipakai (direset saat tileset dilepas semua)
const urlTileset = (slug) => `/tiles/${slug}${pakaiDtm && VARIAN_DTM.has(slug) ? '_dtm' : ''}/tileset.json`;
/** slug -> 'memuat' | 'tampil' | 'galat'; slug yang tidak ada = mati. Selalu diganti utuh agar reaktif. */
const statusKel = shallowRef({});
const galatKel = shallowRef({});
/** { selesai, total } selama "Nyalakan semua"; null bila tidak sedang jalan. */
const kemajuan = shallowRef(null);
const MAKS_PARALEL = 3;
/** [{ slug, name, region: [w,s,e,n,minH,maxH] (radian) }] — dari master-tileset.json. */
const kelurahanList = shallowRef([]);
const loadError = shallowRef(null);

let pickHandler = null; // ScreenSpaceEventHandler — WAJIB di-destroy
let selectionMarker = null; // entity penanda titik klik
let overviewSource = null; // CustomDataSource ikhtisar kelurahan (bukan ref)
const penyimpanTileFailed = new Map(); // slug -> fungsi pelepas listener
let visibilityScope = null; // effectScope terpisah dari siklus hidup komponen
let loadingPromise = null;
let loadGeneration = 0; // membatalkan load yang masih berjalan saat release

// ---------------------------------------------------------------------------
// Utilitas modul (tanpa ketergantungan pada store)
// ---------------------------------------------------------------------------
const isViewerAlive = () => !!viewer.value && !viewer.value.isDestroyed();

const clearSelectionMarker = () => {
  if (selectionMarker && isViewerAlive()) {
    viewer.value.entities.remove(selectionMarker);
  }
  selectionMarker = null;
};

const clearSelectionVisuals = () => {
  clearHighlight(); // sorotan fitur dikelola penyusun style tileset
  clearSelectionMarker();
  requestRender();
};

const showSelectionMarker = (cartesian) => {
  if (!cartesian || !isViewerAlive()) return;
  if (selectionMarker) {
    selectionMarker.position = cartesian;
    return;
  }
  selectionMarker = viewer.value.entities.add({
    position: cartesian,
    point: {
      pixelSize: 12,
      color: css(themeColors().selection),
      outlineColor: css(themeColors().markerOutline),
      outlineWidth: 2,
      disableDepthTestDistance: Number.POSITIVE_INFINITY
    }
  });
};

/** Posisi dunia titik klik: pickPosition (depth buffer) -> fallback ke elipsoid. */
const getClickPosition = (scene, windowPosition) => {
  try {
    if (scene.pickPositionSupported) {
      const p = scene.pickPosition(windowPosition);
      if (Cesium.defined(p)) return p;
    }
  } catch {
    // Lanjut ke fallback.
  }
  return scene.camera.pickEllipsoid(windowPosition, scene.globe.ellipsoid) ?? null;
};

/** Lokasi titik klik (derajat + tinggi elipsoid) dari posisi dunia, atau null. */
const locationOf = (cartesian) => {
  if (!cartesian) return null;
  const c = Cesium.Cartographic.fromCartesian(cartesian);
  return {
    longitude: round(Cesium.Math.toDegrees(c.longitude), 6),
    latitude: round(Cesium.Math.toDegrees(c.latitude), 6),
    elevation: round(c.height, 2) // tinggi elipsoid titik klik, bukan FFL
  };
};

/**
 * Normalisasi hasil scene.pick() menjadi { content, feature } atau null.
 *  - Jalur 1: Cesium3DTileFeature (tile PUNYA property table).
 *  - Jalur 2: objek pick konten glTF { content, primitive: tileset } (tile TANPA property table —
 *    kondisi data saat ini: .glb hanya berisi EXT_mesh_features, tanpa EXT_structural_metadata).
 */
const resolvePick = (picked) => {
  if (!Cesium.defined(picked)) return null;
  if (picked instanceof Cesium.Cesium3DTileFeature) {
    return { content: picked.content, feature: picked };
  }
  if (picked.content && [...tilesets.values()].includes(picked.primitive)) {
    return { content: picked.content, feature: null };
  }
  return null;
};

/** Baca anak-anak master-tileset.json -> daftar kelurahan + region (radian). */
const fetchKelurahanIndex = async (url) => {
  const master = await Cesium.Resource.fetchJson({ url });
  return (master.root?.children ?? [])
    .map((child) => {
      const slug = (child.content?.uri ?? '').split('/')[0];
      const region = child.boundingVolume?.region;
      return slug && region?.length === 6
        ? { slug, name: slugToName(slug), region, geometricError: child.geometricError ?? 0 }
        : null;
    })
    .filter(Boolean);
};

/**
 * Jarak kamera (m) di mana root kelurahan mulai ditelusuri Cesium, yaitu saat
 * SSE root = geometricError * tinggiLayar / (jarak * 2 * tan(fovy/2)) melampaui batas.
 * Perkiraan nominal (layar 1080 px); dynamicScreenSpaceError bisa menggesernya.
 */
/** fovy kamera; fallback 60° bila frustum belum valid (kanvas belum berukuran -> NaN). */
const cameraFovy = (v) => {
  const f = v?.camera?.frustum?.fovy;
  return Number.isFinite(f) && f > 0 ? f : Cesium.Math.toRadians(60);
};

// sse = maximumScreenSpaceError yang BERLAKU (ikut Mode tampilan), bukan nilai awal tileset.
const buildingsVisibleWithin = (geometricError, fovy, sse) =>
  (geometricError * NOMINAL_SCREEN_HEIGHT) / (sse * 2 * Math.tan(fovy / 2));

// Muncul sedikit sebelum bangunan hilang (faktor 0,8) agar tidak ada jeda kosong.
const overviewCondition = (k, fovy, sse) =>
  new Cesium.DistanceDisplayCondition(buildingsVisibleWithin(k.geometricError, fovy, sse) * 0.8, Number.POSITIVE_INFINITY);

/**
 * LOD kasar sisi klien: kotak region tiap kelurahan + label, hanya tampil saat kamera
 * cukup jauh sehingga bangunan belum dirender (root kelurahan tanpa konten).
 * Sumbernya region di master-tileset.json (hasil ETL), bukan GeoJSON/CityJSON mentah.
 *
 * shortcut: kotak bounding region, bukan footprint nyata; ganti bila ETL sudah
 * membuat konten root kasar (lihat TODO(ETL) di data-pipeline/scripts/04_build_master.py).
 */
const SELALU = () => new Cesium.DistanceDisplayCondition(0, Number.POSITIVE_INFINITY);
// Kelurahan mati: kotak selalu tampil sebagai penanda; menyala: hanya saat kamera jauh (bangunan belum dirender).
const kondisiIkhtisar = (k, fovy, sse) => (statusKel.value[k.slug] === 'tampil' ? overviewCondition(k, fovy, sse) : SELALU());
const ikhtisarTampil = (k) => statusKel.value[k.slug] !== 'tampil' || k.geometricError > 0;

const buildKelurahanOverview = (v, list) => {
  const source = new Cesium.CustomDataSource('ikhtisar-kelurahan');
  const colors = themeColors();
  const overview = css(colors.overview);
  const fovy = cameraFovy(v);
  const sse = currentProfile().tilesetSSE;

  for (const k of list) {
    const showFar = kondisiIkhtisar(k, fovy, sse);
    const [w, s, e, n] = k.region;
    const rect = Cesium.Rectangle.fromRadians(w, s, e, n);

    source.entities.add({
      id: `${OVERVIEW_ID_PREFIX}${k.slug}`,
      name: k.name,
      show: ikhtisarTampil(k),
      rectangle: {
        coordinates: rect,
        height: 0, // tinggi eksplisit: outline tidak didukung pada geometri clamp-to-ground
        material: overview.withAlpha(0.05),
        outline: true,
        outlineColor: overview.withAlpha(0.85),
        distanceDisplayCondition: showFar
      },
      position: Cesium.Cartesian3.fromRadians((w + e) / 2, (s + n) / 2, 0),
      label: {
        text: k.name,
        font: '600 13px "Public Sans", system-ui, sans-serif',
        fillColor: css(colors.labelFill),
        outlineColor: css(colors.labelOutline),
        outlineWidth: 3,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        disableDepthTestDistance: Number.POSITIVE_INFINITY,
        distanceDisplayCondition: showFar
      }
    });
  }
  return source;
};

/** Hitung ulang jarak tampil kotak ikhtisar saat Mode tampilan (SSE tileset) berubah. */
const refreshOverviewThresholds = (v, list) => {
  if (!overviewSource) return;
  const fovy = cameraFovy(v);
  const sse = currentProfile().tilesetSSE;
  const bySlug = new Map(list.map((k) => [k.slug, k]));
  for (const entity of overviewSource.entities.values) {
    const k = bySlug.get(String(entity.id).slice(OVERVIEW_ID_PREFIX.length));
    if (!k) continue;
    const cond = kondisiIkhtisar(k, fovy, sse);
    entity.show = ikhtisarTampil(k);
    entity.rectangle.distanceDisplayCondition = cond;
    entity.label.distanceDisplayCondition = cond;
  }
};

/** Terapkan warna tema aktif pada kotak ikhtisar yang sudah ada (ganti tema tanpa membangun ulang). */
const restyleOverview = () => {
  if (!overviewSource) return;
  const colors = themeColors();
  const overview = css(colors.overview);
  for (const entity of overviewSource.entities.values) {
    entity.rectangle.material = overview.withAlpha(0.05);
    entity.rectangle.outlineColor = overview.withAlpha(0.85);
    entity.label.fillColor = css(colors.labelFill);
    entity.label.outlineColor = css(colors.labelOutline);
  }
  requestRender();
};

/** Slug kelurahan bila objek pick adalah entity ikhtisar; selain itu null. */
const overviewSlugOf = (picked) => {
  const id = picked?.id?.id;
  return typeof id === 'string' && id.startsWith(OVERVIEW_ID_PREFIX)
    ? id.slice(OVERVIEW_ID_PREFIX.length)
    : null;
};

const round = (n, digits) => Number(n.toFixed(digits));

/** Keluarkan tileset dari scene dan destroy() agar memori GPU bebas (bukan sekadar show=false). */
const lepasTileset = (ts) => {
  if (!ts || ts.isDestroyed()) return;
  // primitives.remove() ikut men-destroy tileset (destroyPrimitives default true).
  if (isViewerAlive()) viewer.value.scene.primitives.remove(ts);
  if (!ts.isDestroyed()) ts.destroy();
};

const setStatus = (slug, nilai) => {
  const { [slug]: _lama, ...sisa } = statusKel.value;
  statusKel.value = nilai ? { ...sisa, [slug]: nilai } : sisa;
};

const teardownTilePicking = () => {
  if (pickHandler && !pickHandler.isDestroyed()) pickHandler.destroy();
  pickHandler = null;
};

/**
 * Lepas SELURUH resource modul: handler picking, marker, watcher, listener, dan tileset.
 * Idempoten. Dipakai oleh unload3DTiles() dan HMR dispose.
 */
const releaseResources = () => {
  loadGeneration++; // batalkan load yang sedang berjalan
  pakaiDtm = false; // relief ikut direset saat viewer dilepas
  teardownTilePicking();
  clearSelectionVisuals();
  detachTileset(); // lepas referensi tileset di penyusun style sebelum tileset dihancurkan
  kemajuan.value = null;

  visibilityScope?.stop();
  visibilityScope = null;

  for (const lepas of penyimpanTileFailed.values()) lepas();
  penyimpanTileFailed.clear();

  if (overviewSource && isViewerAlive()) viewer.value.dataSources.remove(overviewSource, true);
  overviewSource = null;

  for (const ts of tilesets.values()) lepasTileset(ts);
  tilesets.clear();
  statusKel.value = {};
  galatKel.value = {};
  kelurahanList.value = [];
};

// Hot reload (dev): bersihkan resource modul lama agar handler/tileset tidak bocor.
if (import.meta.hot) {
  import.meta.hot.dispose(releaseResources);
}

// ---------------------------------------------------------------------------
// Composable
// ---------------------------------------------------------------------------
export function use3DTiles() {
  const mapStore = useMapStore();
  const objectStore = useObjectStore();
  const remoteLayerStore = useRemoteLayerStore();
  const settingsStore = useSettingsStore();
  const themeStore = useThemeStore();

  const startVisibilitySync = () => {
    if (visibilityScope) return;
    // effectScope(true) = detached, sehingga watcher TIDAK ikut berhenti saat komponen
    // pemanggil (mis. LayerControl) di-unmount.
    visibilityScope = effectScope(true);
    visibilityScope.run(() => {
      // Pilihan dikosongkan dari panel (tombol tutup) -> hapus penanda/highlight di peta juga.
      watch(
        () => objectStore.selectedObject,
        (obj) => {
          if (!obj) clearSelectionVisuals();
        }
      );
      watch(() => themeStore.theme, restyleOverview);
      watch(
        () => settingsStore.level,
        () => {
          for (const ts of tilesets.values()) if (!ts.isDestroyed()) ts.maximumScreenSpaceError = currentProfile().tilesetSSE;
          if (isViewerAlive()) refreshOverviewThresholds(viewer.value, kelurahanList.value);
          requestRender();
        }
      );
      // Status kelurahan berubah -> kotak ikhtisar menyesuaikan.
      watch(statusKel, () => {
        if (isViewerAlive()) refreshOverviewThresholds(viewer.value, kelurahanList.value);
        requestRender();
      });
      watch(
        () => mapStore.is3DTilesActive,
        (isActive) => {
          for (const ts of tilesets.values()) if (!ts.isDestroyed()) ts.show = isActive; // show=false menghentikan traversal & request tile
          if (overviewSource) overviewSource.show = isActive;
          requestRender();
          if (!isActive) {
            clearSelectionVisuals();
            objectStore.clearSelection();
          }
        }
      );
    });
  };

  /**
   * Baca master-tileset.json HANYA untuk daftar kelurahan (tanpa menambahkan tileset ke scene) dan pasang
   * kotak ikhtisar. Idempoten dan aman terhadap unmount di tengah pemuatan.
   * @returns {Promise<Array>} daftar kelurahan ([] bila gagal; loadError terisi)
   */
  const muatDaftar = async (url = MASTER_TILESET_URL) => {
    if (!isViewerAlive()) return [];
    if (kelurahanList.value.length) return kelurahanList.value;
    if (loadingPromise) return loadingPromise;

    const generation = ++loadGeneration;
    const v = viewer.value;
    loadError.value = null;

    loadingPromise = (async () => {
      try {
        const list = await fetchKelurahanIndex(url);
        if (generation !== loadGeneration || v.isDestroyed()) return [];
        if (!list.length) throw new Error('Daftar kelurahan kosong');
        kelurahanList.value = list;
        startVisibilitySync();

        overviewSource = buildKelurahanOverview(v, list);
        overviewSource.show = mapStore.is3DTilesActive;
        await v.dataSources.add(overviewSource);
        requestRender();
        if (generation !== loadGeneration) return [];

        console.log(`[use3DTiles] Daftar kelurahan dibaca (${list.length}); bangunan belum dimuat`);
        return list;
      } catch (err) {
        loadError.value = err.message;
        console.warn('[use3DTiles] Gagal membaca daftar kelurahan:', err.message);
        return [];
      } finally {
        loadingPromise = null;
      }
    })();

    return loadingPromise;
  };

  const ingatPilihan = () => simpanPilihan([...tilesets.keys()]);

  /** Nyalakan satu kelurahan: tambahkan tilesetnya ke scene (lazy). Idempoten. @returns {Promise<boolean>} */
  const nyalakan = async (slug) => {
    if (!isViewerAlive() || !kelurahanList.value.some((k) => k.slug === slug)) return false;
    if (statusKel.value[slug] === 'tampil') return true;
    if (statusKel.value[slug] === 'memuat') return false;

    const generation = loadGeneration;
    const v = viewer.value;
    setStatus(slug, 'memuat');
    galatKel.value = { ...galatKel.value, [slug]: undefined };
    try {
      const ts = await Cesium.Cesium3DTileset.fromUrl(urlTileset(slug), {
        ...TILESET_OPTIONS,
        maximumScreenSpaceError: currentProfile().tilesetSSE
      });
      // Dimatikan/dilepas selama menunggu, atau viewer sudah dihancurkan.
      if (generation !== loadGeneration || v.isDestroyed() || statusKel.value[slug] !== 'memuat') {
        ts.destroy();
        return false;
      }
      penyimpanTileFailed.set(slug, ts.tileFailed.addEventListener((e) => console.warn('[use3DTiles] Tile gagal dimuat:', e.url, e.message)));
      v.scene.primitives.add(ts);
      ts.show = mapStore.is3DTilesActive;
      tilesets.set(slug, ts);
      attachTileset(ts, themeStore.theme); // gaya tema/analisis: hanya lewat penyusun style
      setStatus(slug, 'tampil');
      ingatPilihan();
      requestRender();
      return true;
    } catch (err) {
      if (generation === loadGeneration) {
        setStatus(slug, 'galat');
        galatKel.value = { ...galatKel.value, [slug]: err.message };
      }
      console.warn(`[use3DTiles] Gagal memuat ${slug}:`, err.message);
      return false;
    }
  };

  /** Matikan satu kelurahan: lepas dari scene dan destroy(). Idempoten. */
  const matikan = (slug) => {
    const ts = tilesets.get(slug);
    if (ts) {
      detachTileset(ts);
      penyimpanTileFailed.get(slug)?.();
      penyimpanTileFailed.delete(slug);
      lepasTileset(ts);
      tilesets.delete(slug);
      ingatPilihan();
    }
    setStatus(slug, null); // juga membatalkan pemuatan yang masih berjalan
    if (objectStore.selectedObject?.identity?.kelurahan === slugToName(slug)) {
      clearSelectionVisuals();
      objectStore.clearSelection();
    }
    requestRender();
  };

  /**
   * Relief 3D menyala/mati: kelurahan ber-varian yang sedang tampil ditukar ke /tiles/<slug>_dtm/ (atau kembali).
   * Tileset lama dilepas setelah yang baru memuat tile awal, agar tidak berkedip kosong.
   */
  const aturVarianDtm = async (aktif) => {
    if (pakaiDtm === aktif) return;
    pakaiDtm = aktif;
    for (const slug of VARIAN_DTM) {
      const lama = tilesets.get(slug);
      if (!lama || !isViewerAlive()) continue;
      const v = viewer.value;
      let ts;
      try {
        ts = await Cesium.Cesium3DTileset.fromUrl(urlTileset(slug), { ...TILESET_OPTIONS, maximumScreenSpaceError: currentProfile().tilesetSSE });
      } catch (err) {
        console.warn(`[use3DTiles] Varian ${slug} gagal dimuat:`, err.message);
        continue;
      }
      if (v.isDestroyed() || tilesets.get(slug) !== lama || pakaiDtm !== aktif) { ts.destroy(); continue; }
      v.scene.primitives.add(ts);
      ts.show = mapStore.is3DTilesActive;
      attachTileset(ts, themeStore.theme);
      await new Promise((ok) => { const lepas = ts.initialTilesLoaded.addEventListener(() => { lepas(); ok(); }); setTimeout(ok, 5000); requestRender(); });
      if (v.isDestroyed() || tilesets.get(slug) !== lama) { detachTileset(ts); lepasTileset(ts); continue; }
      detachTileset(lama);
      penyimpanTileFailed.get(slug)?.();
      penyimpanTileFailed.set(slug, ts.tileFailed.addEventListener((e) => console.warn('[use3DTiles] Tile gagal dimuat:', e.url, e.message)));
      lepasTileset(lama);
      tilesets.set(slug, ts);
      if (objectStore.selectedObject?.identity?.kelurahan === slugToName(slug)) { clearSelectionVisuals(); objectStore.clearSelection(); } // penanda klik ada di ketinggian lama
      requestRender();
    }
  };

  /** Nyalakan banyak kelurahan bertahap (maks. 3 paralel) dengan indikator kemajuan. */
  const nyalakanBanyak = async (slugs) => {
    const antre = slugs.filter((s) => statusKel.value[s] !== 'tampil');
    if (!antre.length || kemajuan.value) return;
    const generation = loadGeneration;
    kemajuan.value = { selesai: 0, total: antre.length };
    const pekerja = async () => {
      while (antre.length && generation === loadGeneration) {
        await nyalakan(antre.shift());
        if (kemajuan.value) kemajuan.value = { ...kemajuan.value, selesai: kemajuan.value.selesai + 1 };
      }
    };
    await Promise.all(Array.from({ length: Math.min(MAKS_PARALEL, antre.length) }, pekerja));
    kemajuan.value = null;
  };

  const nyalakanSemua = () => nyalakanBanyak(kelurahanList.value.map((k) => k.slug));
  const matikanSemua = () => {
    for (const k of kelurahanList.value) if (statusKel.value[k.slug]) matikan(k.slug);
    simpanPilihan([]);
  };
  /** Nyalakan kelurahan yang ada di pilihan terakhir (localStorage). */
  const pulihkanPilihan = () => nyalakanBanyak(pilihanTersimpan().filter((s) => kelurahanList.value.some((k) => k.slug === s)));
  const pilihanTersimpan = () => bacaPilihan();

  // -------------------------------------------------------------------------
  // Picking — hanya LEFT_CLICK (tanpa MOUSE_MOVE/hover), satu handler pada satu waktu.
  // -------------------------------------------------------------------------
  const handleLeftClick = (movement) => {
    if (!isViewerAlive()) return;
    const scene = viewer.value.scene;

    clearSelectionVisuals();

    const picked = scene.pick(movement.position);

    // Klik kotak ikhtisar kelurahan (kamera jauh) -> terbang ke kelurahan tersebut.
    const overviewSlug = overviewSlugOf(picked);
    if (overviewSlug) {
      objectStore.clearSelection();
      bukaKelurahan(overviewSlug);
      return;
    }

    // Fitur layer geoportal (useRemoteLayers) -> atributnya tampil di panel info yang sama.
    const remote = describeRemotePick(picked, remoteLayerStore);
    if (remote) {
      objectStore.selectObject({ ...remote, location: locationOf(getClickPosition(scene, movement.position)) });
      return;
    }

    const hit = resolvePick(picked);
    if (!hit) {
      objectStore.clearSelection();
      return;
    }

    const { content, feature } = hit;
    const { slug, tile } = parseContentUrl(content?.url);
    const kelurahan = slugToName(slug) || 'Tidak diketahui';
    const metadata = feature ? readFeatureProperties(feature) : {};
    const featureId = feature?.featureId;
    const cartesian = getClickPosition(scene, movement.position); // juga dipakai penanda titik
    const location = locationOf(cartesian);

    const baseId = slug ? `${slug}/${tile}` : tile || 'BTG-UNKNOWN';
    const id =
      pickFirst(metadata, ID_KEYS) ?? (featureId !== undefined ? `${baseId}#${featureId}` : baseId);

    // Nama/tinggi final diturunkan di panel dari atribut (tile atau backend); ini nama cadangan.
    objectStore.selectObject({
      identity: {
        id: String(id),
        name: featureId !== undefined ? `Bangunan #${featureId}` : 'Bangunan',
        kelurahan,
        category: 'Bangunan LOD2'
      },
      attributes: metadata,
      location,
      tile: { path: tile, featureId }
    });

    if (feature) {
      // Sorotan amber pada fitur terpilih (jalur property table), lewat penyusun style tileset.
      highlightFeature(feature);
    } else {
      // Tanpa feature table, bangunan tidak bisa di-highlight per objek -> beri penanda titik.
      showSelectionMarker(cartesian);
    }
    requestRender(); // highlight / penanda titik tidak memicu render otomatis
  };

  /** Pasang handler klik. Aman dipanggil ulang: handler lama di-destroy lebih dulu. */
  const setupTilePicking = () => {
    if (!isViewerAlive()) return;
    teardownTilePicking();
    pickHandler = new Cesium.ScreenSpaceEventHandler(viewer.value.scene.canvas);
    pickHandler.setInputAction(handleLeftClick, Cesium.ScreenSpaceEventType.LEFT_CLICK);
  };

  // -------------------------------------------------------------------------
  // Navigasi kamera
  // -------------------------------------------------------------------------
  const flyToSphere = (sphere, { heading = 15, pitch = -35, duration = 2, range = 0 } = {}) => {
    if (!isViewerAlive()) return;
    // range = 0 -> Cesium menghitung jarak otomatis agar seluruh sphere terlihat.
    viewer.value.camera.flyToBoundingSphere(sphere, {
      duration,
      offset: new Cesium.HeadingPitchRange(
        Cesium.Math.toRadians(heading),
        Cesium.Math.toRadians(pitch),
        range
      )
    });
  };

  /** Arahkan kamera agar seluruh kota Bontang (gabungan region 15 kelurahan, tanpa perlu tile termuat) terlihat. */
  const zoomToKota = (options) => {
    const list = kelurahanList.value;
    if (!list.length) return;
    const gabung = list.reduce(
      (g, { region: [w, s2, e, n] }) => [Math.min(g[0], w), Math.min(g[1], s2), Math.max(g[2], e), Math.max(g[3], n)],
      [Infinity, Infinity, -Infinity, -Infinity]
    );
    flyToSphere(Cesium.BoundingSphere.fromRectangle3D(Cesium.Rectangle.fromRadians(...gabung)), options);
  };

  /** Arahkan kamera ke satu kelurahan berdasarkan slug (mis. 'bontang_kuala'). */
  const flyToKelurahan = (slug, options) => {
    const item = kelurahanList.value.find((k) => k.slug === slug);
    if (!item) {
      console.warn('[use3DTiles] Kelurahan tidak dikenal:', slug);
      return;
    }
    const [w, s, e, n, minH, maxH] = item.region;
    const sphere = Cesium.BoundingSphere.fromRectangle3D(
      Cesium.Rectangle.fromRadians(w, s, e, n),
      Cesium.Ellipsoid.WGS84,
      (minH + maxH) / 2
    );
    // Jarak "muat seluruh kelurahan" sering melebihi ambang render bangunan (root tanpa
    // konten), sehingga yang tampil hanya kotak ikhtisar. Batasi agar bangunan ikut dimuat.
    let range = 0;
    if (item.geometricError > 0) {
      const fovy = cameraFovy(viewer.value);
      const fitRange = sphere.radius / Math.sin(fovy / 2);
      range = Math.min(fitRange, buildingsVisibleWithin(item.geometricError, fovy, currentProfile().tilesetSSE) * 0.75);
      if (!Number.isFinite(range) || range <= 0) range = 0; // 0 = jarak otomatis Cesium
    }
    flyToSphere(sphere, { range, ...options });
  };

  const zoomToBontangKuala = (options) => flyToKelurahan('bontang_kuala', options);

  /** Nyalakan kelurahan lalu terbangkan kamera ke sana (tautan ?kelurahan=, pencarian, klik kotak ikhtisar). */
  const bukaKelurahan = (slug, options) => {
    nyalakan(slug);
    flyToKelurahan(slug, options);
  };

  /** Nyalakan kelurahan yang memuat titik (derajat) bila belum menyala; dipakai saat terbang ke bangunan hasil analisis. */
  const nyalakanDiTitik = (lon, lat) => {
    const slug = kelurahanDiTitik(kelurahanList.value, lon, lat);
    if (slug) nyalakan(slug);
    return slug;
  };

  return {
    // state (shallowRef)
    kelurahanList,
    loadError,
    statusKel,
    galatKel,
    kemajuan,
    // siklus hidup
    muatDaftar,
    nyalakan,
    matikan,
    aturVarianDtm,
    nyalakanSemua,
    matikanSemua,
    nyalakanBanyak,
    pulihkanPilihan,
    pilihanTersimpan,
    tilesetPertama: () => [...tilesets.values()].find((t) => !t.isDestroyed()) ?? null,
    bukaKelurahan,
    nyalakanDiTitik,
    unload3DTiles: releaseResources,
    // interaksi
    setupTilePicking,
    teardownTilePicking,
    // navigasi
    zoomToKota,
    flyToKelurahan,
    zoomToBontangKuala
  };
}
