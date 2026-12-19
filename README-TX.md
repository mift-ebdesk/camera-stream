# Persiapan perangkat TX

Laptop TX mengambil gambar dari webcam, meng-encode-nya menjadi H.264, lalu mengirimkannya ke modul VDLINK TX (Air Unit).

**Lingkup:** laptop Windows adalah target utama. Jetson disiapkan, tetapi belum diuji.

## 1. Checklist

Hardware:

| Item | Jumlah | Keterangan |
|---|---|---|
| Modul VDLINK Air Unit (VSK030) | 1 | Unit TX |
| Antena 2 dBi | 2 | Dengan L-connector dan feed cable |
| Kabel J30 tail | 1 | Ikut kit |
| Kabel 4-Pin ke RJ45 | 1 | Ikut kit; dari J30 ke port LAN laptop |
| Adaptor 24 V 1 A | 1 | Modul maks 0.6 A / 15 W |
| Laptop dengan port LAN | 1 | Atau adapter USB ke LAN |
| Webcam | 1 atau 2 | Bawaan laptop dan webcam USB eksternal |

Software (Windows):

| Software | Untuk | Cara pasang |
|---|---|---|
| FFmpeg | Metode baris perintah | `winget install Gyan.FFmpeg` |
| Python 3.10+ dengan PyAV, OpenCV, numpy | Metode program, Python | Lihat bagian 5 |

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
- Untuk uji meja, turunkan TX power ke minimum dan beri jarak beberapa meter antara antena TX dan RX.

## 3. Konfigurasi modul TX

1. Nyalakan modul dan tunggu sekitar 10 detik.
2. Set IP laptop TX seperti di bagian 4.
3. Buka `http://192.168.1.1` di browser, lalu login. IP ini terkonfirmasi dari unit yang dipakai. Kata sandi bawaan belum terverifikasi.
4. Buka **RF Setting**:

| Pengaturan | Yang dilakukan |
|---|---|
| Mesh ID | Catat. Harus sama dengan modul RX |
| Work Mode | Pilih `Smart` atau `Pilot Frequency`, lalu catat |
| Frequency Switching Speed | Biarkan bawaan. Harus sama dengan modul RX |
| Channel Bandwidth | Biarkan bawaan dan catat nilainya. Kalau 5 MHz, hindari profil `hq` |
| Frequency List | Biarkan bawaan. Harus sama dengan modul RX |

5. Buka **Transmit Setting**. Untuk uji meja, turunkan TX power ke minimum bila pilihannya tersedia.
6. Klik Save.
7. Salin semua nilai ke tabel yang sama di `README-RX.md`.

Catatan:

- Work Mode `Pilot Frequency` memakai frekuensi berbeda untuk kirim dan terima. Kemungkinan pengaturan kedua modul harus saling melengkapi. Ini belum terverifikasi.
- Di mode `Smart`, pilih frekuensi bersih lewat **Spectral Scan** bila lingkungan ramai.

## 4. IP laptop

Semua perangkat berada di satu subnet:

| Perangkat | IP |
|---|---|
| Modul TX | `192.168.1.1` |
| Modul RX | `192.168.1.2` bila bawaannya juga `192.168.1.1` |
| Laptop TX | `192.168.1.101` |
| Laptop RX | `192.168.1.102` |

Windows, perlu izin admin:

```
tools\setup-ip.cmd --ip 192.168.1.101
```

Kembali ke DHCP:

```
tools\setup-ip.cmd --restore
```

Cara manual di Windows: buka `ncpa.cpl`, klik kanan Ethernet, Properties, IPv4. Isi IP `192.168.1.101`, mask `255.255.255.0`, gateway dan DNS dikosongkan.

Linux/Jetson, belum diuji:

```
sudo tools/setup-ip.sh --ip 192.168.1.101 --adapter eth0
```

Selama IP statis aktif, jaringan kabel lain di port itu tidak terpakai. Internet tetap jalan lewat Wi-Fi selama subnet Wi-Fi bukan `192.168.1.x`.

Rincian cek ping, port, dan perbaikan firewall ada di `FIREWALL.md`.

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
py -m pip install -r transmitter\program\python\requirements.txt
```

Dipasang ke Python sistem, tanpa venv. Python minimal 3.10. Di Jetson dengan Python 3.10, pakai PyAV 17.0.0 ke bawah.

### Jetson, belum diuji

```
sudo apt install ffmpeg python3-pip v4l-utils
python3 -m pip install -r transmitter/program/python/requirements.txt
```

FFmpeg bawaan Jetson tidak punya encoder hardware. Untuk encode hardware pakai GStreamer; perintahnya ada di `transmitter/command_prompt/README.md`.

## 6. Pilih kamera

Daftar kamera yang tersedia:

```
transmitter\command_prompt\tx.cmd --list
```

Pilih dengan indeks atau nama:

```
transmitter\command_prompt\tx.cmd --camera 0
transmitter\command_prompt\tx.cmd --camera "USB2.0 HD UVC WebCam"
```

Satu webcam tidak bisa dipakai dua program sekaligus. Tutup aplikasi kamera lain sebelum mengirim. Untuk melihat perintah yang akan dijalankan tanpa menjalankannya, tambahkan `--dry-run`.

## 7. Verifikasi

1. **Loopback, tanpa modul.** Di terminal pertama:

   ```
   transmitter\command_prompt\tx.cmd --dest 127.0.0.1 --camera 0
   ```

   Di terminal kedua:

   ```
   receiver\command_prompt\rx.cmd --bind 127.0.0.1
   ```

   Video webcam harus tampil di jendela RX.

2. **Link IP.** Setelah kedua modul menyala dan kedua laptop tersambung:

   ```
   ping 192.168.1.102
   ```

3. **Throughput.** Di laptop RX jalankan `tools\udp-test.cmd --mode recv`. Di laptop TX:

   ```
   tools\udp-test.cmd --mode send --peer 192.168.1.102 --mbps 8
   ```

4. **Video sungguhan.** Di RX jalankan `rx.cmd`. Di TX jalankan `tx.cmd --camera 0`.

### Multi-RX dan siaran

Satu TX dapat melayani beberapa RX di subnet yang sama:

```
transmitter\command_prompt\tx.cmd --dest 192.168.1.102,192.168.1.103
transmitter\command_prompt\tx.cmd --broadcast --broadcast-address 192.168.1.255
```

- Multi-tujuan mengirim salinan unicast ke setiap RX. Bitrate dihitung per stream, jadi 3 Mbps ke dua RX memakai sekitar 6 Mbps dari 24 Mbps.
- Siaran mengirim satu stream ke semua RX. TX memakai alamat siaran subnet; pada PowerShell alamat dihitung dari adapter `Ethernet`, atau isi `--broadcast-address` sendiri.
- Jangan gabungkan `--broadcast` dengan `--dest`.
- Penerusan paket broadcast oleh mesh VDLINK belum diverifikasi. Bila RX tidak menerima siaran, pakai multi-tujuan unicast.
- Mesin mesh dibatasi 3 node; rencana GCS, drone, dan dog memakai tiga node. Node keempat tidak didukung.

## 8. Troubleshooting

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `ffmpeg` tidak dikenali | Belum terpasang, atau PATH belum dimuat ulang | Jalankan `winget install Gyan.FFmpeg`, tutup dan buka lagi terminal |
| Kamera tidak ditemukan | Dipakai aplikasi lain, atau nama salah | Tutup aplikasi kamera, cek `--list` |
| Web UI modul tidak terbuka | IP laptop belum satu subnet dengan modul | Cek `ipconfig`, lalu `ping 192.168.1.1` |
| Internet putus saat IP statis | Gateway terisi pada adapter Ethernet | Kosongkan gateway dan DNS |
| Link Ethernet tidak mau naik | Penghemat daya adapter | Di properti adapter, matikan Energy Efficient Ethernet dan Ultra Low Power Mode |
| Video patah-patah | Bitrate melebihi throughput nyata | Pakai profil `lr`, ukur dengan `udp-test` |
| Skrip diblokir | Execution policy PowerShell | Jalankan lewat file `.cmd`, bukan `.ps1` |
