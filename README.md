# BIST 100 trend kırılmaları

BIST 100 hisselerinin son 5 yıllık haftalık kapanışlarına tek kırılmalı trend
(Perron 1989, Model C) oturtan, kırılmayı grafikle gösteren statik sayfa.

- `index.html` – sayfa (GitHub Pages bunu yayınlar)
- `data.json` – hesaplanmış veri
- `scripts/build.py` – Yahoo Finance'ten çekip `data.json` üretir
- `.github/workflows/update-data.yml` – her cumartesi veriyi otomatik yeniler

Yerelde güncellemek için:

    pip install -r requirements.txt
    python scripts/build.py

Veri: Yahoo Finance. Eğitim amaçlıdır, yatırım tavsiyesi değildir.
