# Receiver

Sisi RX: terima MPEG-TS lewat UDP dari laptop TX, decode H.264, tampilkan, dan opsional rekam.

## Metode

| Metode | Folder | Alat |
|---|---|---|
| Baris perintah | `command_prompt/` | `ffplay` dan `ffmpeg` lewat skrip pembungkus |
| Program Python | `program/python/` | PyAV dan OpenCV |

RX menerima format dari TX metode mana pun karena formatnya sama.

## Aturan penerimaan

| Item | Nilai |
|---|---|
| Sumber | `udp://<bind>:<port>` berisi MPEG-TS |
| Port bawaan | `1234` |
| Codec | H.264 |
| Latensi | Buffer kecil: tanpa buffer tambahan, drop frame terlambat |
| Rekam | Hanya di RX, tanpa encode ulang (stream copy) |

## Parameter utama

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal yang didengar; `127.0.0.1` untuk loopback |
| `--port` | `1234` | Port UDP |
| `--record` | - | Simpan video ke file MP4 tanpa encode ulang |
| `--fullscreen` | - | Tampilkan layar penuh |
| `--headless` | - | Tanpa jendela video; hanya status di terminal |
| `--probesize` | `32` | Ukuran probe awal, kecil agar cepat tampil |
| `--analyzeduration` | `0` | Lama analisis awal, nol agar cepat tampil |

PowerShell memakai satu tanda hubung (`-bind`). Launcher `.cmd` menerima dua tanda hubung (`--bind`).

## Mulai cepat

```
receiver\command_prompt\rx.cmd
```

Loopback di satu laptop:

```
receiver\command_prompt\rx.cmd --bind 127.0.0.1
```

Rekam sambil menonton:

```
receiver\command_prompt\rx.cmd --record out.mp4
```

## Verifikasi

| Uji | Cara | Lulus bila |
|---|---|---|
| Loopback | TX `--dest 127.0.0.1`, RX `--bind 127.0.0.1` | Video tampil kurang dari 3 detik |
| Rekam | `--record out.mp4`, jalankan 10 detik | File bisa diputar, `ffprobe` melaporkan h264 |
| Headless | `--headless` | Status fps dan jumlah paket tercetak, tanpa jendela |

## Status pengujian aktual

| Bagian | Status |
|---|---|
| Skrip RX baris perintah Windows | Dibuat; loopback headless mencapai fps sekitar 29 |
| Rekam PS headless | Lulus membuat MP4 H.264; durasi mengikuti stream yang diterima |
| RX Python | Dibuat; loopback, rekam MP4, dan status headless diuji |

## Dokumen terkait

- `../README-RX.md`: persiapan laptop dan modul RX.
- `command_prompt/README.md`: parameter dan contoh perintah lengkap.
- `program/README.md`: implementasi Python.
