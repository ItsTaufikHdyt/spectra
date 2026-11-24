import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import cesium from 'vite-plugin-cesium';
import path from 'path';

// vite-plugin-cesium menyisipkan Cesium.js dan widgets.css ke index.html (dimuat di SETIAP halaman).
// Dicabut di sini; rute /peta memuatnya sendiri lewat src/utils/cesiumLoader.js, jadi homepage ringan.
const cesiumMalas = () => ({
  name: 'cesium-malas',
  transformIndexHtml: {
    order: 'post',
    handler: (html) =>
      html
        .replace(/<script[^>]*cesium\/Cesium\.js[^>]*><\/script>\s*/g, '')
        .replace(/<link[^>]*cesium\/Widgets\/widgets\.css[^>]*>\s*/g, '')
  }
});

export default defineConfig({
  plugins: [
    vue(),
    cesium(),
    cesiumMalas()
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src')
    }
  },
  server: {
    port: 3000,
    open: true,
    // Backend FastAPI (backend/). Browser hanya memanggil /api; backend yang mengakses geoportal.
    proxy: {
      '/api': process.env.SPECTRA_API_URL || 'http://127.0.0.1:8100'
    }
  }
});
