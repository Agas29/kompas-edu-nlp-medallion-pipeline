"""
Minimalist NLP (Gensim LDA + Cv Coherence) & Geo-Parsing (Jakarta Anti-Bias) Pipeline
for Kompas Education Articles (September - December).
"""

from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd
from gensim import corpora
from gensim.models import CoherenceModel, LdaModel
from Sastrawi.Stemmer.StemmerFactory import StemmerFactory

# ---------------------------------------------------------------------------
# Paths & Configuration
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT_JSON = BASE_DIR / "dags" / "script" / "articles.json"
DEFAULT_OUTPUT_JSON = BASE_DIR / "pipeline_output_sep_dec.json"
DEFAULT_OUTPUT_CSV = BASE_DIR / "pipeline_output_sep_dec.csv"

K_CANDIDATES = (3, 4, 5, 6, 7)

BULAN_INDO = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
}

# ponytail: Hardcoded standard Indonesian stopword extensions; expanded via regex inline.
STOPWORDS_ID = {
    # Standard Indonesian functional stopwords
    "yang", "di", "dan", "dari", "ini", "itu", "untuk", "pada", "ke", "para",
    "dengan", "adalah", "sebagai", "dalam", "bisa", "akan", "juga", "ada",
    "karena", "tersebut", "lebih", "oleh", "saat", "telah", "bagi", "namun",
    "kata", "bukan", "hanya", "serta", "seperti", "sehingga", "ia", "kita",
    "mereka", "kami", "kamu", "dia", "sudah", "belum", "banyak", "atau",
    "tidak", "jadi", "agar", "dapat", "harus", "masih", "sangat", "secara",
    "melalui", "antara", "lain", "yakni", "yaitu", "hingga", "sampai", "bahwa",
    "jika", "kalau", "bila", "ketika", "setelah", "sebelum", "selama", "sejak",
    "terhadap", "tentang", "atas", "bawah", "pun", "tak", "tanpa", "buat",
    "punya", "mau", "semua", "setiap", "seluruh", "beberapa", "satu", "dua",
    "tiga", "empat", "lima", "baru", "besar", "kecil", "tinggi", "rendah",
    "baik", "salah", "sama", "sendiri", "orang", "hal", "waktu",
    # Editorial & portal noise
    "kompas", "com", "wib", "wita", "wit", "baca", "simak", "berikut", "terkait",
    "ujar", "ujarnya", "katanya", "jelas", "jelasnya", "tutur", "tuturnya",
    "ungkap", "ungkapnya", "tambah", "tambahnya", "lanjut", "lanjutnya",
    "dikutip", "menurut", "menyebut", "mengatakan", "menjelaskan", "senin",
    "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu",
    # Year-end recap noise (Sep-Dec editorial artifacts)
    "kaleidoskop", "kilas", "balik", "rekap", "rangkuman", "terpopuler",
    "sepanjang", "akhir", "tutup", "catatan", "refleksi", "sorotan", "daftar",
    "terbaik", "pilihan", "tren", "tahun", "bulan", "hari", "september",
    "oktober", "november", "desember", "edisi", "spesial", "kilasbalik",
}

YEAR_END_NOISE_PATTERN = re.compile(
    r"\b(kaleidoskop|kilas\s+balik|rekap\s+akhir\s+tahun|catatan\s+akhir\s+tahun|"
    r"sepanjang\s+tahun|berita\s+terpopuler|baca\s+juga|lanjutkan\s+membaca|"
    r"dapatkan\s+update\s+berita|simak\s+berita\s+pilihan)\b",
    flags=re.IGNORECASE,
)

# Leading Kompas dateline pattern, e.g. "JAKARTA, KOMPAS.com -" or "KOMPAS.com -"
DATELINE_PATTERN = re.compile(
    r"^\s*(?:[A-Za-z\s]{2,35},\s*)?kompas\.com\s*[-–—:]\s*",
    flags=re.IGNORECASE,
)

# Negative context terms around "Jakarta" indicating editorial/institutional bias rather than regional event
JAKARTA_NEGATIVE_CONTEXT = {
    "kementerian", "kemendikbud", "kemendikdasmen", "kemendiktisaintek", "kemenag",
    "kemenkeu", "kompas", "redaksi", "istana", "dpr", "mpr", "senayan", "pusat",
    "nasional", "konferensi", "pers", "rilis", "wawancara", "dikutip", "resmi",
    "kantor", "gedung", "menteri", "presiden", "wapres", "sekretariat", "dirjen",
    "mahkamah", "konstitusi", "agung", "sidang", "jumpa",
}

# ponytail: Gazetteer matching relies on static dictionary mapping instead of external GIS APIs.
PROVINCE_COORDINATES = {
    "Aceh": (4.6951, 96.7494),
    "Sumatera Utara": (2.1154, 99.5451),
    "Sumatera Barat": (-0.7399, 100.8000),
    "Riau": (0.2933, 101.7068),
    "Kepulauan Riau": (3.9457, 108.1429),
    "Jambi": (-1.4852, 102.4381),
    "Bengkulu": (-3.5778, 102.3464),
    "Sumatera Selatan": (-3.3194, 104.3744),
    "Kepulauan Bangka Belitung": (-2.7411, 106.4406),
    "Lampung": (-4.5586, 105.4068),
    "DKI Jakarta": (-6.2088, 106.8456),
    "Jawa Barat": (-6.9175, 107.6191),
    "Banten": (-6.4058, 106.0640),
    "Jawa Tengah": (-7.1510, 110.1403),
    "DI Yogyakarta": (-7.7956, 110.3695),
    "Jawa Timur": (-7.5361, 112.2384),
    "Bali": (-8.4095, 115.1889),
    "Nusa Tenggara Barat": (-8.6529, 117.3616),
    "Nusa Tenggara Timur": (-8.6574, 121.0794),
    "Kalimantan Barat": (-0.2787, 111.4753),
    "Kalimantan Tengah": (-1.6815, 113.3824),
    "Kalimantan Selatan": (-3.0926, 115.2838),
    "Kalimantan Timur": (0.5387, 116.4194),
    "Kalimantan Utara": (3.0731, 116.0414),
    "Sulawesi Utara": (0.6247, 123.9750),
    "Gorontalo": (0.6999, 122.4467),
    "Sulawesi Tengah": (-1.4300, 121.4456),
    "Sulawesi Barat": (-2.8441, 119.2321),
    "Sulawesi Selatan": (-3.6687, 119.9741),
    "Sulawesi Tenggara": (-4.1449, 122.1746),
    "Maluku": (-3.2385, 130.1453),
    "Maluku Utara": (1.5709, 127.8088),
    "Papua": (-4.2699, 138.0804),
    "Papua Barat": (-1.3361, 133.1747),
    "Papua Selatan": (-7.4914, 139.4019),
    "Papua Tengah": (-3.5568, 136.2464),
    "Papua Pegunungan": (-4.0931, 138.9442),
    "Papua Barat Daya": (-0.8762, 131.2558),
}

GAZETTEER_PROVINCE = {
    "aceh": "Aceh", "banda aceh": "Aceh", "lhokseumawe": "Aceh", "sabang": "Aceh", "meulaboh": "Aceh", "pidie": "Aceh",
    "sumatera utara": "Sumatera Utara", "sumut": "Sumatera Utara", "medan": "Sumatera Utara", "deli serdang": "Sumatera Utara", "binjai": "Sumatera Utara", "pematang siantar": "Sumatera Utara", "nias": "Sumatera Utara",
    "sumatera barat": "Sumatera Barat", "sumbar": "Sumatera Barat", "padang": "Sumatera Barat", "bukittinggi": "Sumatera Barat", "payakumbuh": "Sumatera Barat", "pariaman": "Sumatera Barat",
    "riau": "Riau", "pekanbaru": "Riau", "dumai": "Riau", "kampar": "Riau", "siak": "Riau", "bengkalis": "Riau",
    "kepulauan riau": "Kepulauan Riau", "kepri": "Kepulauan Riau", "batam": "Kepulauan Riau", "tanjungpinang": "Kepulauan Riau", "bintan": "Kepulauan Riau", "natuna": "Kepulauan Riau",
    "jambi": "Jambi", "muaro jambi": "Jambi", "kerinci": "Jambi",
    "bengkulu": "Bengkulu", "rejang lebong": "Bengkulu",
    "sumatera selatan": "Sumatera Selatan", "sumsel": "Sumatera Selatan", "palembang": "Sumatera Selatan", "lubuklinggau": "Sumatera Selatan", "ogan ilir": "Sumatera Selatan",
    "bangka belitung": "Kepulauan Bangka Belitung", "babel": "Kepulauan Bangka Belitung", "pangkalpinang": "Kepulauan Bangka Belitung", "belitung": "Kepulauan Bangka Belitung",
    "lampung": "Lampung", "bandar lampung": "Lampung",
    "dki jakarta": "DKI Jakarta", "jakarta pusat": "DKI Jakarta", "jakarta selatan": "DKI Jakarta", "jakarta timur": "DKI Jakarta", "jakarta barat": "DKI Jakarta", "jakarta utara": "DKI Jakarta", "jakarta": "DKI Jakarta",
    "jawa barat": "Jawa Barat", "jabar": "Jawa Barat", "bandung": "Jawa Barat", "bogor": "Jawa Barat", "depok": "Jawa Barat", "bekasi": "Jawa Barat", "cimahi": "Jawa Barat", "cirebon": "Jawa Barat", "tasikmalaya": "Jawa Barat", "sukabumi": "Jawa Barat", "karawang": "Jawa Barat", "cianjur": "Jawa Barat", "garut": "Jawa Barat", "sumedang": "Jawa Barat", "purwakarta": "Jawa Barat", "itb": "Jawa Barat", "unpad": "Jawa Barat", "ipb": "Jawa Barat",
    "banten": "Banten", "serang": "Banten", "tangerang selatan": "Banten", "tangsel": "Banten", "tangerang": "Banten", "cilegon": "Banten", "lebak": "Banten", "pandeglang": "Banten",
    "jawa tengah": "Jawa Tengah", "jateng": "Jawa Tengah", "semarang": "Jawa Tengah", "surakarta": "Jawa Tengah", "magelang": "Jawa Tengah", "salatiga": "Jawa Tengah", "pekalongan": "Jawa Tengah", "tegal": "Jawa Tengah", "banyumas": "Jawa Tengah", "purwokerto": "Jawa Tengah", "cilacap": "Jawa Tengah", "brebes": "Jawa Tengah", "kudus": "Jawa Tengah", "jepara": "Jawa Tengah", "klaten": "Jawa Tengah", "boyolali": "Jawa Tengah", "undip": "Jawa Tengah", "unnes": "Jawa Tengah",
    "di yogyakarta": "DI Yogyakarta", "yogyakarta": "DI Yogyakarta", "jogja": "DI Yogyakarta", "sleman": "DI Yogyakarta", "bantul": "DI Yogyakarta", "gunungkidul": "DI Yogyakarta", "kulon progo": "DI Yogyakarta", "ugm": "DI Yogyakarta", "uny": "DI Yogyakarta",
    "jawa timur": "Jawa Timur", "jatim": "Jawa Timur", "surabaya": "Jawa Timur", "malang": "Jawa Timur", "sidoarjo": "Jawa Timur", "gresik": "Jawa Timur", "mojokerto": "Jawa Timur", "pasuruan": "Jawa Timur", "probolinggo": "Jawa Timur", "jember": "Jawa Timur", "banyuwangi": "Jawa Timur", "kediri": "Jawa Timur", "blitar": "Jawa Timur", "madiun": "Jawa Timur", "lamongan": "Jawa Timur", "madura": "Jawa Timur", "pamekasan": "Jawa Timur", "sumenep": "Jawa Timur", "unair": "Jawa Timur", "its": "Jawa Timur", "brawijaya": "Jawa Timur",
    "bali": "Bali", "denpasar": "Bali", "badung": "Bali", "gianyar": "Bali", "buleleng": "Bali", "tabanan": "Bali", "udayana": "Bali",
    "nusa tenggara barat": "Nusa Tenggara Barat", "ntb": "Nusa Tenggara Barat", "mataram": "Nusa Tenggara Barat", "lombok": "Nusa Tenggara Barat", "bima": "Nusa Tenggara Barat", "sumbawa": "Nusa Tenggara Barat",
    "nusa tenggara timur": "Nusa Tenggara Timur", "ntt": "Nusa Tenggara Timur", "kupang": "Nusa Tenggara Timur", "flores": "Nusa Tenggara Timur", "sumba": "Nusa Tenggara Timur", "manggarai": "Nusa Tenggara Timur", "ende": "Nusa Tenggara Timur",
    "kalimantan barat": "Kalimantan Barat", "kalbar": "Kalimantan Barat", "pontianak": "Kalimantan Barat", "singkawang": "Kalimantan Barat", "sambas": "Kalimantan Barat",
    "kalimantan tengah": "Kalimantan Tengah", "kalteng": "Kalimantan Tengah", "palangka raya": "Kalimantan Tengah", "kotawaringin": "Kalimantan Tengah", "kapuas": "Kalimantan Tengah",
    "kalimantan selatan": "Kalimantan Selatan", "kalsel": "Kalimantan Selatan", "banjarmasin": "Kalimantan Selatan", "banjarbaru": "Kalimantan Selatan", "martapura": "Kalimantan Selatan",
    "kalimantan timur": "Kalimantan Timur", "kaltim": "Kalimantan Timur", "samarinda": "Kalimantan Timur", "balikpapan": "Kalimantan Timur", "bontang": "Kalimantan Timur", "kutai": "Kalimantan Timur", "ikn": "Kalimantan Timur",
    "kalimantan utara": "Kalimantan Utara", "kaltara": "Kalimantan Utara", "tarakan": "Kalimantan Utara", "bulungan": "Kalimantan Utara", "nunukan": "Kalimantan Utara",
    "sulawesi utara": "Sulawesi Utara", "sulut": "Sulawesi Utara", "manado": "Sulawesi Utara", "bitung": "Sulawesi Utara", "tomohon": "Sulawesi Utara", "minahasa": "Sulawesi Utara",
    "gorontalo": "Gorontalo", "bone bolango": "Gorontalo", "limboto": "Gorontalo",
    "sulawesi tengah": "Sulawesi Tengah", "sulteng": "Sulawesi Tengah", "palu": "Sulawesi Tengah", "poso": "Sulawesi Tengah", "donggala": "Sulawesi Tengah",
    "sulawesi barat": "Sulawesi Barat", "sulbar": "Sulawesi Barat", "mamuju": "Sulawesi Barat", "majene": "Sulawesi Barat", "polewali": "Sulawesi Barat",
    "sulawesi selatan": "Sulawesi Selatan", "sulsel": "Sulawesi Selatan", "makassar": "Sulawesi Selatan", "gowa": "Sulawesi Selatan", "maros": "Sulawesi Selatan", "parepare": "Sulawesi Selatan", "palopo": "Sulawesi Selatan", "toraja": "Sulawesi Selatan", "unhas": "Sulawesi Selatan",
    "sulawesi tenggara": "Sulawesi Tenggara", "sultra": "Sulawesi Tenggara", "kendari": "Sulawesi Tenggara", "baubau": "Sulawesi Tenggara", "buton": "Sulawesi Tenggara", "kolaka": "Sulawesi Tenggara",
    "maluku": "Maluku", "ambon": "Maluku", "tual": "Maluku", "seram": "Maluku", "buru": "Maluku",
    "maluku utara": "Maluku Utara", "malut": "Maluku Utara", "ternate": "Maluku Utara", "tidore": "Maluku Utara", "halmahera": "Maluku Utara",
    "papua": "Papua", "jayapura": "Papua", "keerom": "Papua", "sarmi": "Papua",
    "papua barat": "Papua Barat", "manokwari": "Papua Barat", "fakfak": "Papua Barat",
    "papua selatan": "Papua Selatan", "merauke": "Papua Selatan", "asmat": "Papua Selatan",
    "papua tengah": "Papua Tengah", "nabire": "Papua Tengah", "mimika": "Papua Tengah", "timika": "Papua Tengah",
    "papua pegunungan": "Papua Pegunungan", "jayawijaya": "Papua Pegunungan", "wamena": "Papua Pegunungan",
    "papua barat daya": "Papua Barat Daya", "sorong": "Papua Barat Daya", "raja ampat": "Papua Barat Daya",
}

_SORTED_GAZETTEER_KEYS = sorted(GAZETTEER_PROVINCE.keys(), key=len, reverse=True)
_GAZETTEER_PATTERNS = [
    (kw, GAZETTEER_PROVINCE[kw], re.compile(r"\b" + re.escape(kw) + r"\b", flags=re.IGNORECASE))
    for kw in _SORTED_GAZETTEER_KEYS
]

_STEMMER = None


def get_stemmer():
    global _STEMMER
    if _STEMMER is None:
        _STEMMER = StemmerFactory().create_stemmer()
    return _STEMMER


# ---------------------------------------------------------------------------
# 1. Time Parsing & Explicit Sep-Dec Filter
# ---------------------------------------------------------------------------
def parse_indonesian_date(date_str):
    if not date_str:
        return None
    text = str(date_str).strip()

    # Format 1: "Kompas.com , 10 November 2026, 20:15 WIB"
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if match:
        day, month_name, year = match.groups()
        month = BULAN_INDO.get(month_name.lower())
        if month:
            try:
                return datetime(int(year), month, int(day)).date()
            except ValueError:
                return None

    # Format 2: ISO "YYYY-MM-DD"
    iso_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso_match:
        year, month, day = map(int, iso_match.groups())
        try:
            return datetime(year, month, day).date()
        except ValueError:
            return None
    return None


def filter_sep_dec(articles):
    """Explicitly filter articles published between September and December (9 <= date.month <= 12)."""
    filtered = []
    for art in articles:
        parsed = parse_indonesian_date(art.get("published_date", ""))
        if parsed is not None and 9 <= parsed.month <= 12:
            item = dict(art)
            item["parsed_date"] = parsed
            filtered.append(item)
    return filtered


# ---------------------------------------------------------------------------
# 2. Text Preprocessing (Sastrawi + Stopwords + Year-End Noise Removal)
# ---------------------------------------------------------------------------
def preprocess_text(text):
    if not text:
        return []
    cleaned = DATELINE_PATTERN.sub("", str(text))
    cleaned = YEAR_END_NOISE_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    tokens = re.findall(r"\b[a-zA-Z]{3,}\b", cleaned.lower())
    filtered = [tok for tok in tokens if tok not in STOPWORDS_ID]
    if not filtered:
        return []
    stemmed = get_stemmer().stem(" ".join(filtered))
    return [tok for tok in stemmed.split() if len(tok) >= 3 and tok not in STOPWORDS_ID]


# ---------------------------------------------------------------------------
# 3. Gensim LDA with Optimal K Selection via Cv Coherence & Argmax Extraction
# ---------------------------------------------------------------------------
def fit_optimal_lda(tokenized_docs, k_candidates=K_CANDIDATES, random_state=42):
    dictionary = corpora.Dictionary(tokenized_docs)
    if len(tokenized_docs) >= 10:
        dictionary.filter_extremes(no_below=2, no_above=0.80, keep_n=2500)
    corpus = [dictionary.doc2bow(doc) for doc in tokenized_docs]

    valid_ks = [k for k in k_candidates if 2 <= k <= max(2, len(tokenized_docs) - 1)]
    if not valid_ks:
        valid_ks = [2]

    best_model = None
    best_k = valid_ks[0]
    best_coherence = -1.0

    for k in valid_ks:
        model = LdaModel(
            corpus=corpus,
            id2word=dictionary,
            num_topics=k,
            random_state=random_state,
            passes=10,
            alpha="auto",
            per_word_topics=False,
        )
        coherence_model = CoherenceModel(
            model=model,
            texts=tokenized_docs,
            dictionary=dictionary,
            coherence="c_v",
        )
        score = float(coherence_model.get_coherence())
        print(f"[LDA] K={k} -> Cv Coherence = {score:.4f}")
        if score > best_coherence:
            best_coherence = score
            best_k = k
            best_model = model

    topic_keywords = {}
    topic_labels = {}
    for tid in range(best_k):
        words = [word for word, _ in best_model.show_topic(tid, topn=8)]
        topic_keywords[tid] = words
        topic_labels[tid] = f"Topik {tid + 1}: {', '.join(words[:3])}"[:120]

    # Argmax dominant topic per document
    dominant_topics = []
    for bow in corpus:
        dist = best_model.get_document_topics(bow, minimum_probability=0.0)
        probs = np.array([prob for _, prob in dist], dtype=float)
        best_tid = int(np.argmax(probs))
        best_prob = float(probs[best_tid])
        dominant_topics.append((best_tid, best_prob))

    return {
        "optimal_k": best_k,
        "coherence_cv": best_coherence,
        "topic_labels": topic_labels,
        "topic_keywords": topic_keywords,
        "dominant_topics": dominant_topics,
    }


# ---------------------------------------------------------------------------
# 4. Geo-Parsing with Dateline Removal, Jakarta Anti-Bias & Non-Capital Priority
# ---------------------------------------------------------------------------
def _is_jakarta_negative_context(text_lower, match_start, match_end, window_words=8):
    before = re.findall(r"[a-z]+", text_lower[max(0, match_start - 100):match_start])[-window_words:]
    after = re.findall(r"[a-z]+", text_lower[match_end:match_end + 100])[:window_words]
    context_tokens = set(before + after)
    return bool(context_tokens & JAKARTA_NEGATIVE_CONTEXT)


def geoparse_with_jakarta_antibias(title, raw_text):
    """
    1) Remove leading dateline (e.g. 'JAKARTA, KOMPAS.com -').
    2) Filter out Jakarta mentions surrounded by editorial/institutional negative context.
    3) Prioritize any non-capital (non-DKI Jakarta) Indonesian province over DKI Jakarta.
    """
    body_clean = DATELINE_PATTERN.sub("", str(raw_text or ""))
    combined = f"{title or ''}. {body_clean}"
    combined_lower = combined.lower()

    regional_votes = Counter()
    jakarta_valid_votes = 0
    matched_terms = []

    for kw, prov, pattern in _GAZETTEER_PATTERNS:
        for match in pattern.finditer(combined_lower):
            if prov == "DKI Jakarta":
                if not _is_jakarta_negative_context(combined_lower, match.start(), match.end()):
                    jakarta_valid_votes += 1
                    matched_terms.append(kw)
            else:
                # Give slightly higher weight if mentioned in title
                weight = 2 if kw in str(title or "").lower() else 1
                regional_votes[prov] += weight
                matched_terms.append(kw)

    unique_matches = list(dict.fromkeys(matched_terms))[:10]

    # Non-capital priority logic
    if regional_votes:
        province = regional_votes.most_common(1)[0][0]
    elif jakarta_valid_votes > 0:
        province = "DKI Jakarta"
    else:
        province = "Nasional / Tidak Terdeteksi"

    lat, lon = PROVINCE_COORDINATES.get(province, (None, None))
    return province, lat, lon, unique_matches


# ---------------------------------------------------------------------------
# 5. PostgreSQL Persistence (schema.sql)
# ---------------------------------------------------------------------------
def save_to_postgres(df):
    try:
        import psycopg2
    except ImportError:
        print("[DB] psycopg2 not installed; skipping PostgreSQL insert.")
        return

    conn = None
    db_name = os.getenv("PG_DBNAME", "gold")
    db_user = os.getenv("PG_USER", "l3")
    db_pass = os.getenv("PG_PASSWORD", "l3admin")
    db_port = int(os.getenv("PG_PORT", "5003"))

    for host in (os.getenv("PG_HOST", "localhost"), "127.0.0.1", "host.docker.internal"):
        try:
            conn = psycopg2.connect(
                dbname=db_name, user=db_user, password=db_pass, host=host, port=db_port, connect_timeout=2
            )
            break
        except Exception:
            continue

    if conn is None:
        print(f"[DB] PostgreSQL ({db_name}:{db_port}) unreachable; outputs saved locally.")
        return

    schema_file = BASE_DIR / "schema.sql"
    cursor = conn.cursor()
    if schema_file.exists():
        cursor.execute(schema_file.read_text(encoding="utf-8"))

    upsert_sql = """
        INSERT INTO kompas_edu_analytics (
            urlhash, url, title, raw_text, clean_text, author, tags,
            published_date_raw, published_date, published_year, published_month,
            lda_optimal_k, lda_coherence_cv, lda_topic_id, lda_topic_label,
            lda_topic_keywords, lda_topic_prob,
            location_province, latitude, longitude, matched_locations
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (urlhash) DO UPDATE SET
            clean_text = EXCLUDED.clean_text,
            lda_optimal_k = EXCLUDED.lda_optimal_k,
            lda_coherence_cv = EXCLUDED.lda_coherence_cv,
            lda_topic_id = EXCLUDED.lda_topic_id,
            lda_topic_label = EXCLUDED.lda_topic_label,
            lda_topic_keywords = EXCLUDED.lda_topic_keywords,
            lda_topic_prob = EXCLUDED.lda_topic_prob,
            location_province = EXCLUDED.location_province,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            matched_locations = EXCLUDED.matched_locations;
    """

    for row in df.to_dict("records"):
        cursor.execute(
            upsert_sql,
            (
                row["urlhash"], row["url"], row["title"], row["raw_text"], row["clean_text"],
                row["author"], row["tags"], row["published_date_raw"], row["published_date"],
                int(row["published_year"]), int(row["published_month"]),
                int(row["lda_optimal_k"]), float(row["lda_coherence_cv"]),
                int(row["lda_topic_id"]), row["lda_topic_label"],
                row["lda_topic_keywords"], float(row["lda_topic_prob"]),
                row["location_province"], row["latitude"], row["longitude"],
                row["matched_locations"],
            ),
        )

    conn.commit()
    cursor.close()
    conn.close()
    print(f"[DB] Upserted {len(df)} rows into kompas_edu_analytics ({db_name}:{db_port}).")


# ---------------------------------------------------------------------------
# Main Pipeline Runner
# ---------------------------------------------------------------------------
def run_pipeline(input_path=DEFAULT_INPUT_JSON, save_db=True):
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Input dataset not found: {input_path}")

    raw_articles = json.loads(input_path.read_text(encoding="utf-8"))
    sep_dec_articles = filter_sep_dec(raw_articles)
    print(f"[TIME] Filtered Sep-Dec articles: {len(sep_dec_articles)} / {len(raw_articles)}")

    if not sep_dec_articles:
        return pd.DataFrame()

    tokenized_docs = [
        preprocess_text(f"{a.get('title', '')} {a.get('content', '')}")
        for a in sep_dec_articles
    ]
    lda_res = fit_optimal_lda(tokenized_docs)
    print(f"[LDA] Selected Optimal K={lda_res['optimal_k']} (Cv={lda_res['coherence_cv']:.4f})")

    records = []
    for idx, art in enumerate(sep_dec_articles):
        url = art.get("url", "")
        urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
        title = art.get("title", "")
        raw_text = art.get("content", "")
        pub_date = art["parsed_date"]
        author = ", ".join(art.get("author", [])) if isinstance(art.get("author"), list) else str(art.get("author", ""))
        tags = ", ".join(art.get("tags", [])) if isinstance(art.get("tags"), list) else str(art.get("tags", ""))

        tid, prob = lda_res["dominant_topics"][idx]
        province, lat, lon, matched = geoparse_with_jakarta_antibias(title, raw_text)

        records.append({
            "urlhash": urlhash,
            "url": url,
            "title": title,
            "raw_text": raw_text,
            "clean_text": " ".join(tokenized_docs[idx]),
            "author": author,
            "tags": tags,
            "published_date_raw": art.get("published_date", ""),
            "published_date": pub_date,
            "published_year": pub_date.year,
            "published_month": pub_date.month,
            "lda_optimal_k": lda_res["optimal_k"],
            "lda_coherence_cv": round(lda_res["coherence_cv"], 4),
            "lda_topic_id": tid,
            "lda_topic_label": lda_res["topic_labels"][tid],
            "lda_topic_keywords": ", ".join(lda_res["topic_keywords"][tid]),
            "lda_topic_prob": round(prob, 4),
            "location_province": province,
            "latitude": lat,
            "longitude": lon,
            "matched_locations": ", ".join(matched),
        })

    df = pd.DataFrame(records)
    df.to_csv(DEFAULT_OUTPUT_CSV, index=False, encoding="utf-8")
    df_json = df.copy()
    df_json["published_date"] = df_json["published_date"].astype(str)
    DEFAULT_OUTPUT_JSON.write_text(
        json.dumps(df_json.to_dict("records"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[OUT] Saved {len(df)} records to {DEFAULT_OUTPUT_CSV.name} and {DEFAULT_OUTPUT_JSON.name}")

    if save_db:
        save_to_postgres(df)

    return df


if __name__ == "__main__":
    run_pipeline()
