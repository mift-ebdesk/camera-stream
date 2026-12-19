# UDP test

## Tujuan

Mengukur throughput UDP satu arah dan packet loss pada laju tetap, tanpa encode video, untuk memeriksa tautan, firewall, dan jalur UDP sebelum menjalankan stream kamera.

## Prasyarat

- Windows: PowerShell 5.1, atau Python 3.10+ untuk `udp-test.py`.
- Linux: Python 3.10+ untuk `udp-test.py` (wrapper `udp-test.sh` belum diuji).
- Port UDP tujuan diizinkan di firewall penerima (bawaan `1234`).

## Langkah

Format header 20 byte little-endian: magic `VDLT`, nomor urut `uint32`, timestamp kirim `uint64` milidetik, panjang payload `uint32`. Sisa paket diisi nol sampai ukuran payload.

Windows PowerShell, penerima:

```cmd
tools\udp-test\udp-test.cmd --mode recv --bind 0.0.0.0 --port 1234 --seconds 10
```

Windows PowerShell, pengirim:

```cmd
tools\udp-test\udp-test.cmd --mode send --peer 192.168.1.102 --port 1234 --mbps 8 --seconds 5
```

Python (Windows `py`, Linux `python3`):

```cmd
py tools\udp-test\udp-test.py --mode recv --bind 0.0.0.0 --seconds 5
py tools\udp-test\udp-test.py --mode send --peer 127.0.0.1 --seconds 3 --mbps 8
```

Linux (belum diuji):

```sh
./tools/udp-test/udp-test.sh --mode send --peer 127.0.0.1 --seconds 3 --mbps 8
```

Parameter:

| Parameter | Default | Arti |
|---|---|---|
| `--mode` | `send` (ps1) / wajib (py) | `send` atau `recv` |
| `--peer` | - | IP tujuan; wajib mode `send` |
| `--bind` | `0.0.0.0` | Alamat lokal penerima |
| `--port` | `1234` | Port UDP |
| `--mbps` | `8` | Laju target Mbps untuk pengirim |
| `--seconds` | `15` | Durasi uji |
| `--payload` | `1316` | Ukuran total paket dalam byte, minimal 20 |

Penerima menghitung byte, paket unik, dan persen loss dari rentang nomor urut: `(maks - min + 1 - unik) / (maks - min + 1)`. Status dicetak tiap detik dan ringkasan di akhir.

## Verifikasi

Jalankan penerima lebih dulu, lalu pengirim. Contoh loopback:

- Penerima `--seconds 5`, pengirim `--seconds 3 --mbps 8`.
- Loss penerima harus di bawah 1 persen.
- Throughput yang terlihat mendekati laju target.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Penerima tidak menerima paket | Periksa `--peer`, `--port`, firewall penerima, dan `--bind` |
| Loss tinggi | Turunkan `--mbps`, tutup aplikasi berat, periksa tautan radio |
| `--peer wajib diisi` | Isi IP penerima pada mode `send` |
| Paket asing tidak dihitung | Hanya paket dengan magic `VDLT` yang diproses |

## Dokumen terkait

- [`../../docs/STREAM-CONTRACT.md`](../../docs/STREAM-CONTRACT.md)
- [`../speedtest/README.md`](../speedtest/README.md)
- [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)
