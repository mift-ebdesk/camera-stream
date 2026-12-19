# Speedtest VDLINK

Aplikasi uji throughput dan pemantauan live untuk tautan VDLINK COFDM. Menyerupai Speedtest: mengukur laju kirim, laju terima, packet loss, jitter, dan RTT, lalu menampilkan grafik teks yang bergerak di terminal. Hanya memakai pustaka standar Python, tanpa dependensi tambahan.

## Tujuan

- Mengukur berapa Mbps yang benar-benar lewat pada tautan VDLINK, bukan sekadar bitrate yang diminta.
- Menemukan laju puncak yang masih stabil (loss rendah) lewat fase ramp otomatis.
- Memantau performa secara real-time dalam mode monitor.
- Menampilkan angka yang sama di kedua sisi: TX melihat laju kirim, RX melihat laju terima, keduanya melihat loss, jitter, dan RTT.

## Prasyarat

| Item | Keterangan |
|---|---|
| Python | 3.10 atau lebih baru; di laptop ini 3.14 lewat perintah `py` |
| Pustaka | Tidak ada; hanya modul standar (`socket`, `struct`, `argparse`, `time`) |
| Media | Ethernet RJ45 ke modul VDLINK. Serial/RS232 tidak dipakai |
| IP | TX `192.168.1.101`, RX `192.168.1.102`, satu subnet `192.168.1.0/24` |
| Firewall | RX harus mengizinkan UDP masuk pada port uji (bawaan `1234`; rincian di `../firewall/FIREWALL.md`) |

Tentang port dan media: `--port` adalah nomor port UDP, bukan pilihan media. IP menunjuk host, port menunjuk proses. Modul VDLINK transparan Layer 2, jadi paket IP+UDP diteruskan apa adanya lewat Ethernet. Port hanya perlu karena socket harus di-bind ke satu nomor, dan firewall Windows memblokir per-port. Serial tidak dipakai karena bukan jalur IP dan kecepatannya hanya sekitar 0.1 Mbps.

## Arsitektur

Dua program berbagi satu modul protokol:

```
tools/speedtest/
├── core.py                 # header paket, statistik, pacer, renderer terminal
├── tx.py                   # sisi kirim: speedtest otomatis + monitor
├── rx.py                   # sisi terima: hitung loss/jitter, kirim telemetri
├── cli-launcher/
│   ├── tx.cmd              # launcher Windows sisi TX
│   ├── rx.cmd              # launcher Windows sisi RX
│   ├── tx.sh               # launcher Linux sisi TX (belum diuji)
│   └── rx.sh               # launcher Linux sisi RX (belum diuji)
├── result/                 # lokasi default hasil otomatis (penulis hasil belum ada)
└── testing/                # catatan hasil uji manual
```

Lokasi default hasil adalah `tools/speedtest/result/`. Lokasi itu dapat dialihkan dengan `CAMERA_STREAMER_RESULT_DIR`; path relatif pada variabel dihitung dari root modul.

TX mengirim paket data searah. RX menghitung metrik dan mengirim balik telemetri kecil (sekitar 1 paket per detik) serta jawaban ping, sehingga TX juga bisa menampilkan laju yang diterima RX dan mengukur RTT.

Satu TX dapat mengirim ke beberapa RX sekaligus. Setiap RX tetap memakai satu port dan satu sumber data; telemetri dari tiap RX dilacak terpisah oleh TX. Mode siaran mengirim satu paket ke alamat broadcast subnet, dan TX menemukan peer dari telemetri/pong yang masuk.

## Protokol

Semua paket UDP, little-endian.

| Paket | Magic | Arah | Isi |
|---|---|---|---|
| Data | `VDLT` | TX ke RX | nomor urut, timestamp ms, panjang payload, payload nol |
| Ping | `VDLP` | dua arah | nomor urut, timestamp kirim |
| Pong | `VDLQ` | dua arah | nomor urut, timestamp pantul |
| Telemetri | `VDLR` | RX ke TX | jumlah paket, byte, loss window/kumulatif, jitter |

- Loss window: `(maks - min + 1 - unik) / (maks - min + 1)` per interval.
- Loss kumulatif: `(maks - awal + 1 - jumlah diterima) / (maks - awal + 1)`.
- Jitter: gaya RFC 3550 dari selisih timestamp TX dan waktu tiba RX.
- RTT: selisih waktu saat pong diterima dengan timestamp ping. Ping/pong simetris, jadi RX juga bisa menampilkan RTT.
- Balasan dikirim ke alamat sumber paket, jadi tidak perlu port balik tetap.

## Langkah

1. Pasang IP kedua laptop dan sambungkan modul seperti di `../../docs/VLINK-TX.md` dan `../../docs/VLINK-RX.md`.
2. Di laptop RX, pastikan UDP 1234 diizinkan. Cara termudah, jalankan sekali dengan hak admin:

   ```
   tools\setup\setup-ip.cmd --ip 192.168.1.102 --firewall
   ```

   Perintah itu membuat aturan grup `VDLINK` untuk UDP 1234 dan ICMP dari `192.168.1.0/24`. Bila tidak ingin mengubah IP, tambahkan aturan manual:

   ```
   netsh advfirewall firewall add rule name="VDLINK Speedtest" dir=in action=allow protocol=UDP localport=1234
   ```

   Rincian diagnosis dan perbaikan ada di `../firewall/FIREWALL.md`.
3. Jalankan RX lebih dahulu:

   ```
   tools\speedtest\cli-launcher\rx.cmd --port 1234
   ```
4. Jalankan TX:

   ```
   tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 1234
   ```

Ctrl+C menghentikan kedua sisi dengan rapi dan mencetak ringkasan.

### Loopback di satu laptop

```
tools\speedtest\cli-launcher\rx.cmd --bind 127.0.0.1 --port 1234
tools\speedtest\cli-launcher\tx.cmd --peer 127.0.0.1 --port 1234
```

## Port 1234, 9200, dan uji sambil kirim kamera

`1234` adalah port bawaan video dan speedtest. Satu port UDP tidak bisa dipakai dua penerima sekaligus di laptop RX yang sama.

- **Uji kapasitas murni:** jalankan speedtest tanpa video pada port bawaan `1234`.
- **Uji sambil mengirim kamera:** biarkan video di `1234`, pindahkan speedtest ke `9200` di kedua sisi. Buka UDP 9200 di firewall RX lebih dahulu (`../firewall/FIREWALL.md`).

  ```
  tools\speedtest\cli-launcher\rx.cmd --port 9200
  tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102 --port 9200
  ```

- **Hasilnya bukan kapasitas murni.** Bandwidth radio 24 Mbps dipakai bersama, loss bisa naik, dan encode kamera di TX dapat mengganggu pacing. Bandingkan dengan uji sendirian untuk melihat dampaknya.
- Jangan menjalankan receiver video dan receiver speedtest pada port yang sama di laptop RX.

## Mode

| Mode | Cara | Perilaku |
|---|---|---|
| `speedtest` (bawaan) | `--mode speedtest` | Latensi (ping sampai 3 detik), ramp bitrate bertahap sampai loss melewati ambang, sustain pada 80% puncak, lalu ringkasan dan verdict |
| `monitor` | `--mode monitor --rate 8` | Kirim pada laju tetap tanpa batas, grafik live sampai Ctrl+C |

## Multi-peer, siaran, dan mode laju

Beberapa RX dapat diuji oleh satu TX:

```
tools\speedtest\cli-launcher\rx.cmd --bind 0.0.0.0 --port 9201
tools\speedtest\cli-launcher\rx.cmd --bind 0.0.0.0 --port 9202
tools\speedtest\cli-launcher\tx.cmd --peer 192.168.1.102:9201,192.168.1.103:9202
```

Aturan yang dipakai:

- **Aggregate**: `--rate` atau target ramp adalah total untuk semua peer. TX membagi laju menjadi `target / jumlah peer` untuk tiap kiriman.
- **Per-peer**: target berlaku untuk setiap peer. Total radio adalah `target × jumlah peer`; TX memberi peringatan bila melebihi 24 Mbps.
- **Auto worst** (bawaan untuk banyak peer): ramp berhenti bila peer dengan loss terburuk melewati `--loss-threshold`. Semua peer yang dikonfigurasi harus mengirim telemetri segar; bila ada yang belum, TX menahan laju daripada menebak.
- **Auto single/avg**: `single` hanya membaca peer pertama; `avg` merata-ratakan loss peer yang segar. Ini pilihan eksplisit, bukan bawaan.
- **Siaran**: `--broadcast --broadcast-address 192.168.1.255` mengirim satu paket. TX menemukan peer dari telemetri/pong. Siaran tidak menggandakan bitrate; mode `per-peer` pada siaran sama dengan total siaran.

Telemetri dan RTT dilacak per alamat sumber. Untuk loopback beberapa RX di satu laptop, gunakan port berbeda (`9201`, `9202`, ...) karena satu port hanya boleh dipakai satu receiver.

## Parameter TX

| Parameter | Default | Arti |
|---|---|---|
| `--peer` | wajib kecuali `--broadcast` | `IP[:PORT]`; ulangi opsi atau pisahkan koma untuk beberapa RX |
| `--broadcast` | - | Siarkan ke subnet; tidak boleh digabung dengan `--peer` |
| `--broadcast-address` | `255.255.255.255` | Alamat siaran; disarankan alamat subnet, misalnya `192.168.1.255` |
| `--bind` | `0.0.0.0` | Alamat lokal socket |
| `--port` | `1234` | Port UDP tujuan |
| `--payload` | `1316` | Ukuran paket total dalam byte, termasuk header 20 byte |
| `--mode` | `speedtest` | `speedtest` atau `monitor` |
| `--rate` | `8` | Mbps tetap untuk mode monitor |
| `--rate-mode` | `aggregate` | `aggregate` (target total) atau `per-peer` (target tiap peer) |
| `--auto-policy` | `auto` | `auto`, `single`, `worst`, atau `avg`; `auto` memilih `single` untuk satu peer dan `worst` untuk banyak peer/siaran |
| `--duration` | `0` | Batas waktu detik; `0` berarti sampai Ctrl+C atau selesai |
| `--start-mbps` | `1` | Laju awal fase ramp |
| `--step-mbps` | `1` | Kenaikan per langkah ramp |
| `--max-mbps` | `24` | Batas atas ramp, sesuai throughput modul |
| `--step-seconds` | `1` | Lama tiap langkah ramp |
| `--sustain-seconds` | `8` | Lama fase sustain |
| `--loss-threshold` | `2` | Persen loss yang dianggap batas stabil |
| `--reverse` / `--no-reverse` | `--reverse` | Telemetri RX ke TX dan ping dari RX |
| `--plain` | - | Tanpa animasi layar; satu baris per detik |
| `--no-color` | - | Tanpa warna ANSI |

## Parameter RX

| Parameter | Default | Arti |
|---|---|---|
| `--bind` | `0.0.0.0` | Alamat lokal yang didengar; `127.0.0.1` untuk loopback |
| `--port` | `1234` | Port UDP |
| `--duration` | `0` | Batas waktu detik; `0` berarti sampai Ctrl+C |
| `--reverse` / `--no-reverse` | `--reverse` | Kirim telemetri dan ping balik ke TX |
| `--plain` | - | Tanpa animasi layar; satu baris per detik |
| `--no-color` | - | Tanpa warna ANSI |

Dengan `--no-reverse`, RX tetap menjawab ping dari TX agar TX masih bisa mengukur RTT, tetapi RX tidak mengirim telemetri dan tidak mengukur RTT sendiri.

## Tampilan

Saat terminal mendukung ANSI, layar diperbarui 4 kali per detik dengan grafik sparkline `▁▂▃▄▅▆▇█`. Bila output dialihkan ke file atau tidak interaktif, program otomatis memakai mode `--plain`.

Contoh TX:

```
VDLINK Speedtest - TX
Tujuan 192.168.1.102:1234   Mode speedtest   Fase Ramp 7.00 Mbps
Rate aggregate (total)   Auto peer terburuk

TX kirim      :   7.00 Mbps (target  7.00 total)
RX 192.168.1.102:1234:   6.95 Mbps  loss 0.10 %  jitter 1.2 ms  RTT 148.3 ms
Paket TX      : 123456 kiriman / 123456 logis

Mbps  �-?�-,�-��-,�-.�-+�-؃-^�-؃-+�-.�-,�-��-,�-?
```

Contoh RX:

```
VDLINK Speedtest - RX
Bind 0.0.0.0:1234   Peer 192.168.1.101:52000

RX terima     :   6.95 Mbps
Loss window   :   0.10 % (kumulatif 0.08 %)
Jitter        :   1.2 ms
RTT min/avg/max: 142.5/148.6/155.9 ms (est 74.3 ms)
Paket         : 123456

Mbps  ▁▂▃▄▅▆▇█▇▆▅▄▃▂▁
```

## Latensi

- **RTT** diukur dengan ping/pong dan mencakup perjalanan dua arah lewat tautan.
- **Jitter** adalah variasi delay antar paket.
- **Estimasi satu arah = RTT / 2**, ditandai `est`. Ini perkiraan, bukan delay satu arah sejati. Delay satu arah sejati memerlukan jam yang tersinkron di kedua laptop; tanpa itu hasilnya bias.

## Verifikasi

Uji loopback di satu laptop, port bawaan `1234`, durasi singkat:

| Uji | Hasil |
|---|---|
| Monitor 8 Mbps, 8 detik | TX kirim 8.00 Mbps, RX terima 8.00 Mbps, loss 0.00 %, jitter 0.6 ms |
| Monitor 20 Mbps, 8 detik | TX kirim 20.00 Mbps, RX terima 20.00 Mbps, loss 0.00 %, jitter 0.4 ms |
| Speedtest, cap 24 Mbps, langkah 4 | Ramp 1 sampai 24 Mbps, sustain 19.2 Mbps, loss 0.00 %, verdict layak `hq` |
| RTT loopback | sub-milidetik sampai sekitar 10 ms, estimasi satu arah terbaca |
| `--no-reverse` | TX dan RX berjalan, telemetri mati, verdict `tidak dapat dievaluasi tanpa telemetri` |
| `--plain` | Satu baris per detik, tanpa karakter grafik |
| Mode ANSI | Render escape dan sparkline diverifikasi lewat simulasi TTY; belum diuji di terminal interaktif sungguhan |
| Validasi argumen | Port atau payload tidak valid ditolak dengan kode keluar 2 |
| Dua RX pada port sama | Instance kedua ditolak `WinError 10048`, instance pertama tetap jalan |
| Default port | TX dan RX tanpa `--port` memakai `1234`; telemetri dan RTT muncul |
| Override `9200` | Monitor pada `--port 9200` di kedua sisi tetap berjalan |
| Multi-peer aggregate | Dua RX pada `9201`/`9202`; target total 2 Mbps diterima sekitar 1 Mbps per RX, telemetri dan RTT keduanya muncul |
| Multi-peer per-peer | Dua RX; target 2 Mbps per peer, total sekitar 4 Mbps, tiap RX menerima sekitar 2 Mbps |
| Auto worst dua peer | Ramp 0,5 sampai 3 Mbps total, sustain 2,4 Mbps, verdict per-peer 1,5 Mbps (`lr`) |
| Siaran loopback | Satu RX pada `127.255.255.255`; TX dan RX menerima 2 Mbps, telemetri dan RTT muncul |
| Multi-peer RX | Belum didukung; satu RX hanya melacak satu sumber |

## Troubleshooting

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| TX mengirim, RX tidak menerima | Firewall RX memblok UDP | Buka UDP 1234 di RX (`../firewall/FIREWALL.md`), atau ganti `--port` di kedua sisi |
| `RX terima` di TX kosong | Telemetri tidak sampai, atau `--no-reverse` | Pastikan RX berjalan dengan reverse aktif dan port balik tidak diblok |
| Loss tinggi di loopback | Proses lain memakai CPU berat, atau payload terlalu besar | Tutup aplikasi berat, pakai `--payload` bawaan |
| Ramp berhenti terlalu awal | Ambang loss terlalu ketat | Naikkan `--loss-threshold` atau `--step-seconds` |
| Grafik aneh atau karakter rusak | Terminal tidak mendukung ANSI/Unicode | Pakai `--plain` |
| RTT di RX kosong | RX dijalankan dengan `--no-reverse` | Aktifkan `--reverse` agar RX ikut mengukur RTT |
| Port bentrok | Aplikasi lain memakai `1234`, misalnya video | Pindahkan speedtest ke `--port 9200` di kedua sisi, lalu buka UDP 9200 di RX |
| Loss negatif atau aneh | Nomor urut melompat karena restart TX | Mulai ulang kedua sisi bersamaan |

## Batasan

- Pengukuran satu arah untuk data uji; telemetri hanya balik kecil. Uji dua arah sungguhan (unduh/unggah terpisah) belum ada.
- Ramp bergantung pada telemetri. Bila tidak ada telemetri segar, TX menahan laju dan tidak menebak kapasitas.
- Verdict berbasis ambang loss, bukan jaminan kualitas video.
- RX belum menggabungkan beberapa sumber TX pada satu port. Untuk tiga TX ke satu RX, pakai port berbeda per TX atau tambahkan relay.
- Siaran bergantung pada modul yang meneruskan paket broadcast. Perilaku ini belum diverifikasi pada mesh VDLINK; bila gagal, pakai multi-peer unicast.
- Akurasi laju bergantung pada penjadwalan OS. Target rate dihitung kumulatif agar tetap akurat walau ada jitter pengiriman.

## Dokumen terkait

- `testing/`: berkas hasil uji per tanggal, contoh `testing/TEST1-14-12-2026.md`.
- `../firewall/FIREWALL.md`: peta port, cara cek, dan perbaikan firewall.
- `../udp-test/udp-test.py` dan `../udp-test/udp-test.ps1`: uji UDP satu arah tanpa GUI, format header `VDLT` yang sama.
- `../../docs/VLINK-TX.md` dan `../../docs/VLINK-RX.md`: persiapan laptop dan modul.
- `../../README.md`: gambaran proyek dan anggaran bandwidth.
