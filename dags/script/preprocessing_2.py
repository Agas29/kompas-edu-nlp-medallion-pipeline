import hashlib
import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import joblib
from sklearn.decomposition import LatentDirichletAllocation
from sklearn.feature_extraction.text import CountVectorizer

INPUT_FILE = Path(__file__).with_name("articles.json")
OUTPUT_FILE = Path(__file__).with_name("articles_cleaned.json")
LDA_MODEL_FILE = Path(__file__).with_name("lda_model.joblib")
GEOCODE_CACHE_FILE = Path(__file__).with_name("geocode_cache.json")

LDA_N_TOPICS = int(os.getenv("LDA_N_TOPICS", "5"))
ENABLE_GEOPY_ONLINE = os.getenv("ENABLE_GEOPY_ONLINE", "true").lower() in ("1", "true", "yes")

DEFAULT_STOPWORDS = {
    "yang", "di", "dan", "dari", "ini", "itu", "untuk", "pada", "ke", "para",
    "dengan", "adalah", "sebagai", "dalam", "bisa", "akan", "juga", "ada",
    "karena", "tersebut", "lebih", "oleh", "saat", "telah", "bagi", "namun",
    "kata", "bukan", "hanya", "serta", "seperti", "sehingga", "ia", "kita",
    "mereka", "kami", "kamu", "dia", "sudah", "belum", "banyak", "atau",
    "tidak", "jadi", "agar", "dapat", "harus", "masih", "sangat", "secara",
    "melalui", "antara", "lain", "yakni", "yaitu", "hingga", "sampai", "bahwa",
    "jika", "kalau", "bila", "ketika", "setelah", "sebelum", "selama", "sejak",
    "terhadap", "tentang", "atas", "bawah", "depan", "belakang", "luar",
    "kompas", "com", "wib", "senin", "selasa", "rabu", "kamis", "jumat",
    "sabtu", "minggu", "ujar", "ujarnya", "kata", "katanya", "jelas", "jelasnya",
    "tutur", "tuturnya", "ungkap", "ungkapnya", "tambah", "tambahnya", "lanjut",
    "lanjutnya", "dikutip", "menurut", "menyebut", "mengatakan", "menjelaskan",
    "tahun", "hari", "bulan", "waktu", "orang", "hal", "satu", "dua", "tiga",
    "empat", "lima", "baru", "besar", "kecil", "tinggi", "rendah", "baik",
    "salah", "sama", "sendiri", "semua", "setiap", "seluruh", "beberapa",
    "pun", "lah", "kah", "nya", "tak", "tanpa", "buat", "punya", "mau",
    "baca", "juga", "simak", "berikut", "terkait", "nomor", "persen",
}

PROVINSI_GAZETTEER = {
    "aceh": "Aceh", "banda aceh": "Aceh", "lhokseumawe": "Aceh", "sabang": "Aceh", "meulaboh": "Aceh", "pidie": "Aceh", "unsyiah": "Aceh", "usk": "Aceh",
    "sumatera utara": "Sumatera Utara", "sumut": "Sumatera Utara", "medan": "Sumatera Utara", "deli serdang": "Sumatera Utara", "binjai": "Sumatera Utara", "pematang siantar": "Sumatera Utara", "toba": "Sumatera Utara", "nias": "Sumatera Utara", "usu": "Sumatera Utara", "unimed": "Sumatera Utara",
    "sumatera barat": "Sumatera Barat", "sumbar": "Sumatera Barat", "padang": "Sumatera Barat", "bukittinggi": "Sumatera Barat", "payakumbuh": "Sumatera Barat", "solok": "Sumatera Barat", "tanah datar": "Sumatera Barat", "pariaman": "Sumatera Barat", "unand": "Sumatera Barat", "unp": "Sumatera Barat",
    "riau": "Riau", "pekanbaru": "Riau", "dumai": "Riau", "kampar": "Riau", "siak": "Riau", "bengkalis": "Riau", "unri": "Riau",
    "kepulauan riau": "Kepulauan Riau", "kepri": "Kepulauan Riau", "batam": "Kepulauan Riau", "tanjungpinang": "Kepulauan Riau", "bintan": "Kepulauan Riau", "natuna": "Kepulauan Riau", "umrah": "Kepulauan Riau",
    "jambi": "Jambi", "muaro jambi": "Jambi", "kerinci": "Jambi", "unja": "Jambi",
    "bengkulu": "Bengkulu", "rejang lebong": "Bengkulu", "unib": "Bengkulu",
    "sumatera selatan": "Sumatera Selatan", "sumsel": "Sumatera Selatan", "palembang": "Sumatera Selatan", "ogan ilir": "Sumatera Selatan", "lubuklinggau": "Sumatera Selatan", "unsri": "Sumatera Selatan",
    "bangka belitung": "Kepulauan Bangka Belitung", "kepulauan bangka belitung": "Kepulauan Bangka Belitung", "babel": "Kepulauan Bangka Belitung", "pangkalpinang": "Kepulauan Bangka Belitung", "bangka": "Kepulauan Bangka Belitung", "belitung": "Kepulauan Bangka Belitung", "ubb": "Kepulauan Bangka Belitung",
    "lampung": "Lampung", "bandar lampung": "Lampung", "unila": "Lampung", "itera": "Lampung",
    "dki jakarta": "DKI Jakarta", "jakarta": "DKI Jakarta", "jakarta pusat": "DKI Jakarta", "jakarta selatan": "DKI Jakarta", "jakarta timur": "DKI Jakarta", "jakarta barat": "DKI Jakarta", "jakarta utara": "DKI Jakarta", "dki": "DKI Jakarta", "kemendikbud": "DKI Jakarta", "kemendikdasmen": "DKI Jakarta", "kemenag": "DKI Jakarta", "balai kota": "DKI Jakarta",
    "jawa barat": "Jawa Barat", "jabar": "Jawa Barat", "bandung": "Jawa Barat", "bogor": "Jawa Barat", "depok": "Jawa Barat", "bekasi": "Jawa Barat", "cimahi": "Jawa Barat", "cirebon": "Jawa Barat", "tasikmalaya": "Jawa Barat", "sukabumi": "Jawa Barat", "karawang": "Jawa Barat", "cianjur": "Jawa Barat", "garut": "Jawa Barat", "subang": "Jawa Barat", "sumedang": "Jawa Barat", "purwakarta": "Jawa Barat", "kuningan": "Jawa Barat", "itb": "Jawa Barat", "unpad": "Jawa Barat", "ipb": "Jawa Barat", "upi": "Jawa Barat",
    "banten": "Banten", "serang": "Banten", "tangerang": "Banten", "cilegon": "Banten", "lebak": "Banten", "pandeglang": "Banten", "tangsel": "Banten", "tangerang selatan": "Banten", "untirta": "Banten",
    "jawa tengah": "Jawa Tengah", "jateng": "Jawa Tengah", "semarang": "Jawa Tengah", "surakarta": "Jawa Tengah", "magelang": "Jawa Tengah", "salatiga": "Jawa Tengah", "pekalongan": "Jawa Tengah", "tegal": "Jawa Tengah", "banyumas": "Jawa Tengah", "purwokerto": "Jawa Tengah", "cilacap": "Jawa Tengah", "brebes": "Jawa Tengah", "kudus": "Jawa Tengah", "pati": "Jawa Tengah", "jepara": "Jawa Tengah", "klaten": "Jawa Tengah", "boyolali": "Jawa Tengah", "karanganyar": "Jawa Tengah", "undip": "Jawa Tengah", "unnes": "Jawa Tengah", "uns": "Jawa Tengah",
    "di yogyakarta": "DI Yogyakarta", "daerah istimewa yogyakarta": "DI Yogyakarta", "yogyakarta": "DI Yogyakarta", "jogja": "DI Yogyakarta", "diy": "DI Yogyakarta", "sleman": "DI Yogyakarta", "bantul": "DI Yogyakarta", "gunungkidul": "DI Yogyakarta", "kulon progo": "DI Yogyakarta", "ugm": "DI Yogyakarta", "uny": "DI Yogyakarta", "uii": "DI Yogyakarta",
    "jawa timur": "Jawa Timur", "jatim": "Jawa Timur", "surabaya": "Jawa Timur", "malang": "Jawa Timur", "sidoarjo": "Jawa Timur", "gresik": "Jawa Timur", "mojokerto": "Jawa Timur", "pasuruan": "Jawa Timur", "probolinggo": "Jawa Timur", "jember": "Jawa Timur", "banyuwangi": "Jawa Timur", "kediri": "Jawa Timur", "blitar": "Jawa Timur", "madiun": "Jawa Timur", "lamongan": "Jawa Timur", "tuban": "Jawa Timur", "madura": "Jawa Timur", "pamekasan": "Jawa Timur", "sumenep": "Jawa Timur", "bangkalan": "Jawa Timur", "unair": "Jawa Timur", "its": "Jawa Timur", "brawijaya": "Jawa Timur", "unesa": "Jawa Timur", "unej": "Jawa Timur",
    "bali": "Bali", "denpasar": "Bali", "badung": "Bali", "gianyar": "Bali", "buleleng": "Bali", "tabanan": "Bali", "klungkung": "Bali", "karangasem": "Bali", "udayana": "Bali", "unud": "Bali",
    "nusa tenggara barat": "Nusa Tenggara Barat", "ntb": "Nusa Tenggara Barat", "mataram": "Nusa Tenggara Barat", "lombok": "Nusa Tenggara Barat", "bima": "Nusa Tenggara Barat", "sumbawa": "Nusa Tenggara Barat", "unram": "Nusa Tenggara Barat",
    "nusa tenggara timur": "Nusa Tenggara Timur", "ntt": "Nusa Tenggara Timur", "kupang": "Nusa Tenggara Timur", "flores": "Nusa Tenggara Timur", "sumba": "Nusa Tenggara Timur", "manggarai": "Nusa Tenggara Timur", "ende": "Nusa Tenggara Timur", "undana": "Nusa Tenggara Timur",
    "kalimantan barat": "Kalimantan Barat", "kalbar": "Kalimantan Barat", "pontianak": "Kalimantan Barat", "singkawang": "Kalimantan Barat", "sambas": "Kalimantan Barat", "untan": "Kalimantan Barat",
    "kalimantan tengah": "Kalimantan Tengah", "kalteng": "Kalimantan Tengah", "palangka raya": "Kalimantan Tengah", "kotawaringin": "Kalimantan Tengah", "kapuas": "Kalimantan Tengah", "upr": "Kalimantan Tengah",
    "kalimantan selatan": "Kalimantan Selatan", "kalsel": "Kalimantan Selatan", "banjarmasin": "Kalimantan Selatan", "banjarbaru": "Kalimantan Selatan", "martapura": "Kalimantan Selatan", "ulm": "Kalimantan Selatan", "unlam": "Kalimantan Selatan",
    "kalimantan timur": "Kalimantan Timur", "kaltim": "Kalimantan Timur", "samarinda": "Kalimantan Timur", "balikpapan": "Kalimantan Timur", "bontang": "Kalimantan Timur", "kutai": "Kalimantan Timur", "ikn": "Kalimantan Timur", "unmul": "Kalimantan Timur",
    "kalimantan utara": "Kalimantan Utara", "kaltara": "Kalimantan Utara", "tarakan": "Kalimantan Utara", "bulungan": "Kalimantan Utara", "nunukan": "Kalimantan Utara", "ubt": "Kalimantan Utara",
    "sulawesi utara": "Sulawesi Utara", "sulut": "Sulawesi Utara", "manado": "Sulawesi Utara", "bitung": "Sulawesi Utara", "tomohon": "Sulawesi Utara", "minahasa": "Sulawesi Utara", "unsrat": "Sulawesi Utara",
    "gorontalo": "Gorontalo", "bone bolango": "Gorontalo", "limboto": "Gorontalo", "ung": "Gorontalo",
    "sulawesi tengah": "Sulawesi Tengah", "sulteng": "Sulawesi Tengah", "palu": "Sulawesi Tengah", "poso": "Sulawesi Tengah", "donggala": "Sulawesi Tengah", "untad": "Sulawesi Tengah",
    "sulawesi barat": "Sulawesi Barat", "sulbar": "Sulawesi Barat", "mamuju": "Sulawesi Barat", "majene": "Sulawesi Barat", "polewali": "Sulawesi Barat", "unsulbar": "Sulawesi Barat",
    "sulawesi selatan": "Sulawesi Selatan", "sulsel": "Sulawesi Selatan", "makassar": "Sulawesi Selatan", "gowa": "Sulawesi Selatan", "maros": "Sulawesi Selatan", "parepare": "Sulawesi Selatan", "palopo": "Sulawesi Selatan", "toraja": "Sulawesi Selatan", "unhas": "Sulawesi Selatan", "unm": "Sulawesi Selatan",
    "sulawesi tenggara": "Sulawesi Tenggara", "sultra": "Sulawesi Tenggara", "kendari": "Sulawesi Tenggara", "baubau": "Sulawesi Tenggara", "buton": "Sulawesi Tenggara", "kolaka": "Sulawesi Tenggara", "uho": "Sulawesi Tenggara",
    "maluku": "Maluku", "ambon": "Maluku", "tual": "Maluku", "seram": "Maluku", "buru": "Maluku", "unpatti": "Maluku",
    "maluku utara": "Maluku Utara", "malut": "Maluku Utara", "ternate": "Maluku Utara", "tidore": "Maluku Utara", "halmahera": "Maluku Utara", "unkhair": "Maluku Utara",
    "papua": "Papua", "jayapura": "Papua", "keerom": "Papua", "sarmi": "Papua", "uncen": "Papua",
    "papua barat": "Papua Barat", "manokwari": "Papua Barat", "fakfak": "Papua Barat", "unipa": "Papua Barat",
    "papua selatan": "Papua Selatan", "merauke": "Papua Selatan", "asmat": "Papua Selatan",
    "papua tengah": "Papua Tengah", "nabire": "Papua Tengah", "mimika": "Papua Tengah", "timika": "Papua Tengah",
    "papua pegunungan": "Papua Pegunungan", "jayawijaya": "Papua Pegunungan", "wamena": "Papua Pegunungan",
    "papua barat daya": "Papua Barat Daya", "sorong": "Papua Barat Daya", "raja ampat": "Papua Barat Daya",
}

# Pemetaan nama provinsi bahasa Inggris dari Nominatim/GeoPy ke standar 38 Provinsi Indonesia
NOMINATIM_PROVINCE_MAP = {
    "west java": "Jawa Barat",
    "central java": "Jawa Tengah",
    "east java": "Jawa Timur",
    "special capital region of jakarta": "DKI Jakarta",
    "jakarta": "DKI Jakarta",
    "special region of yogyakarta": "DI Yogyakarta",
    "yogyakarta": "DI Yogyakarta",
    "north sumatra": "Sumatera Utara",
    "west sumatra": "Sumatera Barat",
    "south sumatra": "Sumatera Selatan",
    "riau islands": "Kepulauan Riau",
    "bangka belitung islands": "Kepulauan Bangka Belitung",
    "west nusa tenggara": "Nusa Tenggara Barat",
    "east nusa tenggara": "Nusa Tenggara Timur",
    "west kalimantan": "Kalimantan Barat",
    "central kalimantan": "Kalimantan Tengah",
    "south kalimantan": "Kalimantan Selatan",
    "east kalimantan": "Kalimantan Timur",
    "north kalimantan": "Kalimantan Utara",
    "north sulawesi": "Sulawesi Utara",
    "central sulawesi": "Sulawesi Tengah",
    "south sulawesi": "Sulawesi Selatan",
    "southeast sulawesi": "Sulawesi Tenggara",
    "west sulawesi": "Sulawesi Barat",
    "north maluku": "Maluku Utara",
    "west papua": "Papua Barat",
    "south papua": "Papua Selatan",
    "central papua": "Papua Tengah",
    "highland papua": "Papua Pegunungan",
    "southwest papua": "Papua Barat Daya",
}

# Pola penghapusan dateline Kompas & noise rekap akhir tahun
DATELINE_PATTERN = re.compile(
    r"^\s*(?:[A-Za-z\s]{2,35},\s*)?kompas\.com\s*[-–—:]\s*",
    flags=re.IGNORECASE,
)
YEAR_END_NOISE_PATTERN = re.compile(
    r"\b(kaleidoskop|kilas\s+balik|rekap\s+akhir\s+tahun|catatan\s+akhir\s+tahun|"
    r"sepanjang\s+tahun|berita\s+terpopuler)\b",
    flags=re.IGNORECASE,
)

# Konteks negatif sekitar "Jakarta" (bias redaksi/institusi pusat) untuk Anti-Bias Geo-Parsing
JAKARTA_NEGATIVE_CONTEXT = {
    "kementerian", "kemendikbud", "kemendikdasmen", "kemendiktisaintek", "kemenag",
    "kemenkeu", "kompas", "redaksi", "istana", "dpr", "mpr", "senayan", "pusat",
    "nasional", "konferensi", "pers", "rilis", "wawancara", "dikutip", "resmi",
    "kantor", "gedung", "menteri", "presiden", "wapres", "sekretariat", "dirjen",
    "mahkamah", "konstitusi", "agung", "sidang", "jumpa",
}

BULAN_INDO = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
}

# Cache global agar model tidak dimuat berulang kali per artikel
_STEMMER = None
_SPACY_NLP = None
_GEOCODER = None
_GEOCODE_CACHE = None


def _get_stemmer():
    global _STEMMER
    if _STEMMER is None:
        try:
            from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
            _STEMMER = StemmerFactory().create_stemmer()
        except ImportError:
            _STEMMER = False
    return _STEMMER if _STEMMER is not False else None


def _get_spacy_nlp():
    """Memuat model spaCy NER (xx_ent_wiki_sm / en_core_web_sm) + EntityRuler wilayah Indonesia."""
    global _SPACY_NLP
    if _SPACY_NLP is not None:
        return _SPACY_NLP if _SPACY_NLP is not False else None

    try:
        import spacy

        nlp = None
        for model_name in ("xx_ent_wiki_sm", "en_core_web_sm"):
            try:
                nlp = spacy.load(model_name)
                print(f"[NER] Model spaCy aktif: {model_name}")
                break
            except OSError:
                continue

        if nlp is None:
            nlp = spacy.blank("id")
            print("[NER] Model spaCy tidak ditemukan, menggunakan blank pipeline + EntityRuler.")

        # Tambahkan EntityRuler sebelum NER agar entitas wilayah Indonesia ikut dikenali di doc.ents
        if "entity_ruler" not in nlp.pipe_names:
            ruler_kwargs = {"before": "ner"} if "ner" in nlp.pipe_names else {}
            ruler = nlp.add_pipe("entity_ruler", **ruler_kwargs)
            patterns = [
                {
                    "label": "LOC",
                    "pattern": [{"LOWER": tok} for tok in kw.split()],
                    "id": prov,
                }
                for kw, prov in PROVINSI_GAZETTEER.items()
            ]
            ruler.add_patterns(patterns)

        _SPACY_NLP = nlp
        return _SPACY_NLP
    except ImportError:
        print("[NER] Library spaCy belum terpasang, fallback ke pencocokan kamus.")
        _SPACY_NLP = False
        return None


def _load_geocode_cache():
    global _GEOCODE_CACHE
    if _GEOCODE_CACHE is not None:
        return _GEOCODE_CACHE
    if GEOCODE_CACHE_FILE.exists():
        try:
            with open(GEOCODE_CACHE_FILE, "r", encoding="utf-8") as f:
                _GEOCODE_CACHE = json.load(f)
                return _GEOCODE_CACHE
        except (json.JSONDecodeError, OSError):
            pass
    _GEOCODE_CACHE = {}
    return _GEOCODE_CACHE


def _save_geocode_cache():
    if _GEOCODE_CACHE is not None:
        try:
            with open(GEOCODE_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(_GEOCODE_CACHE, f, indent=2, ensure_ascii=False)
        except OSError:
            pass


def _get_geocoder():
    global _GEOCODER
    if _GEOCODER is not None:
        return _GEOCODER if _GEOCODER is not False else None
    if not ENABLE_GEOPY_ONLINE:
        _GEOCODER = False
        return None
    try:
        from geopy.geocoders import Nominatim
        _GEOCODER = Nominatim(user_agent="kompas_edukasi_bigdata_geoparser", timeout=3)
        return _GEOCODER
    except ImportError:
        _GEOCODER = False
        return None


def _normalize_province_name(raw_name):
    """Menormalisasi nama lokasi/provinsi mentah ke standar 38 Provinsi Indonesia."""
    if not raw_name:
        return None
    clean = re.sub(r"\s+", " ", raw_name.strip().lower())
    if clean in PROVINSI_GAZETTEER:
        return PROVINSI_GAZETTEER[clean]
    if clean in NOMINATIM_PROVINCE_MAP:
        return NOMINATIM_PROVINCE_MAP[clean]
    for key, prov in PROVINSI_GAZETTEER.items():
        if key == clean or (len(key) >= 5 and key in clean):
            return prov
    return None


def _geoparse_entity_with_geopy(entity_text):
    """Memetakan entitas LOC hasil NER ke nama provinsi Indonesia menggunakan GeoPy Nominatim + cache lokal."""
    key = entity_text.strip().lower()
    if len(key) < 3 or key in DEFAULT_STOPWORDS:
        return None

    direct = _normalize_province_name(key)
    if direct:
        return direct

    cache = _load_geocode_cache()
    if key in cache:
        return cache[key]

    geocoder = _get_geocoder()
    if geocoder is None:
        return None

    try:
        loc = geocoder.geocode(f"{entity_text}, Indonesia", addressdetails=True, language="id")
        if loc and isinstance(loc.raw, dict):
            address = loc.raw.get("address", {})
            state = address.get("state") or address.get("region") or address.get("city")
            province = _normalize_province_name(state) if state else None
            cache[key] = province
            return province
    except Exception:
        pass

    cache[key] = None
    return None


# Membaca seluruh data artikel mentah hasil crawling dari file articles.json
def load_raw_articles(input_file=INPUT_FILE):
    if not input_file.exists():
        print(f"File {input_file} tidak ditemukan. Pastikan crawling DAG 1 sudah dijalankan.")
        return []
    with open(input_file, "r", encoding="utf-8") as file:
        return json.load(file)


# Membersihkan teks dari dateline, noise akhir tahun, stopwords, dan stemming Sastrawi
def clean_and_stem_text(text):
    if not text:
        return ""

    cleaned = DATELINE_PATTERN.sub("", str(text))
    cleaned = YEAR_END_NOISE_PATTERN.sub(" ", cleaned)
    tokens = re.findall(r"\b[a-zA-Z]{3,}\b", cleaned.lower())
    filtered_tokens = [word for word in tokens if word not in DEFAULT_STOPWORDS]
    joined = " ".join(filtered_tokens)

    stemmer = _get_stemmer()
    if stemmer is not None:
        return stemmer.stem(joined)
    return joined


def _is_jakarta_negative_context(text_lower, entity_text, window_words=8):
    """Mengecek apakah penyebutan Jakarta berada di konteks institusi/redaksi pusat (anti-bias)."""
    for match in re.finditer(r"\b" + re.escape(entity_text.lower()) + r"\b", text_lower):
        before = re.findall(r"[a-z]+", text_lower[max(0, match.start() - 100):match.start()])[-window_words:]
        after = re.findall(r"[a-z]+", text_lower[match.end():match.end() + 100])[:window_words]
        if not (set(before + after) & JAKARTA_NEGATIVE_CONTEXT):
            return False
    return True


# Mendeteksi lokasi & provinsi menggunakan spaCy NER + Geo-Parsing (GeoPy Nominatim & Jakarta Anti-Bias)
def extract_location_ner_geoparse(title, content, max_geopy_lookups=2):
    nlp = _get_spacy_nlp()
    body_clean = DATELINE_PATTERN.sub("", str(content or ""))
    sample_text = f"{title}. {body_clean[:1800]}"
    sample_lower = sample_text.lower()
    detected_entities = []
    regional_votes = Counter()
    jakarta_valid_votes = 0
    geopy_calls = 0

    if nlp is not None:
        doc = nlp(sample_text)
        for ent in doc.ents:
            if ent.label_ in ("LOC", "GPE"):
                ent_text = ent.text.strip()
                if len(ent_text) < 3:
                    continue
                detected_entities.append(ent_text)

                # Prioritas 1: ent_id langsung dari EntityRuler atau normalisasi lokal
                prov = ent.ent_id_ if ent.ent_id_ else _normalize_province_name(ent_text)

                # Prioritas 2: Geo-parsing online via GeoPy hanya untuk proper noun (huruf kapital) hasil model NER
                if (
                    not prov
                    and geopy_calls < max_geopy_lookups
                    and ent_text[0].isupper()
                    and len(ent_text) >= 4
                    and len(ent_text.split()) <= 3
                ):
                    prov = _geoparse_entity_with_geopy(ent_text)
                    geopy_calls += 1

                if prov == "DKI Jakarta":
                    if not _is_jakarta_negative_context(sample_lower, ent_text):
                        jakarta_valid_votes += 1
                elif prov:
                    weight = 2 if ent_text.lower() in str(title or "").lower() else 1
                    regional_votes[prov] += weight
    else:
        for keyword in sorted(PROVINSI_GAZETTEER.keys(), key=len, reverse=True):
            if re.search(r"\b" + re.escape(keyword) + r"\b", sample_lower):
                prov = PROVINSI_GAZETTEER[keyword]
                detected_entities.append(keyword)
                if prov == "DKI Jakarta":
                    if not _is_jakarta_negative_context(sample_lower, keyword):
                        jakarta_valid_votes += 1
                else:
                    regional_votes[prov] += 1

    unique_entities = list(dict.fromkeys(detected_entities))[:10]
    # Non-capital priority: prioritaskan provinsi non-DKI Jakarta jika terdeteksi
    if regional_votes:
        return regional_votes.most_common(1)[0][0], unique_entities
    if jakarta_valid_votes > 0:
        return "DKI Jakarta", unique_entities
    return "Nasional / Tidak Terdeteksi", unique_entities


def _label_lda_topics(lda_model, feature_names):
    """Memberikan label otomatis murni dari top-3 kata kunci setiap kluster LDA (tanpa kategori manual)."""
    topic_labels = {}
    topic_keywords = {}

    for topic_idx, topic_weights in enumerate(lda_model.components_):
        top_indices = topic_weights.argsort()[:-11:-1]
        top_words = [feature_names[i] for i in top_indices]
        topic_keywords[topic_idx] = top_words
        short_kw = ", ".join(top_words[:3])
        topic_labels[topic_idx] = f"Topik {topic_idx + 1}: {short_kw}"[:95]

    return topic_labels, topic_keywords


def fit_and_predict_lda(clean_texts, n_topics=LDA_N_TOPICS):
    """
    Melatih & memprediksi topik artikel menggunakan Latent Dirichlet Allocation (scikit-learn).
    Jika batch artikel baru terlalu sedikit (< 5), akan memuat model LDA tersimpan sebelumnya.
    """
    if not clean_texts:
        return [], {}, {}

    non_empty_count = sum(1 for t in clean_texts if t.strip())

    # Jika batch cukup besar, latih model LDA baru & simpan
    if non_empty_count >= max(5, n_topics):
        effective_topics = min(n_topics, non_empty_count)
        vectorizer = CountVectorizer(
            max_df=0.85,
            min_df=2 if non_empty_count >= 10 else 1,
            max_features=2000,
            ngram_range=(1, 2),
        )
        dtm = vectorizer.fit_transform(clean_texts)
        lda = LatentDirichletAllocation(
            n_components=effective_topics,
            random_state=42,
            learning_method="batch",
            max_iter=15,
        )
        doc_topic_dist = lda.fit_transform(dtm)
        feature_names = vectorizer.get_feature_names_out()
        topic_labels, topic_keywords = _label_lda_topics(lda, feature_names)

        try:
            joblib.dump(
                {
                    "vectorizer": vectorizer,
                    "lda": lda,
                    "topic_labels": topic_labels,
                    "topic_keywords": topic_keywords,
                },
                LDA_MODEL_FILE,
            )
            print(f"[LDA] Model LDA ({effective_topics} topik) dilatih pada {non_empty_count} artikel & disimpan.")
        except OSError as exc:
            print(f"[LDA] Gagal menyimpan cache model LDA: {exc}")

        for tid, label in topic_labels.items():
            print(f"  -> LDA Kluster {tid}: {label} | Keywords: {', '.join(topic_keywords[tid][:6])}")

        predicted_ids = doc_topic_dist.argmax(axis=1).tolist()
        return predicted_ids, topic_labels, topic_keywords

    # Jika batch kecil (mis. 1-4 artikel baru), pakai model LDA tersimpan
    if LDA_MODEL_FILE.exists():
        try:
            bundle = joblib.load(LDA_MODEL_FILE)
            dtm = bundle["vectorizer"].transform(clean_texts)
            doc_topic_dist = bundle["lda"].transform(dtm)
            predicted_ids = doc_topic_dist.argmax(axis=1).tolist()
            return predicted_ids, bundle["topic_labels"], bundle["topic_keywords"]
        except Exception as exc:
            print(f"[LDA] Gagal memuat model LDA tersimpan ({exc}), fallback ke topik default.")

    return [0] * len(clean_texts), {0: "Pendidikan Umum"}, {0: []}


# Mengonversi format tanggal teks bahasa Indonesia menjadi objek tanggal valid
def parse_date(date_str):
    if not date_str:
        return datetime.now().date()
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", str(date_str))
    if match:
        day, month_name, year = match.groups()
        month = BULAN_INDO.get(month_name.lower(), 1)
        try:
            return datetime(int(year), int(month), int(day)).date()
        except ValueError:
            return datetime.now().date()
    return datetime.now().date()


# Menyimpan data bersih hasil pengayaan NLP ke tabel cleaned_articles di database PostgreSQL Silver
def save_to_silver_db(enriched_articles):
    try:
        import psycopg2
        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="silver", user="l2", password="l2admin", host=host, port=5002, connect_timeout=2
                )
                break
            except Exception:
                continue

        if not conn:
            print("[INFO] Database Silver (port 5002) tidak terhubung. Melewati penyimpanan layer Silver.")
            return

        cursor = conn.cursor()
        insert_query = """
            INSERT INTO cleaned_articles (
                urlhash, url, title, published_date, parsed_date, author, tags, clean_text, topic, location_province, word_count
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (urlhash) DO UPDATE SET
                clean_text = EXCLUDED.clean_text,
                topic = EXCLUDED.topic,
                location_province = EXCLUDED.location_province,
                word_count = EXCLUDED.word_count;
        """

        for item in enriched_articles:
            url = item.get("url", "")
            urlhash = hashlib.md5(url.encode("utf-8")).hexdigest()
            author_str = ", ".join(item.get("author", [])) if isinstance(item.get("author"), list) else str(item.get("author", ""))
            tags_str = ", ".join(item.get("tags", [])) if isinstance(item.get("tags"), list) else str(item.get("tags", ""))
            clean_text = item.get("clean_text", "")
            word_count = len(clean_text.split()) if clean_text else 0
            date_val = parse_date(item.get("published_date", ""))

            cursor.execute(insert_query, (
                urlhash, url, item.get("title", ""), item.get("published_date", ""),
                date_val, author_str, tags_str, clean_text, item.get("topic", ""),
                item.get("location_province", ""), word_count
            ))

        conn.commit()
        cursor.close()
        conn.close()
        print(f"[SUCCESS] Berhasil memuat {len(enriched_articles)} artikel ke tabel cleaned_articles (Silver - Port 5002).")
    except Exception as e:
        print(f"[WARNING] Gagal simpan ke DB Silver: {e}")


# Menggabungkan seluruh tahapan NLP: pembersihan/stemming Sastrawi, Topic Modeling LDA, dan NER + Geo-Parsing
def process_nlp_pipeline(articles):
    if not articles:
        return []

    total = len(articles)
    print(f"[NLP] Tahap 1/3: Pembersihan teks & stemming Sastrawi untuk {total} artikel...")
    clean_texts = []
    for article in articles:
        title = article.get("title", "")
        content = article.get("content", "")
        clean_texts.append(clean_and_stem_text(f"{title} {content}"))

    print(f"[NLP] Tahap 2/3: Menjalankan Topic Modeling LDA ({LDA_N_TOPICS} kluster)...")
    topic_ids, topic_labels, topic_keywords = fit_and_predict_lda(clean_texts, n_topics=LDA_N_TOPICS)

    print(f"[NLP] Tahap 3/3: Menjalankan NER (spaCy) + Geo-Parsing (GeoPy) untuk {total} artikel...")
    enriched_articles = []
    for index, article in enumerate(articles):
        title = article.get("title", "")
        content = article.get("content", "")
        tid = topic_ids[index]
        topic = topic_labels.get(tid, "Pendidikan Umum")
        top_kw = topic_keywords.get(tid, [])[:8]
        location, ner_entities = extract_location_ner_geoparse(title, content)

        enriched = {
            "url": article.get("url", ""),
            "title": title,
            "published_date": article.get("published_date", ""),
            "author": article.get("author", []),
            "tags": article.get("tags", []),
            "clean_text": clean_texts[index],
            "topic": topic,
            "lda_topic_id": int(tid),
            "lda_top_keywords": top_kw,
            "location_province": location,
            "ner_locations": ner_entities,
        }
        enriched_articles.append(enriched)
        if (index + 1) % 50 == 0 or (index + 1) == total:
            print(f"[{index + 1}/{total}] Diproses: [{topic}] - Lokasi: [{location}]")

    _save_geocode_cache()
    return enriched_articles


# Menambahkan hasil pengolahan NLP baru ke file JSON dan menyinkronkan ke Silver
def save_cleaned_articles(new_data, output_file=OUTPUT_FILE, overwrite=False):
    if overwrite:
        combined_data = new_data
        truly_new_data = new_data
    else:
        existing_data = []
        if output_file.exists():
            try:
                with open(output_file, "r", encoding="utf-8") as file:
                    existing_data = json.load(file)
            except (json.JSONDecodeError, OSError):
                existing_data = []

        existing_urls = {item.get("url") for item in existing_data if item.get("url")}
        truly_new_data = [
            item for item in new_data
            if item.get("url") and item["url"] not in existing_urls
        ]
        combined_data = existing_data + truly_new_data

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(combined_data, file, indent=4, ensure_ascii=False)

    print(f"[INFO] {len(truly_new_data)} artikel diproses ke Silver. Total sekarang: {len(combined_data)} artikel.")
    if truly_new_data:
        save_to_silver_db(truly_new_data)


# Menjalankan alur lengkap DAG 2 Preprocessing: memproses artikel baru atau full reprocess jika model LDA belum ada
def main(reprocess_all=False):
    print("=== Memulai Pipeline Preprocessing NLP: Sastrawi + LDA + NER/Geo-Parsing (Menuju Silver) ===")
    raw_articles = load_raw_articles()
    if not raw_articles:
        print("Tidak ada data untuk diproses.")
        return

    # Jika model LDA belum pernah dibuat, proses ulang seluruh korpus agar kluster LDA akurat
    if not LDA_MODEL_FILE.exists():
        reprocess_all = True

    if reprocess_all:
        print(f"[INFO] Menjalankan pemrosesan penuh pada {len(raw_articles)} artikel...")
        cleaned_data = process_nlp_pipeline(raw_articles)
        save_cleaned_articles(cleaned_data, overwrite=True)
        return

    existing_urls = set()
    if OUTPUT_FILE.exists():
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as file:
                existing_urls = {item.get("url") for item in json.load(file) if item.get("url")}
        except (json.JSONDecodeError, OSError):
            pass

    new_articles = [art for art in raw_articles if art.get("url") not in existing_urls]
    print(f"Total data Bronze: {len(raw_articles)} | Sudah diproses: {len(raw_articles) - len(new_articles)} | Baru: {len(new_articles)}")

    if not new_articles:
        print("Semua artikel sudah diproses sebelumnya. Tidak ada data baru.")
        return

    cleaned_data = process_nlp_pipeline(new_articles)
    save_cleaned_articles(cleaned_data)


if __name__ == "__main__":
    main()
