"""
DT132 - IOC Quality Feed & Threat Intelligence Workbench (Offline 100%, 72.648 IOC).
Giao dien ung dung thuc te gom 5 khu vuc:
  1. Threat Feed (Trang chinh: danh sach 72.648 IOC, tim kiem & bo loc da chieu)
  2. Chi tiet IOC (Metadata, tuoi, do moi, diem/rank M1/M2, ly do uu tien, cong thuc mo rong)
  3. Phan tich xep hang (So sanh S0/S1/M1/M2, thay doi Top-K & host cap, bieu do trade-off)
  4. Nghien cuu (Benchmark, bat thuong, audit 100 IOC, 3 seed, ablation, bieu do)
  5. Cong cu du lieu (Menu phu: Import sandbox CSV, Export CSV, Reset snapshot, Kiem thu)

Chay tu thu muc CK/DT132:
    python -B final_research/demo/demo_app.py --open-browser
"""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

DEMO_DIR = Path(__file__).resolve().parent
BASE_DIR = DEMO_DIR.parent.parent
FR_DIR = BASE_DIR / "final_research"
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from lab_backend import IOCLabEngine, MAX_UPLOAD_BYTES

ENGINE = IOCLabEngine(BASE_DIR)


def _render_research_html() -> str:
    bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv", dtype=str, keep_default_na=False)
    sub_b = bench[bench["mo_hinh"].isin(["S0_Baseline", "S1_Balanced", "M1_Entropy_TOPSIS", "M2_Diversity_Cap2"])]
    stab = pd.read_csv(FR_DIR / "tables" / "04_stability_3_seeds.csv", dtype=str, keep_default_na=False)
    ablation = pd.read_csv(FR_DIR / "tables" / "06_ablation_m1.csv", dtype=str, keep_default_na=False)

    def _tbl(headers, rows):
        th = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
        tr = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
        return f'<div class="tbl-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'

    b_rows = [
        [r["mo_hinh"], r["mean_freshness_top100"], r["unique_host_top100"], r["unique_host_top500"], r["online_ratio_top100"], r["tags_coverage_top100"], r["elapsed_sec"], r["peak_ram_mb"]]
        for _, r in sub_b.iterrows()
    ]
    s_rows = []
    for m in ["S0_Baseline", "S1_Balanced", "M1_Entropy_TOPSIS", "M2_Diversity_Cap2"]:
        sub_s = stab[stab["mo_hinh"] == m]
        hosts = sub_s["unique_host_top100"].astype(int).tolist()
        s_rows.append([m, str(hosts), f"{min(hosts)}..{max(hosts)}"])

    ab_rows = [
        [r["mo_hinh"], r["mean_freshness_top100"], r["unique_host_top100"], r["online_ratio_top100"], r["tags_coverage_top100"], r["spearman_rho_vs_s0"]]
        for _, r in ablation.iterrows()
    ]

    return f"""
    <div class="sub-tabs">
      <button class="sub-btn active" onclick="showResearchSub('bench', this)">Benchmark &amp; Ablation</button>
      <button class="sub-btn" onclick="showResearchSub('audit', this); loadResearchAudit(1)">Audit 100 IOC</button>
      <button class="sub-btn" onclick="showResearchSub('anom', this); loadResearchAnomalies(1)">Dữ liệu bất thường (959)</button>
      <button class="sub-btn" onclick="showResearchSub('figs', this)">Biểu đồ khoa học</button>
    </div>

    <div id="rsub-bench" class="rsub active">
      <h3 class="sec-h">Benchmark chính thức trên toàn tập 72.648 IOC</h3>
      {_tbl(["Mô hình", "Fresh@100", "Host@100", "Host@500", "Online@100", "Tags@100", "Time(s)", "RAM(MB)"], b_rows)}
      <div class="two-col">
        <div>
          <h3 class="sec-h">Độ ổn định qua 3 mẫu kiểm soát (Seed 42, 102, 202)</h3>
          {_tbl(["Mô hình", "Unique Host@100", "Khoảng"], s_rows)}
        </div>
        <div>
          <h3 class="sec-h">Ablation Study trên mô hình M1</h3>
          {_tbl(["Biến thể", "Fresh@100", "Host@100", "Online@100", "Tags@100", "Spearman ρ"], ab_rows)}
        </div>
      </div>
    </div>

    <div id="rsub-audit" class="rsub">
      <div class="toolbar">
        <label>Nhóm kết quả xác minh thụ động (VT/ThreatFox):</label>
        <select id="res-ev-filter" onchange="loadResearchAudit(1)">
          <option value="supported">supported (92 IOC)</option>
          <option value="inconclusive">inconclusive (8 IOC)</option>
          <option value="NOT_CHECKED">NOT_CHECKED (72.548 IOC)</option>
        </select>
        <span class="muted">Kết quả tra cứu thụ động chỉ áp dụng cho 100 IOC mẫu; không đồng nhất với Accuracy hay FPR toàn feed.</span>
      </div>
      <div id="res-audit-out"></div>
    </div>

    <div id="rsub-anom" class="rsub">
      <div class="toolbar">
        <span class="muted">Danh sách IOC có bất thường timestamp hoặc định dạng khi kiểm tra snapshot (959 IOC).</span>
      </div>
      <div id="res-anom-out"></div>
    </div>

    <div id="rsub-figs" class="rsub">
      <div class="fig-grid">
        <figure><img src="/figures/fig1_eda_age_and_status.png" alt="EDA Age & Status"/><figcaption>Hình 1: Phân bố tuổi IOC và trạng thái online/offline</figcaption></figure>
        <figure><img src="/figures/fig2_entropy_weights_and_ablation.png" alt="Entropy Weights"/><figcaption>Hình 2: Trọng số Entropy M1 và Ablation</figcaption></figure>
        <figure><img src="/figures/fig3_tradeoff_host_vs_freshness.png" alt="Trade-off"/><figcaption>Hình 3: Đánh đổi Unique Host và Freshness</figcaption></figure>
        <figure><img src="/figures/fig4_sensitivity_halflife_and_stability.png" alt="Sensitivity"/><figcaption>Hình 4: Độ nhạy half-life và ổn định 3 seed</figcaption></figure>
      </div>
    </div>
    """


INDEX_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>IOC Quality Feed — DT132</title>
<style>
  :root {
    --navy: #0b1f3a;
    --navy-2: #16325c;
    --blue: #1d4ed8;
    --bg: #f8fafc;
    --surface: #ffffff;
    --border: #cbd5e1;
    --text: #0f172a;
    --muted: #475569;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Times New Roman", Times, serif;
    font-size: 14.5px;
    line-height: 1.45;
  }
  header {
    background: var(--navy);
    color: #fff;
    padding: 10px 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
  }
  .brand { display: flex; align-items: baseline; gap: 12px; }
  .brand h1 { margin: 0; font-size: 19px; letter-spacing: 0.2px; }
  .brand span { font-size: 13px; color: #cbd5e1; }
  .hdr-meta { font-size: 13px; color: #e2e8f0; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  header code { background: #16325c; color: #f8fafc; padding: 2px 6px; }
  .sandbox-pill { background: #fef3c7; color: #92400e; padding: 2px 8px; font-weight: bold; font-size: 12px; border: 1px solid #f59e0b; }

  nav.topnav {
    background: var(--surface);
    border-bottom: 2px solid var(--border);
    padding: 0 24px;
    display: flex;
    align-items: center;
    gap: 4px;
    flex-wrap: wrap;
  }
  .nav-btn {
    border: none;
    border-bottom: 3px solid transparent;
    background: transparent;
    color: var(--navy);
    padding: 10px 16px;
    font-size: 14.5px;
    font-weight: bold;
    font-family: inherit;
    cursor: pointer;
  }
  .nav-btn:hover { background: #f1f5f9; }
  .nav-btn.active { color: var(--blue); border-bottom-color: var(--blue); background: #eff6ff; }
  .nav-btn.utility { margin-left: auto; color: var(--muted); border-left: 1px solid var(--border); }
  .nav-btn.utility.active { color: var(--navy); border-bottom-color: var(--navy); background: #f1f5f9; }

  main { max-width: 1360px; width: 100%; margin: 14px auto; padding: 0 18px 24px; }
  .view { display: none; background: var(--surface); border: 1px solid var(--border); padding: 16px 20px; }
  .view.active { display: block; }

  .toolbar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
  .filter-bar { display: grid; grid-template-columns: minmax(200px, 2fr) repeat(5, minmax(110px, 1fr)) auto; gap: 8px; margin-bottom: 10px; align-items: center; }
  .filter-bar input, .filter-bar select { min-width: 0; width: 100%; }
  @media (max-width: 1120px) { .filter-bar { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 720px) { .filter-bar { grid-template-columns: 1fr; } }

  input, select {
    padding: 6px 9px;
    border: 1px solid #94a3b8;
    background: #fff;
    color: var(--text);
    font-family: inherit;
    font-size: 14px;
  }
  .btn {
    background: var(--navy);
    color: #fff;
    border: 1px solid var(--navy);
    padding: 6px 14px;
    font-family: inherit;
    font-size: 14px;
    font-weight: bold;
    cursor: pointer;
  }
  .btn:hover { background: var(--navy-2); }
  .btn-primary { background: var(--blue); border-color: var(--blue); }
  .btn-primary:hover { background: #1e40af; }
  .btn-outline { background: #fff; color: var(--navy); border: 1px solid #94a3b8; }
  .btn-outline:hover { background: #f1f5f9; }
  .btn-sm { padding: 4px 10px; font-size: 13px; }

  .summary-strip {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 6px 0;
    border-bottom: 1px solid #e2e8f0;
    margin-bottom: 8px;
    font-size: 13.5px;
    color: var(--muted);
    flex-wrap: wrap;
    gap: 8px;
  }

  .tbl-wrap { width: 100%; overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13.5px; margin: 6px 0; }
  th { background: var(--navy); color: #fff; padding: 7px 8px; text-align: left; font-weight: bold; white-space: nowrap; }
  td { border-bottom: 1px solid #cbd5e1; border-left: 1px solid #e2e8f0; border-right: 1px solid #e2e8f0; padding: 6px 8px; vertical-align: top; word-break: break-word; overflow-wrap: anywhere; }
  td code { overflow-wrap: anywhere; word-break: break-all; }
  tr:nth-child(even) td { background: #f8fafc; }
  tr:hover td { background: #eff6ff; }

  .tag { display: inline-block; padding: 1px 6px; font-size: 12px; border: 1px solid #cbd5e1; background: #f1f5f9; color: var(--navy); }
  .tag-on { background: #dcfce7; border-color: #86efac; color: #166534; }
  .tag-off { background: #f1f5f9; border-color: #cbd5e1; color: #475569; }
  .tag-sup { background: #dbeafe; border-color: #93c5fd; color: #1e40af; font-weight: bold; }
  .tag-inc { background: #fef3c7; border-color: #fcd34d; color: #92400e; font-weight: bold; }
  .tag-warn { background: #fee2e2; border-color: #fca5a5; color: #991b1b; }

  .pager { display: flex; justify-content: flex-end; align-items: center; gap: 10px; margin-top: 10px; }
  .muted { color: var(--muted); font-size: 13px; }
  .sec-h { margin: 12px 0 6px; font-size: 16px; color: var(--navy); border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }

  .detail-grid { display: grid; grid-template-columns: 1.3fr 1fr; gap: 16px; margin-top: 10px; }
  @media (max-width: 960px) { .detail-grid { grid-template-columns: 1fr; } }
  .box { border: 1px solid var(--border); padding: 12px 14px; background: #fff; }
  .kv { width: 100%; border-collapse: collapse; }
  .kv td { border: none; border-bottom: 1px solid #e2e8f0; padding: 6px 4px; }
  .kv td:first-child { width: 170px; font-weight: bold; color: var(--navy); }
  details { margin-top: 12px; border: 1px solid var(--border); padding: 8px 12px; background: #f8fafc; }
  summary { cursor: pointer; font-weight: bold; color: var(--navy); }

  .metrics-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 10px 0; }
  @media (max-width: 900px) { .metrics-row { grid-template-columns: repeat(2, 1fr); } }
  .metric-box { border: 1px solid var(--border); border-top: 3px solid var(--blue); padding: 8px 10px; background: #f8fafc; }
  .metric-box .mv { font-size: 18px; font-weight: bold; color: var(--navy); }
  .metric-box .ml { font-size: 12.5px; color: var(--muted); }

  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 10px; }
  @media (max-width: 960px) { .two-col { grid-template-columns: 1fr; } }

  .sub-tabs { display: flex; gap: 8px; flex-wrap: wrap; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 12px; }
  .sub-btn { border: 1px solid var(--border); background: #f8fafc; color: var(--navy); padding: 5px 12px; font-family: inherit; font-size: 13.5px; font-weight: bold; cursor: pointer; }
  .sub-btn.active { background: var(--navy); color: #fff; border-color: var(--navy); }
  .rsub { display: none; }
  .rsub.active { display: block; }

  .fig-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 960px) { .fig-grid { grid-template-columns: 1fr; } }
  figure { margin: 0; border: 1px solid var(--border); padding: 8px; background: #fff; }
  figure img { width: 100%; display: block; }
  figcaption { font-size: 12.5px; color: var(--muted); margin-top: 6px; text-align: center; }

  pre.term { background: #0f172a; color: #e2e8f0; padding: 10px; font-family: Consolas, monospace; font-size: 12px; max-height: 280px; overflow: auto; }
  code { font-family: Consolas, monospace; font-size: 13px; background: #f1f5f9; padding: 1px 4px; }
  .check-bar { display: flex; gap: 8px; align-items: center; margin-bottom: 10px; padding-bottom: 10px; border-bottom: 1px solid #e2e8f0; flex-wrap: wrap; }
  .check-bar input { flex: 1; min-width: 240px; }
  .check-result { border: 1px solid var(--border); background: #f8fafc; padding: 10px 14px; margin-bottom: 12px; display: none; }
  .check-result.active { display: block; }
  .check-cols { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 8px; }
  @media (max-width: 900px) { .check-cols { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>IOC Quality Feed</h1>
    <span>Đánh giá &amp; ưu tiên Threat Feed URLhaus</span>
  </div>
  <div id="hdr-meta" class="hdr-meta">Đang tải dữ liệu...</div>
</header>

<nav class="topnav">
  <button class="nav-btn active" onclick="showView('feed', this)">Threat Feed</button>
  <button class="nav-btn" onclick="showView('detail', this)">Chi tiết IOC</button>
  <button class="nav-btn" onclick="showView('rank', this)">Phân tích xếp hạng</button>
  <button class="nav-btn" onclick="showView('research', this)">Nghiên cứu</button>
  <button class="nav-btn utility" onclick="showView('tools', this)">Công cụ dữ liệu</button>
</nav>

<main>
  <!-- 1. THREAT FEED (TRANG CHINH) -->
  <section id="view-feed" class="view active">
    <div class="check-bar">
      <input id="chk-q" type="text" placeholder="Kiểm tra IOC (nhập URL, IP hoặc domain)..." onkeydown="if(event.key==='Enter')checkIOC()"/>
      <button class="btn btn-primary" onclick="checkIOC()">Kiểm tra IOC</button>
    </div>
    <div id="ioc-check-result" class="check-result"></div>

    <div class="filter-bar">
      <input id="f-q" type="text" placeholder="Tìm URL, IP, domain, tags hoặc IOC ID..." onkeydown="if(event.key==='Enter')loadFeed(1)"/>
      <select id="f-status" onchange="loadFeed(1)">
        <option value="all">Trạng thái: Tất cả</option>
        <option value="online">online</option>
        <option value="offline">offline</option>
      </select>
      <select id="f-fresh" onchange="loadFeed(1)">
        <option value="all">Độ mới: Tất cả</option>
        <option value="high">Rất mới (&ge; 0.8)</option>
        <option value="mid">Trung bình (0.3–0.8)</option>
        <option value="low">Cũ (&lt; 0.3)</option>
      </select>
      <select id="f-tags" onchange="loadFeed(1)">
        <option value="all">Tags: Tất cả</option>
        <option value="yes">Có tags</option>
        <option value="no">Thiếu tags</option>
      </select>
      <select id="f-comp" onchange="loadFeed(1)">
        <option value="all">Đầy đủ dữ liệu: Tất cả</option>
        <option value="complete">Đầy đủ metadata</option>
        <option value="partial">Thiếu trường</option>
      </select>
      <select id="f-ev" onchange="loadFeed(1)">
        <option value="all">Bằng chứng: Tất cả</option>
        <option value="supported">supported</option>
        <option value="inconclusive">inconclusive</option>
        <option value="NOT_CHECKED">NOT_CHECKED</option>
      </select>
      <button class="btn btn-primary" onclick="loadFeed(1)">Tìm / Lọc</button>
    </div>

    <div class="summary-strip">
      <div id="feed-summary">Đang nạp danh sách IOC...</div>
      <div class="toolbar" style="margin-bottom:0;">
        <label for="f-sort" class="muted">Sắp xếp theo:</label>
        <select id="f-sort" onchange="loadFeed(1)">
          <option value="rank_M1">Ưu tiên M1 (Entropy–TOPSIS)</option>
          <option value="rank_M2">Đa dạng host M2 (Cap=2)</option>
          <option value="rank_S0">Độ mới S0 (Freshness)</option>
          <option value="rank_S1">Trọng số S1 (Weighted)</option>
        </select>
        <button class="btn btn-outline btn-sm" onclick="resetFeedFilters()">Đặt lại bộ lọc</button>
      </div>
    </div>

    <div id="feed-table"></div>

    <div class="pager">
      <button class="btn btn-outline btn-sm" onclick="prevFeedPage()">&laquo; Trang trước</button>
      <span id="feed-page-lbl" class="muted">Trang 1 / 1</span>
      <button class="btn btn-outline btn-sm" onclick="nextFeedPage()">Trang sau &raquo;</button>
    </div>
  </section>

  <!-- 2. CHI TIET IOC -->
  <section id="view-detail" class="view">
    <div class="toolbar">
      <input id="d-id" type="text" value="3947060" placeholder="Nhập IOC ID..." style="width:180px;" onkeydown="if(event.key==='Enter')loadDetail()"/>
      <button class="btn btn-primary" onclick="loadDetail()">Xem chi tiết</button>
      <button class="btn btn-outline btn-sm" onclick="showView('feed', document.querySelectorAll('.nav-btn')[0])">&larr; Quay lại Threat Feed</button>
    </div>
    <div id="detail-out"></div>
  </section>

  <!-- 3. PHAN TICH XEP HANG -->
  <section id="view-rank" class="view">
    <div class="toolbar">
      <label>Mô hình danh sách:</label>
      <select id="r-model" onchange="loadRankView()">
        <option value="M1">M1 — Entropy–TOPSIS</option>
        <option value="M2">M2 — Diversity Reranking</option>
        <option value="S0">S0 — Freshness</option>
        <option value="S1">S1 — Trọng số thủ công</option>
      </select>
      <label>Top-K:</label>
      <input id="r-k" type="number" value="100" min="5" max="1000" style="width:80px;"/>
      <label>Max IOC / Host (Cap):</label>
      <input id="r-cap" type="number" value="2" min="1" max="20" style="width:70px;"/>
      <button class="btn btn-primary" onclick="loadRankView()">Cập nhật phân tích</button>
    </div>
    <div id="rank-summary"></div>
    <div id="rank-chart"></div>
    <div id="rank-tables"></div>
  </section>

  <!-- 4. NGHIEN CUU -->
  <section id="view-research" class="view">__RESEARCH_HTML__</section>

  <!-- 5. CONG CU DU LIEU -->
  <section id="view-tools" class="view">
    <div class="two-col" style="margin-top:0;">
      <div class="box">
        <h3 class="sec-h" style="margin-top:0;">Xuất dữ liệu an toàn (CSV)</h3>
        <p class="muted">URL được defang (<code>hxxp://</code>, <code>[.]</code>) và lọc ký tự công thức chống CSV injection.</p>
        <div class="toolbar">
          <select id="ex-model">
            <option value="M1">M1 (Entropy–TOPSIS)</option>
            <option value="M2">M2 (Diversity Cap=2)</option>
            <option value="S0">S0 (Freshness)</option>
            <option value="S1">S1 (Weighted)</option>
          </select>
          <label>Top-K:</label>
          <input id="ex-k" type="number" value="100" min="1" max="1000" style="width:80px;"/>
          <button class="btn btn-primary" onclick="downloadExport()">Tải CSV an toàn</button>
        </div>

        <h3 class="sec-h">Nạp dữ liệu Sandbox (CSV &le; 25MB, &le; 100.000 dòng)</h3>
        <p class="muted">Dữ liệu nạp vào chế độ Sandbox tách biệt hoàn toàn với snapshot chuẩn.</p>
        <div class="toolbar">
          <input id="sb-file" type="file" accept=".csv"/>
        </div>
        <div class="toolbar">
          <input id="sb-snap" type="text" placeholder="snapshot_utc (vd: 2026-10-15T12:00:00Z)" style="width:260px;"/>
          <label><input id="sb-refit" type="checkbox"/> Refit trọng số Entropy</label>
        </div>
        <div class="toolbar">
          <button class="btn btn-primary" onclick="uploadSandbox()">Nạp Sandbox CSV</button>
          <button class="btn btn-outline" onclick="resetStandard()">Khôi phục Snapshot chuẩn</button>
        </div>
        <div id="sb-msg" style="font-size:13.5px; color:#b91c1c;"></div>
      </div>

      <div class="box">
        <h3 class="sec-h" style="margin-top:0;">Thông tin kỹ thuật &amp; Kiểm thử</h3>
        <div id="tech-info" class="muted" style="margin-bottom:10px;">Đang tải...</div>
        <button class="btn" onclick="runTests()">Chạy kiểm thử hệ thống (36 tests)</button>
        <pre id="test-out" class="term" style="margin-top:10px;">Chưa chạy kiểm thử.</pre>
      </div>
    </div>
  </section>
</main>

<script>
let feedPage = 1, feedTotalPages = 1;

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s == null ? '' : String(s);
  return d.innerHTML;
}

function showView(name, btn) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('view-' + name).classList.add('active');
  if (btn) btn.classList.add('active');
  if (name === 'detail') loadDetail();
  if (name === 'rank') loadRankView();
}

function showResearchSub(key, btn) {
  document.querySelectorAll('.rsub').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.sub-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('rsub-' + key).classList.add('active');
  if (btn) btn.classList.add('active');
}

function statusBadge(st) {
  return st === 'online' ? '<span class="tag tag-on">online</span>' : `<span class="tag tag-off">${esc(st)}</span>`;
}

function evidenceBadge(ev) {
  if (ev === 'supported') return '<span class="tag tag-sup">supported</span>';
  if (ev === 'inconclusive') return '<span class="tag tag-inc">inconclusive</span>';
  return '<span class="tag">NOT_CHECKED</span>';
}

function completenessBadge(it) {
  const ok = Number(it.tag_count) > 0 && Number(it.has_last_online) === 1;
  return ok ? '<span class="tag">Đầy đủ</span>' : '<span class="tag tag-off">Thiếu trường</span>';
}

async function refreshStatus() {
  const r = await fetch('/api/status');
  const d = await r.json();
  const modePill = d.is_sandbox
    ? `<span class="sandbox-pill">SANDBOX (${esc(d.weights_mode)})</span>`
    : '<span>Snapshot chuẩn</span>';
  document.getElementById('hdr-meta').innerHTML =
    `${modePill}<span>|</span><span><b>${Number(d.total_rows).toLocaleString('vi-VN')}</b> IOC</span><span>|</span><span><b>${Number(d.unique_hosts).toLocaleString('vi-VN')}</b> hosts</span><span>|</span><span><code>${esc(d.snapshot_utc)}</code></span>`;
  const warn = d.domain_warnings && d.domain_warnings.length ? `<br/>Cảnh báo: ${esc(d.domain_warnings.join('; '))}` : '';
  document.getElementById('tech-info').innerHTML =
    `<table class="kv">
      <tr><td>Chế độ dữ liệu</td><td>${d.is_sandbox ? 'Sandbox' : 'Snapshot chuẩn (Read-only)'} (${esc(d.weights_mode)})</td></tr>
      <tr><td>Thời điểm Snapshot</td><td><code>${esc(d.snapshot_utc)}</code></td></tr>
      <tr><td>Quy mô dữ liệu</td><td>${d.total_rows} IOC / ${d.unique_hosts} hosts / ${d.anomaly_rows} bất thường</td></tr>
      <tr><td>Hiệu năng nạp &amp; chấm điểm</td><td>${d.build_sec}s | Peak RAM: ${d.peak_ram_mb} MB</td></tr>
    </table>${warn}`;
}

async function loadFeed(p) {
  feedPage = p || 1;
  const qs = new URLSearchParams({
    q: document.getElementById('f-q').value,
    status: document.getElementById('f-status').value,
    freshness_band: document.getElementById('f-fresh').value,
    has_tags: document.getElementById('f-tags').value,
    completeness: document.getElementById('f-comp').value,
    evidence_filter: document.getElementById('f-ev').value,
    sort_by: document.getElementById('f-sort').value,
    page: feedPage,
    page_size: 25
  });
  const r = await fetch('/api/iocs?' + qs.toString());
  const d = await r.json();
  feedTotalPages = d.total_pages;
  document.getElementById('feed-summary').innerHTML =
    `Hiển thị <b>${d.items.length}</b> dòng trên tổng <b>${Number(d.total_matched).toLocaleString('vi-VN')}</b> / ${Number(d.total_dataset).toLocaleString('vi-VN')} IOC phù hợp.`;
  document.getElementById('feed-page-lbl').textContent = `Trang ${d.page} / ${d.total_pages}`;

  let html = '<div class="tbl-wrap"><table><thead><tr><th>Hạng M1</th><th>URL (Defanged)</th><th>Host / Domain</th><th>Tuổi (ngày) &amp; Độ mới</th><th>Trạng thái</th><th>Tags</th><th>Metadata</th><th>Bằng chứng</th><th></th></tr></thead><tbody>';
  for (const it of d.items) {
    const anom = it.anomaly_reason ? ` <span class="tag tag-warn">${esc(it.anomaly_reason)}</span>` : '';
    html += `<tr>
      <td><b>#${it.rank_M1}</b><br/><span class="muted">M2:#${it.rank_M2}</span></td>
      <td><code>${esc(it.url_defanged)}</code><br/><span class="muted">ID: ${esc(it.id)}</span>${anom}</td>
      <td>${esc(it.host_offline)}</td>
      <td>${Number(it.age_days).toFixed(2)} ng<br/><b>${Number(it.freshness_score).toFixed(4)}</b></td>
      <td>${statusBadge(it.url_status_clean)}</td>
      <td>${esc(it.tags_clean || '—')}</td>
      <td>${completenessBadge(it)}</td>
      <td>${evidenceBadge(it.evidence_verdict)}</td>
      <td><button class="btn btn-outline btn-sm" onclick="openIOC('${esc(it.id)}')">Chi tiết</button></td>
    </tr>`;
  }
  html += '</tbody></table></div>';
  document.getElementById('feed-table').innerHTML = html;
}

function resetFeedFilters() {
  document.getElementById('f-q').value = '';
  document.getElementById('f-status').value = 'all';
  document.getElementById('f-fresh').value = 'all';
  document.getElementById('f-tags').value = 'all';
  document.getElementById('f-comp').value = 'all';
  document.getElementById('f-ev').value = 'all';
  document.getElementById('f-sort').value = 'rank_M1';
  loadFeed(1);
}
function prevFeedPage() { if (feedPage > 1) loadFeed(feedPage - 1); }
function nextFeedPage() { if (feedPage < feedTotalPages) loadFeed(feedPage + 1); }

function openIOC(id) {
  document.getElementById('d-id').value = id;
  showView('detail', document.querySelectorAll('.nav-btn')[1]);
}

async function loadDetail() {
  const id = document.getElementById('d-id').value.trim();
  if (!id) return;
  const r = await fetch('/api/ioc?id=' + encodeURIComponent(id));
  const d = await r.json();
  if (!r.ok) {
    document.getElementById('detail-out').innerHTML = `<p style="color:#b91c1c;">${esc(d.error)}</p>`;
    return;
  }

  const reasons = [];
  if (d.url_status === 'online') reasons.push('URL đang hoạt động (online) tại thời điểm snapshot');
  else reasons.push('URL đã offline tại thời điểm snapshot');
  if (d.age_days <= 3) reasons.push(`Rất mới (${d.age_days} ngày)`);
  else if (d.age_days <= 30) reasons.push(`Còn mới (${d.age_days} ngày)`);
  else reasons.push(`Tuổi IOC cao (${d.age_days} ngày)`);
  if (d.tags_clean) reasons.push(`Có ngữ cảnh tags: ${d.tags_clean}`);
  else reasons.push('Thiếu tags phân loại');
  if (d.anomaly_reason) reasons.push(`Cảnh báo bất thường: ${d.anomaly_reason}`);

  const m1Rows = d.m1_breakdown.map(x =>
    `<tr><td>${esc(x.feature)}</td><td>${x.raw_value}</td><td>${x.l2_norm}</td><td>${x.normalized_z}</td><td>${x.entropy_weight}</td><td><b>${x.weighted_v}</b></td></tr>`
  ).join('');

  document.getElementById('detail-out').innerHTML = `
    <div class="detail-grid">
      <div class="box">
        <h3 class="sec-h" style="margin-top:0;">Thông tin IOC #${esc(d.id)}</h3>
        <table class="kv">
          <tr><td>URL (Defanged)</td><td><code>${esc(d.url_defanged)}</code></td></tr>
          <tr><td>Host / Domain</td><td>${esc(d.host_offline)}</td></tr>
          <tr><td>Trạng thái</td><td>${statusBadge(d.url_status)}</td></tr>
          <tr><td>Tuổi IOC &amp; Độ mới</td><td>${Number(d.age_days).toFixed(2)} ngày (Freshness = <b>${Number(d.scores.freshness_s0).toFixed(4)}</b>)</td></tr>
          <tr><td>Tags</td><td>${esc(d.tags_clean || '—')}</td></tr>
          <tr><td>Reporter</td><td>${esc(d.reporter || '—')}</td></tr>
          <tr><td>Lý do ưu tiên</td><td>${reasons.map(x => esc(x)).join('; ')}.</td></tr>
        </table>
      </div>
      <div class="box">
        <h3 class="sec-h" style="margin-top:0;">Kết quả xếp hạng &amp; Xác minh</h3>
        <table class="kv">
          <tr><td>Điểm TOPSIS M1</td><td><b>${d.scores.topsis_m1}</b> (S1 = ${d.scores.priority_s1})</td></tr>
          <tr><td>Thứ hạng M1 / M2</td><td><b>#${d.ranks.M1}</b> / <b>#${d.ranks.M2}</b></td></tr>
          <tr><td>Thứ hạng S0 / S1</td><td>#${d.ranks.S0} / #${d.ranks.S1}</td></tr>
          <tr><td>Xác minh độc lập</td><td>${evidenceBadge(d.evidence_verdict)} (${esc(d.evidence_source)})</td></tr>
          <tr><td>Chi tiết xác minh</td><td>${esc(d.evidence_reason)}</td></tr>
        </table>
      </div>
    </div>
    <details>
      <summary>Chi tiết công thức &amp; trọng số Entropy–TOPSIS (M1 — ${esc(d.weights_mode)})</summary>
      <div class="tbl-wrap" style="margin-top:8px;">
        <table>
          <thead><tr><th>Đặc trưng</th><th>Giá trị gốc</th><th>L2 Norm</th><th>Chuẩn hóa z_ij</th><th>Trọng số w_j</th><th>v_ij = w_j * z_ij</th></tr></thead>
          <tbody>${m1Rows}</tbody>
        </table>
      </div>
    </details>
  `;
}

function renderTradeoffSvg(m, k) {
  const rows = [
    { label: `Unique Host @${k}`, m1: m.m1_unique_hosts / k, m2: m.m2_unique_hosts / k, t1: `${m.m1_unique_hosts}/${k}`, t2: `${m.m2_unique_hosts}/${k}` },
    { label: `Mean Freshness @${k}`, m1: m.m1_mean_freshness, m2: m.m2_mean_freshness, t1: m.m1_mean_freshness, t2: m.m2_mean_freshness },
    { label: `Tags Coverage @${k}`, m1: m.m1_tags_cov, m2: m.m2_tags_cov, t1: m.m1_tags_cov, t2: m.m2_tags_cov },
  ];
  let svg = '<svg viewBox="0 0 760 145" style="width:100%; max-width:760px; border:1px solid #cbd5e1; background:#fff;">';
  svg += '<text x="14" y="20" font-size="12" font-weight="bold" fill="#0b1f3a">So sánh M1 (xanh đậm) và M2 Diversity (xanh dương) trên Top-' + k + '</text>';
  rows.forEach((r, idx) => {
    const y = 36 + idx * 36;
    const w1 = Math.max(2, Math.round(r.m1 * 380));
    const w2 = Math.max(2, Math.round(r.m2 * 380));
    svg += `<text x="14" y="${y + 13}" font-size="12" fill="#0f172a">${r.label}</text>`;
    svg += `<rect x="190" y="${y}" width="${w1}" height="10" fill="#0b1f3a"/><text x="${196 + w1}" y="${y + 9}" font-size="11" fill="#0b1f3a">${r.t1}</text>`;
    svg += `<rect x="190" y="${y + 13}" width="${w2}" height="10" fill="#1d4ed8"/><text x="${196 + w2}" y="${y + 22}" font-size="11" fill="#1d4ed8">${r.t2}</text>`;
  });
  svg += '</svg>';
  return svg;
}

async function loadRankView() {
  const model = document.getElementById('r-model').value;
  const k = document.getElementById('r-k').value;
  const cap = document.getElementById('r-cap').value;
  const [rM2, rList] = await Promise.all([
    fetch(`/api/m2?top_k=${encodeURIComponent(k)}&max_per_host=${encodeURIComponent(cap)}`),
    fetch(`/api/iocs?sort_by=rank_${encodeURIComponent(model)}&page=1&page_size=${Math.min(50, Number(k) || 25)}`)
  ]);
  const dm2 = await rM2.json();
  const dlist = await rList.json();
  const m = dm2.metrics;

  document.getElementById('rank-summary').innerHTML = `
    <div class="metrics-row">
      <div class="metric-box"><div class="mv">${m.m1_unique_hosts} &rarr; ${m.m2_unique_hosts}</div><div class="ml">Unique Host @${dm2.top_k} (Cap=${dm2.max_per_host})</div></div>
      <div class="metric-box"><div class="mv">${m.m1_mean_freshness} &rarr; ${m.m2_mean_freshness}</div><div class="ml">Mean Freshness @${dm2.top_k}</div></div>
      <div class="metric-box"><div class="mv">${m.m1_tags_cov} &rarr; ${m.m2_tags_cov}</div><div class="ml">Tags Coverage @${dm2.top_k}</div></div>
      <div class="metric-box"><div class="mv">${dm2.dropped_count} / ${dm2.added_count}</div><div class="ml">IOC đẩy / bổ sung (${dm2.elapsed_ms} ms)</div></div>
    </div>
  `;
  document.getElementById('rank-chart').innerHTML = renderTradeoffSvg(m, dm2.top_k);

  const fmtRows = dlist.items.map(it =>
    `<tr><td><b>#${esc(it['rank_' + model])}</b></td><td><code>${esc(it.url_defanged)}</code></td><td>${esc(it.host_offline)}</td><td>${Number(it.freshness_score).toFixed(4)}</td><td>${statusBadge(it.url_status_clean)}</td><td>${esc(it.tags_clean || '—')}</td><td>${it.rank_S0}/${it.rank_S1}/${it.rank_M1}/${it.rank_M2}</td><td><button class="btn btn-outline btn-sm" onclick="openIOC('${esc(it.id)}')">Chi tiết</button></td></tr>`
  ).join('');

  const fmtDiff = arr => arr.map(x =>
    `<tr><td>${esc(x.id)}</td><td><code>${esc(x.url_defanged)}</code></td><td>${esc(x.host_offline)}</td><td>#${x.rank_M1}</td><td>#${x.rank_M2}</td></tr>`
  ).join('');

  document.getElementById('rank-tables').innerHTML = `
    <h3 class="sec-h">Danh sách Top theo mô hình ${esc(model)} (hiển thị tối đa 50)</h3>
    <div class="tbl-wrap"><table><thead><tr><th>Rank ${esc(model)}</th><th>URL (Defanged)</th><th>Host</th><th>Freshness</th><th>Trạng thái</th><th>Tags</th><th>S0/S1/M1/M2</th><th></th></tr></thead><tbody>${fmtRows}</tbody></table></div>
    <div class="two-col">
      <div><h3 class="sec-h">IOC bị đẩy khỏi Top-${dm2.top_k} M1</h3><div class="tbl-wrap"><table><thead><tr><th>ID</th><th>URL</th><th>Host</th><th>M1</th><th>M2</th></tr></thead><tbody>${fmtDiff(dm2.dropped_sample)}</tbody></table></div></div>
      <div><h3 class="sec-h">IOC bổ sung vào Top-${dm2.top_k} M2</h3><div class="tbl-wrap"><table><thead><tr><th>ID</th><th>URL</th><th>Host</th><th>M1</th><th>M2</th></tr></thead><tbody>${fmtDiff(dm2.added_sample)}</tbody></table></div></div>
    </div>
  `;
}

async function loadResearchAudit(p) {
  const f = document.getElementById('res-ev-filter').value;
  const r = await fetch(`/api/iocs?evidence_filter=${encodeURIComponent(f)}&page=${p}&page_size=25`);
  const d = await r.json();
  let html = `<p class="muted">Tìm thấy <b>${d.total_matched}</b> IOC ở trạng thái <b>${esc(f)}</b> (trang ${d.page}/${d.total_pages}).</p>` +
    '<div class="tbl-wrap"><table><thead><tr><th>ID</th><th>URL (Defanged)</th><th>Host</th><th>M1 Rank</th><th>Verdict</th><th>Nguồn</th><th>Bằng chứng</th></tr></thead><tbody>';
  for (const it of d.items) {
    html += `<tr><td>${esc(it.id)}</td><td><code>${esc(it.url_defanged)}</code></td><td>${esc(it.host_offline)}</td><td>#${it.rank_M1}</td><td>${evidenceBadge(it.evidence_verdict)}</td><td>${esc(it.evidence_source)}</td><td>${esc(it.evidence_reason)}</td></tr>`;
  }
  document.getElementById('res-audit-out').innerHTML = html + '</tbody></table></div>';
}

async function loadResearchAnomalies(p) {
  const r = await fetch(`/api/iocs?anomaly_only=1&page=${p}&page_size=25`);
  const d = await r.json();
  let html = `<p class="muted">Tổng <b>${d.total_matched}</b> IOC có bất thường (trang ${d.page}/${d.total_pages}).</p>` +
    '<div class="tbl-wrap"><table><thead><tr><th>ID</th><th>URL (Defanged)</th><th>Host</th><th>Lý do bất thường</th><th>Hạng M1</th><th></th></tr></thead><tbody>';
  for (const it of d.items) {
    html += `<tr><td>${esc(it.id)}</td><td><code>${esc(it.url_defanged)}</code></td><td>${esc(it.host_offline)}</td><td><span class="tag tag-warn">${esc(it.anomaly_reason)}</span></td><td>#${it.rank_M1}</td><td><button class="btn btn-outline btn-sm" onclick="openIOC('${esc(it.id)}')">Chi tiết</button></td></tr>`;
  }
  document.getElementById('res-anom-out').innerHTML = html + '</tbody></table></div>';
}

function downloadExport() {
  const m = document.getElementById('ex-model').value;
  const k = document.getElementById('ex-k').value;
  window.location.href = `/api/export?model=${encodeURIComponent(m)}&top_k=${encodeURIComponent(k)}`;
}

async function uploadSandbox() {
  const fileEl = document.getElementById('sb-file');
  if (!fileEl.files.length) { document.getElementById('sb-msg').textContent = 'Vui lòng chọn file CSV.'; return; }
  const raw = await fileEl.files[0].text();
  const snap = document.getElementById('sb-snap').value;
  const refit = document.getElementById('sb-refit').checked;
  const r = await fetch('/api/sandbox/import', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({csv_text: raw, snapshot_utc: snap, refit_entropy: refit})
  });
  const d = await r.json();
  if (!r.ok) { document.getElementById('sb-msg').textContent = 'Lỗi: ' + d.error; return; }
  document.getElementById('sb-msg').style.color = '#166534';
  document.getElementById('sb-msg').textContent = `Đã nạp ${d.total_rows} IOC vào chế độ Sandbox.`;
  await refreshStatus();
  await loadFeed(1);
}

async function resetStandard() {
  await fetch('/api/sandbox/reset', {method: 'POST'});
  document.getElementById('sb-msg').style.color = '#166534';
  document.getElementById('sb-msg').textContent = 'Đã khôi phục snapshot chuẩn (72.648 IOC).';
  await refreshStatus();
  await loadFeed(1);
}

async function runTests() {
  document.getElementById('test-out').textContent = 'Đang chạy 36 kiểm thử...';
  const r = await fetch('/api/run-tests');
  const d = await r.json();
  document.getElementById('test-out').textContent = d.output;
}

async function checkIOC() {
  const q = document.getElementById('chk-q').value.trim();
  const box = document.getElementById('ioc-check-result');
  if (!q) { box.classList.remove('active'); box.innerHTML = ''; return; }
  const r = await fetch('/api/check-ioc?q=' + encodeURIComponent(q));
  const d = await r.json();
  box.classList.add('active');
  if (!r.ok) {
    box.innerHTML = `<div style="color:#991b1b;"><b>Lỗi đầu vào:</b> ${esc(d.error)}</div>`;
    return;
  }
  if (d.status === 'FOUND') {
    const dq = d.data_quality;
    const missTxt = dq.missing_fields.length ? `Thiếu: ${esc(dq.missing_fields.join(', '))}` : 'Đầy đủ';
    const anomTxt = dq.anomaly_reason ? ` | Bất thường: <span class="tag tag-warn">${esc(dq.anomaly_reason)}</span>` : '';
    const matchTxt = d.host_match_count > 1 ? ` (${d.host_match_count} IOC cùng host, hiển thị hạng M1 cao nhất)` : '';
    box.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div><span class="tag tag-sup">FOUND</span> <code>${esc(d.url_defanged)}</code> (ID: <b>${esc(d.id)}</b>)${matchTxt}</div>
        <button class="btn btn-outline btn-sm" onclick="openIOC('${esc(d.id)}')">Xem chi tiết</button>
      </div>
      <div class="check-cols">
        <div class="box"><b>Ưu tiên xếp hạng</b><br/>M1: <b>#${d.ranks.M1}</b> (TOPSIS=${d.scores.topsis_m1})<br/>M2: <b>#${d.ranks.M2}</b> | Freshness: <b>${d.scores.freshness_s0}</b> (${d.age_days} ng)</div>
        <div class="box"><b>Chất lượng dữ liệu</b><br/>Trạng thái: ${statusBadge(d.url_status)} | ${missTxt}<br/>Tags: ${esc(d.tags_clean || '—')}${anomTxt}</div>
        <div class="box"><b>Bằng chứng xác minh</b><br/>${evidenceBadge(d.evidence.verdict)} (${esc(d.evidence.source)})<br/><span class="muted">Điểm TOPSIS phản ánh mức ưu tiên, không kết luận an toàn/độc hại.</span></div>
      </div>
    `;
    return;
  }
  box.innerHTML = `
    <div><span class="tag tag-inc">NOT_FOUND</span> Không tìm thấy <code>${esc(d.normalized_defanged)}</code> (${esc(d.input_type)}) trong ${Number(d.total_searched).toLocaleString('vi-VN')} IOC.</div>
    <div class="toolbar" style="margin-top:8px; margin-bottom:4px;">
      <input id="sb-eval-date" type="text" placeholder="dateadded UTC (vd 2026-10-09 12:00:00)" style="width:230px;"/>
      <select id="sb-eval-status"><option value="">url_status...</option><option value="online">online</option><option value="offline">offline</option></select>
      <input id="sb-eval-tags" type="text" placeholder="tags (tùy chọn)" style="width:140px;"/>
      <input id="sb-eval-last" type="text" placeholder="last_online UTC (tùy chọn)" style="width:200px;"/>
      <input id="sb-eval-snap" type="text" placeholder="snapshot_utc (vd 2026-10-09T17:02:07Z)" style="width:230px;"/>
      <button class="btn btn-sm" onclick="evaluateNewIOC('${esc(d.normalized_defanged)}')">Đánh giá thử (Sandbox)</button>
    </div>
    <div id="sb-eval-out"></div>
  `;
}

async function evaluateNewIOC(normVal) {
  const out = document.getElementById('sb-eval-out');
  const payload = {
    ioc_input: document.getElementById('chk-q').value.trim() || normVal,
    dateadded: document.getElementById('sb-eval-date').value.trim(),
    url_status: document.getElementById('sb-eval-status').value,
    tags: document.getElementById('sb-eval-tags').value.trim(),
    last_online: document.getElementById('sb-eval-last').value.trim(),
    snapshot_utc: document.getElementById('sb-eval-snap').value.trim(),
  };
  const r = await fetch('/api/check-ioc/evaluate', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const d = await r.json();
  if (!r.ok) { out.innerHTML = `<span style="color:#991b1b;">${esc(d.error)}</span>`; return; }
  if (d.status === 'INSUFFICIENT_DATA') {
    out.innerHTML = `<div style="color:#92400e; margin-top:6px;"><span class="tag tag-inc">INSUFFICIENT_DATA</span> ${esc(d.message)}</div>`;
    return;
  }
  const miss = d.data_quality.missing_fields.length ? `Thiếu: ${esc(d.data_quality.missing_fields.join(', '))}` : 'Đầy đủ';
  out.innerHTML = `
    <div class="check-cols">
      <div class="box"><b>Ưu tiên Sandbox</b><br/>TOPSIS M1: <b>${d.scores.topsis_m1}</b><br/>Freshness: <b>${d.scores.freshness_s0}</b> (${d.age_days} ng)</div>
      <div class="box"><b>Chất lượng dữ liệu</b><br/>${statusBadge(d.url_status)} | ${miss}<br/>Tags: ${esc(d.tags_clean || '—')}</div>
      <div class="box"><b>Bằng chứng xác minh</b><br/>${evidenceBadge(d.evidence.verdict)}<br/><span class="muted">${esc(d.evidence.reason)}</span></div>
    </div>
  `;
}

refreshStatus().then(() => loadFeed(1));
</script>
</body>
</html>"""


class LabHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        if parsed.path == "/":
            html_str = INDEX_HTML.replace("__RESEARCH_HTML__", _render_research_html())
            raw = html_str.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path.startswith("/figures/"):
            fname = Path(parsed.path).name
            fig_dir = (FR_DIR / "figures").resolve()
            fpath = (fig_dir / fname).resolve()
            if fpath.is_relative_to(fig_dir) and fpath.exists() and fpath.suffix.lower() == ".png":
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if parsed.path == "/api/status":
            b = ENGINE.get_active_bundle()
            self._send_json(200, {
                "is_sandbox": b["is_sandbox"],
                "snapshot_utc": b["snapshot_utc"],
                "total_rows": b["total_rows"],
                "unique_hosts": b["unique_hosts"],
                "anomaly_rows": b["anomaly_rows"],
                "weights_mode": b["weights_mode"],
                "domain_warnings": b["domain_warnings"],
                "build_sec": b["build_sec"],
                "peak_ram_mb": b["peak_ram_mb"],
            })
            return

        if parsed.path == "/api/iocs":
            res = ENGINE.query_iocs(
                q=qs.get("q", [""])[0],
                status=qs.get("status", ["all"])[0],
                has_tags=qs.get("has_tags", ["all"])[0],
                freshness_band=qs.get("freshness_band", ["all"])[0],
                completeness=qs.get("completeness", ["all"])[0],
                anomaly_only=qs.get("anomaly_only", ["0"])[0] == "1",
                evidence_filter=qs.get("evidence_filter", ["all"])[0],
                sort_by=qs.get("sort_by", ["rank_M1"])[0],
                page=int(qs.get("page", ["1"])[0]),
                page_size=int(qs.get("page_size", ["25"])[0]),
            )
            self._send_json(200, res)
            return

        if parsed.path == "/api/ioc":
            try:
                res = ENGINE.analyze_ioc(qs.get("id", [""])[0])
                self._send_json(200, res)
            except KeyError as exc:
                self._send_json(404, {"error": str(exc)})
            return

        if parsed.path == "/api/check-ioc":
            try:
                res = ENGINE.lookup_ioc(qs.get("q", [""])[0])
                self._send_json(200, res)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            return

        if parsed.path == "/api/m2":
            res = ENGINE.recompute_m2(
                top_k=int(qs.get("top_k", ["100"])[0]),
                max_per_host=int(qs.get("max_per_host", ["2"])[0]),
            )
            self._send_json(200, res)
            return

        if parsed.path == "/api/export":
            csv_str = ENGINE.export_safe_csv(
                model=qs.get("model", ["M1"])[0],
                top_k=int(qs.get("top_k", ["100"])[0]),
            )
            raw = csv_str.encode("utf-8-sig")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", "attachment; filename=dt132_export_safe.csv")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/run-tests":
            outs = []
            for s in ("scripts/test_dt132.py", "scripts/test_final_models.py", "scripts/test_demo_lab.py"):
                r = subprocess.run([sys.executable, "-B", str(BASE_DIR / s)], capture_output=True, text=True, cwd=str(BASE_DIR))
                outs.append(f"$ python -B {s}\n{r.stderr.strip() or r.stdout.strip()}")
            self._send_json(200, {"output": "\n\n".join(outs)})
            return

        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/sandbox/reset":
            ENGINE.switch_to_standard()
            self._send_json(200, {"status": "ok"})
            return

        if parsed.path == "/api/check-ioc/evaluate":
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 65536:
                self._send_json(400, {"error": "Payload không hợp lệ."})
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                res = ENGINE.evaluate_new_ioc_sandbox(
                    ioc_input=str(body.get("ioc_input", "")),
                    dateadded=str(body.get("dateadded", "")),
                    url_status=str(body.get("url_status", "")),
                    tags=str(body.get("tags", "")),
                    last_online=str(body.get("last_online", "")),
                    snapshot_utc=str(body.get("snapshot_utc", "")),
                )
                self._send_json(200, res)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return

        if parsed.path == "/api/sandbox/import":
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_UPLOAD_BYTES + 4096:
                self._send_json(413, {"error": f"Payload vuot gioi han {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."})
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                csv_bytes = str(body.get("csv_text", "")).encode("utf-8")
                sb = ENGINE.import_sandbox_csv(
                    raw_bytes=csv_bytes,
                    snapshot_utc_input=str(body.get("snapshot_utc", "")),
                    refit_entropy=bool(body.get("refit_entropy", False)),
                )
                self._send_json(200, {"status": "ok", "total_rows": sb["total_rows"]})
            except ValueError as exc:
                self._send_json(422, {"error": str(exc)})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return

        self.send_error(404)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="DT132 IOC Quality Feed")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args()

    ENGINE.ensure_standard_loaded()
    server = ThreadingHTTPServer((args.host, args.port), LabHandler)
    url = f"http://{args.host}:{args.port}/"
    print(f"[DT132 IOC Quality Feed] Dang chay offline tai: {url} (Ctrl+C de dung)")
    if args.open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[DT132 IOC Quality Feed] Da dung.")
        server.server_close()


if __name__ == "__main__":
    main()
