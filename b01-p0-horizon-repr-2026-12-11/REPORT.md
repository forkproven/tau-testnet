# Tau B01 P0 — horizon 208 vs bulanan 300 periode & representability/overflow

Audit terukur, read-only terhadap
`b01-index-update2-2026-12-10/tree-combined`, interpreter
`venv314-twonode` (Python 3.14.9). Probe book-level:
`probe/probe.py`, keluaran `probe/probe.out`. Tidak ada tree yang
diubah, tidak ada yang diposting.

## Vonis ringkas

1. **Konflik horizon nyata dan terukur.** Cap install 208 periode
   menolak `end_period_index=299` (300 pembayaran bulanan / 25 tahun)
   dan `4799` (vektor kalender s.d. Des 2399) dengan nama error yang
   sama yang menggagalkan 2 tes calendar-flow di regresi 70 passed /
   3 skipped / 2 failed. Penutup terkecil yang tidak menaikkan
   envelope storage worst-case: **horizon per period-kind**
   (day 208, week 208, **month 299**), tes flow di-rescope ke dalam
   horizon, dan jendela renewal yang aman didokumentasikan +
   satu-id carry-over untuk mencegah double-pay renewal dini.
   Horizon 600 periode bulanan **tidak berguna untuk pembayaran
   padat**: cap 512 records menghentikan pembayaran ke-513 jauh
   sebelum horizon tercapai.
2. **Overflow bv[24] tidak menembus cap node, tapi mengalahkan
   kebijakan clause pemilik.** Leg selalu terikat cap Python-int
   node; yang wrap adalah feed clause (i1/i2/i26/i31 mentah tanpa
   clamp) dan aritmetika clause. Akibat terukur: pacing guard
   `i26+i1<=150` lolos lewat wrap, template persentase bawaan
   membayar leg salah mulai gross 838.861, dan held tepat 2^24
   terbaca 0 sehingga refund tidak pernah menembak dan dana
   terjebak di belakang penolakan replace/remove. Penutup terkecil:
   **bound di install + bound gross + bound held-in + clamp feed
   defensif + overflow-refuse pada pacing**, tanpa mengubah clause
   bukti 1.809 B sama sekali. Widening feed ke bv[64] ditolak
   sebagai penutup terkecil: ia mematahkan pengetikan clause bukti
   dan tetap tidak menaikkan leg maksimum (output bv[24]).

---

## 1. Horizon install 208 vs pembayaran bulanan 300 periode

### 1.1 Fakta terukur

Semantik cap (`consensus/payouts.py:123, validate_payout_shape`,
backstop `clock_due_period`): `end_period_index <= install_period +
208`, inklusif. Jadi cap 208 = **209 due period** (0..208), bukan
208 pembayaran. Probe §1:

| Install bulanan, install period 0 | Hasil |
|---|---|
| `end_period_index=208` | diterima (209 firing padat, ±17,4 tahun) |
| `end_period_index=209` | ditolak: "end_period_index exceeds the install horizon cap (208 periods)" |
| `end_period_index=299` (300 firing, 25 tahun) | ditolak, error sama |
| `end_period_index=4799` (vektor s.d. Des 2399) | ditolak, error sama |
| `max_fires=300` / `max_total=10^9` | install diterima, tapi backstop membuat clock inert sesudah period 208 (`due@209=None`) — end condition lain tidak mengelak horizon |

Dua kegagalan regresi persis dua baris terakhir tabel itu:
`test_monthly_31st_dense_drive_25_years_through_the_flow`
(end 299) dan `test_monthly_vectors_flow_through_standing_payment_settlement`
(end 4799, hanya 3 firing aktual per jadwal — sisanya dilewati,
tidak pernah catch-up). Vektor helper kalender di file yang sama
tetap lolos; yang bertabrakan adalah **span otorisasi**, bukan
aritmetika kalender.

### 1.2 Pertumbuhan ids/storage: 209 vs 300 vs 512 vs 600 periode

Probe §2, satu rule, snapshot canonical bytes (`snapshot_rows`),
root recompute terukur di mesin bersama (indikatif):

| N periode | paid (record+id) | missed (2 id, tanpa record) | insufficient (1 id) | skip (record+id) |
|---|---|---|---|---|
| 209 | 209 id / 209 rec / 66.675 B | 418 id / 32.925 B | 209 id / 18.195 B | 209 rec / 45.353 B |
| 300 | 300 id / 300 rec / 95.522 B | 600 id / 47.030 B | 300 id / 25.839 B | 300 rec / 64.918 B |
| 512 | 512 id / 512 rec / 162.726 B | 1.024 id / 79.890 B | 512 id / 43.647 B | 512 rec / 110.498 B |
| 600 | **ditolak di 512** (record cap) | 1.200 id / 93.530 B | 600 id / 51.039 B | 512 rec + id-only sesudahnya / 117.274 B |

Per periode: paid ±318 B, missed ±156 B, insufficient ±85 B,
skip ±216 B. Root recompute 0,8–12,3 ms per rule pada skala ini.

Full book 4.096 rule, bentuk paid: 209 periode = 273.100.800 B;
300 periode = 391.258.112 B (Δ +118 MB pada bentuk cap absolut
semua-rule-bulanan-padat); 512 periode = 666.525.696 B.

Tiga kesimpulan storage:

- **Menaikkan horizon bulanan ke 299 tidak menaikkan envelope
  worst-case yang sudah dinyatakan.** Envelope dibatasi cap 512
  records + 512 submitted keys per instalasi; 300 firing paid
  masih di bawah 512. Yang naik hanya bentuk ids-only (missed
  418→600 id, insufficient 209→300 id per rule) — jauh di bawah
  bentuk worst-case yang sudah ada.
- **Horizon 600 tidak membeli pembayaran padat.** Record cap 512
  menolak settlement ke-513 (probe §2, N=600 paid: refused@512);
  di sweep, penolakan itu menjadi refusal yang mengonsumsi due
  point sebagai `missed:`. Bulanan padat maksimum satu instalasi
  = 512 pembayaran = 42,7 tahun, apa pun horizonnya. Horizon
  >511 hanya berguna untuk otorisasi **sparse** (span panjang,
  firing sedikit) atau ids-only.
- Horizon adalah bound **live row + re-consent**, bukan bound
  storage kumulatif: renewal membuang row lama (lihat §1.3),
  jadi storage node dibatasi row berjalan. Yang dibatasi horizon
  selain ukuran row adalah umur otorisasi tanpa tanda tangan
  pemilik baru — termasuk lock destination.

### 1.3 Renewal/reinstall: probe book-level

Replace di engine hanya digerbang dua hal: `existing.held > 0`
ditolak tanpa syarat, dan lock yang masih berlaku butuh consent
destination. Selain itu `PayoutBook.install` mengganti row utuh:
records, settlements, fires, total_spent, held semua reset
(dinyatakan di desain: "Reinstall resets the key set"). Probe §3:

- **3a Renewal dini = double-pay periode berjalan.** Rule lama
  membayar period 0..208; reinstall di period 208 (rule_id baru):
  records=0, settlements=0, fires=0, `due@208=208` — period 208
  membayar **lagi** di bawah id baru. Payee read sesudahnya:
  `payments_to(BOB)` = 0 entri; arsip pembayaran lama hilang dari
  node (proof bundle yang sudah diekspor tetap bisa diverifikasi
  offline; node tidak menyimpan apa pun).
- **3b Jendela aman persis satu periode.** Renewal di period 209
  (periode pertama sesudah expiry): `due@209=209`, tidak ada gap,
  tidak ada double. Install tx dan sweep berada di block yang
  sama, jadi renewal kapan pun di dalam period 209 tetap
  menembak period 209.
- **3c Renewal telat = gap permanen.** Renewal di period 211:
  period 209–210 dilewati, tidak pernah catch-up (gap=2).
- **3d Pays-once tidak menyeberangi renewal, bahkan terms
  identik.** Reinstall terms yang sama (rule_id sama): clock id
  period 0 yang sudah settled membayar lagi; submitted id
  `invoice-7` yang sudah settled menjadi replayable
  (`already_settled=False`). Scope pays-once = per instalasi.
- **3e Held terjebak sesudah horizon.** Di book level,
  `install` dengan held=300 membuat held lenyap (300→0); hanya
  guard engine yang mencegahnya di apply. Sesudah horizon,
  `due@209=None` sehingga refund firing (verdict 2, jalur clock)
  inert, sementara replace/remove ditolak selama held>0. Satu-
  satunya jalan keluar yang tersisa adalah submitted held-source
  draw — **jika** clause mengizinkannya di trigger kind submitted.
  Clause yang hanya mengizinkan refund lewat clock mengunci dana
  held selamanya sesudah horizon lewat.
- **3f Otorisasi re-arm.** `max_total=100` habis terpakai;
  reinstall identik mengembalikan total_spent=0, fires=0.
  Ini owner-signed, jadi bukan pencurian; tapi perlindungan
  lock/destination berakhir tepat di expiry, dan renewal dapat
  mengubah recipients/caps tanpa consent destination sesudahnya.

Double-pay 3a dan gap 3c juga owner-signed (pemilik menandatangani
rule baru), tapi keduanya hampir pasti tidak dimaksudkan: pemilik
yang renew "lebih awal supaya aman" justru membayar dobel.

### 1.4 Opsi dinilai

| Opsi | Isi | Biaya / risiko |
|---|---|---|
| **A. Pertahankan 208, rescope tes** | Cap tetap; tes flow dipersempit ke ≤209 periode; helper vectors tetap s.d. 2399 | Nol kode konsensus. Pembayaran bulanan 25 tahun mustahil dalam satu otorisasi; renewal wajib tiap ±17,4 tahun dengan jebakan §1.3 |
| **B. Horizon per kind {day:208, week:208, month:299}** | Satu tabel konstanta dibaca `validate_payout_shape` + backstop `clock_due_period` | Kecil: dua situs baca + pesan error menyebut kind. Envelope worst-case tidak naik (§1.2). Tes dense 25 tahun lolos apa adanya; tes flow 4799 tetap ditolak → rescope install-nya ke end 299 (jump ke period 299), grid helper tidak berubah. Daily/weekly tidak berubah |
| C. Uniform 299 semua kind | Satu konstanta 208→299 | Sama kecilnya dengan B, tapi daily hidup 300 hari dan weekly ±5,8 tahun tanpa kebutuhan produk yang dinyatakan; ids bound per rule sama, hanya laju mencapai bound yang beda. B lebih jujur: yang diminta adalah span bulanan |
| D. Cap total ids menggantikan span | Clock-family ids dibatasi (mis. ≤1.024) dan rule inert saat cap tercapai; span kalender bebas | Mengizinkan otorisasi sparse 4.800 periode (tes flow lolos tanpa rescope) karena yang langka adalah ids/storage/stepping, bukan span. Tapi: (i) inert-at-cap wajib, kalau tidak refusal tidak bisa mengonsumsi due point dan rule di-step tiap block; (ii) re-consent hilang — otorisasi/lock bisa tidur 400 tahun lalu menembak, pemilik tidak bisa remove tanpa consent destination selama itu; (iii) sub-cap per family perlu dirancang (submitted 512 + arrival kept 512 sudah 1.024 id sebelum clock). Perubahan desain, bukan penutup kecil |
| E. Renewal carry-over penuh | Replace mewarisi settlements/records/counters/held | Menutup double-pay, gap tetap ada, pays-once menyeberang. Tapi storage tumbuh lintas generasi tanpa bound kecuali records diarsipkan ke root+ekspor (payee read pecah) dan clock ids lama diprune (hanya period berjalan yang pernah ditanya; caveat ts mundur/reorg). Semantik counters warisan vs otorisasi baru harus diputuskan. Root shape berubah. Sub-sistem baru |
| F. Auto-renewal | Node memperpanjang sendiri di expiry | **Ditolak.** Perpanjangan yang sudah ditandatangani di install adalah horizon lebih panjang dengan nama lain; tanpa tanda tangan ia menghapus re-consent yang jadi alasan horizon ada. Masalah records/ids cap kembali persis seperti horizon tak terbatas |

### 1.5 Rekomendasi keputusan maintainer + penutup terkecil

Keputusan yang diminta maintainer, satu kalimat: **apakah
pembayaran bulanan 25 tahun dalam satu otorisasi adalah kebutuhan
produk?** Jika ya, opsi B. Jika span sparse berabad-abad juga
kebutuhan, itu opsi D dan harus diputuskan sebagai desain, bukan
sebagai perbaikan tes.

Penutup terkecil terukur (opsi B + dua pengaman renewal):

1. `MAX_CLOCK_HORIZON_PERIODS` menjadi per kind:
   `{PERIOD_DAY: 208, PERIOD_WEEK: 208, PERIOD_MONTH: 299}`
   (299 = 300 firing inklusif). Dibaca di dua situs yang sudah
   ada: gate install dan backstop due. Pesan error menyebut
   angka kind-nya. Row lama tanpa `installed_period` tetap tidak
   ter-bound (keadaan sekarang, dinyatakan).
2. Tes flow 4799 di-rescope: install end 299, lompat ke period
   299; grid helper 62 jadwal × 4.800 periode tidak disentuh,
   jadi cakupan kalender s.d. Des 2399 tetap ada di level helper.
   Tes dense 300 periode lolos tanpa perubahan. Regresi kembali
   72 passed / 3 skipped / 0 failed pada file-file itu.
3. **Satu-id carry-over anti-double-pay:** saat install
   mengganti rule yang sudah membayar period berjalan, seed
   `clock:<rule_id_baru>:<period_berjalan>` ke settlements row
   baru (ids-only, seperti skip di record cap). Biaya satu id,
   menutup 3a tanpa mengubah semantik lain; renewal di period
   pertama sesudah expiry (3b) tidak terpengaruh karena period
   berjalan belum dibayar rule lama. Gap 3c dan reset pays-once
   submitted 3d tetap dinyatakan sebagai scope per instalasi.
4. Dokumentasikan jendela renewal aman (period expiry+1),
   ekspor proof/arsip sebelum renewal (payee read row lama
   hilang), dan **drain held sebelum expiry** (3e). Opsional
   keputusan terpisah: held carry-over saat replace (supply sum
   terjaga karena held pindah row, bukan lenyap) untuk menutup
   jebakan 3e secara kode; itu mengubah penolakan held>0 yang
   sekarang dinyatakan, jadi jangan digabung diam-diam.

---

## 2. Representability / overflow

### 2.1 Di mana bound hilang

- `validate_payout_shape` hanya memeriksa caps positif dan
  `max_per_period >= max_per_execution`. Probe §4:
  `max_per_execution = max_per_period = 10^30`, `max_total=10^30`,
  `max_fires=10^30` semua **diterima** di install. `anchor_ts`
  juga tanpa bound atas (10^20 diterima; period index -1 selama
  belum tercapai).
- Feed clause mentah: `payout_values` menulis `str(gross)`,
  base `{2: str(balance)}`, `str(spent_in_period)`,
  `str(held)` apa adanya. Clause mengetik i1/i2/i26/i28/i31
  bv[24], i27/i29/i32 bv[64], i30 bv[16]. Nilai di atas lebar
  terlihat clause sebagai **modulo 2^24 = 16.777.216**
  (perilaku truncasi yang sama yang dicatat `tau_defs` untuk
  i1/i2 transfer). Kontras: feed i2 jalur transfer di-clamp
  eksplisit (`_parent_bal`: `min(value, MAX_TRANSFER_VALUE)`);
  feed payout tidak.
- Gross submitted tanpa bound: admission menolak negatif,
  apply tidak memeriksa sama sekali; tidak ada bound atas di
  keduanya. Gross arrival eksak (transfer dibatasi
  16.777.215 di admission), gross clock 0. Hanya gross
  submitted yang dipilih presenter tanpa batas.
- Leg output bv[24]: leg maksimum 16.777.215, total 4 leg
  maksimum **67.108.860** apa pun caps-nya. `max_per_execution`
  di atas itu dead letter.

Probe §5 (feed mentah → yang clause lihat): gross 16.777.316 →
100; balance 16.782.216 → 5.000; held 16.777.216 → **0**;
total_paid 10^12 di i29 bv[64] eksak.

Skala maksimum yang bisa dicapai book: 512 records × 67.108.860
= 34.359.736.320 — jauh di atas 2^24, jauh di bawah 2^64. Jadi
i27/i29/i32 bv[64] aman; i28 fires bv[24] eksak (≤512 firing
tercatat). Yang tidak representable persis i1/i2/i26/i31 dan
caps/gross/held sebagai istilah.

Spent/held di atas 2^24 bukan hipotetis: satu eksekusi 4 leg
maksimum di bawah caps longgar menghasilkan
spent_in_period = 67.108.860, i26 clause-view 16.777.212
(probe §8). Balance di atas 2^24 tercapai lewat akumulasi
kredit (tiap transfer dibatasi, saldo tidak).

### 2.2 Probe konkret: pacing guard lolos wrap, leg tetap terikat cap node

Guard clause bukti: `i26 + i1 <= 150`, leg = i1 (submitted).
Probe §6, spent_in_period = 16.777.116, gross = 200:
jumlah bv[24] = 100 ≤ 150, **guard lolos** padahal pacing
seharusnya menolak (sudah terpakai 16,7 juta periode ini).

| Caps node | Hasil leg 200 |
|---|---|
| cap_exec=1000, cap_period=20.000.000 | node **menerima** total 200 — pacing pemilik dikalahkan wrap, cap konsensus tidak dilanggar |
| cap_exec=150 | node menolak: "execution exceeds the per-execution cap" |
| cap_period=150 | node menolak: "execution exceeds the period cap" |
| spent=100 (tanpa wrap), caps longgar | guard menolak dengan benar (300 > 150); node sendiri akan menerima — guard adalah satu-satunya pacing |

Kesimpulan keamanan: **tidak ada penembusan cap konsensus.**
`check_execution` membandingkan total leg (Python int) ke caps
dan spent+total ke cap period; cover balance/held juga int
nyata. Wrap mengalahkan kebijakan clause pemilik (pacing,
split persentase, refund), bukan batas node atau dana orang
lain. Presenter yang memilih gross wrap hanya memilih apa yang
clause lihat; leg tetap ≤ min(cap_exec, cap_period − spent,
balance/held, 67.108.860).

Dua akibat pemilik yang terukur:

- **Held terjebak.** held tepat 2^24: i31 terbaca 0, clause
  bukti mengambil cabang skip (`i31 = 0`), refund tidak pernah
  menembak, dan replace/remove ditolak selama held>0 — dana
  terkunci kecuali submitted held draw yang clause izinkan.
  held = 2^24+5: refund leg = i31 membayar 5, sisa 16.777.216
  tetap. Spent tepat 2^24: i26 terbaca 0, pacing terbaca
  seperti periode segar.
- **Template persentase bawaan salah bayar.** 
  `TEMPLATE_PERCENTAGE_ROUTE_CLAUSE` (20%, mul-first
  `(i1*20)/100`) eksak hanya untuk gross ≤ 838.860. Probe §7:
  gross 838.861 → leg **0** (seharusnya 167.772); gross
  1.000.000 → 32.227 (seharusnya 200.000); gross maksimum
  16.777.215 → 167.771 (seharusnya 3.355.443). Bentuk
  division-first clause bukti eksak di semua titik itu.
  Template royalty 5% punya cacat yang sama di ambang
  gross > 3.355.443.

### 2.3 Opsi closure dinilai

| Opsi | Isi | Biaya / kompatibilitas clause bukti 1.809 B |
|---|---|---|
| **Bound install** | `max_per_execution ≤ 67.108.860` (4 leg) — atau ≤16.777.215 bila representability satu leg yang dimaksud; `max_per_period ≤ 16.777.215` agar i26 eksak (spent ≤ cap_period selalu, ditegakkan node); `max_total ≤ 2^64−1`; `anchor_ts ≤ 253402300799` | Pengetatan install saja. Row lama di atas bound tetap restore (restore hanya memeriksa recompute id) — dinyatakan. Clause bukti tidak berubah byte/sha. Membatasi throughput periode ke 16,7 juta, magnitudo yang sama dengan cap transfer yang sudah ada |
| **Bound gross** | `0 ≤ gross ≤ 16.777.215` di admission **dan** apply (apply sekarang tidak memeriksa negatif) | Presenter mengajukan ulang lebih kecil. Arrival/clock sudah eksak. Clause tidak berubah |
| **Bound held-in** | Tolak settlement bila `held + held_delta > 16.777.215` | i31 eksak, refund leg=i31 bisa menguras penuh satu firing; jebakan held=2^24 mustahil untuk instalasi baru. Held share di atas 16,7 juta tidak bisa terakumulasi — magnitudo cap transfer lagi |
| Clamp feed | Saturasi i2/i26/i31 ke 16.777.215 di `payout_values`, preseden `_parent_bal` | Defensif untuk row legacy/restore. **Clamp saja tidak cukup:** guard aditif tetap wrap (spent ter-clamp maksimum + gross 200 → 199; gross 100 → 99 ≤ 150 lolos). Dan clamp mengubah perilaku evaluasi row legacy dari wrap ke saturasi — deterministik di semua node, tapi perubahan perilaku yang harus dinyatakan |
| Refuse feed | Tolak eksekusi bila feed bv[24] melebihi lebar | Fail-closed tapi berbahaya untuk held: held > maksimum membuat refund tidak pernah di-step, dana terkunci permanen. Untuk pacing submitted aman: tolak bila `spent + gross ≥ 2^24` membuat guard eksak setiap kali di-step; brick hanya sisa periode saat spent dekat ceiling, periode berikut reset |
| Prescribed widths bv[64] | i26/i31 dipreskripsikan bv[64] | **Mematahkan clause bukti:** ia mengetik i26 bv[24] (2 kemunculan) dan i31 bv[24] (3 kemunculan); guard `i26+i1` menjadi mixed-width (i1 terpin bv[24] oleh shipped rules, tidak bisa dilebarkan), `o21 = i31` mismatch lebar output. Clause harus ditulis ulang, di-offer ulang, bukti diukur ulang; leg maksimum tetap 16.777.215. Hanya masuk akal bila jumlah di atas 16,7 juta jadi kebutuhan produk — dan saat itu i1 bv[24] adalah masalah yang lebih dalam |
| Perbaiki clause/template | Template division-first; guard bentuk `i26<=cap && i1<=cap−i26` | Template di `payouts.py` bukan clause bukti; memperbaikinya tidak menyentuh 1.809 B. Guard dua-perbandingan menambah 1 comparison: clause bukti 31→32 = maksimum screen, byte tumbuh, sha berubah — hanya bila clause ditulis ulang; tidak diperlukan bila overflow-refuse di atas dipakai |

### 2.4 Penutup terkecil terukur

Kombinasi bound install + bound gross + bound held-in +
overflow-refuse pacing + clamp defensif + template
division-first. Sifatnya:

- Untuk instalasi baru, setiap feed bv[24] eksak: gross
  ter-bound, spent ≤ cap_period ≤ 16.777.215, held ≤
  16.777.215, dan guard pacing tidak pernah di-step dalam
  keadaan jumlah wrap. Balance i2 di-clamp seperti jalur
  transfer (satu-satunya feed yang tetap saturasi, preseden
  sudah ada; clause min-balance membaca "≥ ceiling" dengan
  benar arahnya).
- **Clause bukti 1.809 B byte-identik**: sha, 31 comparisons,
  depth 9 tidak berubah; tidak ada re-offer, tidak ada
  pengukuran ulang populasi. Yang berubah teksnya hanya
  template contoh di `payouts.py`.
- Row legacy di atas bound: restore tetap jalan; clamp feed
  membuat evaluasinya saturasi bukan wrap (dinyatakan sebagai
  perubahan perilaku), overflow-refuse tetap menjaga guard.
  Held legacy di atas maksimum bisa dikuras bertahap lewat
  refund leg ter-clamp 16.777.215 per firing, bukan terkunci.
- Yang **tidak** ditutup dan dinyatakan: caps di atas bound
  untuk instalasi baru ditolak, jadi throughput periode dan
  akumulasi held di atas 16,7 juta bukan produk yang
  didukung; bila maintainer menginginkannya, jalurnya
  prescribed widths + clause baru, bukan melonggarkan bound.

---

## 3. Yang tidak diukur

- Probe book-level saja: tidak ada engine apply/sweep/native
  evaluator run untuk renewal atau wrap; perilaku truncasi
  bv[24] diambil dari catatan `tau_defs` dan aritmetika modulo
  dimodelkan di probe, bukan di-step di evaluator native.
- Root recompute dan snapshot bytes di mesin bersama;
  overhead SQLite/index di skala cap tidak diukur (sudah
  dinyatakan terbuka sebelumnya).
- Carry-over satu-id (§1.5.3) dan held carry-over opsional
  adalah usulan terukur basisnya, bukan kode yang dibangun
  atau diuji di tree.
- Interaksi horizon per kind dengan lock expiry panjang
  (locked monthly end 299 = lock ±25 tahun) dinyatakan,
  tidak di-probe terpisah.

## Artefak

- `probe/probe.py` — probe book-level (§1 horizon gate,
  §2 storage, §3 renewal, §4–8 representability).
- `probe/probe.out` — keluaran penuh, exit 0.
