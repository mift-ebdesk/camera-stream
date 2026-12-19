# Engine FFmpeg

Engine FFmpeg menyediakan TX, RX, dan relay untuk stream VDLINK. Ada dua bentuk implementasi:

| Peran | Baris perintah (`cli/`) | Program Python (`py/`) | Dokumentasi |
|---|---|---|---|
| TX | `tx/cli/tx.cmd`, `tx.ps1`, `tx.sh` | `tx/py/tx.py` | [`tx/TX.md`](tx/TX.md) |
| RX | `rx/cli/rx.cmd`, `rx.ps1`, `rx.sh` | `rx/py/rx.py` | [`rx/RX.md`](rx/RX.md) |
| Relay | `relay/cli/rly.cmd`, `rly.ps1`, `rly.sh` | `relay/py/rly.py` | [`relay/RELAY.md`](relay/RELAY.md) |

Kedua bentuk mengirim format yang sama sesuai [`docs/STREAM-CONTRACT.md`](../docs/STREAM-CONTRACT.md), sehingga TX satu bentuk dapat diterima RX bentuk lain.

## Tujuan

Mengelompokkan semua implementasi berbasis FFmpeg/PyAV dalam satu engine, terpisah dari engine GStreamer yang direncanakan.

## Prasyarat

- FFmpeg dan ffplay di PATH untuk `cli/`; winget `Gyan.FFmpeg` adalah cara yang diuji di Windows.
- Python 3.10+ dan paket di [`tools/installer/requirements.txt`](../tools/installer/requirements.txt) untuk `py/`.
- IP dan firewall laptop sudah disiapkan sesuai [`docs/VLINK-TX.md`](../docs/VLINK-TX.md) dan [`docs/VLINK-RX.md`](../docs/VLINK-RX.md).

## Langkah

Contoh cepat dari root repositori:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Python:

```cmd
py ffmpeg\rx\py\rx.py --bind 127.0.0.1 --headless
py ffmpeg\tx\py\tx.py --dest 127.0.0.1
```

Relay:

```cmd
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --dest 192.168.1.103
```

Rekaman RX dengan nama file saja disimpan di `rx/record/` relatif engine ini. Path eksplisit dipakai apa adanya. Lokasi default dapat dialihkan dengan `CAMERA_STREAMER_RECORD_DIR`.

## Verifikasi

- `tx.cmd --list` menampilkan kamera dan `--dry-run` mencetak perintah ffmpeg lengkap.
- Loopback TX ke RX menampilkan fps RX di atas 20.
- Rekaman RX menghasilkan MP4 H.264.
- Relay meneruskan paket MPEG-TS loopback.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Launcher tidak menemukan skrip | Jalankan file dari lokasi aslinya; launcher memakai direktori launcher, bukan cwd |
| `ffmpeg` tidak dikenali | Pasang FFmpeg dan buka ulang terminal |
| Import `av`/`cv2` gagal | Jalankan `tools\installer\installer.cmd -Install` |
