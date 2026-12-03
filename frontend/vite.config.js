import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import cesium from 'vite-plugin-cesium';
import path from 'path';
import fs from 'fs';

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

// Lapisan dasar lokal (orthofoto, kontur, tint DTM, terrain): tile XYZ dilayani LANGSUNG dari data-pipeline/processed/ (ratusan MB, tidak
// disalin ke public/ dan tidak ikut build). Tile kosong di dalam cakupan (area tanpa data) dijawab PNG transparan 1x1,
// bukan 404, agar konsol tidak penuh galat. Produksi: alias web server yang sama + fallback ke kosong.png (lihat README data).
const LAPISAN_DASAR = {
  '/lapisan-dasar/ortho/': path.resolve(__dirname, '../data-pipeline/processed/ortho/tiles'),
  '/lapisan-dasar/kontur/': path.resolve(__dirname, '../data-pipeline/processed/kontur/tiles'),
  '/lapisan-dasar/dem/': path.resolve(__dirname, '../data-pipeline/processed/dem/tiles'),
  '/lapisan-dasar/terrain/': path.resolve(__dirname, '../data-pipeline/processed/terrain')
};
const PNG_KOSONG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==', 'base64');
const JENIS = { '.webp': 'image/webp', '.png': 'image/png', '.json': 'application/json', '.terrain': 'application/vnd.quantized-mesh' };
const lapisanDasarLokal = () => ({
  name: 'lapisan-dasar-lokal',
  configureServer(server) {
    server.middlewares.use((req, res, next) => {
      const url = decodeURIComponent((req.url || '').split('?')[0]);
      const awalan = Object.keys(LAPISAN_DASAR).find((a) => url.startsWith(a));
      if (!awalan) return next();
      const akar = LAPISAN_DASAR[awalan];
      const berkas = path.resolve(akar, url.slice(awalan.length));
      if (!berkas.startsWith(akar + path.sep)) { res.statusCode = 400; return res.end(); } // tolak ../
      const ext = path.extname(berkas);
      res.setHeader('Cache-Control', ext === '.json' ? 'no-cache' : 'public, max-age=86400');
      fs.readFile(berkas, (err, isi) => {
        if (err && ext !== '.webp' && ext !== '.png') { res.statusCode = 404; return res.end(); } // json/terrain: 404, imagery: PNG kosong
        if (ext === '.terrain') res.setHeader('Content-Encoding', 'gzip'); // ctb-tile -C menulis tile ter-gzip
        res.setHeader('Content-Type', err ? 'image/png' : JENIS[ext] || 'application/octet-stream');
        res.end(err ? PNG_KOSONG : isi);
      });
    });
  }
});

export default defineConfig({
  plugins: [
    vue(),
    cesium(),
    cesiumMalas(),
    lapisanDasarLokal()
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
