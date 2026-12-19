# VDLINK-stream

Modul streaming video webcam satu arah lewat pasangan modul VDLINK COFDM 30 km (VSK030). Repositori ini dirancang sebagai modul mandiri yang dapat dipasang di proyek lain sebagai GitHub submodule.

## Tujuan

- Mengirim video webcam dari laptop TX ke laptop RX melalui tautan Ethernet transparan modul VDLINK.
- Menyediakan dua engine implementasi: `ffmpeg/` (FFmpeg CLI dan Python/PyAV) dan `gstreamer/` (disiapkan untuk pengembangan berikutnya).
- Menyediakan alat bantu di `tools/` untuk instalasi dependensi, pengaturan IP/firewall, uji UDP, dan speedtest tautan.

## Perangkat

| Perangkat | Peran |
|---|---|
| VDLINK COFDM 30 km (VSK030) Air Unit dan Ground Unit | Tautan radio Layer 2 transparan, maksimum 24 Mbps per node |
| Laptop TX Windows | Webcam, encode H.264, kirim MPEG-TS/UDP |
| Laptop RX Windows | Terima MPEG-TS/UDP, decode, tampilkan, rekam |
| Jetson/Linux (opsional) | Pengganti laptop TX/RX; skrip tersedia, belum diuji |

Datasheet: [`docs/vdlink-cofdm-pro-datasheet.pdf`](docs/vdlink-cofdm-pro-datasheet.pdf).

## Struktur repositori

```text
camera-streamer/
├── README.md
├── docs/
│   ├── STREAM-CONTRACT.md        # kontrak stream: profil, format, port
│   ├── VLINK-TX.md               # persiapan laptop dan modul TX
│   ├── VLINK-RX.md               # persiapan laptop dan modul RX
│   └── vdlink-cofdm-pro-datasheet.pdf
├── ffmpeg/
│   ├── README.md
│   ├── tx/{cli/, py/, TX.md}
│   ├── rx/{cli/, py/, RX.md, record/}
│   └── relay/{cli/, py/, RELAY.md}
├── gstreamer/
│   ├── README.md
│   ├── tx/
│   ├── rx/
│   └── relay/
└── tools/
    ├── installer/
    ├── speedtest/
    ├── setup/
    ├── firewall/
    └── udp-test/
```

`AGENTS.md` di `ffmpeg/`, `gstreamer/`, dan `tools/` bersifat lokal untuk agen dan diabaikan git. Pengetahuan proyek yang dibagikan ada di `README.md` dan `docs/`.

## Titik masuk

| Kebutuhan | Engine FFmpeg | Engine GStreamer |
|---|---|---|
| Kirim webcam (Windows/Linux) | `ffmpeg/tx/cli/tx.cmd`, `tx.sh` | Belum ada |
| Kirim webcam (Python) | `ffmpeg/tx/py/tx.py` | Belum ada |
| Terima, tampil, rekam | `ffmpeg/rx/cli/rx.cmd`, `rx.sh` | Belum ada |
| Terima, tampil, rekam (Python) | `ffmpeg/rx/py/rx.py` | Belum ada |
| Relay UDP | `ffmpeg/relay/cli/rly.cmd`, `rly.sh`, `ffmpeg/relay/py/rly.py` | Belum ada |
| Dependensi Python | `tools/installer/requirements.txt` | — |
| Installer | `tools/installer/installer.cmd`, `installer.sh` | — |
| Setup IP dan firewall | `tools/setup/setup-ip.cmd`, `setup-ip.sh` | — |
| Uji UDP | `tools/udp-test/udp-test.cmd`, `udp-test.py`, `udp-test.sh` | — |
| Speedtest tautan | `tools/speedtest/cli-launcher/tx.cmd`, `rx.cmd`, `tx.sh`, `rx.sh` | — |

Semua launcher menentukan lokasi skrip relatif terhadap dirinya sendiri, sehingga dapat dipanggil dari direktori kerja mana pun. Rekaman default berada di `ffmpeg/rx/record/` dan hasil speedtest di `tools/speedtest/result/`; keduanya dapat dialihkan dengan `CAMERA_STREAMER_RECORD_DIR` dan `CAMERA_STREAMER_RESULT_DIR` (path relatif dihitung dari root modul).

## Profil stream

| Profil | Resolusi | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | 30 |
| `hq` | 1920x1080 | 30 | 8 Mbps | 30 |
| `lr` | 640x360 | 30 | 1 Mbps | 30 |

Kontrak lengkap ada di [`docs/STREAM-CONTRACT.md`](docs/STREAM-CONTRACT.md). Ringkasnya: H.264 `yuv420p`, tanpa audio, tanpa B-frame, MPEG-TS lewat UDP, `pkt_size=1316`, port bawaan `1234`, keyframe tiap 1 detik.

## Mulai cepat

Persiapan perangkat dan modul:

1. [`docs/VLINK-TX.md`](docs/VLINK-TX.md)
2. [`docs/VLINK-RX.md`](docs/VLINK-RX.md)

Contoh loopback di satu laptop:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Loopback Python:

```cmd
py ffmpeg\rx\py\rx.py --bind 127.0.0.1 --headless
py ffmpeg\tx\py\tx.py --dest 127.0.0.1
```

Rekam di RX:

```cmd
ffmpeg\rx\cli\rx.cmd --record rekaman.mp4
```

Nama file saja (tanpa folder) disimpan ke `ffmpeg/rx/record/` relatif root modul. Path yang memuat folder, path absolut, atau awalan `~` dipakai apa adanya. Direktori rekaman dapat dialihkan dengan `CAMERA_STREAMER_RECORD_DIR`.

## Instalasi dependensi

Satu berkas dependensi untuk engine FFmpeg ada di `tools/installer/requirements.txt`. Isinya range paket yang kompatibel; versi exact yang sudah diuji dicatat sebagai komentar di berkas itu.

```cmd
tools\installer\installer.cmd
tools\installer\installer.cmd -Install
```

Linux/Jetson (belum diuji):

```sh
./tools/installer/installer.sh
./tools/installer/installer.sh --install
```

## Pemakaian sebagai submodule

```sh
git submodule add <url-repo> vendor/camera-streamer
git -C vendor/camera-streamer checkout v1.0.0
```

Panggil entrypoint dengan path relatif dari root proyek, misalnya `vendor/camera-streamer/ffmpeg/tx/cli/tx.cmd`. Semua launcher aman dipanggil dari direktori kerja proyek induk. Output rekaman dan hasil speedtest tetap berada di dalam folder modul dan diabaikan git, kecuali diarahkan lewat `CAMERA_STREAMER_RECORD_DIR` atau `CAMERA_STREAMER_RESULT_DIR`.

## Uji cepat tautan

```cmd
tools\udp-test\udp-test.cmd --mode recv --bind 0.0.0.0 --seconds 10
tools\udp-test\udp-test.cmd --mode send --peer 192.168.1.102 --mbps 8 --seconds 5
```

Speedtest:

```cmd
tools\speedtest\cli-launcher\rx.cmd --port 1234
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 1234
```

## Status pengujian

| Bagian | Status |
|---|---|
| Struktur engine-first dan dokumentasi | Dimigrasikan; tautan dan launcher diperbarui |
| `ffmpeg/` TX/RX baris perintah Windows | Diuji sebelum restrukturisasi; dry-run, loopback, rekam, multi-tujuan, dan siaran lulus |
| `ffmpeg/` TX/RX Python Windows | Diuji sebelum restrukturisasi; loopback dan rekam lulus |
| `ffmpeg/relay/` | Unicast, broadcast loopback, dan siklus preview lulus; mesh VDLINK belum diuji |
| `tools/speedtest/` | Loopback, multi-peer, siaran, dan validasi argumen lulus; launcher `.sh` belum diuji |
| `tools/installer/` | Dibuat ulang untuk membaca `requirements.txt`; skrip `.sh` belum diuji di Linux/Jetson |
| `tools/setup/` | `-WhatIf` lulus; perubahan nyata hanya dilakukan pengguna |
| `tools/udp-test/` | Loopback lulus; varian `.sh` baru belum diuji |
| `gstreamer/` | Placeholder; belum ada implementasi |
| Linux/Jetson | Skrip padanan tersedia; belum diuji perangkat nyata |

## Keselamatan RF

- Pasang antena sebelum menyalakan daya modul.
- Jangan menumpuk antena saat modul menyala.
- Untuk uji meja, turunkan TX power ke minimum dan beri jarak antara antena TX dan RX.
- Suhu chip di atas 94 °C membuat modul restart otomatis.
- Band 1350 sampai 1450 MHz bukan band bebas; pastikan izin pemakaian di lokasi Anda.

## Referensi

- [Halaman produk VDLINK COFDM 30km di Foxtech](https://www.foxtechuav.com/vdlink-cofdm-30km-long-range-video-data-transmission-system-anti-jamming.html)
- [`docs/vdlink-cofdm-pro-datasheet.pdf`](docs/vdlink-cofdm-pro-datasheet.pdf)
