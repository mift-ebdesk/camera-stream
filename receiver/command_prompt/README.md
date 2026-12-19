# RX baris perintah

Folder ini berisi pembungkus FFmpeg untuk menerima video dari laptop TX.

## File

| File | Platform | Fungsi |
|---|---|---|
| `rx.ps1` | Windows | Logika utama: pilih mode tampil, rekam, atau headless |
| `rx.cmd` | Windows | Launcher; menerima `--parameter`, memakai `-ExecutionPolicy Bypass` |
| `rx.sh` | Linux | Padanan `rx.ps1`, belum diuji |

Jalankan `rx.cmd` di Windows.

## Prasyarat

- FFmpeg terpasang (berisi `ffplay`). Pasang dengan `winget install Gyan.FFmpeg`.
- Port UDP 1234 diizinkan di firewall: `tools\setup-ip.cmd --firewall`.
- TX sudah mengirim: `../../transmitter/command_prompt/tx.cmd`.

## Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal yang didengar; `127.0.0.1` untuk loopback |
| `--port` | `1234` | Port UDP |
| `--record` | - | Simpan ke MP4 tanpa encode ulang |
| `--fullscreen` | - | Jendela video layar penuh |
| `--headless` | - | Tanpa jendela; status di terminal |
| `--probesize` | `32` | Probe awal kecil agar cepat tampil |
| `--analyzeduration` | `0` | Analisis awal nol agar cepat tampil |

Untuk menerima video siaran, biarkan `--bind 0.0.0.0`; bila diarahkan ke `127.0.0.1`, paket broadcast tidak akan diterima.

## Mode

| Kombinasi | Yang terjadi |
|---|---|
| Tanpa opsi | `ffplay` menampilkan video langsung |
| `--record file.mp4` | `ffmpeg` menyalin stream ke file sekaligus meneruskannya ke `127.0.0.1:<port+1>`; `ffplay` menampilkan relay |
| `--headless` | `ffmpeg -f null -` mencetak status fps dan jumlah paket |
| `--headless --record file.mp4` | Hanya menyalin ke file, tanpa jendela |
| `--fullscreen` | Sama dengan mode tampil, jendela penuh |

Rekam memakai stream copy: tidak ada encode ulang, jadi CPU ringan dan kualitas sama dengan yang diterima.

## Contoh

```
rx.cmd
```

Loopback:

```
rx.cmd --bind 127.0.0.1
```

Rekam:

```
rx.cmd --record rekaman.mp4
```

Uji tanpa jendela:

```
rx.cmd --headless
```

## Verifikasi

```
rx.cmd --bind 127.0.0.1 --headless
```

Jalankan TX loopback di terminal lain. Baris status harus menunjukkan fps mendekati 30 dan jumlah paket terus naik. Hentikan TX: status RX berhenti menerima.

Uji rekam selama 10 detik, hentikan dengan Ctrl+C, lalu:

```
ffprobe -v error -show_entries stream=codec_name,width,height -of default=nw=1 rekaman.mp4
```

Hasil harus `h264` dengan resolusi sesuai profil TX.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Tidak ada jendela, tidak ada status | TX belum jalan, `--bind` salah, atau firewall memblok UDP |
| `Address already in use` | Port dipakai proses lain; tutup proses lama atau ganti `--port` |
| Video hitam lama | Pakai bawaan `--probesize 32`; pastikan TX mengirim keyframe tiap detik |
| Tidak bisa menutup jendela | Tekan `q`, atau Ctrl+C di terminal |
| MP4 rusak setelah dipaksa mati | Hentikan dengan Ctrl+C, jangan matikan proses secara paksa |

## Status pengujian aktual

| Uji | Status |
|---|---|
| Loopback headless PS ke PS | Lulus; fps sekitar 29 |
| Rekam MP4 headless | Belum lulus; MP4 memakai fragmented moov, uji akhir terhambat race port/format kamera |
