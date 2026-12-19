# Firewall VDLINK

Dokumen ini menjelaskan cara memeriksa dan memperbaiki firewall Windows agar ping, video, dan speedtest lewat tautan VDLINK berjalan. Linux/Jetson disebut singkat dan belum diuji.

## Tujuan

- Mengetahui port dan protokol apa saja yang harus diizinkan.
- Membedakan gejala ping gagal, UDP 1234 gagal, dan UDP 9200 gagal.
- Mengetahui perintah cek dan perbaikan yang aman, tanpa mematikan firewall total.

## Peta port

| Layanan | Protokol | Port | Arah | Keterangan |
|---|---|---|---:|---|
| Ping | ICMPv4 Echo (tipe 8) | - | masuk | Untuk cek dasar dan `setup-ip --firewall` |
| Video | UDP | `1234` | masuk | Juga default speedtest dan udp-test |
| Speedtest alternatif | UDP | `9200` | masuk | Saat speedtest dijalankan bersamaan video |
| Speedtest multi-peer | UDP | `9201`, `9202`, ... | masuk | Satu port per RX pada uji beberapa peer |
| Web UI modul | TCP/HTTP | `80` | keluar | Hanya dari laptop ke `192.168.1.1`; tidak perlu aturan masuk |

Serial/RS232 tidak dipakai. Semua lalu lintas uji berjalan lewat Ethernet RJ45 dan diteruskan transparan oleh modul.

Setelah perubahan default, `1234` dipakai bersama oleh video, speedtest, dan udp-test. Satu port UDP tidak bisa dipakai dua penerima sekaligus di laptop RX yang sama. Untuk menjalankan speedtest bersamaan video, pindahkan speedtest ke `9200`.

Siaran video dan speedtest tetap memakai port UDP yang sama; aturan masuk `1234`/`9200` berlaku untuk paket unicast maupun broadcast. RX sebaiknya mendengarkan `0.0.0.0`, dan aturan firewall harus mengizinkan profil jaringan yang dipakai adapter VDLINK (biasanya Private atau Domain).

Untuk uji multi-peer, setiap RX memakai port sendiri (`9201`, `9202`, dan seterusnya). Buat aturan masuk untuk setiap port itu, atau gunakan satu rentang port dengan nama grup `VDLINK`.

## Cek cepat

Jalankan di laptop yang bermasalah, PowerShell biasa untuk cek, admin untuk memperbaiki.

### 1. Pastikan IP dan subnet

```
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -like '192.168.1.*' } |
  Format-Table InterfaceAlias, IPAddress, PrefixLength
```

TX harus `192.168.1.101/24`, RX `192.168.1.102/24`, tanpa gateway pada adapter Ethernet.

### 2. Cek ping

```
ping -n 4 192.168.1.102
```

Ping lulus berarti ICMP diizinkan dan rute dasar benar. Ping lulus **tidak** menjamin UDP lulus, karena aturan firewall dipisah per protokol dan port.

### 3. Cek penerima UDP benar-benar mendengarkan

Di laptop RX, saat receiver berjalan:

```
netstat -ano | findstr :1234
```

Atau:

```
Get-NetUDPEndpoint -LocalPort 1234 | Format-Table LocalAddress, LocalPort, OwningProcess
```

Yang diharapkan: `0.0.0.0:1234` milik proses Python. Bila kosong, receiver belum jalan atau salah port.

### 4. Cek aturan firewall

```
Get-NetFirewallRule -Group VDLINK | Format-Table DisplayName, Enabled, Direction, Action
```

Atau:

```
netsh advfirewall firewall show rule name=all | findstr /i "VDLINK"
```

Aturan yang dibuat `setup-ip --firewall` bernama `VDLINK UDP 1234` dan `VDLINK ICMP Echo`.

### 5. Cek profil jaringan

```
Get-NetConnectionProfile | Format-Table Name, InterfaceAlias, NetworkCategory
```

Aturan grup `VDLINK` memakai `Profile Any`, jadi tetap berlaku di Private maupun Public. Bila Anda membuat aturan sendiri, pastikan profilnya cocok.

### 6. Uji UDP nyata

Di RX:

```
tools\speedtest\cli-launcher\rx.cmd --port 1234 --plain
```

Di TX:

```
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 1234 --mode monitor --duration 10 --plain
```

Lulus bila TX menampilkan `RX terima` sekitar laju kirim dan RX menampilkan Mbps yang bergerak. Bila TX tetap `menunggu telemetri`, paket masuk ke RX kemungkinan diblokir.

Catatan: `Test-NetConnection` hanya menguji TCP. Jangan memakainya untuk menyimpulkan UDP 1234 tertutup.

## Mengatasi

### Cara utama: setup-ip dengan firewall

Dengan hak admin di laptop RX:

```
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

Perintah ini:

1. Menyimpan konfigurasi IPv4 lama ke `tools/setup/setup-ip.backup.json`.
2. Mengatur IP statis tanpa gateway dan DNS.
3. Membuat grup aturan `VDLINK` berisi UDP 1234 dan ICMP Echo dari `192.168.1.0/24`.

Pratinjau tanpa mengubah apa pun:

```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup\setup-ip.ps1 -WhatIf -Ip 192.168.1.102 -Firewall
```

### Aturan manual 1234

Bila tidak ingin mengubah IP, buka PowerShell **admin** lalu jalankan salah satu:

```
New-NetFirewallRule -DisplayName "VDLINK UDP 1234" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 1234 -RemoteAddress "192.168.1.0/24" -Profile Any
```

```
netsh advfirewall firewall add rule name="VDLINK UDP 1234" dir=in action=allow ^
  protocol=UDP localport=1234 remoteip=192.168.1.0/24
```

### Aturan manual 9200

Dipakai bila speedtest dijalankan bersamaan video:

```
New-NetFirewallRule -DisplayName "VDLINK UDP 9200" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 9200 -RemoteAddress "192.168.1.0/24" -Profile Any
```

```
netsh advfirewall firewall add rule name="VDLINK UDP 9200" dir=in action=allow ^
  protocol=UDP localport=9200 remoteip=192.168.1.0/24
```

`setup-ip --firewall` **tidak** membuka 9200. Aturan ini harus ditambahkan sendiri.

### Aturan ICMP manual

```
New-NetFirewallRule -DisplayName "VDLINK ICMP Echo" -Group "VDLINK" -Direction Inbound `
  -Action Allow -Protocol ICMPv4 -IcmpType 8 -RemoteAddress "192.168.1.0/24" -Profile Any
```

### Menghapus aturan

```
Get-NetFirewallRule -Group VDLINK | Remove-NetFirewallRule
```

Atau satu aturan saja:

```
Remove-NetFirewallRule -DisplayName "VDLINK UDP 9200"
```

Peringatan: `tools\setup\setup-ip.cmd --restore` menghapus grup `VDLINK` **dan** mengembalikan adapter ke DHCP. Jangan pakai bila Anda hanya ingin menghapus aturan firewall.

### Linux/Jetson, belum diuji

```
sudo ufw allow 1234/udp
sudo ufw allow 9200/udp
sudo ufw allow proto icmp from 192.168.1.0/24
sudo ufw status verbose
```

## Verifikasi setelah perbaikan

1. `ping -n 4 192.168.1.102` balas.
2. `Get-NetUDPEndpoint -LocalPort 1234` menunjukkan receiver Python.
3. `Get-NetFirewallRule -Group VDLINK` memuat UDP 1234 dan ICMP.
4. Speedtest menampilkan `RX terima`, loss, jitter, dan RTT.
5. Untuk 9200, ulangi dengan `--port 9200` di kedua sisi.

## Gejala dan solusi

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| Ping tidak balas | ICMP diblokir, beda subnet, atau rute lewat Wi-Fi | Cek IP, buat aturan ICMP, matikan Wi-Fi dengan subnet sama |
| Ping balas, speedtest diam | UDP 1234 diblokir | Buka UDP 1234 di RX |
| UDP 1234 jalan, 9200 diam | Aturan 9200 belum ada | Tambah aturan UDP 9200 |
| RX menampilkan Mbps, TX `menunggu telemetri` | Balasan RX ke TX diblokir, atau `--no-reverse` | Cek firewall TX, pastikan reverse aktif |
| `Gagal bind`: WinError 10048 | Port sudah dipakai proses lain, misalnya receiver video | Hentikan pemakai port atau pindah `--port` |
| Berfungsi lalu berhenti setelah reboot | Aturan tidak persisten atau profil jaringan berubah | Buat ulang aturan grup `VDLINK`, cek profil |
| Hanya ping yang jalan | Hanya ICMP yang diizinkan | Tambahkan aturan UDP sesuai port |
| `Test-NetConnection` gagal padahal UDP jalan | Alat itu menguji TCP | Pakai uji speedtest/udp-test, bukan Test-NetConnection |

## Uji sambil mengirim kamera

- Video dan speedtest memakai bandwidth radio yang sama, maksimum 24 Mbps per node.
- Jalankan video di `1234` dan speedtest di `9200`, dengan aturan UDP 9200 terbuka di RX.
- Hasil speedtest mencerminkan link yang sedang dipakai bersama, bukan kapasitas murni. Loss bisa naik dan laju turun.
- Encode kamera di TX juga membebani CPU dan dapat mengganggu ketepatan pacing.
- Untuk angka kapasitas, jalankan speedtest sendirian tanpa video.

## Referensi

- `tools/setup/setup-ip.ps1`: pembuat aturan grup `VDLINK` dan pengatur IP.
- `tools/speedtest/README.md`: cara pakai speedtest dan penjelasan port.
- `docs/VLINK-TX.md` dan `docs/VLINK-RX.md`: persiapan laptop dan modul.

## Lampiran: buka port UDP 9200

Langkah ringkas berikut sudah dijalankan dengan PowerShell Administrator dan berhasil. Lakukan di **setiap laptop RX**. Membuka 9200 di satu RX tidak membuka RX lain.

### 1. Buka PowerShell Administrator

Klik kanan **PowerShell** lalu **Run as administrator**. Dari PowerShell biasa, bisa juga:

```
Start-Process powershell -Verb RunAs
```

### 2. Cek aturan yang sudah ada

```
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" -ErrorAction SilentlyContinue
Get-NetUDPEndpoint -LocalPort 9200 -ErrorAction SilentlyContinue
```

### 3. Buat aturan masuk UDP 9200

```
New-NetFirewallRule -DisplayName "VDLINK UDP 9200" -Group "VDLINK" -Direction Inbound -Action Allow -Protocol UDP -LocalPort 9200 -RemoteAddress "192.168.1.0/24" -Profile Any
```

### 4. Verifikasi aturan

```
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" | Format-List DisplayName,Enabled,Direction,Action,Profile
Get-NetFirewallRule -DisplayName "VDLINK UDP 9200" | Get-NetFirewallPortFilter
```

Hasil yang diharapkan: `Enabled True`, `Inbound`, `Allow`, protokol `UDP`, port `9200`.

### 5. Uji cepat UDP

Di RX:

```
py tools\udp-test\udp-test.py --mode recv --bind 0.0.0.0 --port 9200 --seconds 10
```

Di TX:

```
py tools\udp-test\udp-test.py --mode send --peer 192.168.1.102 --port 9200 --seconds 5 --mbps 8
```

Lulus bila RX menerima paket dan loss 0%. Ulangi untuk RX kedua dengan IP-nya.

### 6. Jalankan speedtest

Di RX:

```
tools\speedtest\cli-launcher\rx.cmd --port 9200
```

Di TX:

```
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 9200 --mode monitor --rate 8 --duration 120
```

### 7. Hapus aturan bila selesai

```
Remove-NetFirewallRule -DisplayName "VDLINK UDP 9200"
```

Catatan: bila port `1234` bebas di kedua RX, tidak perlu membuka 9200. `setup-ip --firewall` hanya membuka `1234`; aturan 9200 di atas harus ditambahkan manual.
