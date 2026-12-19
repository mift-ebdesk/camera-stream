# VDLINK-stream

Streaming video satu arah dari webcam di laptop TX ke laptop RX melalui pasangan modul VDLINK COFDM 30 km. Tersedia dua cara yang setara: metode baris perintah dan metode program (library).

## Perangkat

| Perangkat | Yang dipakai | Peran |
|---|---|---|
| VDLINK COFDM 30 km (VSK030) | Air Unit di TX, Ground Unit di RX | Tautan radio dua arah yang bekerja seperti kabel LAN nirkabel |
| Laptop TX, Windows | Port LAN, webcam bawaan `USB2.0 HD UVC WebCam`, webcam USB eksternal | Ambil gambar, encode, kirim |
| Laptop RX, Windows 10/11 | Port LAN | Terima, decode, tampilkan, rekam |
| Jetson, opsional | Linux 64-bit ARM | Pengganti laptop TX atau RX; belum diuji |
| Adaptor 24 V 1 A, dua buah | Satu untuk tiap modul | Daya modul, maks 0.6 A / 15 W |

Referensi produk: [VDLINK COFDM 30km Long-Range Video & Data Transmission System](https://www.foxtechuav.com/vdlink-cofdm-30km-long-range-video-data-transmission-system-anti-jamming.html). Spesifikasi lengkap ada di `vdlink-cofdm-pro-datasheet.pdf` di folder ini.

## Modul VDLINK singkatnya

| Item | Nilai |
|---|---|
| Frekuensi | 1350 sampai 1450 MHz, frequency hopping |
| Bandwidth kanal | 5 MHz atau 10 MHz |
| Throughput | Maks 24 Mbps per node, dibagi semua trafik |
| Latensi link | ≤150 ms |
| Port | 1 Ethernet, 2 RS232, 2 TTL, 2 SBUS, 1 RS422 |
| Daya | 24 V, maks 0.6 A |
| Konfigurasi | Web UI di IP modul |

Tiga sifat modul yang menentukan desain proyek ini:

1. **Tidak ada input HDMI atau analog.** Video wajib berbentuk paket IP lewat port Ethernet.
2. **Transparan di Layer 2.** Kedua laptop seperti tersambung ke satu switch. Tidak perlu router, DHCP, atau gateway.
3. **RS232 dan TTL hanya untuk data kecil** seperti telemetri. Kecepatannya sekitar 0.1 Mbps, jauh di bawah kebutuhan video.

## Alur video

```
Webcam --USB--> [Laptop TX: encode] --RJ45--> [Modul TX] ~~~radio~~~ [Modul RX] --RJ45--> [Laptop RX: decode]
```

1. Laptop TX mengambil gambar dari webcam lewat USB.
2. Laptop TX meng-encode gambar menjadi H.264. Ini wajib: gambar mentah 720p30 sekitar 330 Mbps, sedangkan link maksimal 24 Mbps.
3. Hasil encode dikirim sebagai MPEG-TS lewat UDP ke IP laptop RX.
4. Modul meneruskan paket apa adanya. Modul tidak mengolah video.
5. Laptop RX menerima paket, men-decode H.264, lalu menampilkannya.

Satu TX dapat mengirim ke beberapa RX sekaligus: sebagai salinan unicast ke daftar alamat, atau sebagai satu stream siaran subnet. Siaran memakai satu kali bandwidth; multi-unicast memakai bandwidth sebesar bitrate dikali jumlah RX. Keduanya tetap dibatasi 24 Mbps per node.

## Istilah

| Istilah | Arti |
|---|---|
| Encode (kompres) | Memadatkan gambar mentah menjadi format kecil, di sini H.264 |
| Decode | Mengembalikan H.264 menjadi gambar yang bisa ditampilkan |
| H.264 | Format hasil kompresi |
| FFmpeg | Program sekaligus library yang melakukan encode dan decode |
| MPEG-TS over UDP | Cara membungkus H.264 menjadi paket IP dan mengirimnya |
| Profil | Paket pengaturan resolusi, fps, dan bitrate |

## Anggaran bandwidth dan profil

| Profil | Resolusi | FPS | Bitrate | Dipakai saat |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | Penggunaan umum |
| `hq` | 1920x1080 | 30 | 8 Mbps | Jarak dekat atau sinyal kuat |
| `lr` | 640x360 | 30 | 1 Mbps | Link marginal atau jarak maksimum |

Throughput nyata turun saat sinyal lemah karena modulasi menyesuaikan diri. Jaga total bitrate di bawah separuh throughput nyata, dan ukur dulu dengan `tools/udp-test`. Bila Channel Bandwidth modul diatur 5 MHz, hindari profil `hq`.

## Dua metode

| | Baris perintah (`command_prompt/`) | Library (`program/`) |
|---|---|---|
| Alat | `ffmpeg` dan `ffplay` | Python: PyAV + OpenCV |
| Bentuk | Skrip pembungkus satu perintah FFmpeg | Program yang memanggil encode dan decode sendiri |
| Cocok untuk | Uji cepat dan pemakaian harian | Integrasi ke aplikasi, mengolah frame sendiri |
| GUI | Tidak | Python: opsional dengan `--gui` |

Semuanya mengirim format yang sama, jadi TX dan RX boleh berasal dari metode yang berbeda.

## Peta folder

```
VDLINK-stream/
├── README.md
├── README-TX.md
├── README-RX.md
├── AGENTS.md
├── FIREWALL.md
├── vdlink-cofdm-pro-datasheet.pdf
├── tools/
├── transmitter/
│   ├── README.md
│   ├── command_prompt/
│   └── program/
│       ├── README.md
│       └── python/
└── receiver/
    ├── README.md
    ├── command_prompt/
    └── program/
        ├── README.md
        └── python/
```

| Lokasi | Isi |
|---|---|
| `README-TX.md` | Persiapan laptop TX dan konfigurasi modul TX |
| `README-RX.md` | Persiapan laptop RX dan konfigurasi modul RX |
| `tools/` | Set IP statis dan uji throughput link |
| `transmitter/` | Semua untuk sisi TX |
| `receiver/` | Semua untuk sisi RX |
| `AGENTS.md` | Pengetahuan dan tahapan kerja untuk agent AI |
| `FIREWALL.md` | Peta port, cara cek, dan perbaikan firewall ping/UDP |

## Urutan pakai

1. Siapkan laptop TX dan modul TX: `README-TX.md`.
2. Siapkan laptop RX dan modul RX: `README-RX.md`.
3. Uji loopback di laptop TX tanpa modul, lalu uji dengan modul. Caranya ada di `transmitter/README.md`.
4. Kirim video sungguhan: `transmitter/README.md` dan `receiver/README.md`.

## Status pengujian

| Bagian | Status |
|---|---|
| Dokumen dan struktur folder | Selesai |
| `tools/` | Dibuat; keempat launcher `.cmd` diubah untuk jalur skrip absolut/fallback, `setup-ip -WhatIf` lulus, pengirim UDP mencapai sekitar 8 Mbps; default port `udp-test` kini `1234`; `installer/` dibuat, cek dependensi lulus |
| `tools/speedtest/` | Dibuat; default port `1234`, monitor 8 dan 20 Mbps loopback loss 0 persen, speedtest otomatis cap 24 Mbps lulus verdict `hq`, multi-peer aggregate/per-peer dan siaran loopback lulus, auto worst dua peer lulus, validasi argumen dan `--no-reverse` lulus; `FIREWALL.md` ditambahkan |
| `relay/` | Dibuat; dry-run unicast/broadcast, forwarding UDP MPEG-TS sintetis loopback, siaran loopback, dan siklus hidup preview `--check` lulus; tampilan visual, Linux, dan mesh VDLINK belum diuji |
| `command_prompt/` Windows | Dibuat; kamera DSHOW dan `--dry-run` lulus, launcher diuji dari root, multi-tujuan unicast dengan `tee` lulus ke dua penerima, loopback headless mencapai fps sekitar 29 |
| `program/` Python di Windows | Dibuat; dry-run/list dan import PyAV lulus, loopback Py-ke-Py dan rekam MP4 lulus, multi-tujuan lewat relay lokal dan siaran diuji |
| Linux dan Jetson | Skrip padanan ditulis; belum diuji |

Pekerjaan kode dijalankan oleh agent AI mengikuti `AGENTS.md`. Setelah selesai, tabel ini diperbarui.

## Keselamatan RF

- Pasang antena sebelum menyalakan daya modul.
- Jangan menumpuk antena saat modul menyala. Ini bisa merusak chip.
- Untuk uji meja, turunkan TX power ke minimum dan beri jarak beberapa meter antara antena TX dan RX.
- Suhu chip di atas 94 °C membuat modul restart otomatis.
- Band 1350 sampai 1450 MHz bukan band bebas. Pastikan izin pemakaian frekuensi di lokasi Anda.

## Referensi

1. [Halaman produk VDLINK COFDM 30km di Foxtech](https://www.foxtechuav.com/vdlink-cofdm-30km-long-range-video-data-transmission-system-anti-jamming.html)
2. Datasheet: `vdlink-cofdm-pro-datasheet.pdf`

## Data Throughput & Link Performance

| Parameter | Interface / Category | Specification |
|---|---|---:|
| **Maximum Radio Throughput** | Overall (Shared Bandwidth) | **24 Mbps / node** |
| Ethernet Data Throughput | RJ45 (TCP/UDP) | Up to radio link capacity* |
| Serial Data Rate | RS232 / TTL | ~100 Kbps (estimated) |
| Number of Ethernet Ports | RJ45 | 1 |
| Number of Serial Ports | RS232 / TTL | 2 RS232 + 2 TTL |
| Channel Bandwidth | RF Channel | 5 / 10 MHz |
| Operating Frequency | RF Link | 1350–1450 MHz |
| Link Latency | End-to-End Radio Link | ≤150 ms |

**Notes:**
- Maximum radio throughput is shared across Ethernet and Serial traffic.
- Ethernet does not have a separately specified throughput limit; its effective throughput depends on available radio bandwidth.
- Serial data rate is an estimate and requires datasheet verification.
- Actual throughput depends on RF signal quality, modulation, channel bandwidth, and protocol overhead.
- Ethernet and Serial can operate simultaneously but compete for shared radio bandwidth.