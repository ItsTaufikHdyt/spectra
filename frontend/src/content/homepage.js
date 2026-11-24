// Seluruh teks homepage yang MASIH DRAF (menunggu keputusan pemilik proyek) ada di berkas ini. Tanda "DRAF" = belum final.
// Angka TIDAK ditulis di sini: semuanya dari /api/statistik dan /api/terkini. Gambar dari src/assets/homepage (render asli aplikasi).

// --- Placeholder yang HARUS diisi pemilik (ditandai jelas di halaman) ---
export const PLACEHOLDER = {
  logo: 'LOGO', // DRAF: logo instansi/proyek
  instansi: '[Nama Instansi]', // DRAF
  email: '[email]', // DRAF
  kreditFoto: 'Render: spectra' // render dari aplikasi sendiri; ganti bila nanti memakai foto berlisensi
};

export const MERK = { nama: 'spectra', sub: 'Digital Twin Kota Bontang' };
export const GEOPORTAL_URL = 'https://geoportal.bontangkota.go.id';

export const NAV = [
  { label: 'Beranda', href: '#beranda' },
  { label: 'Peta 3D', href: '#modul' },
  { label: 'Data', href: '#data' },
  { label: 'Kelurahan', href: '#kelurahan' },
  { label: 'Sumber', href: '#sumber' }
];

// DRAF
export const HERO = {
  badge: 'Pemerintah Kota Bontang',
  judul: ['Kota Bontang, ', 'bangunan demi bangunan', ', dalam 3D.'],
  lead: 'Kembaran digital Kota Bontang: jelajahi setiap bangunan beserta identitas resminya, padukan dengan data geoportal, dan pantau kondisi lingkungan terkini dalam satu peta.',
  ctaUtama: 'Masuk ke Digital Twin',
  ctaSekunder: 'Buka Geoportal',
  alt: 'Render 3D bangunan di pesisir Bontang Kuala dari sudut miring, dibuat dari model LOD2 aplikasi spectra.'
};

// DRAF
export const MODUL = {
  eyebrow: 'Modul',
  judul: 'Satu kota, tiga cara membacanya.',
  twin: {
    judul: 'Digital Twin 3D',
    isi: 'Seluruh bangunan kota dalam model 3D LOD2. Klik satu bangunan untuk melihat identitas resmi dan atributnya.',
    cek: ['Atribut per bangunan', 'Tampilan 3D dan atas', 'Mode terang dan gelap'],
    tautan: 'Buka Digital Twin →',
    alt: 'Tangkapan layar aplikasi: satu bangunan terpilih dan atributnya tampil di panel kanan.'
  },
  geoportal: {
    judul: 'Lapisan Geoportal',
    isi: 'Tambahkan lapisan WFS/CSW dari Geoportal Kota Bontang ke atas peta 3D, lalu aktifkan atau sembunyikan sesuai kebutuhan.',
    tautan: 'Kelola lapisan →'
  },
  banjir: {
    judul: 'Simulasi Banjir',
    status: 'Direncanakan',
    isi: 'Dampak genangan terhadap bangunan, dibangun bertahap bersama mitra.',
    fase: [
      { kode: 'FASE A', teks: 'Data kejadian historis', berikut: true },
      { kode: 'FASE B', teks: 'Model elevasi (DTM)' },
      { kode: 'FASE C', teks: 'Skenario genangan' },
      { kode: 'FASE D', teks: 'Model 2D bersama mitra' }
    ]
  }
};

// DRAF
export const CERITA = {
  eyebrow: 'Bontang · kota industri pesisir',
  judul: 'Kota yang tumbuh di antara industri, pesisir, dan mangrove.',
  isi: 'Permukiman di atas air, kawasan industri, dan perbukitan berada dalam satu kota yang ringkas. Model 3D membantu membaca semuanya dalam satu ruang yang sama.',
  alt: 'Render 3D kawasan bangunan besar di Bontang Lestari dari sudut miring.'
};

// DRAF
export const PIPELINE = {
  eyebrow: 'Dari data ke kembaran',
  judul: 'Setiap bangunan punya jejak asal-usul.',
  lead: 'Model bangunan diolah dari CityGML, disimpan sebagai sumber kebenaran di basis data spasial, lalu disajikan ke peta sebagai 3D Tiles.',
  langkah: [
    { judul: 'CityGML', ket: 'berkas sumber dari 15 kelurahan' },
    { judul: 'Validasi & ID', ket: 'bangunan terbaca dan diperiksa duplikasinya' },
    { judul: 'PostGIS', ket: 'ID resmi BTG-BLD diterbitkan', sorot: true },
    { judul: '3D Tiles · Web', ket: 'bangunan tampil di peta' }
  ]
};

export const KELURAHAN = {
  eyebrow: 'Wilayah',
  judul: 'Jelajahi 15 kelurahan.', // DRAF; angka "15" mengikuti data pada tampilan
  urutanKecamatan: ['Bontang Utara', 'Bontang Selatan', 'Bontang Barat']
};

// DRAF: pihak penyedia dan lisensi perlu dikonfirmasi pemilik. "—" = belum dicatat.
export const SUMBER = {
  eyebrow: 'Sumber data',
  judul: 'Dari mana datanya berasal.',
  baris: [
    { nama: 'Universitas Gadjah Mada', isi: 'Model 3D bangunan (CityGML)', lisensi: '—', draf: true },
    { nama: 'Geoportal Kota Bontang', isi: 'Lapisan data spasial daerah (WFS/CSW)', lisensi: '—' },
    { nama: 'BMKG', isi: 'Gempa bumi dan prakiraan cuaca', lisensi: 'Sumber: BMKG' },
    { nama: 'NASA FIRMS', isi: 'Titik panas (VIIRS)', lisensi: 'NASA FIRMS' },
    { nama: 'Open-Meteo', isi: 'Prakiraan gelombang laut', lisensi: 'CC BY 4.0' },
    { nama: 'Esri dan OpenStreetMap contributors', isi: 'Peta dasar', lisensi: 'Atribusi tampil di peta' }
  ]
};

// DRAF
export const FOOTER = {
  tautan: [
    { label: 'Geoportal', href: GEOPORTAL_URL },
    { label: 'Tentang', href: '#' }, // DRAF: halaman belum ada
    { label: 'Kebijakan data', href: '#' } // DRAF: halaman belum ada
  ],
  catatan: 'Data bersifat informatif dan bukan dokumen resmi.'
};
