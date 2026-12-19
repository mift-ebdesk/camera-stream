# Relay video UDP

Relay meneruskan stream video MPEG-TS/UDP dari laptop A melalui laptop B ke satu atau beberapa tujuan. Relay meneruskan datagram tanpa decode atau encode ulang. Opsi `--check` menampilkan salinan stream yang diterima di laptop B; opsi ini tidak membuka kamera B.

## Tujuan

Mendukung jalur aplikasi berikut:

```text
Laptop A (TX) -> Laptop B (relay; opsional preview) -> Laptop C (RX)
```

Relay ini tidak mengatur mesh atau menjamin modul VDLINK meneruskan paket antar-node. Kemampuan forwarding mesh dan siaran broadcast harus diuji pada perangkat. Mulai dengan unicast.

## Prasyarat

- Python 3.10 atau lebih baru.
- Laptop B dapat menerima UDP dari IP laptop A dan mengirim UDP ke tujuan.
- `ffplay` tersedia di PATH hanya bila memakai `--check`.
- Firewall B mengizinkan port masuk dan firewall C mengizinkan port tujuan. Aturan `tools\setup-ip.cmd --firewall` hanya membuka UDP 1234.
- Untuk mencegah relay menjadi penerus UDP terbuka, `--source` wajib diisi dengan IP laptop A. Tujuan unicast dibatasi ke alamat IPv4 privat atau loopback.

## Langkah

### A mengirim stream ke B

Atur TX A agar mengirim ke IP laptop B dan port masuk relay, bawaan `1234`:

```cmd
transmitter\command_prompt\tx.cmd --dest 192.168.1.102:1234
```

### B meneruskan ke C dengan unicast

```cmd
relay\command_prompt\relay.cmd --source 192.168.1.101 --dest 192.168.1.103
```

B menerima pada UDP 1234 dan meneruskan ke UDP 1234 di C. RX C memakai port yang sama:

```cmd
receiver\command_prompt\rx.cmd --bind 0.0.0.0 --port 1234
```

Untuk melihat stream di B sekaligus meneruskannya:

```cmd
relay\command_prompt\relay.cmd --source 192.168.1.101 --dest 192.168.1.103 --check
```

`--check` mengirim salinan lokal ke port 1235 dan membuka `ffplay`. Port preview tidak mengubah port tujuan C.

### Broadcast dari B (opsional)

```cmd
relay\command_prompt\relay.cmd --source 192.168.1.101 --broadcast --broadcast-address 192.168.1.255
```

RX pada subnet mendengarkan pada `0.0.0.0:1234`. Pengiriman broadcast memerlukan alamat broadcast subnet yang benar; penerusan broadcast oleh mesh VDLINK belum terverifikasi.

Argumen yang sama dapat diberikan ke `relay.ps1`, `relay.sh`, atau `relay.py`. Lihat README pada subfolder masing-masing.

## Verifikasi

1. Jalankan pengirim stream ke loopback B pada port masuk `1234`.
2. Jalankan relay dengan `--bind 127.0.0.1 --source 127.0.0.1 --dest 127.0.0.1:1236`.
3. Jalankan RX headless pada port `1236`; pastikan fps dan paket bertambah.
4. Ulangi dengan `--check` bila desktop dan `ffplay` tersedia; pastikan preview B tampil dan RX tujuan tetap menerima.
5. Untuk uji broadcast lokal, gunakan `--broadcast-address 127.255.255.255` dan penerima lokal. Hasil ini tidak membuktikan forwarding broadcast lewat mesh radio.

Relay mencetak jumlah paket yang diterima, diteruskan, ditolak karena sumber/payload, dan laju keluaran. Hentikan dengan Ctrl+C.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `--source wajib` atau argumen ditolak | Isi IP laptop TX yang mengirim ke port masuk relay |
| Paket diterima tetapi tidak diteruskan | Pastikan stream berupa MPEG-TS/UDP dan cocok dengan `--source` |
| RX C tidak menerima video | Periksa IP/port tujuan, firewall RX, dan bahwa RX mendengarkan port keluaran |
| `ffplay` tidak ditemukan atau preview gagal | Pasang FFmpeg atau jalankan tanpa `--check` |
| Unicast berfungsi tetapi broadcast tidak | Periksa alamat broadcast subnet; mesh VDLINK mungkin tidak meneruskan broadcast |
| `Address already in use` | Port masuk atau port preview sedang digunakan; hentikan proses lama atau pilih port lain |

## Status pengujian aktual

| Uji | Status |
|---|---|
| Relay unicast loopback dengan stream MPEG-TS sintetis | Lulus; datagram diteruskan tanpa perubahan |
| Broadcast loopback `127.255.255.255` | Lulus; tidak membuktikan forwarding broadcast lewat mesh VDLINK |
| Preview `--check` | Proses `ffplay` mulai dan berhenti pada uji sintetis; tampilan visual belum diperiksa |
| Linux | Skrip tersedia; belum diuji |
| Mesh VDLINK A-B-C | Belum diuji pada perangkat |
