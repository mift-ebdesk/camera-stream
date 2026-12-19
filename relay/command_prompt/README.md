# Relay baris perintah

Folder ini menyediakan launcher Windows dan Linux. Keduanya menjalankan implementasi Python bersama agar perilaku relay konsisten.

## Tujuan

Teruskan datagram MPEG-TS/UDP dari TX yang ditentukan dengan `--source` ke tujuan unicast atau alamat broadcast. `--check` opsional menampilkan salinan stream masuk pada laptop relay.

## Prasyarat

- Python 3.10 atau lebih baru.
- `ffplay` di PATH untuk `--check`.
- Port UDP masuk tersedia dan firewall B mengizinkan trafik dari laptop TX.
- Firewall C mengizinkan port UDP keluaran; aturan `tools\setup-ip.cmd --firewall` hanya membuka port 1234.

## Langkah

Windows:

```cmd
relay.cmd --source 192.168.1.101 --dest 192.168.1.103
```

Linux:

```sh
bash relay.sh --source 192.168.1.101 --dest 192.168.1.103
```

Launcher meneruskan semua opsi ke Python. Port masuk default `1234`; tujuan tanpa port juga menggunakan `1234`.

## Parameter

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal untuk menerima stream |
| `--listen-port` | `1234` | Port UDP masuk dari TX |
| `--source` | wajib | Alamat IPv4 TX yang diizinkan |
| `--dest` | wajib kecuali `--broadcast` | IP tujuan, bisa diulang atau dipisah koma; boleh `IP:PORT` |
| `--port` | `1234` | Port keluaran bila tujuan tidak mencantumkan port |
| `--broadcast` | nonaktif | Teruskan ke satu alamat broadcast; eksklusif dengan `--dest` |
| `--broadcast-address` | wajib dengan `--broadcast` | Alamat broadcast IPv4 subnet |
| `--check` | nonaktif | Tampilkan salinan stream masuk di `ffplay` |
| `--preview-port` | `1235` | Port loopback untuk preview lokal |
| `--duration` | `0` | Lama jalan dalam detik; `0` berarti sampai Ctrl+C |
| `--dry-run` | nonaktif | Validasi dan cetak rencana tanpa membuka socket |

Tujuan unicast hanya menerima alamat IPv4 privat atau loopback. Relay memeriksa alamat sumber dan format paket transport stream. Datagram yang bukan MPEG-TS ditolak.

## Contoh

Dua tujuan unicast:

```cmd
relay.cmd --source 192.168.1.101 --dest 192.168.1.103:1234 --dest 192.168.1.104:1234
```

Daftar tujuan dipisah koma:

```cmd
relay.cmd --source 192.168.1.101 --dest 192.168.1.103,192.168.1.104
```

Preview stream di B:

```cmd
relay.cmd --source 192.168.1.101 --dest 192.168.1.103 --check
```

Broadcast subnet:

```cmd
relay.cmd --source 192.168.1.101 --broadcast --broadcast-address 192.168.1.255
```

Periksa rencana:

```cmd
relay.cmd --dry-run --source 192.168.1.101 --dest 192.168.1.103
```

## Verifikasi

Untuk loopback, TX mengirim ke port input relay `1234`. Jalankan relay menuju port lain, lalu RX mendengarkan port tersebut:

```cmd
relay.cmd --bind 127.0.0.1 --source 127.0.0.1 --dest 127.0.0.1:1236
receiver\command_prompt\rx.cmd --bind 127.0.0.1 --port 1236 --headless
```

RX harus menunjukkan fps di atas nol dan paket terus bertambah. Uji memakai stream TX aktif, bukan `udp-test`, karena relay hanya meneruskan paket MPEG-TS.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Tidak ada paket yang diteruskan | Cocokkan IP TX dengan `--source`; pastikan TX mengirim ke `--listen-port` |
| Output menolak payload | Pastikan input MPEG-TS dan port UDP benar |
| Preview tidak muncul | Pastikan `ffplay` tersedia dan port `--preview-port` bebas |
| Siaran tidak sampai ke node lain | Mesh broadcast belum terverifikasi; gunakan unicast |

## Status pengujian aktual

| Platform | Status |
|---|---|
| Windows launcher | Lihat status relay pada README root |
| Linux launcher | Ditulis; belum diuji |
