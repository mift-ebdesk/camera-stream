# Installer dependensi

## Tujuan

Memeriksa dan memasang dependensi proyek di satu laptop tanpa menyentuh setelan jaringan, firewall, atau modul. Satu berkas dependensi untuk engine FFmpeg ada di folder ini: `requirements.txt`.

## Prasyarat

- Windows 10/11 dengan PowerShell 5.1, atau Linux/Jetson untuk skrip `.sh` (belum diuji).
- `winget` tersedia di Windows untuk memasang FFmpeg.
- Python 3.10 atau lebih baru. Python tidak dipasang otomatis oleh skrip ini.
- Untuk Linux: `apt`, `ffmpeg`, `v4l-utils` (dipasang oleh `--install`).

## Langkah

Windows, cek status saja:

```cmd
tools\installer\installer.cmd
```

Pasang FFmpeg dan paket pip yang belum memenuhi `requirements.txt`:

```cmd
tools\installer\installer.cmd -Install
```

Lihat rencana tanpa menjalankan:

```cmd
tools\installer\installer.cmd -Install -WhatIf
```

Opsi:

| Opsi | Arti |
|---|---|
| `-Install` | Pasang FFmpeg dan jalankan `pip install -r requirements.txt` bila ada paket yang belum sesuai |
| `-Force` | Paksa pasang ulang paket pip walau sudah dalam range |
| `-WhatIf` | Cetak rencana tanpa mengubah sistem; tidak butuh admin |
| `-Help` | Tampilkan bantuan |

Linux/Jetson (belum diuji):

```sh
./tools/installer/installer.sh
./tools/installer/installer.sh --install
./tools/installer/installer.sh --what-if
```

### requirements.txt

`requirements.txt` adalah satu-satunya sumber daftar paket. Isinya range kompatibel dan komentar versi exact yang sudah diuji:

```text
# Tested exact versions (Windows, Python 3.14):
#   av==19.0.2
#   numpy==2.4.6
#   opencv-python==5.0.0.93
av>=19.0.2,<20
numpy>=2.0
opencv-python>=4.9
```

Installer membaca baris paket dan range dari file ini; versi di komentar hanya catatan dan tidak dipaksa. Mode install memasang versi terbaru yang memenuhi range.

## Verifikasi

- Mode cek menampilkan `OK`/`MISSING`/`BEDA` untuk Python, ffmpeg, ffplay, dan setiap paket di `requirements.txt`.
- `ffmpeg -version` dan `ffplay -version` menampilkan versi.
- `py -c "import av, cv2, numpy; print(av.__version__)"` berhasil.
- Skrip menutup dengan `Status: SEMUA SIAP.` dan kode keluar 0 bila semua siap.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `winget` tidak dikenali | Pasang App Installer dari Microsoft Store atau pasang FFmpeg manual |
| `ffmpeg` tidak dikenali setelah install | Tutup dan buka ulang terminal agar PATH dimuat |
| pip menolak karena izin | Skrip mencoba ulang dengan `--user`; jalankan terminal biasa tanpa admin |
| Versi paket dianggap `BEDA` | Jalankan `installer.cmd -Install`; tambahkan `-Force` untuk pasang ulang |
| `requirements.txt tidak ditemukan` | Jalankan installer dari folder `tools/installer` yang utuh |
