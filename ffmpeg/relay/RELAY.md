# Relay video UDP

Relay meneruskan stream video MPEG-TS/UDP dari laptop A melalui laptop B ke satu atau beberapa tujuan, tanpa decode atau encode ulang. Opsi `--check` menampilkan salinan stream yang diterima di laptop B.

## Tujuan

Mendukung jalur aplikasi:

```text
Laptop A (TX) -> Laptop B (relay; opsional preview) -> Laptop C (RX)
```

Relay tidak mengatur mesh dan tidak menjamin modul VDLINK meneruskan paket antar-node. Kemampuan forwarding mesh dan siaran broadcast harus diuji pada perangkat; mulai dengan unicast.

## Prasyarat

- Python 3.10 atau lebih baru; relay dasar hanya memakai pustaka standar.
- Laptop B dapat menerima UDP dari IP laptop A dan mengirim UDP ke tujuan.
- `ffplay` di PATH hanya bila memakai `--check`.
- Firewall B mengizinkan port masuk dan firewall C mengizinkan port tujuan. `tools\setup\setup-ip.cmd --firewall` hanya membuka UDP 1234.
- `--source` wajib diisi dengan IP laptop A. Tujuan unicast dibatasi ke alamat IPv4 privat atau loopback.

## Langkah

Program tersedia sebagai:

| Platform | Launcher | Program langsung |
|---|---|---|
| Windows | `ffmpeg\relay\cli\rly.cmd`, `rly.ps1` | `ffmpeg\relay\py\rly.py` |
| Linux | `ffmpeg/relay/cli/rly.sh` | `ffmpeg/relay/py/rly.py` |

Semua launcher meneruskan opsi yang sama ke `rly.py`.

### A mengirim stream ke B

Atur TX A agar mengirim ke IP laptop B dan port masuk relay, bawaan `1234`:

```cmd
ffmpeg\tx\cli\tx.cmd --dest 192.168.1.102:1234
```

### B meneruskan ke C dengan unicast

```cmd
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --dest 192.168.1.103
```

B menerima pada UDP 1234 dan meneruskan ke UDP 1234 di C. RX C memakai port yang sama:

```cmd
ffmpeg\rx\cli\rx.cmd --bind 0.0.0.0 --port 1234
```

Untuk melihat stream di B sekaligus meneruskannya:

```cmd
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --dest 192.168.1.103 --check
```

`--check` mengirim salinan lokal ke port 1235 dan membuka `ffplay`. Port preview tidak mengubah port tujuan C.

### Broadcast dari B (opsional)

```cmd
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --broadcast --broadcast-address 192.168.1.255
```

RX pada subnet mendengarkan pada `0.0.0.0:1234`. Pengiriman broadcast memerlukan alamat broadcast subnet yang benar; penerusan broadcast oleh mesh VDLINK belum terverifikasi.

### Dua tujuan unicast

```cmd
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --dest 192.168.1.103:1234 --dest 192.168.1.104:1234
ffmpeg\relay\cli\rly.cmd --source 192.168.1.101 --dest 192.168.1.103,192.168.1.104
```

### Python langsung

```cmd
py ffmpeg\relay\py\rly.py --source 192.168.1.101 --dest 192.168.1.103
```

```sh
python3 ffmpeg/relay/py/rly.py --source 192.168.1.101 --dest 192.168.1.103
```

### Parameter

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

Relay memeriksa alamat sumber dan format paket; datagram yang bukan MPEG-TS ditolak.

## Verifikasi

1. Jalankan pengirim stream ke loopback B pada port masuk `1234`.
2. Jalankan relay ke port lain, misalnya:

   ```cmd
   ffmpeg\relay\cli\rly.cmd --bind 127.0.0.1 --source 127.0.0.1 --dest 127.0.0.1:1236
   ```

3. Jalankan RX headless pada port `1236`:

   ```cmd
   ffmpeg\rx\cli\rx.cmd --bind 127.0.0.1 --port 1236 --headless
   ```

   RX harus menunjukkan fps di atas nol dan paket terus bertambah.

4. Ulangi dengan `--check` bila desktop dan `ffplay` tersedia; pastikan preview B tampil dan RX tujuan tetap menerima.
5. Untuk uji broadcast lokal, gunakan `--broadcast-address 127.255.255.255` dan penerima lokal. Hasil ini tidak membuktikan forwarding broadcast lewat mesh radio.

Uji unit Python:

```cmd
py -m unittest discover -s ffmpeg\relay\py -p "test_*.py"
```

Relay mencetak jumlah paket diterima, diteruskan, ditolak karena sumber/payload, dan laju keluaran. Hentikan dengan Ctrl+C. Uji memakai stream TX aktif, bukan `udp-test`, karena relay hanya meneruskan paket MPEG-TS.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `--source wajib` atau argumen ditolak | Isi IP laptop TX yang mengirim ke port masuk relay |
| Tidak ada paket yang diteruskan | Cocokkan IP TX dengan `--source`; pastikan TX mengirim ke `--listen-port` |
| Paket diterima tetapi ditolak | Pastikan stream MPEG-TS/UDP dan sumber cocok |
| RX C tidak menerima video | Periksa IP/port tujuan, firewall RX, dan bahwa RX mendengarkan port keluaran |
| `ffplay` tidak ditemukan atau preview gagal | Pasang FFmpeg atau jalankan tanpa `--check` |
| Siaran tidak sampai ke node lain | Mesh broadcast belum terverifikasi; gunakan unicast |
| `Address already in use` | Port masuk atau preview sedang dipakai; hentikan proses lama atau pilih port lain |

## Status pengujian aktual

| Uji | Status |
|---|---|
| Relay unicast loopback dengan stream MPEG-TS sintetis | Lulus; datagram diteruskan tanpa perubahan |
| Broadcast loopback `127.255.255.255` | Lulus; tidak membuktikan forwarding broadcast lewat mesh VDLINK |
| Preview `--check` | Proses `ffplay` mulai dan berhenti pada uji sintetis; tampilan visual belum diperiksa |
| Linux | Launcher `rly.sh` tersedia; belum diuji |
| Mesh VDLINK A-B-C | Belum diuji pada perangkat |
