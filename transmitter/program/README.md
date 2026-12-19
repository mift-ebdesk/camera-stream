# TX program

Implementasi Python (dipakai di Windows dan Jetson) mengirim format yang sama seperti metode baris perintah.

## Python

### Prasyarat

- Python 3.10 atau lebih baru.
- Paket dari `python/requirements.txt`: `av`, `numpy`, `opencv-python`.
- Dipasang ke Python sistem, tanpa venv.

```
py -m pip install -r transmitter\program\python\requirements.txt
```

Wheel PyAV `cp312-abi3-win_amd64` berjalan di Python 3.14. Bila pip menolak karena izin, tambahkan `--user`. Di Jetson dengan Python 3.10, pakai `av` versi 17.0.0 ke bawah.

### Menjalankan

```
py transmitter\program\python\tx.py --dest 192.168.1.102 --camera 0
```

Dengan pratinjau lokal:

```
py transmitter\program\python\tx.py --dest 192.168.1.102 --camera 0 --gui
```

Ke beberapa RX atau siaran:

```
py transmitter\program\python\tx.py --dest 192.168.1.102,192.168.1.103 --camera 0
py transmitter\program\python\tx.py --broadcast --broadcast-address 192.168.1.255 --camera 0
```

Daftar kamera:

```
py transmitter\program\python\tx.py --list
```

### Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--list` | - | Daftar kamera, lalu keluar |
| `--camera` | `0` | Indeks dari `--list` atau nama perangkat |
| `--profile` | `lowlatency` | `lowlatency`, `hq`, `lr` |
| `--dest` | wajib kecuali `--broadcast` | Satu atau beberapa `IP[:PORT]`; ulangi opsi atau pisahkan koma |
| `--broadcast` | - | Siarkan satu stream; tidak boleh digabung dengan `--dest` |
| `--broadcast-address` | `255.255.255.255` | Alamat siaran; disarankan alamat subnet, misalnya `192.168.1.255` |
| `--port` | `1234` | Port UDP tujuan |
| `--bitrate` | `0` | Bitrate kbps; `0` berarti ikut profil |
| `--gop` | `0` | GOP; `0` berarti ikut fps |
| `--gui` | - | Tampilkan pratinjau frame yang dikirim |
| `--dry-run` | - | Cetak pengaturan tanpa membuka kamera |

### Perilaku

- Ambil frame webcam, encode sekali dengan libx264 sesuai profil, mux MPEG-TS, kirim UDP `pkt_size=1316`.
- Beberapa tujuan unicast memakai satu relay UDP lokal: encoder menulis ke `127.0.0.1`, lalu relay menyalin paket ke setiap tujuan. Ini menjaga satu encode dan satu kamera.
- `--broadcast` mengirim langsung ke alamat siaran dengan `broadcast=1`; tidak ada penggandaan paket.
- Tanpa `--gui`, status dicetak tiap detik: fps aktual, kbps, jumlah frame. Ctrl+C berhenti bersih.
- Dengan `--gui`, pratinjau OpenCV tampil sambil mengirim; tombol `q` berhenti.
- Tanpa `--dest` dan tanpa `--broadcast`, program berhenti dengan pesan error dan kode keluar bukan nol.
- `--bitrate` berlaku per stream. Total unicast adalah bitrate dikali jumlah tujuan; jaga di bawah 24 Mbps.
- `--list` memakai FFmpeg `-list_devices`; bila FFmpeg CLI tidak ada, tampilkan pesan agar memakai nama perangkat.

### Status pengujian aktual

| Implementasi | Status |
|---|---|
| Python TX | Dry-run dan daftar kamera lulus; kamera bawaan mengirim dengan profil `lowlatency`, `lr`, dan `hq`; multi-tujuan lewat relay dan siaran diuji |

## Dokumen terkait

- `../README.md`: aturan stream dan profil.
- `../command_prompt/README.md`: padanan FFmpeg.
