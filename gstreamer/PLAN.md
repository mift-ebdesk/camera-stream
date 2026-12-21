# GStreamer TX Plan: Multi-camera Go2 ke IP

Dokumen ini adalah konteks kerja untuk implementasi GStreamer TX di `src/camera-stream/gstreamer/`. Gunakan sebagai panduan sebelum menambah kode agar implementasi baru tetap menjadi bagian dari camera-stream dan tidak tercampur dengan node penerima kamera yang sudah ada.

## Tujuan

Buat engine TX di Jetson Orin Nano yang dapat mengambil dua sumber kamera: (1) kamera RGB yang dipublikasikan sebagai native ROS 2 topic oleh companion computer Go2, dan (2) kamera thermal USB webcam. TX mengirim hanya sumber yang diminta RX melalui Ethernet/VDLink. Engine harus mengikuti kontrak bersama di [`../docs/CONTRACT.md`](../docs/CONTRACT.md), sehingga dapat diterima RX camera-stream yang sudah ada, termasuk RX FFmpeg/PyAV.

Alur konseptual:

```text
Go2 companion computer → native ROS 2 topic RGB ─┐
USB thermal webcam ───────────────────────────────┤
                                                  ▼
                                  Jetson TX control + GStreamer
                                  IDLE sampai RX meminta sumber
                                                  │
                                  MPEG-TS/H.264 over UDP
                                    ├─ direct → laptop/PC RX
                                    └─ relay → Raspberry Pi → laptop/PC RX
```

Kamera RGB dan thermal adalah sumber terpisah. Secara default, rencanakan stream terpisah (port/stream identity yang jelas) agar RX bisa memilih RGB, thermal, atau keduanya tanpa harus membongkar satu stream gabungan. Perincian port dan identifikasi stream harus ditentukan konsisten untuk direct dan relay mode.

## Batas integrasi ROS 2

- TX perlu berinteraksi dengan ROS 2 untuk **subscribe** ke native camera topic.
- TX tidak perlu menerbitkan topic ROS 2 baru. Tujuan keluaran adalah jaringan IP/UDP.
- Implementasi boleh berupa executable ROS 2 khusus di submodule `camera-stream`; ia bukan node `go2_controller` dan tidak boleh bergantung pada implementasi `go2_gstreamer` yang ada.
- Jangan menambah dependency atau mengubah `go2_controller` sebagai bagian dari engine ini kecuali kebutuhan integrasi baru disepakati secara terpisah.
- API ROS 2, tipe pesan, nama topic, QoS, dan format payload harus diverifikasi dari interface native Go2 sebelum pipeline final dipilih. Jangan mengasumsikan `/frontvideostream` adalah topic ROS 2 lokal atau bahwa payload-nya dapat langsung dimasukkan ke GStreamer.
- Thermal adalah input kamera USB lokal Jetson, bukan ROS 2 topic, kecuali integrasi aktual menunjukkan sebaliknya.
- TX memiliki kanal kontrol dua arah terpisah dari video. RX meminta `rgb`, `thermal`, atau `both`; kontrol tidak dijalankan oleh GStreamer/FFmpeg, tetapi oleh aplikasi TX/RX. GStreamer hanya menjalankan pipeline media yang diminta.
- Transport fisik kontrol adalah Ethernet melalui VDLink. Harus ada routing dan firewall yang mengizinkan RX mengirim kontrol kembali ke Jetson.
- Dalam relay mode, Raspberry Pi meneruskan video tanpa decode/re-encode. Kanal kontrol juga harus bisa mencapai Jetson (routing atau forwarding yang dirancang); relay video satu arah saja tidak memenuhi kontrol dinamis.

## Hal yang harus diverifikasi sebelum implementasi

1. Untuk RGB, temukan nama, tipe pesan, QoS, encoding, dan aksesibilitas native topic dari companion computer ke Jetson.
2. Tentukan apakah RGB topic membawa frame, H.264, atau format lain; validasi timestamp/framing sebelum memilih jalur GStreamer.
3. Untuk thermal USB, periksa device node, mode capture, format, resolusi, dan FPS yang benar-benar didukung kamera.
4. Pastikan ROS 2 graph antar companion computer dan Jetson bekerja stabil; jangan menganggap topic terlihat hanya karena kedua perangkat berada di VDLink.
5. Verifikasi encoder software/hardware yang tersedia di Jetson dan apakah output mematuhi kontrak.
6. Pastikan pemilihan IP tujuan/credential mengikuti shared tools camera-stream serta mode direct/relay yang dikehendaki.
7. Tentukan port video yang berbeda untuk RGB dan thermal, serta jalur kontrol dua arah dan perilaku saat koneksi terputus.

Jika RGB topic berisi frame, jalurnya subscriber → konversi ke format raw yang didukung → encoder H.264 → `h264parse` → `mpegtsmux` → `udpsink`. Jika berisi H.264, jalur mungkin menghindari decode/re-encode setelah framing, timestamps, codec profile, dan access unit tervalidasi. Thermal USB biasanya masuk melalui elemen capture lokal yang sesuai device dan lalu diencode, tetapi format aktual harus diperiksa. Pilihan elemen GStreamer harus mengikuti data nyata, bukan asumsi.

## Mode IDLE dan kanal kontrol RX → TX

Saat proses TX dimulai, TX masuk **IDLE**: control service aktif, tetapi pipeline video tidak mengirim stream. RX terhubung melalui kanal kontrol aplikasi dua arah di Ethernet VDLink. RX mengirim pilihan kamera; TX memvalidasi permintaan, menyalakan pipeline yang diperlukan, lalu mengirim balasan status. Perubahan pilihan saat runtime dapat mengaktifkan/menonaktifkan pipeline terkait.

Perintah konseptual:

| Permintaan RX | Perilaku TX |
|---|---|
| `rgb` | Aktifkan dan kirim RGB saja |
| `thermal` | Aktifkan dan kirim thermal saja |
| `both` | Aktifkan dan kirim dua stream |
| stop/none (jika disediakan) | Hentikan stream video dan kembali IDLE |

TCP merupakan kandidat awal untuk control service karena memberi koneksi dua arah dan batas pesan yang jelas, tetapi protokol final belum dipilih. Jangan mengirim command kamera melalui pipeline media. Kontrol dan video memiliki kanal/port terpisah.

Perlu dirancang secara eksplisit:

- autentikasi/validasi minimal dan format command/status;
- siapa yang berwenang saat beberapa RX tersambung dan meminta pilihan berbeda;
- timeout, reconnect, heartbeat, serta perilaku saat control link putus;
- apakah TX kembali ke IDLE atau mempertahankan stream terakhir setelah disconnect;
- bagaimana kontrol melewati Raspberry Pi pada relay mode;
- apakah channel kontrol langsung RX↔Jetson bisa dirutekan lewat VDLink atau perlu control forwarding pada Pi.

Jika hanya satu RX dipakai, kebijakan awal dapat satu koneksi kontrol aktif. Jangan menetapkan kebijakan multi-RX tanpa keputusan eksplisit.

## Kontrak output wajib

Semua output harus memenuhi [`../docs/CONTRACT.md`](../docs/CONTRACT.md):

- H.264 dengan pixel format `yuv420p` (`I420` pada jalur raw GStreamer).
- Tanpa audio dan tanpa B-frame.
- MPEG-TS melalui UDP dengan `pkt_size=1316`.
- Port default `1234`.
- Keyframe setiap satu detik; GOP mengikuti FPS kecuali dioverride.
- Pilihan encoding default setara `libx264`, `veryfast`, dan zerolatency bila encode software digunakan.
- Mendukung pilihan tujuan unicast/broadcast sesuai kontrak; jangan mencampur kedua mode.
- Satu encode dapat dipakai untuk beberapa tujuan unicast dengan duplikasi paket; total bitrate bertambah menurut jumlah tujuan.

Jangan gunakan RTP, RTSP, WebRTC, atau port 1720 untuk output TX ini; kontrak menetapkan MPEG-TS/UDP. Port 1720 adalah bagian dari jalur kamera Go2 yang digunakan node `go2_controller`, bukan port output camera-stream. Bila kedua kamera aktif, bitrate total di VDLink adalah jumlah bitrate stream aktif (ditambah overhead jaringan); ketika hanya satu kamera diminta, pipeline kamera lain harus berhenti mengirim agar bandwidth-nya tidak terpakai.

## Parameter TX yang diharapkan

Ikuti antarmuka dan aturan yang sudah dipakai engine FFmpeg camera-stream sejauh masuk akal:

- pilihan kamera/topic native dan opsi profil (`lr`, `hd`, `max`, `custom`) bila relevan untuk tipe sumber;
- `--dest` berulang atau mode broadcast sesuai kontrak;
- bitrate, GOP, resolusi, dan FPS dengan perilaku override yang konsisten dengan CONTRACT;
- default destination port 1234;
- credential IP dari `templates/credential/ips.env` melalui loader bersama, tanpa menyimpan IP privat di kode;
- validasi input dan pesan error yang mudah ditindaklanjuti.

Sediakan pemilihan sumber `rgb`, `thermal`, atau `both` sebagai state runtime yang dikendalikan kanal kontrol RX. Jangan menyalin opsi perangkat webcam secara membabi buta untuk RGB: sumber RGB adalah ROS 2 native topic; thermal adalah device USB dan dapat memerlukan opsi capture sendiri. Profil/resolusi/FPS perlu dapat berbeda per kamera bila sumber memiliki kemampuan berbeda.

## Alur proses TX yang direncanakan

1. Baca argumen/config jaringan dan opsi untuk kedua kamera, lalu siapkan ROS 2 subscriber dan capture thermal.
2. Mulai control service Ethernet; status awal `IDLE`, pipeline video belum aktif.
3. Terima command RX `rgb`, `thermal`, atau `both`; balas status/errored source dengan jelas.
4. Aktifkan hanya pipeline yang diminta. Validasi pesan/timestamp/format RGB serta mode capture thermal.
5. Batasi antrean agar beban RX/jaringan tidak membentuk latensi dan penggunaan memori tak terbatas.
6. Encode/remux sesuai jenis payload, buat MPEG-TS per sumber, dan kirim UDP ke tujuan/port yang ditetapkan.
7. Saat command berubah, mulai/stop pipeline yang relevan dengan shutdown terkontrol; kamera yang tidak dipilih tidak boleh mengonsumsi bitrate video.
8. Untuk relay mode, kirim stream ke Raspberry Pi atau gunakan tujuan sesuai routing. Pi meneruskan datagram tanpa mengubah MPEG-TS.
9. Tangani disconnect, error ROS/capture/pipeline, dan kegagalan jaringan; definisikan state setelah kontrol putus dan hentikan resource dengan bersih.
10. Log state, sumber aktif, format, tujuan, bitrate/profil, serta error tanpa mencetak credential sensitif.

## Lokasi dan pemisahan komponen

Implementasi TX baru ditempatkan di `gstreamer/tx/`. Dokumentasi penggunaan TX diletakkan di folder TX tersebut. Pertahankan batas berikut:

- `gstreamer/tx/`: subscriber RGB, capture thermal, control service, pipeline TX GStreamer, CLI/launcher, dan dokumentasi TX.
- `ffmpeg/`: implementasi engine FFmpeg yang sudah ada; gunakan sebagai rujukan CLI dan perilaku kontrak.
- `tools/config/` dan `templates/`: konfigurasi bersama yang sudah ada; gunakan loader/profil/credential jika sesuai.
- `go2_controller`: node yang sudah ada untuk menerima stream UDP Go2 dan menerbitkan `CompressedImage`; jangan menganggapnya sebagai library sumber untuk TX native topic.

Folder `gstreamer/README.md` saat ini menyebut GStreamer sebagai placeholder. Setelah implementasi dibuat, README tersebut perlu diperbarui agar layout dan status aktual jelas.

## Verifikasi penerimaan

Sebelum menyatakan TX selesai, pastikan:

1. Source RGB benar-benar native Go2 dan diterima di Jetson; source thermal USB berhasil dicapture.
2. TX dapat dijalankan tanpa node `go2_controller` dan masuk IDLE tanpa mengirim video.
3. RX dapat mengontrol TX melalui Ethernet VDLink untuk mode RGB, thermal, dan both.
4. Pada mode satu kamera hanya stream terpilih yang keluar; pada both kedua stream dapat diterima bersamaan.
5. Uji direct Jetson→laptop dan relay Jetson→Pi→laptop berhasil dengan RX FFmpeg.
6. RX/`ffprobe` melaporkan H.264 pada resolusi terpilih; FPS loopback melampaui 20 untuk profil yang diuji sesuai contract.
7. Tidak ada audio, B-frame, atau transport menyimpang; ukuran paket/port mengikuti contract.
8. Uji kontrol putus/reconnect, pipeline stop/start, dan relay dua stream tidak meninggalkan pipeline aktif yang tak diminta.
9. Ukur bitrate gabungan, frame drop, dan kestabilan pada VDLink untuk mode satu dan dua kamera.

## Hal yang belum diputuskan

Nilai berikut belum diketahui dari dokumentasi project dan harus ditentukan melalui inspeksi interface/runtime atau diskusi sebelum implementasi final:

- nama dan tipe native camera topic serta apakah dapat diakses sebagai ROS 2 topic di host TX;
- QoS, encoding, framing, timestamp, dan resolusi/FPS aktual;
- device path, format capture, resolusi/FPS kamera thermal USB;
- dukungan zero-copy atau jalur H.264 tanpa re-encode;
- encoder Jetson yang tersedia dan kompatibel untuk tiap sumber;
- protokol/port kanal kontrol, autentikasi, timeout/reconnect, dan kebijakan multi-RX;
- port/identitas stream RGB dan thermal;
- routing kanal kontrol saat relay melalui Raspberry Pi;
- pemetaan opsi profil ke karakteristik RGB native dan thermal.

## Implementasi pembanding (bukan sumber TX ini)

`src/go2_controller/src/go2_gstreamer.cpp` adalah receiver jalur lain: ia menerima RTP/H.264 multicast pada `230.1.1.1:1720`, mendekode ke frame BGR, lalu memublikasikan JPEG sebagai `/frontcamera/compressed`. Kode itu menjelaskan jalur kamera ROS yang sudah ada, tetapi bukan implementasi TX camera-stream dan bukan kontrak output untuk rencana ini.

## Skenario deployment

```text
Direct:
Go2 companion (ROS 2 RGB) + USB thermal
  → Jetson Orin Nano (TX; IDLE sampai dikontrol RX)
  → VDLink
  → laptop/PC (RX + UI pemilihan RGB/thermal/both)

Relay/hop:
Go2 companion + USB thermal
  → Jetson Orin Nano (TX)
  → VDLink/mesh
  → Raspberry Pi (datagram relay, tanpa transcode)
  → VDLink/mesh
  → laptop/PC (RX)

Kanal kontrol RX → Jetson harus tersedia pada dua mode; pada relay mode,
routing/forwarding kontrol lewat Pi harus dirancang terpisah dari video.
```
