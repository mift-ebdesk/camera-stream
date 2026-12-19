# Relay program Python

Implementasi Python bersama untuk launcher Windows/Linux dan penggunaan langsung.

## Tujuan

Meneruskan stream MPEG-TS/UDP dari satu IP sumber yang diizinkan ke tujuan unicast atau broadcast tanpa decode atau encode ulang. Opsi `--check` menampilkan salinan stream yang masuk melalui `ffplay`.

## Prasyarat

- Python 3.10 atau lebih baru; relay dasar hanya memakai standard library.
- FFmpeg/`ffplay` di PATH bila memakai `--check`.
- Tidak ada paket pip tambahan yang diperlukan.

## Langkah

Windows:

```cmd
py relay\program\python\relay.py --source 192.168.1.101 --dest 192.168.1.103
```

Linux:

```sh
python3 relay/program/python/relay.py --source 192.168.1.101 --dest 192.168.1.103
```

Semua opsi dijelaskan pada [README baris perintah](../command_prompt/README.md). Relay menolak sumber yang tidak cocok dan datagram yang bukan paket MPEG-TS.

## Verifikasi

Uji dasar:

```cmd
py -m unittest discover -s relay\program\python -p "test_*.py"
```

Uji stream loopback dan preview dijelaskan di README baris perintah. Pengujian software lokal tidak membuktikan kemampuan forwarding mesh VDLINK.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Python tidak ditemukan | Gunakan Python 3.10+ melalui `py` di Windows atau `python3` di Linux |
| `ffplay` tidak ditemukan saat `--check` | Pasang FFmpeg atau jalankan tanpa `--check` |
| Relay tidak meneruskan input | Periksa IP sumber, port masuk, dan format MPEG-TS |

## Status pengujian aktual

| Uji | Status |
|---|---|
| Unicast UDP loopback dan filter MPEG-TS | Lihat hasil validasi pada README root |
| Preview `--check` | Belum diuji pada desktop |
| Linux dan mesh VDLINK | Belum diuji |
