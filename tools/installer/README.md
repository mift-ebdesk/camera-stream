# Installer dependensi

## Tujuan

Memeriksa dan memasang dependensi yang dibutuhkan proyek VDLINK-stream di satu laptop, tanpa menyentuh setelan jaringan, firewall, atau modul.

## Prasyarat

- Windows 10/11 dengan PowerShell 5.1, atau Linux/Jetson untuk skrip `.sh`.
- `winget` tersedia di Windows (bawaan Windows 10/11 modern).
- Python 3.10 atau lebih baru. Python tidak dipasang otomatis oleh skrip ini.

Launcher `installer.cmd` berjalan di Command Prompt, PowerShell, Windows Terminal, atau lewat double-click. Di PowerShell sebutkan jalurnya, misalnya `.\tools\installer\installer.cmd`, karena direktori saat ini tidak ada di PATH. Launcher memanggil PowerShell dengan `-ExecutionPolicy Bypass`, jadi kebijakan eksekusi tidak menghalangi.

## Langkah

Windows, cek status saja (tanpa mengubah apa pun):

```
tools\installer\installer.cmd
```

Pasang FFmpeg dan paket pip yang belum sesuai pin:

**tools\installer\installer.cmd -Install**

Lihat rencana tanpa menjalankan:

**tools\installer\installer.cmd -Install -WhatIf**

Linux/Jetson, cek status:

```
./tools/installer/installer.sh
```

Pasang paket sistem dan pip:

**./tools/installer/installer.sh --install**

Skrip `.sh` belum diuji di Linux/Jetson (baru diverifikasi sintaks).

## Verifikasi

- Mode cek memakai range kompatibel (`av>=19.0.2,<20`, `numpy>=2.0`, `opencv-python>=4.9`); mode install memasang versi exact proyek (`av==19.0.2`, `numpy==2.4.6`, `opencv-python==5.0.0.93`).
- `ffmpeg -version` dan `ffplay -version` menampilkan versi.
- `py -c "import av, cv2, numpy; print(av.__version__)"` berhasil.
- Skrip menutup dengan `Status: SEMUA SIAP.` dan kode keluar 0.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `winget` tidak dikenali | Pasang App Installer dari Microsoft Store, atau pasang FFmpeg manual |
| `ffmpeg` tidak dikenali setelah install | Tutup dan buka ulang terminal agar PATH dimuat |
| pip menolak karena izin | Skrip otomatis mencoba `--user`; bila tetap gagal, jalankan terminal biasa tanpa admin |
| Versi paket dianggap `BEDA` | Jalankan `installer.cmd -Install` untuk memasang versi exact proyek; `-Force` memaksa penyamaan walau sudah dalam range |
