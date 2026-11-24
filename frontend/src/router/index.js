import { createRouter, createWebHistory } from 'vue-router';
import HomeView from '@/views/HomeView.vue';
import { muatCesium } from '@/utils/cesiumLoader';

// "/" = homepage (ringan, tanpa Cesium). "/peta" = viewer; Cesium dan semua modul yang memakainya hanya ada di chunk ini.
export const routes = [
  { path: '/', name: 'beranda', component: HomeView, meta: { judul: 'spectra — Digital Twin Kota Bontang' } },
  {
    path: '/peta',
    name: 'peta',
    component: () => muatCesium().then(() => import('@/views/PetaView.vue')),
    meta: { judul: 'Peta 3D — spectra Kota Bontang' }
  },
  { path: '/:tidakAda(.*)*', redirect: '/' }
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: (to, from, saved) => saved ?? (to.hash ? { el: to.hash, behavior: 'smooth' } : { top: 0 })
});
router.afterEach((to) => { document.title = to.meta.judul ?? document.title; });
export default router;
