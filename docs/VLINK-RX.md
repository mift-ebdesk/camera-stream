# Persiapan perangkat RX

Laptop RX menerima paket video dari modul VDLINK RX (Ground Unit), men-decode-nya, lalu menampilkan dan merekamnya.

**Lingkup:** laptop Windows 10/11 adalah target utama. Jetson disiapkan, tetapi belum diuji.

## 1. Checklist

Hardware:

| Item | Jumlah | Keterangan |
|---|---|---|
| Modul VDLINK Ground Unit (VSK030) | 1 | Unit RX |
| Antena 10 dBi | 2 | Dengan tripod dan feed cable |
| Kabel J30 tail | 1 | Ikut kit |
| Kabel 4-Pin ke RJ45 | 1 | Ikut kit; dari J30 ke port LAN laptop |
| Adaptor 24 V 1 A | 1 | Modul maks 0.6 A / 15 W |
| Laptop dengan port LAN | 1 | Atau adapter USB ke LAN |

Software (Windows):

| Software | Untuk | Cara pasang |
|---|---|---|
| FFmpeg | Metode baris perintah | `winget install Gyan.FFmpeg` |
| Python 3.10+ dengan PyAV, OpenCV, numpy | Metode program, Python | Lihat bagian 5 |

File proyek: salin seluruh folder proyek `camera-streamer` ke laptop RX, misalnya lewat flashdisk. Yang dipakai di RX adalah folder `ffmpeg/`, folder `tools/`, folder `docs/`, dan berkas ini.

## 2. Wiring dan daya

1. Pasang kedua antena ke modul sebelum menyalakan daya.
2. Sambungkan kabel J30 tail ke konektor modul.
3. Sambungkan ujung 4-pin ke kabel 4-Pin ke RJ45, lalu ke port LAN laptop.
4. Sambungkan 24 V dari adaptor ke pin VCC dan GND.

Pin J30 yang dipakai:

| Pin | Fungsi |
|---|---|
| 14 sampai 19 | VCC, 24 V |
| 28 dan 29 | ETH_TX+ dan ETH_TX- |
| 30 dan 31 | ETH_RX+ dan ETH_RX- |
| 32 sampai 37 | GND |

Peringatan:

- Jangan menyalakan modul tanpa antena. Antena yang ditumpuk juga bisa merusak chip.
- Suhu chip di atas 94 °C membuat modul restart otomatis.
- Arahkan antena ke arah modul TX dan hindari penghalang di antara keduanya.

## 3. Konfigurasi modul RX

1. Sambungkan laptop RX langsung ke Ground Unit, dengan modul TX dimatikan.
2. Set IP laptop RX seperti di bagian 4.
3. Buka web UI modul di browser.
4. Di **Basic Setting**, cek IP modul. Kalau juga `192.168.1.1`, ubah ke `192.168.1.2`. Kedua modul berada di satu jaringan yang sama, jadi IP yang sama akan saling menimpa.
5. Buka **RF Setting** dan samakan dengan modul TX:

| Pengaturan | Yang dilakukan |
|---|---|
| Mesh ID | Sama dengan modul TX |
| Work Mode | Sama dengan modul TX |
| Frequency Switching Speed | Sama dengan modul TX |
| Channel Bandwidth | Sama dengan modul TX |
| Frequency List | Sama dengan modul TX |

6. Di **Transmit Setting**, biarkan bawaan.
7. Klik Save.

Setelah selesai, matikan Ground Unit, sambungkan laptop ke modul TX untuk konfigurasi di `VLINK-TX.md` bila belum dilakukan, lalu nyalakan keduanya.

Catatan:

- Work Mode `Pilot Frequency` memakai frekuensi berbeda untuk kirim dan terima. Kemungkinan pengaturan kedua modul harus saling melengkapi. Ini belum terverifikasi.
- Di tab **Network Topology**, modul TX harus muncul saat kedua modul sudah tersambung.

## 4. IP laptop dan firewall

Semua perangkat berada di satu subnet:

| Perangkat | IP |
|---|---|
| Modul TX | `192.168.1.1` |
| Modul RX | `192.168.1.2` bila bawaannya juga `192.168.1.1` |
| Laptop TX | `192.168.1.101` |
| Laptop RX | `192.168.1.102` |

Windows, perlu izin admin. Opsi `--firewall` membuka port UDP 1234 dan ping dari subnet lokal:

```
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

Kembali ke DHCP dan hapus aturan firewall buatan skrip:

```
tools\setup\setup-ip.cmd --restore
```

Cara manual firewall di Windows: buka Windows Defender Firewall with Advanced Security, Inbound Rules, New Rule, Port, UDP, `1234`, Allow the connection.

Rincian diagnosis, aturan 9200, dan perintah perbaikan ada di [`../tools/firewall/FIREWALL.md`](../tools/firewall/FIREWALL.md).

Linux/Jetson, belum diuji:

```
sudo tools/setup/setup-ip.sh --ip 192.168.1.102 --adapter eth0 --firewall
```

Kalau Wi-Fi laptop RX juga memakai subnet `192.168.1.x`, matikan Wi-Fi selama memakai VDLINK.

## 5. Instalasi software

### Windows

FFmpeg:

```
winget install Gyan.FFmpeg
```

Tutup dan buka lagi terminal, lalu cek:

```
ffmpeg -version
```

Library Python, hanya untuk metode program:

```
py -m pip install -r tools\installer\requirements.txt
```

Dipasang ke Python sistem, tanpa venv. Python minimal 3.10. Di Jetson dengan Python 3.10, pakai PyAV 17.0.0 ke bawah.

### Jetson, belum diuji

```
sudo apt install ffmpeg python3-pip
python3 -m pip install -r tools/installer/requirements.txt
```

## 6. Verifikasi

1. **Link IP.** Dari laptop TX:

   ```
   ping 192.168.1.102
   ```

2. **Throughput.** Di laptop RX jalankan `tools\udp-test\udp-test.cmd --mode recv`. Di laptop TX:

   ```
   tools\udp-test\udp-test.cmd --mode send --peer 192.168.1.102 --mbps 8
   ```

   Hasil di RX menampilkan Mbps yang diterima dan persen paket hilang.

3. **Loopback di laptop RX sendiri**, tanpa modul. Di terminal pertama:

   ```
   ffmpeg\tx\cli\tx.cmd --dest 127.0.0.1
   ```

   Di terminal kedua:

   ```
   ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1
   ```

4. **Video sungguhan.** Di RX jalankan `ffmpeg\rx\cli\rx.cmd`. Di TX jalankan `tx.cmd --camera 0`.

### Siaran dan beberapa TX

- Untuk menerima stream siaran, RX harus mendengarkan alamat lokal yang tepat: `rx.cmd --bind 0.0.0.0` (bawaan) lebih aman daripada `127.0.0.1`.
- Satu RX hanya boleh menerima satu sumber pada satu port. Bila ada beberapa TX, beri port berbeda per TX atau jalankan relay.
- Beberapa RX pada satu laptop (uji loopback) juga harus memakai port berbeda.
- Siaran dari TX memakai alamat broadcast subnet, misalnya `192.168.1.255`. Penerusan broadcast oleh mesh VDLINK belum diverifikasi; bila gagal, gunakan multi-tujuan unicast dari TX.

## 7. Troubleshooting

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `ping` tidak balas | Firewall RX memblok ping, atau IP beda subnet | Jalankan `tools\setup\setup-ip.cmd --firewall`, cek `ipconfig` di kedua laptop |
| Ping balas, video tidak masuk | Firewall RX memblok UDP 1234 | Jalankan `tools\setup\setup-ip.cmd --firewall` |
| Tidak ada paket sama sekali | TX belum jalan, atau modul belum tersambung | Cek `tx.cmd` berjalan, cek tab Network Topology |
| Video muncul lama setelah TX jalan | Analisis awal stream terlalu besar | Pakai nilai bawaan `--probesize 32 --analyzeduration 0` |
| Gambar patah atau berartefak | Packet loss di link | Pakai profil `lr` di TX, cek posisi antena |
| Delay lebih dari 2 detik | Frame terlambat menumpuk | Pastikan `--framedrop` aktif dan port sesuai |
| Skrip diblokir | Execution policy PowerShell | Jalankan lewat file `.cmd`, bukan `.ps1` |
