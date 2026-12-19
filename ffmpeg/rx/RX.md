# RX FFmpeg

Sisi RX menerima MPEG-TS lewat UDP dari TX atau relay, men-decode H.264, menampilkan, dan opsional merekam tanpa encode ulang.

## Tujuan

Menyediakan dua cara menerima stream:

| Metode | Lokasi | Alat |
|---|---|---|
| Baris perintah | `cli/rx.cmd`, `cli/rx.ps1`, `cli/rx.sh` | `ffplay` dan `ffmpeg` |
| Program Python | `py/rx.py` | PyAV dan OpenCV |

Keduanya mengikuti [`docs/STREAM-CONTRACT.md`](../../docs/STREAM-CONTRACT.md) dan dapat menerima dari TX metode mana pun.

## Prasyarat

- Windows: FFmpeg (termasuk `ffplay`) di PATH, biasanya `winget install Gyan.FFmpeg`.
- Python: Python 3.10+ dan paket dari [`tools/installer/requirements.txt`](../../tools/installer/requirements.txt).
- Firewall RX mengizinkan UDP 1234; cara cepat: `tools\setup\setup-ip.cmd --firewall` (butuh admin).
- TX sudah berjalan atau siap dijalankan.

## Langkah

### Baris perintah

```cmd
ffmpeg\rx\cli\rx.cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1
ffmpeg\rx\cli\rx.cmd --record rekaman.mp4
ffmpeg\rx\cli\rx.cmd --headless
ffmpeg\rx\cli\rx.cmd --record uji.mp4 --headless
ffmpeg\rx\cli\rx.cmd --record .\uji.mp4
ffmpeg\rx\cli\rx.cmd --record out\uji.mp4
ffmpeg\rx\cli\rx.cmd --fullscreen
```

Linux (belum diuji):

```sh
./ffmpeg/rx/cli/rx.sh --bind 0.0.0.0 --port 1234
```

### Python

```cmd
py ffmpeg\rx\py\rx.py
py ffmpeg\rx\py\rx.py --bind 127.0.0.1
py ffmpeg\rx\py\rx.py --record rekaman.mp4
py ffmpeg\rx\py\rx.py --headless
```

### Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal yang didengar; `127.0.0.1` untuk loopback; wajib `0.0.0.0` untuk siaran |
| `--port` | `1234` | Port UDP |
| `--record` | - | Simpan MP4 tanpa encode ulang; nama file saja masuk ke `ffmpeg/rx/record/`, path eksplisit dipakai apa adanya |
| `--fullscreen` | - | Jendela video layar penuh |
| `--headless` | - | Tanpa jendela; status di terminal |
| `--probesize` | `32` | Probe awal kecil agar cepat tampil |
| `--analyzeduration` | `0` | Analisis awal nol agar cepat tampil |

### Mode baris perintah

| Kombinasi | Yang terjadi |
|---|---|
| Tanpa opsi | `ffplay` menampilkan video langsung |
| `--record file.mp4` | `ffmpeg` menyalin ke file sekaligus meneruskan ke `127.0.0.1:<port+1>`; `ffplay` menampilkan relay |
| `--headless` | `ffmpeg -f null -` mencetak status fps dan jumlah paket |
| `--headless --record file.mp4` | Hanya menyalin ke file, tanpa jendela |
| `--fullscreen` | Mode tampil dengan jendela penuh |

### Rekaman

- Rekaman hanya dilakukan di RX dan memakai stream copy.
- Bila `--record` hanya diberi nama file (tanpa folder), file disimpan di `ffmpeg/rx/record/` relatif root modul, bukan direktori kerja.
- Path yang memuat folder, path absolut, atau awalan `~` dianggap eksplisit dan dipakai apa adanya. Contoh: `./uji.mp4`, `out/uji.mp4`, `D:\video\uji.mp4`.
- Direktori default dapat dialihkan dengan `CAMERA_STREAMER_RECORD_DIR`. Path relatif pada variabel itu dihitung dari root modul. Contoh: `set CAMERA_STREAMER_RECORD_DIR=D:\video` di Windows atau `export CAMERA_STREAMER_RECORD_DIR=~/video` di Linux sebelum menjalankan RX.
- Isi `ffmpeg/rx/record/` diabaikan git.

### Perilaku Python

- Demux MPEG-TS dari UDP, decode H.264, tampilkan lewat OpenCV dengan overlay fps dan kbps.
- Tanpa jendela, status dicetak tiap detik.
- `--record` menyalin paket ke MP4 tanpa encode ulang, bersamaan dengan tampilan atau headless.
- Tombol `q` atau ESC menutup jendela; Ctrl+C berhenti bersih dan menutup file rekaman.

## Verifikasi

Loopback headless:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless
ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
```

Status RX harus menunjukkan fps mendekati 30 dan jumlah paket terus naik. Hentikan TX; RX tetap hidup sampai dihentikan manual.

Rekam selama 10 detik lalu hentikan dengan Ctrl+C:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --headless --record uji.mp4
ffprobe -v error -show_entries stream=codec_name,width,height -show_entries format=duration -of default=nw=1 ffmpeg\rx\record\uji.mp4
```

Hasil harus `h264` dengan resolusi sesuai profil TX dan durasi sesuai stream.

Python: jalankan `py ffmpeg\rx\py\rx.py --bind 127.0.0.1 --headless` bersama TX, pastikan fps di atas nol; ulangi dengan `--record uji.mp4` dan periksa file.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Tidak ada jendela/status | Pastikan TX berjalan, `--bind` benar, firewall mengizinkan UDP 1234 |
| `Address already in use` | Port dipakai proses lain; hentikan atau ganti `--port` |
| Video hitam lama | Pakai bawaan `--probesize 32 --analyzeduration 0`; pastikan TX mengirim keyframe tiap detik |
| Tidak bisa menutup jendela | Tekan `q`, ESC, atau Ctrl+C di terminal |
| MP4 rusak setelah dipaksa mati | Hentikan dengan Ctrl+C, jangan kill paksa |
| Siaran tidak diterima | Gunakan `--bind 0.0.0.0` |
| Import `av`/`cv2` gagal | Jalankan `tools\installer\installer.cmd -Install` |

## Status pengujian aktual

| Uji | Status |
|---|---|
| Loopback headless PS ke PS | Lulus; fps sekitar 29 |
| Rekam PS headless | Lulus membuat MP4 H.264; durasi mengikuti stream |
| RX Python | Loopback, status headless, dan rekam MP4 H.264 diuji |
| `rx.sh` Linux | Ditulis; belum diuji |
