# TX FFmpeg

Sisi TX mengambil gambar dari webcam, meng-encode H.264, dan mengirim MPEG-TS lewat UDP ke laptop RX atau relay melalui modul VDLINK.

## Tujuan

Menyediakan dua cara mengirim stream yang identik:

| Metode | Lokasi | Alat |
|---|---|---|
| Baris perintah | `cli/tx.cmd`, `cli/tx.ps1`, `cli/tx.sh` | FFmpeg lewat skrip pembungkus |
| Program Python | `py/tx.py` | PyAV dan OpenCV, opsional `--gui` |

Keduanya mengikuti [`docs/STREAM-CONTRACT.md`](../../docs/STREAM-CONTRACT.md). RX dari metode mana pun dapat menerima stream.

## Prasyarat

- Windows memakai PowerShell 5.1 atau lebih baru; FFmpeg ada di PATH (`winget install Gyan.FFmpeg`).
- Untuk Python: Python 3.10+ dan paket dari [`tools/installer/requirements.txt`](../../tools/installer/requirements.txt), dipasang ke Python sistem tanpa venv.
- Webcam tidak dipakai aplikasi lain.
- IP laptop TX dan RX sudah diatur; lihat [`docs/VLINK-TX.md`](../../docs/VLINK-TX.md).

## Langkah

### Baris perintah

Jalankan `tx.cmd` di Windows (jangan `tx.ps1` langsung bila execution policy Restricted).

```cmd
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102 --camera 0
```

Loopback:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Beberapa RX:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102,192.168.1.103
```

Siaran subnet:

```cmd
ffmpeg\tx\cli\tx.cmd --broadcast --broadcast-address 192.168.1.255
ffmpeg\tx\cli\tx.cmd --broadcast
```

Daftar kamera dan rencana tanpa membuka kamera:

```cmd
ffmpeg\tx\cli\tx.cmd --list
ffmpeg\tx\cli\tx.cmd --dry-run --dest 192.168.1.102
```

Linux (belum diuji):

```sh
./ffmpeg/tx/cli/tx.sh --dest 192.168.1.102
./ffmpeg/tx/cli/tx.sh --device /dev/video0 --dest 192.168.1.102
```

### Python

```cmd
py ffmpeg\tx\py\tx.py --dest 192.168.1.102 --camera 0
py ffmpeg\tx\py\tx.py --dest 192.168.1.102 --camera 0 --gui
py ffmpeg\tx\py\tx.py --dest 192.168.1.102,192.168.1.103
py ffmpeg\tx\py\tx.py --broadcast --broadcast-address 192.168.1.255
py ffmpeg\tx\py\tx.py --list
py ffmpeg\tx\py\tx.py --dry-run --dest 192.168.1.102
```

### Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--list` | - | Daftar kamera DSHOW (V4L2 di `tx.sh`), lalu keluar |
| `--camera` | `0` | Indeks kamera atau nama perangkat; `tx.sh` memakai `--device` |
| `--device` | `/dev/video0` | Perangkat V4L2 untuk `tx.sh` |
| `--profile` | `lowlatency` | `lowlatency` (720p30 3 Mbps), `hq` (1080p30 8 Mbps), `lr` (360p30 1 Mbps) |
| `--dest` | wajib kecuali `--broadcast` | Satu atau beberapa `IP[:PORT]`; ulangi atau pisahkan koma |
| `--broadcast` | - | Siaran ke alamat broadcast subnet; tidak boleh digabung dengan `--dest` |
| `--broadcast-address` | otomatis di PowerShell; `255.255.255.255` di sh/py | Alamat siaran, misalnya `192.168.1.255` |
| `--adapter` | `Ethernet` | Adapter untuk menghitung alamat siaran otomatis di PowerShell |
| `--port` | `1234` | Port UDP tujuan |
| `--bitrate` | `0` | Bitrate kbps; `0` mengikuti profil |
| `--gop` | `0` | Panjang GOP; `0` mengikuti fps |
| `--gui` | - | Khusus Python: pratinjau OpenCV, tombol `q` berhenti |
| `--dry-run` | - | Cetak rencana/perintah tanpa membuka kamera atau mengirim |

PowerShell memakai satu tanda hubung (`-camera`); launcher `.cmd` meneruskan `--camera` menjadi `-camera`.

### Perilaku

- Tanpa `--dest` dan tanpa `--broadcast`, program berhenti dengan kode keluar bukan nol.
- `--dest` dan `--broadcast` tidak boleh digabung.
- Satu tujuan unicast memakai muxer `mpegts` ke `udp://DEST:PORT?pkt_size=1316`.
- Beberapa tujuan memakai `-f tee` (PS/sh) atau relay UDP lokal (Python): satu encode, stream sama ke semua tujuan.
- Siaran memakai URL UDP dengan `broadcast=1`.
- `--bitrate` berlaku per stream; total unicast = bitrate x jumlah tujuan; peringatan bila melebihi 24 Mbps.
- Stream memakai `libx264`, `yuv420p`, tanpa audio, tanpa B-frame, GOP satu detik, `-map 0:v:0`.
- `tx.sh` memakai V4L2 dan belum diuji di Linux/Jetson.

## Verifikasi

Baris perintah:

```cmd
ffmpeg\tx\cli\tx.cmd --dry-run --dest 192.168.1.102
```

Keluaran harus memuat `libx264`, `-pix_fmt yuv420p`, `-g 30`, `-bf 0`, `-map 0:v:0`, dan `udp://192.168.1.102:1234?pkt_size=1316`.

Loopback: jalankan RX `--bind 127.0.0.1 --headless`, lalu TX `--dest 127.0.0.1` selama 10 detik; log RX harus menunjukkan fps di atas 0.

Python:

```cmd
py ffmpeg\tx\py\tx.py --dry-run --dest 192.168.1.102
py ffmpeg\tx\py\tx.py --list
```

Dengan kamera, jalankan TX Python ke RX headless; status RX menunjukkan fps dan paket bertambah. Uji singkat `--gui` untuk memastikan jendela tampil dan `q` menutup bersih.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `ffmpeg tidak dikenali` | Pasang FFmpeg, buka ulang terminal |
| `Device ... not found` | Jalankan `--list`, gunakan nama perangkat persis |
| Skrip diblokir execution policy | Jalankan `tx.cmd`, bukan `tx.ps1` |
| Kamera sibuk | Tutup OBS, browser, atau aplikasi kamera lain |
| Video patah-patah | Turunkan profil ke `lr` atau cek throughput dengan `udp-test` |
| Total bitrate melewati 24 Mbps | Kurangi jumlah tujuan, bitrate, atau profil |
| Import `av` gagal | Jalankan `tools\installer\installer.cmd -Install` |

## Catatan Jetson

FFmpeg bawaan Jetson umumnya tidak memiliki encoder hardware. Contoh GStreamer untuk TX Jetson (belum diuji) disimpan di [`gstreamer/README.md`](../../gstreamer/README.md).

## Status pengujian aktual

| Uji | Status |
|---|---|
| `tx.cmd --list` | Lulus sebelum restrukturisasi; kamera bawaan dan webcam eksternal terdeteksi |
| `tx.cmd --dry-run --dest 192.168.1.102` | Lulus; perintah memuat libx264, GOP 30, yuv420p, bf 0, `-map 0:v:0`, pkt_size 1316 |
| Dry-run multi `--dest` dan `--broadcast` | Lulus; `tee` dan `broadcast=1` muncul |
| Multi-tujuan unicast nyata | Lulus loopback dengan dua penerima UDP |
| Loopback TX PS ke RX PS | Lulus headless sekitar 29 fps |
| TX Python | Dry-run/list, loopback, multi-tujuan lewat relay lokal, siaran, dan profil `lr`/`hq` diuji |
| `tx.sh` Linux | Dry-run multi/siaran lulus lewat Git Bash; pengiriman V4L2 nyata belum diuji |
