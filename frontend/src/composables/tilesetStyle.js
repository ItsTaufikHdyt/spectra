import * as Cesium from 'cesium';
import { requestRender, viewer } from './useCesium';
import { HIGHLIGHT_HEX } from '@/utils/mapColors';
import { BUILDING_STYLE_COLOR, buildStyleSpec } from '@/utils/tilesetStyleSpec';
import { warnaAnalisis } from '@/utils/analisis';

/**
 * PENYUSUN STYLE TILESET — satu-satunya tempat yang mengatur gaya warna tileset bangunan.
 * Fitur lain (picking, tema, simulasi) TIDAK boleh menyentuh `tileset.style` atau `feature.color`;
 * mereka memanggil API di bawah. Prioritas tampilan: sorotan > analisis > simulasi > tema.
 *  - analisis  : lookup Map {id -> warna} lewat evaluator kustom; TANPA ekspresi berisi daftar ID
 *  - tema      : warna bangunan per tema (utils/tilesetStyleSpec.js)
 *  - simulasi  : slot untuk hasil simulasi per bangunan (ADR-006); kondisi gaya Cesium berbasis properti `id`
 *  - sorotan   : satu fitur terpilih, `feature.color` per fitur (murah; tanpa menyusun ulang gaya seluruh tileset)
 * Objek Cesium disimpan di variabel biasa (BUKAN ref/reactive).
 */
const tilesets = new Set(); // satu tileset per kelurahan yang dinyalakan
let theme = 'gelap';
let simulation = null; // { conditions: [[ekspresi, warna], ...] } | null
let highlighted = null; // Cesium3DTileFeature | null
let analisis = null; // { peta: Map<id, hex>, sorot: id|null } | null
let removePostRender = null;
const scratch = new Cesium.Color();
const HIGHLIGHT_COLOR = Cesium.Color.fromCssColorString(HIGHLIGHT_HEX).withAlpha(0.85);

const viewerAlive = () => !!viewer.value && !viewer.value.isDestroyed();

const paintHighlight = () => {
  if (!highlighted) return;
  try {
    highlighted.color = HIGHLIGHT_COLOR;
  } catch {
    highlighted = null; // tile sudah di-unload dari cache
  }
};

/** Warna fitur menurut gaya yang berlaku (putih = tanpa perubahan bila tidak ada gaya). */
const styledColor = (feature) => {
  const color = feature?.tileset?.style?.color;
  return color ? color.evaluateColor(feature, scratch) : Cesium.Color.WHITE;
};

/** Gaya baru diterapkan Cesium pada frame berikutnya dan menimpa warna fitur; cat ulang sorotan sesudahnya. */
const repaintHighlightAfterRestyle = () => {
  if (!highlighted || !viewerAlive()) return;
  removePostRender?.();
  removePostRender = viewer.value.scene.postRender.addEventListener(() => {
    removePostRender?.(); // satu kali
    removePostRender = null;
    paintHighlight();
    requestRender();
  });
};

/**
 * Gaya hasil analisis. Cesium memanggil evaluateColor sekali per fitur saat gaya diterapkan (juga pada tile yang baru dimuat),
 * jadi biayanya satu pencarian Map per bangunan, bukan evaluasi ekspresi per frame.
 */
const analisisStyle = ({ peta, sorot }) => {
  const warna = new Map(); // hex -> Cesium.Color
  const cesium = (hex) => warna.get(hex) ?? warna.set(hex, Cesium.Color.fromCssColorString(hex)).get(hex);
  const dasar = BUILDING_STYLE_COLOR[theme] ?? '#FFFFFF';
  const style = new Cesium.Cesium3DTileStyle();
  style.color = {
    evaluateColor: (feature, result) => Cesium.Color.clone(cesium(warnaAnalisis(feature.getProperty('id'), { peta, sorot }) ?? dasar), result)
  };
  return style;
};

const styleBaru = () => {
  const spec = analisis ? null : buildStyleSpec({ theme, simulation });
  return analisis ? analisisStyle(analisis) : spec ? new Cesium.Cesium3DTileStyle(spec) : undefined;
};

const apply = () => {
  const alive = [...tilesets].filter((t) => !t.isDestroyed());
  if (!alive.length) return;
  const style = styleBaru(); // satu gaya dipakai bersama semua tileset
  for (const t of alive) t.style = style;
  repaintHighlightAfterRestyle();
  requestRender();
};

/** Hubungkan tileset kelurahan (dipanggil use3DTiles setelah ditambahkan ke scene); langsung diberi gaya yang berlaku. */
export const attachTileset = (ts, initialTheme = theme) => {
  theme = initialTheme;
  tilesets.add(ts);
  ts.style = styleBaru();
  requestRender();
};

/** Lepas satu tileset (atau semuanya bila tanpa argumen) sebelum di-destroy. Idempoten. */
export const detachTileset = (ts) => {
  if (ts) {
    tilesets.delete(ts);
    if (highlighted?.tileset === ts) highlighted = null;
  } else {
    tilesets.clear();
    highlighted = null;
  }
  if (!highlighted) {
    removePostRender?.();
    removePostRender = null;
  }
};

export const setTheme = (next) => {
  if (next === theme) return;
  theme = next;
  apply();
};

/** Slot simulasi (ADR-006). Argumen: { conditions: [[ekspresi, warna], ...] } atau null untuk menghapus. */
export const setSimulationStyle = (spec) => {
  simulation = spec ?? null;
  apply();
};

/** Hasil analisis: { peta, sorot } atau null. */
export const setAnalisisStyle = (next) => {
  if (!next && !analisis) return;
  analisis = next;
  apply();
};

export const clearHighlight = () => {
  const feature = highlighted;
  highlighted = null;
  if (!feature) return;
  try {
    feature.color = styledColor(feature);
  } catch {
    // Tile sudah di-unload dari cache; tidak ada yang perlu dipulihkan.
  }
  requestRender();
};

export const highlightFeature = (feature) => {
  clearHighlight();
  if (!feature) return;
  highlighted = feature;
  paintHighlight();
  requestRender();
};
