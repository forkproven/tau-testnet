# Tau B01 forkproven — penutup material P0/P1 (build)

Tree: `b01-index-update2-2026-12-10/tree-combined` (fix DB + proof
RPC sudah masuk; baseline dinyatakan 87 passed / 3 skipped /
2 failed, dua kegagalan = tes calendar horizon). Interpreter
`venv314-twonode`. Sumber: `b01-p0-horizon-repr-2026-12-11/REPORT.md`
+ `b01-p1-adversarial-2026-12-11/REPORT.md`. Tidak ada yang
diposting.

## Vonis ringkas

Keempat item terbangun, kecil, dan teruji; tidak ada item yang
berhenti sebagai proposal. Regresi file payout/B01/K-05 penuh:
**115 passed / 27 skipped / 0 failed** (`regression.out`, 370 dtk;
termasuk 16 tes baru `tests/test_payout_p01_closures.py` dan dua
tes calendar yang sebelumnya gagal). Sesudah satu guard 2 baris
terakhir (arrival `rule_offers` None), subset tes baru + calendar
dijalankan ulang: 21 passed. Probe terukur: `probe/probe.py` →
`probe/probe.out`, exit 0. Patch terverifikasi diterapkan bersih
ke salinan tree asal: `fix.patch`.

Berkas diubah: `consensus/payouts.py`, `consensus/engine.py`,
`consensus/facade.py`, `tests/test_payout_calendar_vectors.py`
(rescope flow), `tests/test_payout_triggers.py` (asersi template),
baru `tests/test_payout_p01_closures.py`.

---

## 1. Satu meter total keluarga payout: 256/blok

`PayoutEvalMeter` (`consensus/payouts.py`): sweep + pull +
submitted + arrival berbagi total **256 evaluasi/blok**. Keluarga
loop (pull/submitted/arrival, berjalan sebelum sweep) dibatasi
**128**, menyisakan reserve 128 untuk sweep blok-akhir — bentuk
"128 sweep reserved + 128 loop" dari laporan P1, dipilih atas
meter polos tanpa reserve karena loop berjalan duluan: banjir
submitted tiap blok akan menggeser clock keluar periodenya
(period terlewat tidak pernah catch-up). Sweep tetap dibatasi
sub-cap lamanya 128 langkah + total meter; deferral lewat cursor
persisten yang sudah ada, due point tidak dikonsumsi.

Semantik penolakan, semua bernama, pays-once utuh:

- **Submitted/pull**: ditolak sebelum evaluasi, alasan receipt
  menyebut meter + "settlement id unburned, retry in a later
  block" (pull menambah due period ditinggal ke sweep/blok
  berikut). Id yang sama settle di blok berikut, dan hanya sekali
  (tes engine).
- **Arrival**: kredit tetap berdiri, route tidak settle apa pun,
  log receipt bernama "arrival deferred: payout evaluation meter
  exhausted … arrival id unburned". Dinyatakan apa adanya: tidak
  ada mekanisme retry arrival (tx kredit tidak bisa masuk dua
  kali), jadi penolakan meter = routing kredit itu hilang, bukan
  tertunda; yang dijaga adalah tidak ada double-pay dan tidak
  ada keheningan.
- **Sweep**: defer via cursor, bukan skip/missed.
- Penghitungan konservatif: langkah yang diterima meter dihitung
  walau clause kemudian menolak. Grant evaluation bukan keluarga
  payout dan tidak masuk meter ini. `MAX_PULL_STEPS_PER_BLOCK`
  (128) dipertahankan sebagai konstanta; pull kini dihitung meter
  loop yang angkanya sama.

Tes: unit meter (128 loop → loop ditolak, 128 sweep → total 256,
keduanya ditolak); engine satu blok dengan meter diperkecil
(loop 1/total 2): submitted pertama settle, kedua ditolak bernama
+ id tidak di buku, sweep tetap menembak clock dari reserve,
retry blok berikut settle sekali; arrival meter-0; pull meter-0
ditinggal ke sweep yang menembak di blok yang sama.

## 2. Payee read slice-before-build + cap panjang cursor

- `PayoutBook.payments_to_page`: scan record menghitung match,
  hanya entri halaman ini yang dimaterialisasi (dict + salinan
  legs). Urutan entri sama persis `payments_to` (owner, lalu
  settle order); offset = jumlah entri = halaman kosong terakhir,
  offset lewat = malformed, seperti sebelumnya.
- `TipAdmissionView.get_payout_payments_page` (jalur persisted):
  bentuk yang sama atas baris yang sudah diambil untuk digest
  cursor — tiap baris di-parse sekali, `records_scanned` dari
  pass yang sama. Tiga pass + bangun-semua-entri hilang; digest
  cursor tetap meng-hash `records_json` (pengikat cursor, satu
  pass atas byte).
- Cap cursor: `MAX_PAYMENTS_CURSOR_HEX_LEN = 462`, dicek sebelum
  hex-decode. 462 = cursor terpanjang yang bisa diterbitkan
  (offset pada maksimum entri 4.096×512; terverifikasi probe).

Terukur probe (sampel 256×512 all-hit, root hangat, median 5,
mesin bersama): halaman 100 lama (bangun semua lalu slice)
2,283 dtk → baru 0,061 dtk (**37,5×**; run sebelumnya 26,7× —
varians mesin, orde sama); payee absen 0,042 dtk. Aritmetika
4.096×512: ±36,5 dtk/halaman → ±0,97 dtk/halaman. Dinyatakan:
paginasi penuh tetap O(halaman × scan); cursor posisi-scan (v2)
tidak dibangun di item ini.

Tes: kedua jalur halaman (limit 7, cursor berantai) sama persis
oracle daftar penuh `payments_to`/`get_payout_payments`, termasuk
match/miss berselang; cap cursor di tepi 462/464.

## 3. Cap id submitted + bound representability + overflow-refuse pacing

- **Id submitted**: ≤128 char, printable ASCII tanpa `"` dan `\`
  (dua karakter yang di-escape JSON), di `parse_payout_execute`
  yang dipakai admission dan apply bersama. 128 char = tepat
  128 byte canonical per salinan (record + key), jadi envelope
  2,08 GB adalah bound absolut; id kontrol 128 char yang dulu
  mengembang +640 B/salinan (probe: key canonical 877 B vs
  237 B) kini ditolak bernama. Spasi tetap legal. Id non-ASCII,
  tab, quote, backslash ditolak — dinyatakan sebagai penolakan
  id yang sebelumnya legal. Kunci yang sudah settle tidak disentuh.
- **Bound install** (`validate_payout_shape`): `max_per_execution
  ≤ 67.108.860` (4 leg bv[24]), `max_per_period ≤ 16.777.215`
  (feed i26 eksak), `max_total ≤ 2^64−1` (feed i29), plus
  `anchor_ts ≤ 253402300799` dari laporan P0. Dinyatakan:
  invariant lama `max_per_period ≥ max_per_execution` membuat
  bound efektif per-execution = 16.777.215; plafon 4-leg adalah
  cap representability yang ditolak bila dilewati.
- **Gross**: `0 ≤ gross ≤ 16.777.215` di parse (admission +
  apply identik; apply sebelumnya tidak memeriksa negatif).
- **Held-in**: settlement yang mengambil held melewati
  16.777.215 ditolak bernama di `check_execution` (semua jalur
  engine, sebelum staging) + backstop di `PayoutBook.settle`.
  Draw keluar tidak pernah ditolak bound ini. Jebakan held tepat
  2^24 terbaca 0 mustahil untuk instalasi baru.
- **Overflow-refuse pacing**: `pacing_feed_overflows(spent,
  gross)` = spent+gross ≥ 2^24 → ditolak sebelum evaluasi di
  ketiga jalur. Submitted: bernama, id unburned, retry periode
  berikut (tes engine: gross 200 ditolak, id sama gross 100
  settle). Clock: penolakan mengonsumsi due point sebagai
  missed/retry, bukan skip record (tes engine, spent legacy
  2^24). Arrival: kredit berdiri, route kosong, log bernama, id
  unburned. Pull yang ditolak pacing ditinggal ke sweep, yang
  menolaknya sebagai missed di blok yang sama — spent tidak
  turun dalam periode, jadi firing periode itu memang tidak bisa
  lolos guard pacing mana pun.
- **Clamp feed defensif + template** (penutup terkecil laporan
  P0): `payout_values` mensaturasi feed bv[24] i2/i26/i31 ke
  16.777.215 — untuk instalasi baru clamp tidak pernah menyala
  (semua feed eksak oleh bound di atas); untuk row legacy ia
  mengubah wrap menjadi saturasi, dinyatakan sebagai perubahan
  perilaku deterministik. Gross tidak di-clamp (ditolak di
  parse). Template contoh 20%/5% diganti bentuk divisi eksak
  `i1/5` / `i1/20` (bentuk multiply-first wrap dari gross
  838.861); asersi template di `test_payout_triggers.py`
  diperbarui mengikuti. Clause bukti tidak disentuh.

Tes tepi persis di tiap bound (diterima di maksimum, ditolak di
maksimum+1), charset id, held-in di `check_execution` + `settle`,
pacing unit + engine.

## 4. Horizon per kind + rescope calendar + renewal carry-over

- `MAX_CLOCK_HORIZON_PERIODS_BY_KIND = {day: 208, week: 208,
  month: 299}`, dibaca gate install dan backstop
  `clock_due_period`; pesan error menyebut angka kind-nya
  ("299 periods for period_kind 2"). Nama lama
  `MAX_CLOCK_HORIZON_PERIODS = 208` dipertahankan. Row lama tanpa
  `installed_period` tetap tidak ter-bound, seperti sebelumnya.
  Probe: day/week end 208 diterima, 209 ditolak; month 299
  diterima, 300 ditolak. Envelope storage worst-case tidak naik
  (300 firing < cap 512 records).
- **Rescope tes calendar** (tes kita): flow
  `test_monthly_vectors_flow_through_standing_payment_settlement`
  dari end 4799 → end 299, lompat ke period 299; grid helper
  62 jadwal × 4.800 periode s.d. Des 2399 tidak disentuh.
  Tes dense 300 periode/25 tahun lolos apa adanya. Keduanya
  hijau di regresi.
- **Renewal carry-over satu clock-id**: terbangun, kecil.
  `PayoutBook.install` saat mengganti rule yang sudah **membayar**
  (record verdict paid/refund) periode berjalannya men-seed
  `clock:<rule_id_baru>:<periode_berjalan_baru>` ids-only ke row
  baru: renewal dini tidak double-pay, periode berikut menembak
  normal, renewal di expiry+1 tidak terpengaruh, skip/missed
  tidak membawa apa-apa, reinstall terms identik di periode
  terbayar juga tidak refire. Semua teruji book-level + probe.
  Dinyatakan tetap terbuka: gap renewal telat (periode terlewat
  tidak catch-up), reset pays-once submitted/arrival per
  instalasi, dan drain held sebelum expiry (replace/remove
  ditolak selama held > 0) — tidak digabung diam-diam.

## Yang tidak dibangun / batas pengukuran

- Cache proof-generation + tier RPC proof: di luar item tugas;
  tidak disentuh.
- Cursor v2 posisi-scan dan indeks payee: tidak dibangun;
  paginasi penuh tetap O(halaman × scan) walau per halaman kini
  ±0,97 dtk aritmetika di cap shape.
- Meter arrival: penolakan = routing hilang (di atas), bukan
  antrean tertunda; mengubahnya jadi tertunda butuh state antrean
  baru dan dinyatakan sebagai keputusan desain terpisah.
- Probe book-level + tes engine harness scripted; tidak ada run
  evaluator native baru untuk wrap bv[24] (perilaku truncasi dari
  catatan `tau_defs` + aritmetika modulo, seperti laporan P0).
- Angka waktu probe di mesin bersama; rasio lama/baru yang
  diklaim, bukan absolutnya.

## Artefak

- `fix.patch` — diff tree asal → tree terbangun (6 berkas,
  termasuk tes baru), terverifikasi `patch -p1` bersih +
  hasil identik tree.
- `probe/probe.py`, `probe/probe.out` — probe terukur, exit 0.
- `regression.out` — 115 passed / 27 skipped / 0 failed
  (`tests/test_payout*.py tests/test_b01*.py tests/test_k05*.py`).
