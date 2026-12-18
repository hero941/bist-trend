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
