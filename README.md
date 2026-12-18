# BIST 100 trend kırılmaları

BIST 100 hisselerinin son 5 yıllık haftalık kapanışlarına, hem nominal hem de
TÜFE'den arındırılmış reel fiyatlarla, tek kırılmalı trend (Perron 1989, Model C)
oturtan ve kırılmayı grafikle gösteren statik sayfa.

- `index.html` – sayfa (GitHub Pages bunu yayınlar)
- `data.json` – hesaplanmış veri
- `scripts/build.py` – Yahoo Finance'ten çekip `data.json` üretir
- `data/tufe_aylik.csv` – TÜİK aylık TÜFE değişimleri (TCMB tablosundan); script yeni ayları kendisi eklemeyi dener
- `.github/workflows/update-data.yml` – her cumartesi veriyi otomatik yeniler

Yerelde güncellemek için:

    pip install -r requirements.txt
    python scripts/build.py

Veri: Yahoo Finance; TÜFE: TÜİK (TCMB aracılığıyla). Eğitim amaçlıdır, yatırım tavsiyesi değildir.

## TÜFE kaynağı ve EVDS anahtarı

`scripts/build.py` yeni TÜFE aylarını sırayla şuralardan almayı dener:

1. **TCMB EVDS** (`evds3.tcmb.gov.tr`), yalnızca `EVDS_API_KEY` tanımlıysa. Aylık yüzde
   değişim `formulas=1` ile istenir. Örtüşen aylar mevcut dosyayla uyuşmazsa (yanlış seri)
   EVDS verisi kullanılmaz.
2. TCMB'nin enflasyon tablosu sayfası.
3. İkisi de olmazsa `data/tufe_aylik.csv` olduğu gibi kullanılır.

GitHub Actions için anahtar: Settings → Secrets and variables → Actions →
**New repository secret**, ad `EVDS_API_KEY`. Anahtar koda ya da loglara yazılmaz.

Seri kodu varsayılan olarak `TP.GENENDEKS.T1` (TÜFE genel, 2003=100, aylık). EVDS'de TÜFE genel endeksinin kodu farklıysa
aynı ekranın **Variables** sekmesinde `EVDS_TUFE_SERIES` değişkeni olarak verin.

Yerelde: `EVDS_API_KEY` ortam değişkenini tanımlayıp `python scripts/build.py`.
