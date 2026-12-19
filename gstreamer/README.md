# Engine GStreamer

Folder ini disiapkan untuk implementasi engine GStreamer. Saat ini belum ada kode; hanya kerangka folder `tx/`, `rx/`, dan `relay/`.

## Rencana struktur

Setiap peran nantinya mengikuti bentuk yang sama dengan engine FFmpeg:

```text
gstreamer/
├── README.md
├── tx/       # pipeline kirim kamera
├── rx/       # pipeline terima/tampil/rekam
└── relay/    # penerusan MPEG-TS/UDP
```

Kontrak yang wajib diikuti ada di [`docs/STREAM-CONTRACT.md`](../docs/STREAM-CONTRACT.md): H.264 `yuv420p`, tanpa audio, tanpa B-frame, MPEG-TS/UDP, `pkt_size=1316`, port `1234`, keyframe tiap 1 detik.

## Contoh TX Jetson (belum diuji)

FFmpeg bawaan Jetson umumnya tidak punya encoder hardware. Contoh pipeline GStreamer untuk TX:

```sh
gst-launch-1.0 v4l2src device=/dev/video0 ! \
  video/x-raw,width=1280,height=720,framerate=30/1 ! \
  nvvidconv ! nvv4l2h264enc bitrate=3000000 insert-sps-pps=true iframeinterval=30 ! \
  h264parse config-interval=1 ! mpegtsmux ! \
  udpsink host=192.168.1.102 port=1234 sync=false
```

## Verifikasi

Belum ada yang dapat diverifikasi. Setelah implementasi dibuat, TX GStreamer harus dapat diterima RX FFmpeg dan sebaliknya.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `gst-launch-1.0` tidak ditemukan | Pasang paket GStreamer untuk platform target |
| Encoder hardware tidak tersedia | Periksa dukungan `nvv4l2h264enc` atau encoder lain di perangkat |
