"""BIST 100 hisseleri için Yahoo Finance'ten 5 yıllık veri çeker, nominal ve reel
(TÜFE ile arındırılmış) log fiyatlara Perron Model C tipi tek kırılmalı trend
oturtur ve data.json üretir.  Çalıştırma: python scripts/build.py"""
import json
import os
from pathlib import Path
from urllib.parse import quote
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
CPI_CSV = ROOT / "data" / "tufe_aylik.csv"
EVDS_BASE = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
EVDS_HOST = "evds3.tcmb.gov.tr"
EVDS_DEFAULT_SERIES = "TP.GENENDEKS.T1"   # TÜFE genel (2003=100, aylık); değişirse EVDS_TUFE_SERIES ile verin
CPI_URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/EN/TCMB%20EN/Main%20Menu/"
           "Statistics/Inflation%20Data")
TICKERS = """AEFES AGHOL AKBNK AKSA AKSEN ALARK ALFAS ALTNY ANSGR ARCLK ASELS ASTOR BERA BIMAS
BINHO BRSAN BRYAT BSOKE BTCIM CANTE CCOLA CIMSA CLEBI CWENE DOAS DOHOL ECILC EGEEN EKGYO ENERY
ENJSA ENKAI EREGL EUPWR FENER FROTO GARAN GESAN GLRMK GOLTS GRSEL GUBRF HALKB HEKTS ISCTR ISMEN
KARSN KCAER KCHOL KONTR KONYA KRDMD KTLEV LMKDC MAVI MGROS MIATK MPARK OBAMS ODAS OTKAR OYAKC
PASEU PETKM PGSUS RALYH REEDR RYGYO SAHOL SASA SAYAS SELEC SISE SKBNK SMRTG SOKM TABGD TAVHL
TCELL THYAO TKFEN TMSN TOASO TSKB TTKOM TTRAK TUKAS TUPRS TURSG ULKER VAKBN VESBE VESTL YEOTK
YKBNK ZOREN DSTKF GRTHO""".split()
TRIM = 0.15          # kırılma aramasında baştan/sondan dışarıda bırakılan pay
MIN_WEEKS = 104      # bundan kısa seriler atlanır


# ---------------------------------------------------------------- veri
def weekly_prices():
    syms = [t + ".IS" for t in TICKERS] + ["XU100.IS"]
    d = yf.download(syms, period="5y", auto_adjust=True, progress=False)["Close"]
    d = d.dropna(axis=1, how="all")
    # Yahoo'nun düzeltmediği bedelsiz bölünmeler: BIST'te günlük taban %10,
    # tek günde %20'den fazla düşüş bölünme/bedelli kabul edilip geçmiş düzeltilir.
    for c in d.columns:
        if c == "XU100.IS":
            continue
        s = d[c]
        r = s / s.ffill().shift(1)
        for dt, v in r[r < 0.8].items():
            d.loc[d.index < dt, c] *= v
    return d.ffill(limit=5).groupby(pd.Grouper(freq="W-FRI")).tail(1)


def evds_monthly_change(series, start):
    """EVDS'den serinin aylık yüzde değişimini (formulas=1) çeker.
    Anahtar yalnızca EVDS_API_KEY ortam değişkeninden okunur, yalnızca
    evds3.tcmb.gov.tr'ye HTTP başlığında gönderilir ve hiçbir yere yazılmaz."""
    import requests
    from urllib.parse import urlsplit
    q = (f"series={quote(series, safe='.')}&startDate={start}&endDate=01-01-2100"
         f"&type=json&formulas=1&frequency=5")
    url = EVDS_BASE + q
    if urlsplit(url).hostname != EVDS_HOST:
        return None
    try:
        r = requests.get(url, headers={"key": os.environ.get("EVDS_API_KEY", "")},
                         timeout=30, allow_redirects=False)
    except Exception as e:
        print("EVDS isteği başarısız:", type(e).__name__)
        return None
    if r.status_code != 200:
        print("EVDS yanıt kodu:", r.status_code)
        return None
    try:
        items = r.json().get("items", [])
    except ValueError:
        print("EVDS yanıtı JSON değil")
        return None
    col = series.replace(".", "_")
    rows = []
    for it in items:
        k = next((c for c in it if c.startswith(col)), None)
        t, v = str(it.get("Tarih", "")), it.get(k) if k else None
        if v in (None, "", "ND"):
            continue
        if len(t) == 7 and t[2] == "-":          # 11-2021
            t = t[3:] + "-" + t[:2]
        elif len(t) >= 7 and t[4] == "-":        # 2021-11
            t = t[:7]
        else:
            continue
        rows.append((t, float(str(v).replace(",", "."))))
    return pd.DataFrame(rows, columns=["ay", "aylik_degisim_yuzde"]) if rows else None


def merge_new(old, new, source):
    new = new[new["ay"] > old["ay"].max()].dropna()
    new = new[new["aylik_degisim_yuzde"].between(-10, 30)]   # makul olmayan değerleri alma
    if len(new):
        old = pd.concat([old, new]).sort_values("ay").reset_index(drop=True)
        old.to_csv(CPI_CSV, index=False)
        print(f"TÜFE eklendi ({source}):", ", ".join(new["ay"]))
    else:
        print(f"TÜFE güncel ({source}), son ay {old['ay'].max()}")
    return old


def update_cpi():
    """Yeni TÜFE aylarını önce EVDS'den (anahtar varsa), sonra TCMB'nin tablosundan
    ekler; ikisi de olmazsa mevcut dosyayla devam eder."""
    old = pd.read_csv(CPI_CSV, dtype={"ay": str})
    if os.environ.get("EVDS_API_KEY"):
        series = os.environ.get("EVDS_TUFE_SERIES") or EVDS_DEFAULT_SERIES
        start = pd.Period(old["ay"].max(), "M") - 12
        ev = evds_monthly_change(series, start.start_time.strftime("01-%m-%Y"))
        if ev is not None and len(ev):
            # örtüşen aylarda EVDS ile dosya uyuşmalı; uyuşmuyorsa seri yanlış demektir
            both = old.merge(ev, on="ay", suffixes=("", "_e"))
            if len(both) and (both["aylik_degisim_yuzde"] - both["aylik_degisim_yuzde_e"]).abs().max() < 0.05:
                if ev["ay"].max() < old["ay"].max():
                    # seri kesilmiş olabilir (ör. yeni baz yılına geçiş): EVDS'ye güvenme
                    print(f"EVDS {series} {ev['ay'].max()} ayında bitiyor, dosya {old['ay'].max()}'e kadar; "
                          "seri durmuş olabilir, TCMB tablosu deneniyor")
                else:
                    return merge_new(old, ev, f"EVDS {series}")
            else:
                print(f"EVDS {series} mevcut dosyayla uyuşmadı; seri kodunu kontrol edin")
        else:
            print(f"EVDS'den {series} alınamadı; TCMB tablosu deneniyor")
    try:
        for tb in pd.read_html(CPI_URL):
            if tb.shape[1] >= 3 and tb.iloc[:, 0].astype(str).str.match(r"^\d{2}-\d{4}$").sum() > 12:
                tb = tb.iloc[:, [0, 2]].dropna()
                tb.columns = ["ay", "aylik_degisim_yuzde"]
                tb = tb[tb["ay"].astype(str).str.match(r"^\d{2}-\d{4}$")]
                tb["ay"] = tb["ay"].str[3:] + "-" + tb["ay"].str[:2]
                tb["aylik_degisim_yuzde"] = pd.to_numeric(tb["aylik_degisim_yuzde"], errors="coerce")
                return merge_new(old, tb, "TCMB tablosu")
    except Exception as e:  # ağ/site sorunu: mevcut dosya kullanılır
        print("TÜFE güncellenemedi, mevcut dosya kullanılıyor:", type(e).__name__)
    return old


def weekly_deflator(dates, cpi):
    """Aylık TÜFE endeksini ayın ortasına yerleştirip haftalara log-doğrusal
    enterpole eder; son yayımlanan aydan sonrası son ayın hızıyla uzatılır.
    Dönüş: her hafta için (son hafta TÜFE / o hafta TÜFE), yani fiyatı
    son haftanın TL'sine çeviren çarpan."""
    m = pd.PeriodIndex(cpi["ay"], freq="M")
    lvl = np.log1p(cpi["aylik_degisim_yuzde"].values / 100).cumsum()
    first = m[0] - 1
    m = m.insert(0, first)
    lvl = np.r_[0.0, lvl]
    x = np.array([(p.start_time + pd.Timedelta(days=14)).value for p in m], dtype=float)
    xt = np.array([d.value for d in dates], dtype=float)
    slope = (lvl[-1] - lvl[-2]) / (x[-1] - x[-2])
    lc = np.interp(xt, x, lvl)
    beyond = xt > x[-1]
    lc[beyond] = lvl[-1] + slope * (xt[beyond] - x[-1])
    return np.exp(lc[-1] - lc), str(cpi["ay"].iloc[-1])


# ---------------------------------------------------------------- model
def fit(y, tb):
    n = len(y); t = np.arange(n)
    X = np.column_stack([np.ones(n), t, (t > tb).astype(float), np.where(t > tb, t - tb, 0.0)])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    return b, r @ r, X @ b


def classify(a1, a2):
    if a1 > 0 > a2: return "Yükselişten düşüşe"
    if a1 < 0 < a2: return "Düşüşten yükselişe"
    if a1 >= 0 and a2 >= 0: return "Trend hızlandı" if a2 > a1 else "Trend yavaşladı"
    return "Düşüş yavaşladı" if a2 > a1 else "Düşüş sertleşti"


def breakfit(prices, off):
    y = np.log(prices); n = len(y); t = np.arange(n)
    X0 = np.column_stack([np.ones(n), t]); b0, *_ = np.linalg.lstsq(X0, y, rcond=None)
    ssr0 = ((y - X0 @ b0) ** 2).sum()
    best = min(range(int(TRIM * n), int((1 - TRIM) * n)), key=lambda k: fit(y, k)[1])
    b, ssr1, yhat = fit(y, best)
    a1 = (np.exp(52 * b[1]) - 1) * 100
    a2 = (np.exp(52 * (b[1] + b[3])) - 1) * 100
    return dict(f=[round(float(np.exp(v)), 2) for v in yhat], tb=int(off + best),
                a1=round(float(a1), 1), a2=round(float(a2), 1),
                j=round(float((np.exp(b[2]) - 1) * 100), 1),
                F=round(float(((ssr0 - ssr1) / 2) / (ssr1 / (n - 4))), 1),
                k=classify(a1, a2))


def weekly_vol(prices):
    """Haftalık log getirilerin (%) GARCH(1,1), Student-t koşullu standart sapması.
    Model yakınsamazsa ya da kalıcılık 1'e çok yakınsa EWMA (lambda=0.9) kullanılır."""
    r = 100 * np.diff(np.log(prices))
    try:
        from arch import arch_model
        m = arch_model(r, mean="Constant", vol="GARCH", p=1, q=1, dist="t").fit(disp="off")
        if m.convergence_flag == 0 and m.params["alpha[1]"] + m.params["beta[1]"] < 0.999:
            return [round(float(v), 2) for v in m.conditional_volatility], "garch"
    except Exception:
        pass
    v = np.empty(len(r)); v[0] = r.var()
    for t in range(1, len(r)):
        v[t] = 0.9 * v[t - 1] + 0.1 * r[t - 1] ** 2
    return [round(float(x), 2) for x in np.sqrt(v)], "ewma"


def main():
    df = weekly_prices()
    cpi = update_cpi()
    defl, cpi_last = weekly_deflator(df.index, cpi)
    out = []
    for col in df.columns:
        s = df[col].dropna(); s = s[s > 0]
        if len(s) < MIN_WEEKS:
            continue
        off = len(df) - len(s)
        nom = s.values
        real = nom * defl[off:]
        vol, vk = weekly_vol(nom)
        out.append(dict(t=col.replace(".IS", ""), o=off,
                        p=[round(float(v), 2) for v in nom],
                        n=breakfit(nom, off), r=breakfit(real, off), v=vol, vm=vk))
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    payload = dict(dates=dates, d=[round(float(v), 5) for v in defl], cpi=cpi_last, s=out)
    (ROOT / "data.json").write_text(json.dumps(payload, separators=(",", ":")))
    print(f"{len(out)} seri yazıldı, son tarih {dates[-1]}, son TÜFE ayı {cpi_last}")
    for m in "nr":
        ks = pd.Series([x[m]["k"] for x in out]).value_counts()
        print(m, dict(ks))


if __name__ == "__main__":
    main()
