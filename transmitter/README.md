# Transmitter

Sisi TX: ambil gambar webcam di laptop TX, encode H.264, kirim MPEG-TS lewat UDP ke laptop RX melalui modul VDLINK.

## Metode

| Metode | Folder | Alat |
|---|---|---|
| Baris perintah | `command_prompt/` | `ffmpeg` lewat skrip pembungkus |
| Program Python | `program/python/` | PyAV dan OpenCV, opsi `--gui` |

Keduanya mengirim format yang sama. RX dari metode mana pun bisa menerimanya.

## Aturan stream

Semua implementasi wajib menghasilkan stream berikut:

| Item | Nilai |
|---|---|
| Codec | H.264, `yuv420p`, tanpa B-frame |
| Pembungkus | MPEG-TS |
| Transport | UDP, `pkt_size=1316` |
| Audio | Tidak ada |
| Keyframe | Tiap 1 detik, GOP = fps |
| Port tujuan | `1234` |

Tanpa ketentuan ini, RX akan lambat menampilkan gambar atau tidak bisa menampilkannya sama sekali.

## Profil

| Profil | Resolusi | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | 30 |
| `hq` | 1920x1080 | 30 | 8 Mbps | 30 |
| `lr` | 640x360 | 30 | 1 Mbps | 30 |

`--bitrate` mengalahkan nilai profil. `--gop` mengalahkan GOP bawaan. Bila Channel Bandwidth modul 5 MHz, hindari `hq`.

## Parameter utama

| Parameter | Default | Arti |
|---|---|---|
| `--camera` | `0` | Indeks kamera atau nama perangkat DSHOW |
| `--profile` | `lowlatency` | Pilihan `lowlatency`, `hq`, `lr` |
| `--dest` | wajib kecuali `--broadcast` | Satu atau beberapa `IP[:PORT]`, atau `127.0.0.1` untuk loopback |
| `--broadcast` | - | Siarkan satu stream ke subnet; tidak boleh digabung dengan `--dest` |
| `--broadcast-address` | otomatis di PowerShell | Alamat siaran, misalnya `192.168.1.255` |
| `--port` | `1234` | Port UDP tujuan |
| `--bitrate` | `0` | Bitrate kbps; `0` berarti ikut profil |
| `--gop` | `0` | Panjang GOP; `0` berarti ikut fps |
| `--list` | - | Daftar kamera, lalu keluar |
| `--dry-run` | - | Cetak perintah tanpa menjalankan |

PowerShell memakai satu tanda hubung (`-camera`). Launcher `.cmd` menerima dua tanda hubung (`--camera`) dan meneruskannya.

## Mulai cepat

```
transmitter\command_prompt\tx.cmd --dest 192.168.1.102 --camera 0
```

Loopback di satu laptop:

```
transmitter\command_prompt\tx.cmd --dest 127.0.0.1 --camera 0
```

Kirim ke beberapa RX sekaligus:

```
transmitter\command_prompt\tx.cmd --dest 192.168.1.102,192.168.1.103
```

Siarkan ke subnet:

```
transmitter\command_prompt\tx.cmd --broadcast --broadcast-address 192.168.1.255
```

Untuk uji tanpa menyalakan kamera sungguhan, lihat `--dry-run` di `command_prompt/README.md`. Pada multi-tujuan, bitrate dihitung per stream; jaga total di bawah 24 Mbps.

## Verifikasi

| Uji | Cara | Lulus bila |
|---|---|---|
| Kamera terdeteksi | `--list` | Nama webcam muncul |
| Perintah benar | `--dry-run` | Ada `libx264`, `pkt_size=1316`, IP tujuan benar |
| Loopback | TX `--dest 127.0.0.1`, RX `--bind 127.0.0.1` | Video tampil di RX kurang dari 3 detik |
| Throughput | `tools\udp-test.cmd --mode send` | RX melaporkan loss di bawah 1 persen di loopback |

## Status pengujian aktual

| Bagian | Status |
|---|---|
| Skrip TX baris perintah Windows | Dibuat; dry-run tunggal, multi-tujuan, dan siaran lulus |
| Enumerasi kamera DSHOW | Terdeteksi `USB2.0 HD UVC WebCam` dan webcam eksternal |
| Multi-tujuan PS | Lulus loopback dengan dua penerima UDP; `tee` bekerja untuk kedua tujuan |
| Loopback TX PS ke RX PS | Diuji; RX headless mencapai fps sekitar 29 |
| TX Python | Dibuat; dry-run/list lulus, multi-tujuan (relay lokal), siaran, dan profil `lr`/`hq` dengan kamera bawaan diuji |

## Dokumen terkait

- `../README-TX.md`: persiapan laptop dan modul TX.
- `command_prompt/README.md`: parameter dan contoh perintah lengkap.
- `program/README.md`: implementasi Python.
