import calendar
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from nicegui import ui

# Lokasi file data hasil NLP sebagai fallback
DATA_FILE = Path(__file__).parent / "dags" / "script" / "articles_cleaned.json"

# Kamus Koordinat Ibu Kota / Pusat Provinsi di Indonesia untuk Visualisasi Peta
PROVINCE_COORDINATES = {
    "Aceh": {"lat": 4.6951, "lon": 96.7494},
    "Sumatera Utara": {"lat": 2.1154, "lon": 99.5451},
    "Sumatera Barat": {"lat": -0.7399, "lon": 100.8000},
    "Riau": {"lat": 0.2933, "lon": 101.7068},
    "Kepulauan Riau": {"lat": 3.9457, "lon": 108.1429},
    "Jambi": {"lat": -1.4852, "lon": 102.4381},
    "Bengkulu": {"lat": -3.5778, "lon": 102.3464},
    "Sumatera Selatan": {"lat": -3.3194, "lon": 104.3744},
    "Kepulauan Bangka Belitung": {"lat": -2.7411, "lon": 106.4406},
    "Lampung": {"lat": -4.5586, "lon": 105.4068},
    "DKI Jakarta": {"lat": -6.2088, "lon": 106.8456},
    "Jawa Barat": {"lat": -6.9175, "lon": 107.6191},
    "Banten": {"lat": -6.4058, "lon": 106.0640},
    "Jawa Tengah": {"lat": -7.1510, "lon": 110.1403},
    "DI Yogyakarta": {"lat": -7.7956, "lon": 110.3695},
    "Jawa Timur": {"lat": -7.5361, "lon": 112.2384},
    "Bali": {"lat": -8.4095, "lon": 115.1889},
    "Nusa Tenggara Barat": {"lat": -8.6529, "lon": 117.3616},
    "Nusa Tenggara Timur": {"lat": -8.6574, "lon": 121.0794},
    "Kalimantan Barat": {"lat": -0.2787, "lon": 111.4753},
    "Kalimantan Tengah": {"lat": -1.6815, "lon": 113.3824},
    "Kalimantan Selatan": {"lat": -3.0926, "lon": 115.2838},
    "Kalimantan Timur": {"lat": 0.5387, "lon": 116.4194},
    "Kalimantan Utara": {"lat": 3.0731, "lon": 116.0414},
    "Sulawesi Utara": {"lat": 0.6247, "lon": 123.9750},
    "Gorontalo": {"lat": 0.6999, "lon": 122.4467},
    "Sulawesi Tengah": {"lat": -1.4300, "lon": 121.4456},
    "Sulawesi Barat": {"lat": -2.8441, "lon": 119.2321},
    "Sulawesi Selatan": {"lat": -3.6687, "lon": 119.9741},
    "Sulawesi Tenggara": {"lat": -4.1449, "lon": 122.1746},
    "Maluku": {"lat": -3.2385, "lon": 130.1453},
    "Maluku Utara": {"lat": 1.5709, "lon": 127.8088},
    "Papua": {"lat": -4.2699, "lon": 138.0804},
    "Papua Barat": {"lat": -1.3361, "lon": 133.1747},
    "Papua Selatan": {"lat": -7.4914, "lon": 139.4019},
    "Papua Tengah": {"lat": -3.5568, "lon": 136.2464},
    "Papua Pegunungan": {"lat": -4.0931, "lon": 138.9442},
    "Papua Barat Daya": {"lat": -0.8762, "lon": 131.2558},
}

BULAN_INDO = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
}
NAMA_BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def parse_date(date_str):
    if not date_str:
        return None
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", str(date_str))
    if match:
        day, month_name, year = match.groups()
        month = BULAN_INDO.get(month_name.lower(), 1)
        try:
            return datetime(int(year), int(month), int(day)).date()
        except ValueError:
            return None
    return None


def load_data():
    """Memuat dataset artikel dari PostgreSQL Gold (Star Schema) atau fallback ke JSON lokal."""
    try:
        import psycopg2

        conn = None
        for host in ["localhost", "127.0.0.1", "host.docker.internal"]:
            try:
                conn = psycopg2.connect(
                    dbname="gold", user="l3", password="l3admin", host=host, port=5003, connect_timeout=1
                )
                break
            except Exception:
                continue

        if conn:
            query = """
                SELECT
                    f.title,
                    t.date_actual as parsed_date,
                    t.date_actual::text as published_date,
                    tp.topic_name as topic,
                    l.province_name as location_province,
                    f.clean_text,
                    f.url
                FROM fact_articles f
                JOIN dim_time t ON f.time_id = t.time_id
                JOIN dim_topic tp ON f.topic_id = tp.topic_id
                JOIN dim_location l ON f.location_id = l.location_id;
            """
            df_db = pd.read_sql(query, conn)
            conn.close()
            if not df_db.empty:
                df_db["parsed_date"] = pd.to_datetime(df_db["parsed_date"], errors="coerce").dt.date
                df_db["ner_locations"] = [[] for _ in range(len(df_db))]
                df_db["lda_top_keywords"] = [[] for _ in range(len(df_db))]
                return df_db, "PostgreSQL Gold (Star Schema Port 5003)"
    except Exception:
        pass

    if not DATA_FILE.exists():
        return pd.DataFrame(), "Tidak Ada Sumber Data"

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        articles = json.load(file)

    df = pd.DataFrame(articles)
    if df.empty:
        return df, "File JSON Kosong"

    df["parsed_date"] = df["published_date"].apply(parse_date)
    df["clean_text"] = df["clean_text"].fillna("")
    df["topic"] = df["topic"].fillna("Pendidikan Umum")
    df["location_province"] = df["location_province"].fillna("Nasional / Tidak Terdeteksi")
    if "ner_locations" not in df.columns:
        df["ner_locations"] = [[] for _ in range(len(df))]
    if "lda_top_keywords" not in df.columns:
        df["lda_top_keywords"] = [[] for _ in range(len(df))]

    return df, "File Lokal (articles_cleaned.json)"


def build_map_figure(prov_counts):
    prov_counts = prov_counts.copy()
    prov_counts["lat"] = prov_counts["Provinsi"].apply(lambda p: PROVINCE_COORDINATES.get(p, {}).get("lat"))
    prov_counts["lon"] = prov_counts["Provinsi"].apply(lambda p: PROVINCE_COORDINATES.get(p, {}).get("lon"))
    prov_map_data = prov_counts.dropna(subset=["lat", "lon"])

    fig = px.scatter_geo(
        prov_map_data,
        lat="lat",
        lon="lon",
        size="Jumlah Berita",
        color="Jumlah Berita",
        hover_name="Provinsi",
        size_max=35,
        color_continuous_scale="Reds",
        scope="asia",
    )
    fig.update_geos(
        center=dict(lat=-2.5, lon=118.0),
        projection_scale=3.8,
        visible=True,
        showcountries=True,
        showcoastlines=True,
        showland=True,
        landcolor="#f8fafc",
    )
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=10), height=380)
    return fig


def build_donut_figure(topic_counts):
    fig = px.pie(
        topic_counts,
        values="Jumlah",
        names="Topik",
        hole=0.45,
        color_discrete_sequence=px.colors.qualitative.Safe,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=False, margin=dict(l=10, r=10, t=10, b=10), height=380)
    return fig


def build_bar_figure(prov_counts, top_n):
    prov_top = (
        prov_counts.nlargest(top_n, "Jumlah Berita")
        if isinstance(top_n, int)
        else prov_counts
    ).sort_values(by="Jumlah Berita", ascending=True)

    fig = px.bar(
        prov_top,
        x="Jumlah Berita",
        y="Provinsi",
        orientation="h",
        color="Jumlah Berita",
        color_continuous_scale="Teal",
        text="Jumlah Berita",
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(
        height=max(340, len(prov_top) * 34 + 60),
        margin=dict(l=10, r=40, t=10, b=10),
        xaxis_title="Jumlah Artikel",
        yaxis_title="",
        yaxis=dict(dtick=1),
    )
    return fig


def build_calendar_figure(year, month, date_counts):
    weeks = calendar.monthcalendar(year, month)
    weeks_display = weeks[::-1]

    z_values, text_labels, hover_texts = [], [], []
    for week in weeks_display:
        z_row, label_row, hover_row = [], [], []
        for day in week:
            if day == 0:
                z_row.append(None)
                label_row.append("")
                hover_row.append("")
            else:
                current_dt = datetime(year, month, day).date()
                count = date_counts.get(current_dt, 0)
                z_row.append(count)
                label_row.append(f"<b>{day}</b><br>{count} art" if count > 0 else f"{day}<br>(0)")
                status = "✅ Sudah Di-crawl" if count > 0 else "❌ Terlewat / Kosong"
                hover_row.append(f"Tanggal: {current_dt}<br>Jumlah Artikel: {count}<br>Status: {status}")
        z_values.append(z_row)
        text_labels.append(label_row)
        hover_texts.append(hover_row)

    max_val = max([v for row in z_values for v in row if v is not None] + [1])
    colorscale = [
        [0.0, "#fee2e2"],
        [0.01, "#a7f3d0"],
        [1.0, "#047857"],
    ]

    fig = go.Figure(
        data=go.Heatmap(
            z=z_values,
            x=["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"],
            y=[f"Minggu {len(weeks_display) - i}" for i in range(len(weeks_display))],
            text=text_labels,
            texttemplate="%{text}",
            textfont={"size": 13},
            hovertext=hover_texts,
            hoverinfo="text",
            colorscale=colorscale,
            zmin=0,
            zmax=max_val,
            xgap=4,
            ygap=4,
            showscale=True,
            colorbar=dict(title="Artikel"),
        )
    )
    fig.update_layout(
        title=f"Kalender Cakupan Crawl: {NAMA_BULAN[month - 1]} {year}",
        height=400,
        margin=dict(l=20, r=20, t=50, b=20),
        xaxis=dict(side="top"),
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def kpi_card(title, value, subtitle="", accent="text-slate-900"):
    with ui.card().classes("flex-1 min-w-[200px] p-4 shadow-sm border border-slate-200"):
        ui.label(title).classes("text-xs font-semibold uppercase tracking-wide text-slate-500")
        ui.label(str(value)).classes(f"text-2xl font-bold mt-1 {accent}")
        if subtitle:
            ui.label(subtitle).classes("text-xs text-slate-500 mt-1")


@ui.page("/")
def dashboard_page():
    ui.colors(primary="#0f766e", secondary="#0284c7", accent="#f59e0b")
    df_raw, data_source = load_data()

    valid_dates = df_raw["parsed_date"].dropna() if not df_raw.empty else pd.Series(dtype="object")
    min_date = valid_dates.min() if not valid_dates.empty else None
    max_date = valid_dates.max() if not valid_dates.empty else None
    all_topics = sorted(df_raw["topic"].unique().tolist()) if not df_raw.empty else []
    all_provinces = sorted(df_raw["location_province"].unique().tolist()) if not df_raw.empty else []

    state = {
        "start_date": min_date.isoformat() if min_date else "",
        "end_date": max_date.isoformat() if max_date else "",
        "topics": list(all_topics),
        "provinces": list(all_provinces),
        "top_n": 10,
        "search": "",
        "selected_ym": None,
    }

    with ui.header().classes("bg-teal-800 text-white items-center justify-between px-6 py-3 shadow"):
        with ui.row().classes("items-center gap-3"):
            drawer_btn = ui.button(icon="menu", on_click=lambda: left_drawer.toggle()).props("flat color=white")
            with ui.column().classes("gap-0"):
                ui.label("🎓 Big Data Analytics: Portal Berita Kompas Edukasi").classes("text-lg font-bold")
                ui.label(f"LDA Topic Modeling • spaCy NER & Geo-Parsing • Sumber: {data_source}").classes("text-xs text-teal-100")
        ui.button("Muat Ulang", icon="refresh", on_click=lambda: ui.navigate.reload()).props("outline color=white dense")

    with ui.left_drawer(value=True).classes("bg-slate-50 border-r border-slate-200 p-4 w-80") as left_drawer:
        ui.label("🔍 Filter Pencarian").classes("text-base font-bold text-slate-800 mb-3")

        if df_raw.empty:
            ui.label("Belum ada data untuk difilter.").classes("text-sm text-slate-500")
        else:
            start_input = ui.input("Tanggal Mulai (YYYY-MM-DD)", value=state["start_date"]).classes("w-full mb-2")
            end_input = ui.input("Tanggal Akhir (YYYY-MM-DD)", value=state["end_date"]).classes("w-full mb-3")

            topic_select = ui.select(
                options=all_topics,
                value=state["topics"],
                multiple=True,
                label="Kluster Topik (LDA)",
            ).classes("w-full mb-3").props("use-chips clearable")

            prov_select = ui.select(
                options=all_provinces,
                value=state["provinces"],
                multiple=True,
                label="Wilayah / Provinsi (NER)",
            ).classes("w-full mb-4").props("use-chips clearable")

            def apply_filters():
                state["start_date"] = start_input.value.strip()
                state["end_date"] = end_input.value.strip()
                state["topics"] = topic_select.value or []
                state["provinces"] = prov_select.value or []
                render_dashboard.refresh()

            def reset_filters():
                start_input.value = min_date.isoformat() if min_date else ""
                end_input.value = max_date.isoformat() if max_date else ""
                topic_select.value = list(all_topics)
                prov_select.value = list(all_provinces)
                apply_filters()

            with ui.row().classes("w-full gap-2"):
                ui.button("Terapkan", icon="filter_alt", on_click=apply_filters).classes("flex-1")
                ui.button("Reset", icon="restart_alt", on_click=reset_filters).props("outline")

    if df_raw.empty:
        with ui.column().classes("w-full items-center justify-center p-12"):
            ui.icon("warning", size="48px", color="amber")
            ui.label("Data belum tersedia. Jalankan crawling (main.py) & preprocessing NLP (preprocessing_2.py) terlebih dahulu.").classes("text-base text-slate-600 mt-2")
        return

    def get_filtered_df():
        df_f = df_raw.copy()
        try:
            if state["start_date"]:
                s_dt = datetime.strptime(state["start_date"], "%Y-%m-%d").date()
                df_f = df_f[df_f["parsed_date"] >= s_dt]
            if state["end_date"]:
                e_dt = datetime.strptime(state["end_date"], "%Y-%m-%d").date()
                df_f = df_f[df_f["parsed_date"] <= e_dt]
        except ValueError:
            pass

        if state["topics"]:
            df_f = df_f[df_f["topic"].isin(state["topics"])]
        if state["provinces"]:
            df_f = df_f[df_f["location_province"].isin(state["provinces"])]
        return df_f

    with ui.column().classes("w-full max-w-[1440px] mx-auto p-6 gap-4"):
        with ui.tabs().classes("w-full border-b border-slate-200") as tabs:
            tab_dash = ui.tab("📊 Dashboard Analitik")
            tab_cal = ui.tab("📅 Kalender Cakupan Crawl (Sep–Des)")

        with ui.tab_panels(tabs, value=tab_dash).classes("w-full bg-transparent"):
            with ui.tab_panel(tab_dash).classes("p-0 pt-4"):
                @ui.refreshable
                def render_dashboard():
                    df_filtered = get_filtered_df()
                    total_articles = len(df_filtered)
                    df_daerah = df_filtered[df_filtered["location_province"] != "Nasional / Tidak Terdeteksi"]
                    total_daerah = len(df_daerah)
                    pct_daerah = f"{(total_daerah / total_articles * 100):.1f}% dari total" if total_articles else "0%"
                    top_topic = df_filtered["topic"].mode()[0] if not df_filtered.empty else "-"
                    top_provinsi = df_daerah["location_province"].mode()[0] if not df_daerah.empty else "Belum Terdeteksi"

                    # KPI Row
                    with ui.row().classes("w-full gap-4 flex-wrap"):
                        kpi_card("Total Berita", f"{total_articles} Artikel", "Sesuai filter aktif")
                        kpi_card("Berita Isu Daerah", f"{total_daerah} Artikel", pct_daerah, "text-teal-700")
                        kpi_card("Topik Terbanyak (LDA)", top_topic, "Kluster dominan", "text-sky-700")
                        kpi_card("Provinsi Teraktif (NER)", top_provinsi, "Hasil NER & Geo-Parsing", "text-amber-700")

                    if df_filtered.empty:
                        ui.label("Tidak ada artikel yang cocok dengan filter saat ini.").classes("text-slate-500 mt-4")
                        return

                    prov_counts = df_daerah["location_province"].value_counts().reset_index()
                    prov_counts.columns = ["Provinsi", "Jumlah Berita"]

                    topic_counts = df_filtered["topic"].value_counts().reset_index()
                    topic_counts.columns = ["Topik", "Jumlah"]

                    # Map & Donut Row
                    with ui.row().classes("w-full gap-4 mt-4 flex-wrap lg:flex-nowrap"):
                        with ui.card().classes("w-full lg:w-7/12 p-4 shadow-sm border border-slate-200"):
                            ui.label("🗺️ Sebaran Frekuensi Berita per Provinsi").classes("text-base font-bold text-slate-800")
                            ui.label("Peta interaktif hasil spaCy NER & Geo-Parsing pada berita Kompas Edukasi.").classes("text-xs text-slate-500 mb-2")
                            if not prov_counts.empty:
                                ui.plotly(build_map_figure(prov_counts)).classes("w-full")
                            else:
                                ui.label("Tidak ada berita spesifik daerah pada filter ini.").classes("text-sm text-slate-500 p-6")

                        with ui.card().classes("w-full lg:w-5/12 p-4 shadow-sm border border-slate-200"):
                            ui.label("🍩 Proporsi Kluster Topik (LDA)").classes("text-base font-bold text-slate-800")
                            ui.label("Distribusi topik hasil Latent Dirichlet Allocation (scikit-learn).").classes("text-xs text-slate-500 mb-2")
                            ui.plotly(build_donut_figure(topic_counts)).classes("w-full")

                    # Ranking Provinsi Bar Chart
                    if not prov_counts.empty:
                        with ui.card().classes("w-full p-4 mt-4 shadow-sm border border-slate-200"):
                            with ui.row().classes("w-full items-center justify-between"):
                                label_top = f"Top {state['top_n']}" if isinstance(state["top_n"], int) else "Semua"
                                ui.label(f"📊 Peringkat Provinsi ({label_top}) Berdasarkan Intensitas Berita").classes("text-base font-bold text-slate-800")
                                ui.select(
                                    options={5: "Top 5", 10: "Top 10", 15: "Top 15", "Semua": "Semua Provinsi"},
                                    value=state["top_n"],
                                    label="Peringkat",
                                    on_change=lambda e: (state.__setitem__("top_n", e.value), render_dashboard.refresh()),
                                ).classes("w-40").props("dense outlined")
                            ui.plotly(build_bar_figure(prov_counts, state["top_n"])).classes("w-full")

                    # Tabel Eksplorasi Artikel
                    with ui.card().classes("w-full p-4 mt-4 shadow-sm border border-slate-200"):
                        with ui.row().classes("w-full items-center justify-between mb-2"):
                            with ui.column().classes("gap-0"):
                                ui.label("📰 Eksplorasi Data Artikel Berita").classes("text-base font-bold text-slate-800")
                                ui.label(f"Menampilkan {len(df_filtered)} artikel hasil NLP.").classes("text-xs text-slate-500")
                            search_box = ui.input(placeholder="Cari judul / topik / provinsi...").props("dense outlined clearable").classes("w-72")

                        columns = [
                            {"name": "title", "label": "Judul Berita", "field": "title", "align": "left", "sortable": True},
                            {"name": "published_date", "label": "Tanggal Rilis", "field": "published_date", "align": "left", "sortable": True},
                            {"name": "topic", "label": "Topik (LDA)", "field": "topic", "align": "left", "sortable": True},
                            {"name": "location_province", "label": "Provinsi (NER)", "field": "location_province", "align": "left", "sortable": True},
                            {"name": "url", "label": "Tautan", "field": "url", "align": "left"},
                        ]
                        rows = df_filtered[["title", "published_date", "topic", "location_province", "url"]].to_dict("records")

                        table = ui.table(
                            columns=columns,
                            rows=rows,
                            row_key="url",
                            pagination={"rowsPerPage": 10},
                        ).classes("w-full")
                        table.bind_filter_from(search_box, "value")
                        table.add_slot(
                            "body-cell-url",
                            '<q-td :props="props"><a :href="props.value" target="_blank" class="text-teal-700 underline">Buka Artikel</a></q-td>',
                        )

                    # Preview Contoh Hasil Preprocessing + LDA + NER
                    sample = df_filtered.iloc[0]
                    with ui.expansion("🔍 Lihat Contoh Hasil Preprocessing (Sastrawi, LDA Keywords & NER Entities)").classes("w-full mt-3 bg-white border border-slate-200 rounded"):
                        ui.label(f"Judul: {sample['title']}").classes("font-semibold text-slate-800")
                        ui.label(f"Topik (LDA): {sample['topic']} | Provinsi (NER): {sample['location_province']}").classes("text-sm text-teal-700 mt-1")
                        ner_ents = sample.get("ner_locations", [])
                        lda_kws = sample.get("lda_top_keywords", [])
                        if isinstance(ner_ents, list) and ner_ents:
                            ui.label(f"Entitas NER Terdeteksi: {', '.join(ner_ents)}").classes("text-xs text-slate-600 mt-1")
                        if isinstance(lda_kws, list) and lda_kws:
                            ui.label(f"Kata Kunci Kluster LDA: {', '.join(lda_kws)}").classes("text-xs text-slate-600 mt-1")
                        ui.textarea("Teks Bersih (Stemming Sastrawi):", value=str(sample["clean_text"])[:700] + "...").classes("w-full mt-2").props("readonly outlined")

                render_dashboard()

            with ui.tab_panel(tab_cal).classes("p-0 pt-4"):
                if valid_dates.empty:
                    ui.label("Belum ada tanggal artikel yang valid untuk ditampilkan di kalender.").classes("text-slate-500")
                else:
                    date_counts = valid_dates.value_counts().to_dict()
                    total_span_days = (max_date - min_date).days + 1
                    all_expected_dates = [min_date + timedelta(days=i) for i in range(total_span_days)]
                    missing_dates = [d for d in all_expected_dates if date_counts.get(d, 0) == 0]
                    crawled_days = len(date_counts)

                    with ui.row().classes("w-full gap-4 flex-wrap"):
                        kpi_card("Rentang Data", f"{min_date.strftime('%d %b')} - {max_date.strftime('%d %b %Y')}")
                        kpi_card("Hari Sudah Ter-crawl", f"{crawled_days} Hari", accent="text-teal-700")
                        kpi_card("Tanggal Terlewat (Bolong)", f"{len(missing_dates)} Hari", accent="text-rose-600")
                        kpi_card("Rata-rata / Hari", f"{(len(valid_dates) / crawled_days):.1f} Artikel" if crawled_days else "0")

                    available_ym = sorted({(d.year, d.month) for d in valid_dates}, reverse=True)
                    ym_options = {f"{y}-{m:02d}": f"{NAMA_BULAN[m - 1]} {y}" for y, m in available_ym}
                    default_ym = next(iter(ym_options.keys()))
                    state["selected_ym"] = default_ym

                    @ui.refreshable
                    def render_calendar():
                        sel_y, sel_m = map(int, state["selected_ym"].split("-"))
                        with ui.card().classes("w-full p-4 mt-4 shadow-sm border border-slate-200"):
                            ui.select(
                                options=ym_options,
                                value=state["selected_ym"],
                                label="Pilih Bulan Kalender",
                                on_change=lambda e: (state.__setitem__("selected_ym", e.value), render_calendar.refresh()),
                            ).classes("w-60 mb-2").props("dense outlined")
                            ui.plotly(build_calendar_figure(sel_y, sel_m, date_counts)).classes("w-full")

                    render_calendar()

                    with ui.card().classes("w-full p-4 mt-4 shadow-sm border border-slate-200"):
                        ui.label("🔎 Pengecekan Tanggal Terlewat").classes("text-base font-bold text-slate-800 mb-2")
                        if not missing_dates:
                            ui.label(f"🎉 Lengkap! Tidak ada tanggal yang terlewat antara {min_date} sampai {max_date}.").classes("text-teal-700 font-medium")
                        else:
                            ui.label(f"Ditemukan {len(missing_dates)} tanggal tanpa artikel di rentang {min_date} s/d {max_date}:").classes("text-amber-700 mb-2")
                            miss_cols = [
                                {"name": "tanggal", "label": "Tanggal Terlewat", "field": "tanggal", "align": "left"},
                                {"name": "hari", "label": "Hari", "field": "hari", "align": "left"},
                                {"name": "status", "label": "Status", "field": "status", "align": "left"},
                            ]
                            miss_rows = [
                                {"tanggal": d.strftime("%Y-%m-%d"), "hari": d.strftime("%A"), "status": "❌ Belum ada artikel / Terlewat"}
                                for d in missing_dates
                            ]
                            ui.table(columns=miss_cols, rows=miss_rows, pagination={"rowsPerPage": 10}).classes("w-full")


if __name__ in {"__main__", "__mp_main__"}:
    port = int(os.getenv("NICEGUI_PORT", "8501"))
    ui.run(
        title="Dashboard Analitik Kompas Edukasi (NiceGUI)",
        host="0.0.0.0",
        port=port,
        reload=False,
        show=False,
    )
