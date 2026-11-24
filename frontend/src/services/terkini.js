// Klien API "Kondisi Terkini" (/api/terkini/*, diteruskan proxy Vite ke backend). Browser tidak memanggil BMKG/FIRMS/Open-Meteo langsung.
import { ambilApi } from '@/services/api';

export const ambilTerkini = (path, opsi) => ambilApi(`/api/terkini/${path}`, opsi);
