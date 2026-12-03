import * as Cesium from 'cesium';
import { onBeforeUnmount, watch } from 'vue';
import { viewer } from './useCesium';
import { setAnalisisStyle } from './tilesetStyle';
import { use3DTiles } from './use3DTiles';
import { useAnalisisStore } from '@/stores/analisisStore';

/** Meneruskan hasil analisis (data biasa di store) ke peta. Gaya hanya disusun ulang saat pilihan berganti. */
export function useAnalisisPeta() {
  const store = useAnalisisStore();
  const { nyalakanDiTitik } = use3DTiles();

  watch(
    [() => store.peta, () => store.sorot],
    ([peta, sorot]) => setAnalisisStyle(peta || sorot ? { peta: peta ?? new Map(), sorot } : null),
    { immediate: true }
  );

  watch(
    () => store.tujuan,
    (t) => {
      const v = viewer.value;
      if (!t || !v || v.isDestroyed()) return;
      nyalakanDiTitik(t.lon, t.lat); // kelurahan bangunan itu belum menyala -> nyalakan lalu sorot
      v.camera.flyToBoundingSphere(new Cesium.BoundingSphere(Cesium.Cartesian3.fromDegrees(t.lon, t.lat), 40), {
        duration: 1.5,
        offset: new Cesium.HeadingPitchRange(0, Cesium.Math.toRadians(-45), 300)
      });
    }
  );

  // Hasil bisa ditarik atau diganti kapan saja, juga saat panel tertutup: periksa saat masuk, berkala, dan saat jendela kembali terlihat.
  // Hanya mengubah state bila status berubah, jadi tidak memicu render saat diam.
  const periksa = () => { if (!document.hidden) store.periksa(); };
  const timer = setInterval(periksa, 30_000);
  document.addEventListener('visibilitychange', periksa);
  periksa();

  onBeforeUnmount(() => {
    clearInterval(timer);
    document.removeEventListener('visibilitychange', periksa);
    setAnalisisStyle(null);
  });
}
