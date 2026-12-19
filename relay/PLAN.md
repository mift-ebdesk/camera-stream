# Rencana relay video UDP

## Tujuan dan cakupan

Menambahkan relay aplikasi pada laptop B untuk meneruskan MPEG-TS/UDP dari TX A ke RX C. Relay meneruskan datagram tanpa decode/encode ulang. `--check` opsional menampilkan salinan stream masuk pada laptop B; relay tidak membuka kamera B.

Lokasi fitur adalah `relay/` di root proyek. Launcher Windows dan Linux meneruskan opsi ke satu implementasi Python agar perilakunya sama.

## Rencana kerja

1. **Menetapkan CLI dan batas jaringan**
   - Port masuk default `1234`, bind default `0.0.0.0`.
   - Wajib membatasi sumber dengan `--source`.
   - Mode default unicast memakai `--dest`; `--broadcast` memakai `--broadcast-address` dan eksklusif dengan unicast.
   - Tujuan memakai port `1234` secara default; `IP:PORT` dapat mengubah port per tujuan.
2. **Membangun forwarding**
   - Validasi payload MPEG-TS, teruskan UDP tanpa transcode, tampilkan statistik, dan hentikan bersih.
   - Implementasikan `--check` melalui salinan loopback dan `ffplay` pada port preview terpisah.
3. **Menyediakan cara menjalankan**
   - Windows: `relay.cmd` dan `relay.ps1`.
   - Linux: `relay.sh`.
   - Python langsung: `relay/program/python/relay.py`; tidak memerlukan paket pip.
4. **Memverifikasi dan mendokumentasikan**
   - Uji dry-run, validasi paket, forwarding unicast loopback, dan siklus hidup preview lokal.
   - Catat Linux dan mesh VDLINK sebagai belum diuji sampai ada hasil perangkat nyata.

## Hasil aktual

- Implementasi dan dokumentasi utama dibuat.
- Dry-run Windows unicast dan broadcast lulus.
- Uji UDP MPEG-TS sintetis pada loopback berhasil meneruskan datagram tanpa perubahan.
- Uji siaran lokal ke `127.255.255.255` berhasil; ini tidak membuktikan forwarding broadcast lewat mesh radio.
- `--check` berhasil menjalankan dan menutup preview `ffplay` pada uji sintetis; tampilan video tidak diperiksa secara visual.
- Sintaks launcher Bash lulus pemeriksaan Git Bash.
- Linux/Jetson dan forwarding lewat mesh radio belum diuji. Git Bash di Windows tidak memiliki `python3`, jadi launcher Linux tidak diuji saat runtime.
