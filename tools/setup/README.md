# Setup IP dan firewall

## Tujuan

Menyiapkan adapter Ethernet laptop TX/RX untuk tautan VDLINK: IP statis, tanpa gateway/DNS, opsional aturan firewall grup `VDLINK`, serta memulihkan DHCP. Alat ini mengubah konfigurasi jaringan dan firewall sungguhan; hanya jalankan pada adapter khusus VDLINK.

## Prasyarat

- Windows 10/11 dengan PowerShell 5.1, atau Linux dengan `nmcli` dan opsional `ufw`.
- Hak administrator untuk perubahan nyata. `-WhatIf`/`--what-if` dapat dijalankan tanpa admin.
- Nama adapter benar (bawaan `Ethernet` di Windows; `--adapter` wajib di Linux).
- Bukan adapter Wi-Fi atau LAN kantor yang sedang dipakai.

## Langkah

### Windows

Cek rencana tanpa mengubah apa pun:

```cmd
tools\setup\setup-ip.cmd --what-if --ip 192.168.1.101
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup\setup-ip.ps1 -WhatIf -Ip 192.168.1.101 -Firewall
```

Atur IP statis (contoh laptop TX):

```cmd
tools\setup\setup-ip.cmd --ip 192.168.1.101
```

Atur IP statis dan buat aturan firewall grup `VDLINK` (UDP 1234 dan ICMP Echo dari subnet lokal):

```cmd
tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
```

Kembalikan adapter ke DHCP dan hapus aturan grup `VDLINK`:

```cmd
tools\setup\setup-ip.cmd --restore
```

Opsi PowerShell:

| Parameter | Default | Arti |
|---|---|---|
| `-Ip` | - | Alamat IPv4 statis; wajib kecuali `-Restore` |
| `-Adapter` | `Ethernet` | Nama adapter |
| `-Mask` | `255.255.255.0` | Subnet mask |
| `-Firewall` | - | Buat aturan masuk UDP 1234 dan ICMP Echo dari `192.168.1.0/24` |
| `-Restore` | - | Kembalikan DHCP/DNS dan hapus aturan grup `VDLINK` |
| `-WhatIf` | - | Cetak rencana tanpa perubahan; tidak butuh admin |

### Linux/Jetson (belum diuji)

```sh
sudo ./tools/setup/setup-ip.sh --ip 192.168.1.101 --adapter eth0
sudo ./tools/setup/setup-ip.sh --ip 192.168.1.102 --adapter eth0 --firewall
sudo ./tools/setup/setup-ip.sh --restore --adapter eth0
```

### Backup

Sebelum mengubah IP, versi PowerShell menyimpan konfigurasi IPv4 lama ke `setup-ip.backup.json` di folder ini. File itu diabaikan git.

### Batasan firewall

- Aturan otomatis hanya membuka UDP `1234` dan ICMP dari `192.168.1.0/24`.
- Port speedtest alternatif seperti `9200` belum dibuka otomatis; lihat [`tools/firewall/FIREWALL.md`](../firewall/FIREWALL.md).

## Verifikasi

- `-WhatIf` selesai dengan kode 0 dan mencetak rencana.
- Setelah menerapkan: `Get-NetIPAddress` menunjukkan IP `192.168.1.x/24` pada adapter, tanpa gateway.
- `Get-NetFirewallRule -Group VDLINK` menampilkan aturan UDP 1234 dan ICMP setelah `-Firewall`.
- `-Restore` mengembalikan adapter ke DHCP dan menghapus aturan grup `VDLINK`.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Adapter tidak ditemukan | Periksa nama dengan `Get-NetAdapter`, isi `-Adapter` |
| Diminta elevasi | Jalankan dari terminal admin atau setujui prompt UAC |
| Internet putus setelah setup | Pastikan setup hanya dijalankan pada adapter khusus VDLINK |
| Port 9200 tetap diblokir | Tambahkan aturan manual; setup hanya membuka 1234 |

## Dokumen terkait

- [`../firewall/FIREWALL.md`](../firewall/FIREWALL.md)
- [`../../docs/VLINK-TX.md`](../../docs/VLINK-TX.md)
- [`../../docs/VLINK-RX.md`](../../docs/VLINK-RX.md)
