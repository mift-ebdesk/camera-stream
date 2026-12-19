# Kontrak stream VDLINK

Dokumen ini adalah sumber tunggal untuk format stream, profil, port, dan aturan perilaku yang wajib dipenuhi semua engine (`ffmpeg/` dan `gstreamer/`).

## Tujuan

Memastikan TX dari engine mana pun dapat diterima RX dari engine mana pun, serta menjadi acuan bersama untuk relay, speedtest, dan udp-test.

## Prasyarat

- Paham pembagian peran: TX mengambil gambar dan mengirim, RX menerima dan menampilkan/merekam, relay meneruskan.
- Modul VDLINK bekerja sebagai tautan Ethernet Layer 2 transparan dengan throughput maksimum 24 Mbps per node.

## Kontrak video

| Item | Nilai wajib |
|---|---|
| Codec | H.264, pixel format `yuv420p` |
| Audio | Tidak ada |
| B-frame | Tidak ada (`-bf 0`, `tune=zerolatency`) |
| Pembungkus | MPEG-TS |
| Transport | UDP, `pkt_size=1316` |
| Port tujuan bawaan | `1234` |
| Keyframe | Tiap 1 detik; GOP = fps kecuali diatur lain |
| Encoding | `libx264`, `preset=veryfast`, `sc_threshold=0` |
| Stream map | Video saja (`-map 0:v:0`) |

## Profil

| Profil | Resolusi | FPS | Bitrate | GOP |
|---|---|---|---|---|
| `lowlatency` (default) | 1280x720 | 30 | 3 Mbps | 30 |
| `hq` | 1920x1080 | 30 | 8 Mbps | 30 |
| `lr` | 640x360 | 30 | 1 Mbps | 30 |

- `--bitrate` (kbps) mengalahkan bitrate profil; `0` berarti ikut profil.
- `--gop` mengalahkan GOP bawaan; `0` berarti ikut fps.
- Bila Channel Bandwidth modul 5 MHz, hindari profil `hq`.
- Bitrate dihitung per stream. Total unicast = bitrate x jumlah tujuan. Jaga total di bawah 24 Mbps.

## Multi-tujuan dan siaran

- TX dapat mengirim ke beberapa tujuan unicast (`--dest` diulang atau dipisah koma) atau satu siaran subnet (`--broadcast` + `--broadcast-address`).
- `--dest` dan `--broadcast` saling eksklusif.
- Multi-unicast memakai satu encode dan menggandakan paket; total bitrate bertambah sesuai jumlah tujuan.
- Siaran memakai satu stream ke alamat broadcast subnet. Penerusan broadcast oleh mesh VDLINK belum terverifikasi; bila gagal, gunakan multi-unicast.

## Perilaku RX

- Mendengarkan `udp://<bind>:<port>`; `--bind 0.0.0.0` diperlukan untuk menerima siaran.
- Decode H.264, tampilkan, opsional headless, opsional fullscreen.
- Rekam hanya di RX, dengan stream copy MP4 tanpa encode ulang.
- Rekaman dengan nama file saja (tanpa folder) disimpan di `ffmpeg/rx/record/` relatif root modul. Path yang memuat folder, path absolut, atau awalan `~` dianggap eksplisit dan dipakai apa adanya.
- Direktori rekaman dapat dialihkan dengan `CAMERA_STREAMER_RECORD_DIR`; path relatif override dihitung dari root modul.
- Buffer kecil untuk latensi rendah (`--probesize 32`, `--analyzeduration 0`, `--framedflags low_delay`, `--framedrop` pada ffplay).

## Perilaku relay

- Relay meneruskan datagram MPEG-TS/UDP tanpa decode atau encode ulang.
- `--source` wajib: hanya paket dari IP sumber itu yang diteruskan.
- Tujuan unicast dibatasi ke alamat IPv4 privat atau loopback. `--broadcast` memakai `--broadcast-address`.
- Payload yang bukan MPEG-TS ditolak. Relay mencegah loop balik ke dirinya sendiri.
- Program relay memakai nama pendek `rly` di folder `ffmpeg/relay/`.

## Alat bantu

- `tools/udp-test/`: uji UDP satu arah dengan laju tetap; header 20 byte `VDLT`, hitung loss dari nomor urut.
- `tools/speedtest/`: uji throughput dengan telemetri balik, loss, jitter, RTT, mode `speedtest` (ramp otomatis) dan `monitor` (laju tetap). Slot hasil otomatis ada di `tools/speedtest/result/`; lokasinya dapat dialihkan dengan `CAMERA_STREAMER_RESULT_DIR` (path relatif dihitung dari root modul).
- `tools/setup/`: mengatur IP statis, mengosongkan gateway/DNS, dan opsional membuat aturan firewall grup `VDLINK`.
- `tools/firewall/`: dokumentasi diagnosis firewall; alat pemeriksaan dapat ditambahkan kemudian.

## Verifikasi

- TX dan RX dari engine berbeda harus saling menerima stream.
- Loopback `127.0.0.1` harus menghasilkan fps RX di atas 20 untuk semua profil.
- `ffprobe` pada hasil rekaman melaporkan `h264` dengan resolusi sesuai profil.

## Troubleshooting

| Gejala | Periksa |
|---|---|
| RX tidak menampilkan video | Codec/format stream, port, `--bind`, firewall |
| Video lambat tampil | Nilai `--probesize` dan `--analyzeduration` |
| Rekaman rusak | Hentikan RX dengan Ctrl+C agar MP4 selesai |
| Siaran tidak diterima | Coba multi-unicast; penerusan broadcast mesh belum terverifikasi |
