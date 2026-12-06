import logging
import os
import time
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup

try:
    from script.preprocessing import get_existing_urls, preprocess_articles, save_articles
except ImportError:
    from preprocessing import get_existing_urls, preprocess_articles, save_articles


logger = logging.getLogger(__name__)

INDEX_URL = "https://indeks.kompas.com/?site=edukasi&date={}&page={}"
CRAWL_YEAR = int(os.getenv("CRAWL_YEAR", str(date.today().year)))
CRAWL_START_MONTH = 9   # September
CRAWL_END_MONTH = 12    # Desember
MAX_PAGE = int(os.getenv("CRAWL_MAX_PAGE", "5"))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def get_crawl_date_range(start_date=None, end_date=None):
    """Menentukan rentang tanggal crawling Q3/Q4: 1 September s/d 31 Desember (maksimal hari ini)."""
    today = date.today()
    env_start = os.getenv("CRAWL_START_DATE")
    env_end = os.getenv("CRAWL_END_DATE")

    if start_date is None:
        if env_start:
            start_date = datetime.strptime(env_start, "%Y-%m-%d").date()
        else:
            start_date = date(CRAWL_YEAR, CRAWL_START_MONTH, 1)
    elif isinstance(start_date, str):
        start_date = datetime.strptime(start_date, "%Y-%m-%d").date()

    if end_date is None:
        if env_end:
            end_date = datetime.strptime(env_end, "%Y-%m-%d").date()
        else:
            end_date = min(date(CRAWL_YEAR, CRAWL_END_MONTH, 31), today)
    elif isinstance(end_date, str):
        end_date = datetime.strptime(end_date, "%Y-%m-%d").date()

    # Jika start_date berada di masa depan (mis. sistem belum masuk September), mundurkan 1 tahun
    if start_date > today:
        start_date = date(start_date.year - 1, CRAWL_START_MONTH, 1)
        end_date = date(start_date.year, CRAWL_END_MONTH, 31)

    if end_date < start_date:
        end_date = start_date

    return start_date, end_date


# Mengambil kode HTML dari sebuah URL menggunakan User-Agent agar tidak diblokir oleh server
def request(url):
    try:
        response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        logger.warning("Gagal mengambil %s: %s", url, error)
        return None

    return BeautifulSoup(response.text, "html.parser")


# Mengumpulkan semua tautan (URL) artikel dari halaman indeks Kompas untuk rentang September - Desember
def get_index(start_date=None, end_date=None, max_page=MAX_PAGE):
    urls = []
    seen_urls = set()

    start_dt, end_dt = get_crawl_date_range(start_date=start_date, end_date=end_date)
    total_days = (end_dt - start_dt).days + 1
    print(f"[CRAWLER] Rentang crawling Q3 (Sep-Des): {start_dt.isoformat()} s/d {end_dt.isoformat()} ({total_days} hari)")

    current_dt = start_dt
    while current_dt <= end_dt:
        crawl_date = current_dt.isoformat()
        day_found = 0

        for page_number in range(1, max_page + 1):
            index_url = INDEX_URL.format(crawl_date, page_number)
            soup = request(index_url)
            if soup is None:
                continue

            links = soup.select("a.article-link")
            if not links:
                break

            page_new = 0
            for link in links:
                url = link.get("href")
                if url and "/read/" in url and url not in seen_urls:
                    urls.append(url)
                    seen_urls.add(url)
                    page_new += 1
                    day_found += 1

            if page_new == 0:
                break

        print(f"  -> {crawl_date}: {day_found} URL ditemukan")
        current_dt += timedelta(days=1)

    return urls


# Mengambil dan mengekstrak elemen detail artikel (judul, tanggal, penulis, kategori, isi) dari halaman berita
def get_page(url):
    soup = request(url)
    if soup is None:
        return None

    title = soup.select_one("h1.read__title")
    if title is None:
        logger.warning("Judul tidak ditemukan: %s", url)
        return None

    date = soup.select_one("div.read__time")
    authors = [
        author.get_text(strip=True).rstrip(",")
        for author in soup.select("div.credit-title-nameEditor")
        if author.get_text(strip=True)
    ]
    categories = [
        tag.get_text(strip=True)
        for tag in soup.select(".tagsCloud-tag ul li a")
        if tag.get_text(strip=True)
    ]
    paragraphs = soup.select("div.read__content div.clearfix p")
    content = "\n".join(
        paragraph.get_text(" ", strip=True)
        for paragraph in paragraphs
        if paragraph.get_text(strip=True)
    )

    if not content:
        logger.warning("Isi artikel kosong: %s", url)
        return None

    return {
        "url": url,
        "title": title.get_text(strip=True),
        "published_date": date.get_text(" ", strip=True) if date else "",
        "author": authors,
        "tags": categories,
        "content": content,
    }


# Menjalankan alur utama: skip URL yang sudah ada, scraping artikel baru, lalu tambahkan ke JSON dan Bronze
def main():
    urls = get_index()
    if not urls:
        logger.warning("Tidak ada URL artikel yang ditemukan.")
        return []

    existing_urls = get_existing_urls()
    new_urls = [url for url in urls if url not in existing_urls]
    skipped_count = len(urls) - len(new_urls)

    print(f"Ditemukan {len(urls)} URL | Dilewati (sudah ada): {skipped_count} | Baru: {len(new_urls)}")

    if not new_urls:
        print("Semua artikel sudah pernah di-crawl. Tidak ada data baru yang perlu diambil.")
        return []

    articles = []
    print(f"Mulai mengambil {len(new_urls)} artikel baru...")

    for index, url in enumerate(new_urls, start=1):
        article = get_page(url)
        if article is None:
            continue

        articles.append(article)
        print(f"[{index}/{len(new_urls)}] Berhasil ambil: {article['title'][:50]}...")
        time.sleep(0.2)

    print("\nMenjalankan preprocessing data...")
    cleaned_articles = preprocess_articles(articles)
    save_articles(cleaned_articles)

    print(f"Selesai! {len(cleaned_articles)} artikel baru berhasil ditambahkan.")
    return cleaned_articles


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
