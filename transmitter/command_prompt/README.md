# TX baris perintah

Folder ini berisi pembungkus perintah FFmpeg untuk mengirim video webcam.

## File

| File | Platform | Fungsi |
|---|---|---|
| `tx.ps1` | Windows | Logika utama: validasi parameter lalu menjalankan `ffmpeg` |
| `tx.cmd` | Windows | Launcher; menerima `--parameter`, mengubahnya jadi `-parameter`, memakai `-ExecutionPolicy Bypass` |
| `tx.sh` | Linux | Padanan `tx.ps1` untuk V4L2, belum diuji |

Jalankan `tx.cmd` di Windows. Jangan memanggil `tx.ps1` langsung kecuali execution policy sudah longgar.

## Prasyarat

- FFmpeg terpasang dan ada di PATH. Pasang dengan `winget install Gyan.FFmpeg`.
- Webcam terpasang dan tidak dipakai aplikasi lain.
- IP laptop TX dan RX sudah diatur: lihat `../../README-TX.md`.

## Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--list` | - | Daftar kamera DSHOW yang tersedia, lalu keluar |
| `--camera` | `0` | Indeks kamera dari `--list`, atau nama perangkat penuh seperti `USB2.0 HD UVC WebCam` |
| `--profile` | `lowlatency` | `lowlatency` (720p30 3 Mbps), `hq` (1080p30 8 Mbps), `lr` (360p30 1 Mbps) |
| `--dest` | wajib kecuali `--broadcast` | Satu atau beberapa `IP[:PORT]`; ulangi opsi atau pisahkan dengan koma. `127.0.0.1` untuk loopback |
| `--broadcast` | - | Kirim satu stream ke alamat siaran subnet; tidak boleh digabung dengan `--dest` |
| `--broadcast-address` | otomatis dari adapter | Alamat siaran, misalnya `192.168.1.255`; dipakai bersama `--broadcast` |
| `--adapter` | `Ethernet` | Adapter untuk menghitung alamat siaran otomatis di PowerShell |
| `--port` | `1234` | Port UDP tujuan |
| `--bitrate` | `0` | Bitrate kbps; `0` berarti ikut profil |
| `--gop` | `0` | Panjang GOP; `0` berarti ikut fps |
| `--dry-run` | - | Cetak perintah ffmpeg tanpa menjalankannya |
| `--device` | `/dev/video0` | Khusus `tx.sh`: perangkat V4L2 |

Indeks kamera dipetakan ke nama perangkat DSHOW dengan membaca keluaran enumerasi kamera FFmpeg, karena FFmpeg DSHOW memerlukan nama, bukan nomor. Bila angka tidak cocok, pakai nama perangkat persis seperti pada `--list`.

## Contoh

Kirim ke RX:

```
tx.cmd --dest 192.168.1.102
```

Pilih webcam eksternal dan profil ringan:

```
tx.cmd --list
tx.cmd --camera "USB Video" --profile lr --dest 192.168.1.102
```

Bitrate khusus 4 Mbps:

```
tx.cmd --dest 192.168.1.102 --bitrate 4000
```

Loopback tanpa modul:

```
tx.cmd --dest 127.0.0.1
```

Kirim satu stream ke dua RX dengan alamat berbeda:

```
tx.cmd --dest 192.168.1.102,192.168.1.103
```

Kirim satu stream siaran ke semua RX di subnet:

```
tx.cmd --broadcast
tx.cmd --broadcast --broadcast-address 192.168.1.255
```

Periksa rencana tanpa membuka kamera:

```
tx.cmd --dry-run --dest 192.168.1.102,192.168.1.103
tx.cmd --dry-run --broadcast --broadcast-address 192.168.1.255
```

## Perilaku yang diharapkan

- Tanpa `--dest` dan tanpa `--broadcast`, skrip berhenti dengan pesan error.
- `--broadcast` dan `--dest` tidak boleh dipakai bersamaan.
- `--dry-run` mencetak satu baris perintah lengkap lalu keluar dengan kode 0.
- Beberapa `--dest` dijalankan sebagai satu encode dan satu muxer `tee`; setiap tujuan menerima stream yang sama. `--broadcast` memakai URL UDP `broadcast=1`.
- `--bitrate` berlaku per stream. Total bitrate adalah bitrate dikali jumlah tujuan unicast; skrip memberi peringatan bila melewati 24 Mbps.
- Stream yang dihasilkan memakai H.264 `yuv420p`, tanpa audio, MPEG-TS, `pkt_size=1316`, GOP satu detik, tanpa B-frame, dan `-map 0:v:0` agar muxer `tee` menerima stream video.
- Ctrl+C menghentikan ffmpeg dengan bersih.
- Status ringkas (fps dan bitrate) terlihat dari log FFmpeg.

## Verifikasi

```
tx.cmd --dry-run --dest 192.168.1.102
```

Periksa keluaran: ada `libx264`, `-g 30`, `pkt_size=1316`, `-map 0:v:0`, dan alamat `udp://192.168.1.102:1234`. Lalu uji loopback bersama `../../receiver/command_prompt/rx.cmd`.

Untuk multi-tujuan, periksa keluaran memuat `-f tee` dan dua spesifikasi `[f=mpegts]udp://...`. Untuk siaran, periksa `broadcast=1` dan alamat siaran yang benar.

## Jetson dengan GStreamer, belum diuji

FFmpeg bawaan Jetson tidak punya encoder hardware. Ganti perintah TX dengan:

```
gst-launch-1.0 v4l2src device=/dev/video0 ! \
  video/x-raw,width=1280,height=720,framerate=30/1 ! \
  nvvidconv ! nvv4l2h264enc bitrate=3000000 insert-sps-pps=true iframeinterval=30 ! \
  h264parse config-interval=1 ! mpegtsmux ! \
  udpsink host=192.168.1.102 port=1234 sync=false
```

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `ffmpeg tidak dikenali` | Pasang FFmpeg, buka ulang terminal |
| `Device ... not found` | Jalankan `--list`, pakai nama yang persis |
| Skrip diblokir execution policy | Jalankan `tx.cmd`, bukan `tx.ps1` |
| Video patah-patah | Turunkan profil ke `lr` atau cek throughput dengan `udp-test` |
| Kamera sibuk | Tutup OBS, browser, atau aplikasi kamera lain |

## Status pengujian aktual

| Uji | Status |
|---|---|
| `tx.cmd --list` | Lulus; kamera bawaan dan webcam eksternal terdeteksi |
| `tx.cmd --dry-run --dest 192.168.1.102` | Lulus dari folder root; perintah memuat libx264, GOP 30, yuv420p, bf 0, `-map 0:v:0`, dan pkt_size 1316 |
| Dry-run multi `--dest` dan `--broadcast` | Lulus; `tee` dan `broadcast=1` muncul |
| Multi-tujuan unicast nyata | Lulus loopback dengan dua penerima UDP; kedua tujuan menerima paket |
| Loopback TX PS ke RX PS | Lulus headless sekitar 29 fps |
| Siaran PS nyata | Belum diuji terpisah; URL siaran sudah diverifikasi lewat dry-run |
| `tx.sh` Linux | Sintaks dan dry-run multi/siaran lulus lewat Git Bash; pengiriman V4L2 nyata belum diuji |
