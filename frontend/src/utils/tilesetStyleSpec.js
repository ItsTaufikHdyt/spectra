// Penyusun SPESIFIKASI gaya tileset (murni, tanpa Cesium) — dipakai composables/tilesetStyle.js.
// Prioritas tampilan: sorotan (per fitur, di tilesetStyle.js) > simulasi > tema.
// Kondisi simulasi menang atas warna tema; tanpa simulasi hanya warna tema.

/**
 * Pengali warna bangunan per tema (Cesium3DTileStyle.color mengalikan warna material).
 * Kedua tema tanpa gaya (material apa adanya, tampak putih): keputusan pemilik 2026-11-29.
 */
export const BUILDING_STYLE_COLOR = Object.freeze({ gelap: null, terang: null });

const isCondition = (c) => Array.isArray(c) && c.length === 2 && typeof c[0] === 'string' && typeof c[1] === 'string';

/**
 * @param {{ theme: 'terang'|'gelap', simulation?: { conditions: [string, string][] } | null }} opts
 * @returns {null | { color: { conditions: [string, string][] } }} null = tanpa gaya (material asli)
 */
export const buildStyleSpec = ({ theme, simulation = null }) => {
  const conditions = simulation?.conditions ?? [];
  if (!conditions.every(isCondition)) {
    throw new Error('Kondisi gaya simulasi harus berupa pasangan [ekspresi, warna] bertipe string');
  }
  const themeColor = BUILDING_STYLE_COLOR[theme] ?? null;
  if (!conditions.length && !themeColor) return null;
  const fallback = themeColor ? `color("${themeColor}")` : 'color("#FFFFFF")';
  return { color: { conditions: [...conditions, ['true', fallback]] } };
};
