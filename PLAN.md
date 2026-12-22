# PLAN — go2 camera diagnosis: findings & follow-up updates

Status: **G1–G2 eksekusi berjalan; G3 di Jetson (user); G4 setelah G3.**
Dibuat 2026-12-22 dari diagnosa lengkap kamera RGB Go2 di Jetson Orin Nano
(probe RTP multicast `230.1.1.1:1720`, iface `enP8p1s0`, tanpa menyentuh
sistem robot).

## 1. Ringkasan diagnosa (fakta terverifikasi)

| Properti stream go2 | Nilai terukur | Catatan |
|---|---|---|
| Codec / profile | H.264 High@L4.0, 4:2:0 8-bit | kompatibel dengan semua decoder GCS |
| Resolusi | 1280x720 | = profil `hd` camstream |
| **Frame rate aktual** | **≈ 14,3 fps** | SPS mendeklarasikan 30 (nominal) — bukan laju nyata |
| GOP | 30 frame → keyframe tiap ≈ 2,1 s wall-clock | "GOP = fps" terpenuhi dalam *frame*, tidak dalam detik |
| B-frames | 0 | sesuai kontrak — passthrough tanpa latency reorder |
| Bitrate | ≈ 1,95–1,97 Mbps (dua metode cocok) | jauh di bawah budget 24 Mbps |
| Timestamp RTP | real-time (durasi MP4 ≈ jam dinding) | playback di GCS mulus, tanpa drift |
| Join multicast | `multicast-iface` eksplisit **wajib** | route multicast Jetson default → Wi-Fi (`ip route get 230.1.1.1`) |
| Jitterbuffer | `latency=10` vs `200` → fps identik (14,27 vs 14,32) | **tidak ada frame yang dibuang** — buffer ketat aman |
| Akuisisi input | identik dengan `go2_gstreamer.cpp` (udpsrc/caps/jitterbuffer/depay) | kompatibilitas terkonfirmasi elemen-per-elemen |
| End-to-end TX (camstream) | ✅ Jetson: 20,6 s berjalan, 604 buffer, stop bersih | jalur rtp→mux→udpsink terbukti di hardware |

## 2. Temuan & keputusan

| # | Temuan | Keputusan |
|---|---|---|
| F1 | Laju aktual ≈ 14,3 fps (SPS nominal 30) | **Dokumentasikan** ekspektasi GCS (~14 fps); jangan klaim 30 |
| F2 | Keyframe tiap 30 frame ≈ **2,1 s wall-clock** (bukan 1 s) | **Catatan kontrak** untuk sumber passthrough: "GOP = fps dalam frame; interval wall-clock mengikuti laju publisher". Kriteria "fps > 20" berlaku untuk profil yang di-encode camstream |
| F3 | Tanpa B-frames, ~2 Mbps | **Passthrough final** — re-encode tidak diperlukan |
| F4 | Akuisisi identik dengan `go2_gstreamer` | Tidak ada tindakan; kompatibilitas terkonfirmasi |
| F5 | Route multicast Jetson default → Wi-Fi | `iface` **wajib eksplisit** di config (sudah). Bentuk ad-hoc tanpa iface = jebakan di Jetson → lihat W2 |
| F6 | `reuse=true` belum ada di `udpsrc` rtp | **Ditunda** — baru perlu jika `go2_gstreamer` (topik ROS) dan camstream harus jalan bersamaan; perubahan satu baris + perlu `reuse` juga di sisi go2_gstreamer |
| F7 | `h264parse config-interval`: `-1` (go2_gstreamer) vs `1` (camstream) | **Tetap `1`** — SPS/PPS ≥ tiap 1 s lebih sering daripada per-keyframe (GOP 2,1 s); tidak ada bug |
| F8 | Counter RX pasif tidak berguna (frame dibuang NIC sebelum dihitung sampai ada join) | Metode verifikasi: selalu **sambil join** (`ip maddr`, counter saat pipeline jalan) |
| F9 | Statistik TX menghitung **buffer NAL** (31/s) bukan picture (14,3/s) pada jalur rtp | W5: paksa `alignment=au` (capsfilter) supaya 1 buffer = 1 picture |
| F10 | `--print-argv` engine gst mencetak string per karakter | W4: helper harus menangani argv berbentuk string |
| F11 | RX gagal: memuncak `/root/config/camera-stream.toml` rusak (cwd salah) | Gunakan config repo (`cd` repo / `--config` / `CAMSTREAM_CONFIG`); hapus file liar |
| F12 | `nvv4l2h264enc` absent di JetPack 6.2 (L4T r36.4.7, tanpa DeepStream); `nvvidconv` + `nvv4l2decoder` ada | Encode HW untuk thermal tidak tersedia → `x264enc` software (720x480@25 murah); DeepStream tidak dibutuhkan. Doctor: pesan per-platform (W3) |
| F13 | `scripts/install.sh` gagal PEP 660 di Jetson (pip/setuptools lama) | W1: installer self-healing (upgrade pip/setuptools dulu) |
| F14 | `camstream: command not found` setelah `pip install --user` | W2: cetak baris PATH eksak di akhir installer |

## 3. Work items

### G1 — Dokumentasi (code agent)

- [x] `docs/CONTRACT.md`: kriteria fps > 20 berlaku untuk sumber encode;
      passthrough mengikuti laju publisher (GOP dalam frame).
- [x] `docs/ENGINES.md` § GStreamer/rtp: "Publisher timing facts" (probe
      2026-12-22) + catatan `reuse` (F6) + catatan encoder HW JetPack 6 (F12).
- [x] `docs/ARCHITECTURE.md` § 13: sel matrix go2 rtp ingress.
- [x] `docs/SETUP.md` + `docs/GUIDES.md`: catatan route multicast Wi-Fi →
      `iface` wajib; opsional `ip route add 230.0.0.0/8 dev <iface>`.

### G2 — Work items kode (W1–W5)

- [x] **W5** AU alignment (F9): capsfilter `byte-stream/au` setelah
      `h264parse` di TX (semua branch) dan di RX headless; + test.
- [x] **W4** print-argv (F10): helper menangani argv berbentuk string
      (engine gst) + test.
- [x] **W1** `scripts/install.{sh,ps1}` self-healing PEP 660 (F13): upgrade
      pip/setuptools/wheel sebelum `pip install --user -e .`; deteksi
      `PIP_CONSTRAINT`.
- [x] **W2** installer mencetak baris PATH eksak di akhir (F14).
- [x] **W3** `camstream doctor`: pesan `nvv4l2h264enc` per-platform
      (is_jetson) (F12).

### G3 — Verifikasi end-to-end di Jetson (dijalankan manual di Jetson)

- [x] Config siap: `[sources.go2]` dengan `iface = "enP8p1s0"` (contoh
      config sudah benar).
- [x] Dry-run: argv memuat `multicast-iface=enP8p1s0`.
- [x] TX end-to-end: `tx --source go2 --no-control --dest 127.0.0.1 --engine
      gst` → 20,6 s berjalan, 604 buffer, stop bersih (2026-12-22).
- [ ] RX: `rx --listen --source go2 --port 1234 --headless --record` —
      jalankan dari folder repo (bukan `~`; ada config rusak liar di
      `/root/config/`), ~10 s lalu Ctrl+C.
      CATATAN (2026-12-22): setelah W5, statistik RX menghitung **picture**
      (~14 fps) — bukan lagi 31 buffer/s.
- [ ] `ffprobe` rekaman: h264, 1280x720, fps aktual ≈ 14.
- [ ] Guard: `python3 --version` ≥ 3.10; `camstream: command not found` →
      `export PATH="$HOME/.local/bin:$PATH"` atau `python3 -m camstream …`;
      "GStreamer unavailable" → `scripts/install.sh`.

### G4 — Penutup

- [ ] Update `docs/ARCHITECTURE.md` § 13: sel go2 rtp ingress = tested
      (dengan tanggal + angka probe).
- [ ] Segarkan angka di dokumen ini bila ada perubahan (fps/bitrate bisa
      berbeda antar sesi robot).
- [ ] Push `main`; update pointer submodule di `sdk_ws` bila perlu.

## 4. Acceptance

- [ ] G3 semua kotak tercentang dengan output ffprobe terlampir.
- [ ] Dokumen (G1) konsisten dengan angka probe; tidak ada klaim 30 fps.
- [ ] Suite lokal tetap hijau; tidak ada string/aturan baru yang melanggar
      P2/P6/P7.
- [ ] Tidak ada perubahan pada sistem robot (sesuai batasan diagnosa).
