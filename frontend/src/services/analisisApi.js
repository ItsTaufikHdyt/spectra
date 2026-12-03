// Klien /api/analisis/*. Token admin hanya dikirim di header Authorization: tidak pernah di URL, log, atau pesan galat.
const BASE = '/api/analisis';
const MATI = 'Backend spectra tidak dapat dihubungi.';

async function ambil(path, { token, method = 'GET', body } = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      cache: 'no-store', // hasil yang ditarik harus langsung hilang
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined
    });
  } catch {
    throw new Error(MATI);
  }
  const json = (res.headers.get('content-type') ?? '').includes('json');
  if (res.ok) return { res, json };
  const detail = json ? (await res.json().catch(() => null))?.detail : null;
  const err = new Error((Array.isArray(detail) ? detail[0]?.msg : detail) || (res.status >= 500 ? MATI : `Permintaan gagal (HTTP ${res.status}).`));
  err.status = res.status;
  throw err;
}

export async function apiAnalisis(path, opsi) {
  const { res, json } = await ambil(path, opsi);
  if (!json) throw new Error(MATI);
  return res.json();
}

/** Unduh CSV lewat fetch (draf admin butuh header). Respons JSON = hasil sedang diperbarui, bukan CSV. */
export async function unduhCsv(path, nama, token) {
  const { res, json } = await ambil(path, { token });
  if (json) throw new Error('Hasil sedang diperbarui; belum ada data untuk diunduh.');
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), { href: url, download: nama });
  a.click();
  URL.revokeObjectURL(url);
}
