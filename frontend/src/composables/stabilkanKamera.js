import * as Cesium from 'cesium';

/**
 * Peta yang diam harus berhenti merender (requestRenderMode). Pada orientasi kamera tertentu tidak, di Cesium 1.146.0:
 * pendengar camera.changed APA PUN (termasuk milik viewer.entities bawaan setiap Viewer) membuat Cesium memanggil getter
 * camera.heading tiap tick. Getter itu mengganti transform lalu mengembalikannya, vektor `up` bergeser ~1,4e-15 (di atas
 * ambang 1e-15 Cesium), kamera dianggap bergerak, dan frame dirender terus.
 *
 * Penangkalnya hanya memakai API publik (tidak menimpa apa pun): pada scene.preUpdate, orientasi yang berbeda sebesar derau
 * pembulatan dikembalikan ke nilai sebelumnya. Ini bergantung pada urutan frame Cesium (getter -> preUpdate -> pemeriksaan
 * gerak kamera). Dijaga uji "diam di pose pemicu" di tests/browser/uji_tata_letak.cjs; periksa ulang saat upgrade Cesium.
 */
const DERAU = 1e-12; // komponen vektor satuan; gerakan sungguhan jauh lebih besar
const VEKTOR = ['direction', 'up', 'right'];

/** Pasang pada viewer; mengembalikan fungsi pelepas. Pendengar ikut hilang saat viewer dihancurkan. */
export const stabilkanKamera = (viewer) => {
  const { camera, scene } = viewer;
  const lalu = Object.fromEntries(VEKTOR.map((k) => [k, Cesium.Cartesian3.clone(camera[k])]));
  return scene.preUpdate.addEventListener(() => {
    const derau = VEKTOR.every((k) => Cesium.Cartesian3.equalsEpsilon(camera[k], lalu[k], 0, DERAU));
    for (const k of VEKTOR) {
      if (derau) Cesium.Cartesian3.clone(lalu[k], camera[k]);
      else Cesium.Cartesian3.clone(camera[k], lalu[k]);
    }
  });
};
