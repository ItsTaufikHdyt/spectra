// Pemuat Cesium untuk rute /peta saja. Homepage tidak boleh menarik Cesium (JS ±4 MB, tile, worker).
// Produksi: vite-plugin-cesium memperlakukan `import 'cesium'` sebagai global `Cesium` dari /cesium/Cesium.js, jadi skrip itu
// harus ada SEBELUM chunk peta dievaluasi (dipanggil dari router). Dev: `import 'cesium'` ditangani Vite; hanya CSS yang dimuat.
const BASE = '/cesium/';
let janji = null;

const muatCss = () => {
  if (document.querySelector('link[data-cesium-widgets]')) return;
  const l = document.createElement('link');
  l.rel = 'stylesheet';
  l.href = `${BASE}Widgets/widgets.css`;
  l.dataset.cesiumWidgets = '';
  document.head.appendChild(l);
};

/** Muat CSS widget Cesium (+ Cesium.js di produksi). Aman dipanggil berulang; gagal memuat -> ditolak agar rute menampilkan galat. */
export function muatCesium() {
  muatCss();
  if (!import.meta.env.PROD || window.Cesium) return Promise.resolve();
  janji ??= new Promise((ok, gagal) => {
    window.CESIUM_BASE_URL = BASE;
    const s = document.createElement('script'); // elemen dibiarkan di DOM: Cesium menurunkan base URL dari src-nya
    s.src = `${BASE}Cesium.js`;
    s.onload = () => ok();
    s.onerror = () => { janji = null; s.remove(); gagal(new Error('Cesium gagal dimuat.')); };
    document.head.appendChild(s);
  });
  return janji;
}
