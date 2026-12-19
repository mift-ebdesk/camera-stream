# RX program

Implementasi Python (Windows dan Jetson) menerima format yang sama dengan metode baris perintah.

## Python

### Prasyarat

- Python 3.10 atau lebih baru.
- Paket dari `python/requirements.txt`: `av`, `numpy`, `opencv-python`.
- Dipasang ke Python sistem, tanpa venv.

```
py -m pip install -r receiver\program\python\requirements.txt
```

Wheel PyAV `cp312-abi3-win_amd64` berjalan di Python 3.14. Di Jetson dengan Python 3.10, pakai `av` versi 17.0.0 ke bawah.

### Menjalankan

```
py receiver\program\python\rx.py
```

Loopback:

```
py receiver\program\python\rx.py --bind 127.0.0.1
```

Rekam sambil menonton:

```
py receiver\program\python\rx.py --record rekaman.mp4
```

### Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal yang didengar; `127.0.0.1` untuk loopback |
| `--port` | `1234` | Port UDP |
| `--record` | - | Simpan MP4 tanpa encode ulang |
| `--fullscreen` | - | Jendela layar penuh |
| `--headless` | - | Tanpa jendela; status di terminal |
| `--probesize` | `32` | Probe awal kecil |
| `--analyzeduration` | `0` | Analisis awal nol |

### Perilaku

- Demux MPEG-TS dari UDP, decode H.264, tampilkan lewat OpenCV.
- Overlay status di jendela: fps dan kbps. Tanpa jendela, status dicetak tiap detik.
- `--record` menyalin paket ke MP4 tanpa encode ulang, berjalan bersamaan dengan tampilan.
- Tombol `q` atau ESC menutup jendela. Ctrl+C berhenti bersih dan menyelesaikan file rekaman.
- `--headless` dan `--record` boleh digabung untuk merekam tanpa jendela.

### Status pengujian aktual

| Implementasi | Status |
|---|---|
| Python RX | Loopback, tampilan/status headless, dan rekam MP4 H.264 diuji |

## Dokumen terkait

- `../README.md`: aturan penerimaan.
- `../command_prompt/README.md`: padanan FFmpeg.
