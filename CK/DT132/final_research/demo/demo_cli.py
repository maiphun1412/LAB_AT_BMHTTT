"""
DT132 | ĐÁNH GIÁ CHẤT LƯỢNG THREAT FEED (Demo Nghiên cứu Python Terminal CLI).
Tái sử dụng trực tiếp pipeline gốc và IOCLabEngine trên toàn bộ 72.648 IOC.

Chế độ chạy:
  1. Menu tương tác:       python -B final_research/demo/demo_cli.py
  2. Trình diễn pipeline:  python -B final_research/demo/demo_cli.py --presentation
  3. Tự động demo nhanh:   python -B final_research/demo/demo_cli.py --auto
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

DEMO_DIR = Path(__file__).resolve().parent
BASE_DIR = DEMO_DIR.parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"
FR_DIR = BASE_DIR / "final_research"
CLI_OUT_DIR = DEMO_DIR / "cli_output"

for p in (DEMO_DIR, SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from audit_sample_100 import defang_url  # noqa: E402
from ingest_clean import (  # noqa: E402
    _find_header_line_index,
    compute_sha256,
    ingest_and_clean,
    parse_header_metadata,
)
from lab_backend import IOCLabEngine, _get_process_rss_mb  # noqa: E402
from m1_m2_models import (  # noqa: E402
    M1_FEATURE_SPECS,
    extract_m1_features,
    fit_entropy_weights,
    rank_m1,
    rerank_diversity,
)
from run_10seed_and_benchmark import (  # noqa: E402
    MODELS_4 as BENCH_MODELS_4,
    SEEDS_10,
    run_10seed_experiment,
    run_performance_benchmark,
)
from run_experiments import rank_dataframe  # noqa: E402
from score_rank import compute_scores  # noqa: E402


def _setup_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


_ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[90m",
    "white": "\033[97m",
    "cyan": "\033[96m",
    "yellow": "\033[93m",
    "blue": "\033[94m",
    "green": "\033[92m",
    "red": "\033[91m",
}
_ANSI_RE = re.compile(r"\033\[[0-9;]*m")
_MODEL_COLORS = {
    "S0": "cyan",
    "S0_Baseline": "cyan",
    "S1": "yellow",
    "S1_Balanced": "yellow",
    "S2_FreshnessHeavy": "dim",
    "S3_MetadataHeavy": "dim",
    "M1": "blue",
    "M1_Entropy_TOPSIS": "blue",
    "M2": "green",
    "M2_Diversity_Cap2": "green",
}
_BRAILLE_BITS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)
_BLOCKS = " ▁▂▃▄▅▆▇█"
_FORCE_COLOR: bool | None = None


def _enable_windows_ansi() -> None:
    if os.name != "nt":
        return
    try:
        k32 = ctypes.windll.kernel32
        for handle_id in (-11, -12):
            h = k32.GetStdHandle(handle_id)
            mode = ctypes.c_uint32()
            if k32.GetConsoleMode(h, ctypes.byref(mode)):
                k32.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass


def _use_color() -> bool:
    if _FORCE_COLOR is not None:
        return _FORCE_COLOR
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR") == "1":
        return True
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def _c(text: str, *styles: str) -> str:
    if not _use_color() or not styles:
        return text
    prefix = "".join(_ANSI.get(s, "") for s in styles)
    return f"{prefix}{text}{_ANSI['reset']}" if prefix else text


def _vis_len(text: str) -> int:
    return len(_ANSI_RE.sub("", text))


def _term_width() -> int:
    cols = shutil.get_terminal_size((100, 30)).columns
    return max(78, min(114, int(cols)))


def _print_banner(title: str) -> None:
    w = _term_width()
    line = _c("=" * w, "dim")
    print(f"\n{line}\n  {_c(title, 'bold', 'white')}\n{line}")


def _bar(val: float, max_val: float, width: int, ch: str = "█") -> str:
    if max_val <= 0 or val <= 0:
        return ""
    n = max(1, int(round((val / max_val) * width)))
    return ch * min(width, n)


def _print_bar_chart(
    title: str,
    rows: list[tuple[str, float, str, str]],
    max_val: float,
    label_w: int = 23,
) -> None:
    tw = _term_width()
    max_info_w = max((len(info) for _, _, _, info in rows), default=12)
    bar_w = max(12, tw - label_w - max_info_w - 6)
    print(f"\n{_c(title, 'bold', 'cyan')}")
    print(_c("-" * min(tw, label_w + bar_w + max_info_w + 5), "dim"))
    for lbl, val, color, info in rows:
        lbl_txt = (lbl[: label_w - 1] + "…") if len(lbl) > label_w else lbl.ljust(label_w)
        b = _bar(val, max_val, bar_w, "█")
        pad = " " * max(0, bar_w - len(b))
        print(f"{lbl_txt} {_c('│', 'dim')} {_c(b, color)}{pad} {info}")


def _print_vertical_bar_chart(
    title: str,
    items: list[tuple[str, float, str, str]],
    y_max: float,
    y_fmt: str = "{:.0f}",
    height: int = 9,
) -> None:
    tw = _term_width()
    n = len(items)
    y_lbls = [y_fmt.format(y_max * r / height) for r in range(height, -1, -1)]
    y_w = max(len(s) for s in y_lbls)
    avail = max(24, tw - y_w - 4)
    slot_w = max(8, min(16, avail // max(1, n)))
    col_w = max(3, min(6, slot_w - 3))

    print(f"\n{_c(title, 'bold', 'cyan')}")
    # Value labels on top
    val_line = " " * (y_w + 3) + "".join(val_txt.center(slot_w) for _, _, _, val_txt in items)
    print(val_line[:tw])

    for r in range(height, 0, -1):
        y_tick = y_fmt.format(y_max * r / height) if r in (height, height // 2, 1) else ""
        row_cells = []
        for _, val, color, _ in items:
            frac = (val / y_max) * height if y_max > 0 else 0.0
            if frac >= r:
                cell = _c("█" * col_w, color)
            elif frac > r - 1:
                idx = max(1, min(8, int(round((frac - (r - 1)) * 8))))
                cell = _c(_BLOCKS[idx] * col_w, color)
            else:
                cell = " " * col_w
            pad_l = (slot_w - col_w) // 2
            pad_r = slot_w - col_w - pad_l
            row_cells.append((" " * pad_l) + cell + (" " * pad_r))
        print(f"{y_tick.rjust(y_w)} {_c('┤', 'dim')} {''.join(row_cells)}")

    axis_y0 = y_fmt.format(0).rjust(y_w)
    print(f"{axis_y0} {_c('└' + '─' * (slot_w * n + 1), 'dim')}")
    lbl_line = " " * (y_w + 3) + "".join(lbl[:slot_w].center(slot_w) for lbl, _, _, _ in items)
    print(_c(lbl_line[:tw], "bold"))


def _print_grouped_vertical_bar_chart(
    title: str,
    categories: list[str],
    s1_vals: list[float],
    m1_vals: list[float],
    y_max: float = 0.55,
    height: int = 9,
) -> None:
    tw = _term_width()
    n = len(categories)
    y_w = 5
    avail = max(30, tw - y_w - 4)
    slot_w = max(10, min(18, avail // max(1, n)))
    bar_w = max(2, min(3, (slot_w - 4) // 2))

    print(f"\n{_c(title, 'bold', 'cyan')}")
    print(f"  Chú giải: {_c('██', 'yellow')} S1 thủ công   {_c('██', 'blue')} M1 Entropy (dev_split=36.324)")

    for r in range(height, 0, -1):
        y_tick = f"{(y_max * r / height):.2f}" if r in (height, height // 2, 1) else ""
        cells = []
        for v1, v2 in zip(s1_vals, m1_vals):
            def _seg(v: float, clr: str) -> str:
                frac = (v / y_max) * height if y_max > 0 else 0.0
                if frac >= r:
                    return _c("█" * bar_w, clr)
                if frac > r - 1:
                    idx = max(1, min(8, int(round((frac - (r - 1)) * 8))))
                    return _c(_BLOCKS[idx] * bar_w, clr)
                return " " * bar_w

            pair = _seg(v1, "yellow") + " " + _seg(v2, "blue")
            pair_len = bar_w * 2 + 1
            pad_l = (slot_w - pair_len) // 2
            pad_r = slot_w - pair_len - pad_l
            cells.append((" " * pad_l) + pair + (" " * pad_r))
        print(f"{y_tick.rjust(y_w)} {_c('┤', 'dim')} {''.join(cells)}")

    print(f"{'0.00'.rjust(y_w)} {_c('└' + '─' * (slot_w * n + 1), 'dim')}")
    print(_c(" " * (y_w + 3) + "".join(c[:slot_w].center(slot_w) for c in categories), "bold"))
    s1_line = " " * (y_w + 3) + "".join(f"S1:{v:.2f}".center(slot_w) for v in s1_vals)
    m1_line = " " * (y_w + 3) + "".join(f"M1:{v:.3f}".center(slot_w) for v in m1_vals)
    print(_c(s1_line[:tw], "yellow"))
    print(_c(m1_line[:tw], "blue"))


def _print_braille_line_chart(
    title: str,
    x_labels: list[str],
    series: list[tuple[str, list[float], str]],
    y_min: float,
    y_max: float,
    y_fmt: str = "{:.3f}",
    plot_rows: int = 8,
) -> None:
    tw = _term_width()
    y_w = max(len(y_fmt.format(y_min)), len(y_fmt.format(y_max)))
    plot_cols = max(24, min(64, tw - y_w - 8))
    dot_w = plot_cols * 2
    dot_h = plot_rows * 4

    grid_bits = [[0] * plot_cols for _ in range(plot_rows)]
    grid_clr = [[""] * plot_cols for _ in range(plot_rows)]

    def _to_dot(xi: int, yv: float) -> tuple[int, int]:
        dx = int(round(xi * (dot_w - 3) / max(1, len(x_labels) - 1))) + 1
        norm = (yv - y_min) / max(1e-9, y_max - y_min)
        norm = max(0.0, min(1.0, norm))
        dy = int(round((1.0 - norm) * (dot_h - 1)))
        return dx, dy

    for _, y_vals, color in series:
        pts = [_to_dot(i, yv) for i, yv in enumerate(y_vals)]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            steps = max(1, abs(x1 - x0), abs(y1 - y0))
            for s in range(steps + 1):
                px = int(round(x0 + (x1 - x0) * s / steps))
                py = int(round(y0 + (y1 - y0) * s / steps))
                cx, cy = px // 2, py // 4
                if 0 <= cx < plot_cols and 0 <= cy < plot_rows:
                    grid_bits[cy][cx] |= _BRAILLE_BITS[py % 4][px % 2]
                    grid_clr[cy][cx] = color

    print(f"\n{_c(title, 'bold', 'cyan')}")
    legend = "   ".join(_c(f"● {name}", clr) for name, _, clr in series)
    print(f"  {legend}")
    for r in range(plot_rows):
        if r == 0:
            y_tick = y_fmt.format(y_max)
        elif r == plot_rows // 2:
            y_tick = y_fmt.format((y_max + y_min) / 2.0)
        elif r == plot_rows - 1:
            y_tick = y_fmt.format(y_min)
        else:
            y_tick = ""
        line_chars = []
        for c in range(plot_cols):
            bits = grid_bits[r][c]
            if bits:
                line_chars.append(_c(chr(0x2800 + bits), grid_clr[r][c]))
            else:
                line_chars.append(" ")
        print(f"{y_tick.rjust(y_w)} {_c('│', 'dim')} {''.join(line_chars)}")

    print(f"{' ' * y_w} {_c('└' + '─' * (plot_cols + 1), 'dim')}")
    # Place x_labels evenly under plot_cols
    x_buf = [" "] * (plot_cols + 4)
    for i, xl in enumerate(x_labels):
        pos = int(round(i * max(1, plot_cols - len(xl)) / max(1, len(x_labels) - 1)))
        for j, ch in enumerate(xl):
            if pos + j < len(x_buf):
                x_buf[pos + j] = ch
    print(_c(" " * (y_w + 3) + "".join(x_buf).rstrip(), "bold"))


def _print_errorbar_vertical_chart(
    title: str,
    items: list[tuple[str, float, float, str]],
    y_max: float = 100.0,
    height: int = 9,
) -> None:
    tw = _term_width()
    n = len(items)
    y_w = 4
    avail = max(28, tw - y_w - 4)
    slot_w = max(11, min(18, avail // max(1, n)))
    col_w = 5

    print(f"\n{_c(title, 'bold', 'cyan')}")
    val_line = " " * (y_w + 3) + "".join(f"{m:.1f}±{sd:.1f}".center(slot_w) for _, m, sd, _ in items)
    print(val_line[:tw])

    for r in range(height, 0, -1):
        y_tick = f"{int(round(y_max * r / height))}" if r in (height, height // 2, 1) else ""
        cells = []
        for _, mean_v, sd_v, color in items:
            top_v = ((mean_v + sd_v) / y_max) * height
            mid_v = (mean_v / y_max) * height
            bot_v = (max(0.0, mean_v - sd_v) / y_max) * height
            if r <= mid_v:
                if bot_v <= r <= top_v:
                    cell = _c("██", color) + _c("│", "white") + _c("██", color)
                else:
                    cell = _c("█" * col_w, color)
            elif r - 1 < top_v:
                if top_v - (r - 1) <= 0.5:
                    cell = "  " + _c("┬", "white") + "  "
                else:
                    cell = "  " + _c("│", "white") + "  "
            else:
                cell = " " * col_w
            pad_l = (slot_w - col_w) // 2
            pad_r = slot_w - col_w - pad_l
            cells.append((" " * pad_l) + cell + (" " * pad_r))
        print(f"{y_tick.rjust(y_w)} {_c('┤', 'dim')} {''.join(cells)}")

    print(f"{'0'.rjust(y_w)} {_c('└' + '─' * (slot_w * n + 1), 'dim')}")
    print(_c(" " * (y_w + 3) + "".join(lbl[:slot_w].center(slot_w) for lbl, _, _, _ in items), "bold"))


def _print_table(headers: list[str], rows: list[list[str]], right_align: set[int] | None = None) -> None:
    right_align = right_align or set()
    str_rows = [[str(c) for c in r] for r in rows]
    widths = [len(str(h)) for h in headers]
    for r in str_rows:
        for i, c in enumerate(r):
            if i < len(widths):
                widths[i] = max(widths[i], len(c))

    max_total = _term_width()
    sep_total = 3 * max(0, len(headers) - 1)
    avail = max(20, max_total - sep_total)
    while sum(widths) > avail:
        idx = max(range(len(widths)), key=lambda i: widths[i])
        if widths[idx] <= 6:
            break
        widths[idx] -= 1

    def _fit(val: str, w: int) -> str:
        if len(val) > w:
            return (val[: w - 1] + "…") if w > 1 else val[:w]
        return val

    def _fmt_row(vals: list[str]) -> str:
        cells = []
        for i, v in enumerate(vals):
            w = widths[i]
            fv = _fit(v, w)
            cells.append(fv.rjust(w) if i in right_align else fv.ljust(w))
        return " | ".join(cells)

    sep = "-+-".join("-" * w for w in widths)
    print(_fmt_row([str(h) for h in headers]))
    print(sep)
    for r in str_rows:
        print(_fmt_row(r))


@dataclass
class ResearchSession:
    """Trang thai phien nghien cuu tuong tac (tach biet hoan toan voi benchmark chuan)."""

    half_life_days: float = 7.0
    top_k: int = 100
    max_per_host: int = 2
    weights_source: str = "dev_standard"
    weights_dict: dict[str, float] | None = None
    last_ioc_query: str = "3947060"
    sandbox_master: pd.DataFrame | None = None
    sandbox_metrics: dict = field(default_factory=dict)

    @property
    def is_sandbox(self) -> bool:
        return (
            abs(self.half_life_days - 7.0) > 1e-9
            or self.weights_dict is not None
            or self.sandbox_master is not None
        )

    def status_tag(self) -> str:
        if self.sandbox_master is not None or abs(self.half_life_days - 7.0) > 1e-9 or self.weights_dict is not None:
            return f"[SANDBOX: half_life={self.half_life_days:g}d | K={self.top_k} | cap={self.max_per_host} | w={self.weights_source}]"
        return f"[CHUẨN: half_life=7d | K={self.top_k} | cap={self.max_per_host} | w=dev_standard]"

    def reset_to_standard(self, engine: IOCLabEngine) -> None:
        self.half_life_days = 7.0
        self.top_k = 100
        self.max_per_host = 2
        self.weights_source = "dev_standard"
        self.weights_dict = None
        self.sandbox_master = None
        self.sandbox_metrics = {}
        engine.switch_to_standard()

    def active_master(self, engine: IOCLabEngine) -> pd.DataFrame:
        if self.sandbox_master is not None:
            return self.sandbox_master
        return engine.get_active_bundle()["master"]

    def recompute_sandbox(
        self,
        engine: IOCLabEngine,
        half_life_days: float | None = None,
        max_per_host: int | None = None,
        weights_dict: dict[str, float] | None = None,
        weights_source: str | None = None,
    ) -> float:
        """Tinh lai toan bo Freshness -> 5 dac trung -> S0/S1/M1/M2 trong RAM (khong sua du lieu goc)."""
        if half_life_days is not None:
            self.half_life_days = float(half_life_days)
        if max_per_host is not None:
            self.max_per_host = int(max_per_host)
        if weights_dict is not None:
            self.weights_dict = dict(weights_dict)
        if weights_source is not None:
            self.weights_source = weights_source

        t0 = time.perf_counter()
        bundle = engine.get_active_bundle()
        base_master = bundle["master"].copy()
        cfg = json.loads((BASE_DIR / "config" / "scoring_config.json").read_text(encoding="utf-8"))
        cfg["freshness_half_life_days"] = float(self.half_life_days)

        w_use = self.weights_dict
        if w_use is None:
            w_use = json.loads((FR_DIR / "models" / "model_config.json").read_text(encoding="utf-8"))["m1_entropy_fit_dev"]["weights"]

        scored = compute_scores(base_master, bundle["snapshot_utc"], cfg)
        s0_r = rank_dataframe(scored, "freshness_score", "rank")
        s1_r = rank_dataframe(scored, "priority_score", "rank")
        m1_r = rank_m1(scored, weights=w_use, feature_specs=M1_FEATURE_SPECS)
        m2_r = rerank_diversity(m1_r, max_per_host=self.max_per_host)

        scored["rank_S0"] = s0_r.set_index("id").loc[scored["id"], "rank"].values
        scored["rank_S1"] = s1_r.set_index("id").loc[scored["id"], "rank"].values
        m1_idx = m1_r.set_index("id")
        scored["m1_score"] = m1_idx.loc[scored["id"], "m1_score"].values
        scored["rank_M1"] = m1_idx.loc[scored["id"], "rank"].values
        scored["rank_M2"] = m2_r.set_index("id").loc[scored["id"], "rank"].values
        scored = scored.sort_values("rank_M1").reset_index(drop=True)
        self.sandbox_master = scored
        self.sandbox_metrics = {
            "elapsed_sec": round(time.perf_counter() - t0, 3),
            "half_life_days": self.half_life_days,
            "max_per_host": self.max_per_host,
            "weights_source": self.weights_source,
        }
        return float(self.sandbox_metrics["elapsed_sec"])


def _prompt_int(label: str, default: int, min_v: int, max_v: int) -> int:
    while True:
        raw = input(f"{label} (gợi ý {default}, khoảng {min_v}–{max_v}): ").strip()
        if not raw:
            return default
        try:
            val = int(raw)
            if min_v <= val <= max_v:
                return val
            print(_c(f"[LỖI] Giá trị phải nằm trong [{min_v}, {max_v}].", "yellow"))
        except ValueError:
            print(_c("[LỖI] Vui lòng nhập số nguyên hợp lệ.", "yellow"))


def _prompt_float(label: str, default: float, min_v: float, max_v: float) -> float:
    while True:
        raw = input(f"{label} (gợi ý {default:g}, khoảng {min_v:g}–{max_v:g}): ").strip()
        if not raw:
            return default
        try:
            val = float(raw)
            if min_v <= val <= max_v:
                return val
            print(_c(f"[LỖI] Giá trị phải nằm trong [{min_v:g}, {max_v:g}].", "yellow"))
        except ValueError:
            print(_c("[LỖI] Vui lòng nhập số thực hợp lệ.", "yellow"))


def _find_ioc_row(master: pd.DataFrame, raw_query: str) -> tuple[str, pd.Series | None, pd.DataFrame | None]:
    """Phan biet ID, exact URL va host (IP/domain); tra ve (match_kind, row, multi_matches_df)."""
    q = raw_query.strip()
    if not q:
        return "invalid", None, None
    if q.isdigit():
        m = master.loc[master["id"].astype(str) == q]
        if m.empty:
            return "not_found", None, None
        return "id", m.iloc[0], None

    q_norm = q.replace("hxxps://", "https://").replace("hxxp://", "http://").replace("[.]", ".")
    if "://" in q_norm:
        m = master.loc[master["url"].astype(str) == q_norm]
        if m.empty:
            alt = q_norm.rstrip("/") if q_norm.endswith("/") else f"{q_norm}/"
            m = master.loc[master["url"].astype(str) == alt]
        if m.empty:
            return "not_found", None, None
        return "url", m.iloc[0], None

    host_q = q_norm.lower()
    matches = master.loc[master["host_offline"].astype(str).str.lower() == host_q]
    if matches.empty:
        return "not_found", None, None
    if len(matches) == 1:
        return "host_single", matches.iloc[0], None
    return "host_multi", matches.sort_values("rank_M1").iloc[0], matches.sort_values("rank_M1")


def _pick_ioc_from_matches(matches: pd.DataFrame, host_label: str) -> pd.Series:
    print(_c(f"\n[HOST MATCH] Tìm thấy {len(matches):,} IOC thuộc host '{host_label}'. Hiển thị top 8 theo M1:", "cyan"))
    top_m = matches.head(8).reset_index(drop=True)
    _print_table(
        ["#", "ID", "Rank M1", "Rank M2", "Status", "URL (Defanged)"],
        [
            [str(i + 1), str(r["id"]), f"#{int(r['rank_M1'])}", f"#{int(r['rank_M2'])}", str(r["url_status_clean"]), defang_url(str(r["url"]))[:36]]
            for i, (_, r) in enumerate(top_m.iterrows())
        ],
        right_align={0, 2, 3},
    )
    sel = input("Chọn số thứ tự (1–8) hoặc nhập thẳng IOC ID (Enter = #1): ").strip()
    if not sel:
        return top_m.iloc[0]
    if sel.isdigit():
        idx = int(sel)
        if 1 <= idx <= len(top_m):
            return top_m.iloc[idx - 1]
        by_id = matches.loc[matches["id"].astype(str) == sel]
        if not by_id.empty:
            return by_id.iloc[0]
    print(_c("[CẢNH BÁO] Lựa chọn không khớp danh sách, dùng kết quả #1.", "yellow"))
    return top_m.iloc[0]


def step_0_presentation(engine: IOCLabEngine, interactive: bool = False, session: ResearchSession | None = None) -> None:
    """Trinh dien 8 giai doan pipeline nghien cuu DT132 tren toan bo 72.648 IOC (read-only)."""
    sess = session or ResearchSession()
    state: dict = {}
    raw_path = BASE_DIR / "data" / "urlhaus_raw.csv"

    def _stage_1() -> None:
        _print_banner("GIAI ĐOẠN 1/8: THU THẬP & NGUỒN DỮ LIỆU URLHAUS (72.648 IOC)")
        if "s1" not in state:
            t0 = time.perf_counter()
            sha = compute_sha256(raw_path)
            meta = parse_header_metadata(raw_path)
            hdr_idx = _find_header_line_index(raw_path)
            raw_df = pd.read_csv(raw_path, skiprows=hdr_idx, dtype=str, keep_default_na=False, encoding="utf-8")
            raw_df.columns = [c.lstrip("# ").strip() for c in raw_df.columns]
            state["s1"] = {
                "sha": sha,
                "meta": meta,
                "raw_df": raw_df,
                "sec": time.perf_counter() - t0,
            }
        d = state["s1"]
        raw_df = d["raw_df"]
        _print_table(
            ["Thông số nguồn dữ liệu", "Giá trị xác minh trực tiếp"],
            [
                ["Tệp nguồn", "data/urlhaus_raw.csv"],
                ["SHA-256 Checksum", d["sha"]],
                ["Snapshot UTC", d["meta"].get("snapshot_updated_utc_iso", "")],
                ["Schema (9 cột)", ", ".join(list(raw_df.columns))],
                ["Tổng số bản ghi thô", f"{len(raw_df):,} IOC (thời gian đọc: {d['sec']:.3f}s)"],
            ],
        )
        print(f"\n{_c('5 bản ghi đại diện (đã defang URL an toàn):', 'bold', 'cyan')}")
        sample = raw_df.head(5)
        _print_table(
            ["ID", "DateAdded (UTC)", "URL (Defanged)", "Status", "Tags"],
            [
                [r["id"], r["dateadded"], defang_url(r["url"])[:42], r["url_status"], r["tags"] or "—"]
                for _, r in sample.iterrows()
            ],
        )

    def _stage_2() -> None:
        _print_banner("GIAI ĐOẠN 2/8: TIỀN XỬ LÝ IN-MEMORY (KHÔNG GHI ĐÈ FILE GỐC)")
        if "s2" not in state:
            t0 = time.perf_counter()
            with tempfile.TemporaryDirectory() as tmpd:
                tp = Path(tmpd)
                manifest = ingest_and_clean(
                    raw_csv_path=raw_path,
                    clean_csv_path=tp / "clean.csv",
                    stats_csv_path=tp / "stats.csv",
                    anomalies_csv_path=tp / "anom.csv",
                    manifest_json_path=tp / "manifest.json",
                )
                clean_df = pd.read_csv(tp / "clean.csv", dtype=str, keep_default_na=False)
                anom_df = pd.read_csv(tp / "anom.csv", dtype=str, keep_default_na=False)
            state["s2"] = {
                "manifest": manifest,
                "clean_df": clean_df,
                "anom_df": anom_df,
                "sec": time.perf_counter() - t0,
            }
        d = state["s2"]
        m = d["manifest"]
        cnt = m["counts"]
        miss = m["missing_or_none"]
        _print_table(
            ["Chỉ mục tiền xử lý (hàm ingest_and_clean)", "Kết quả thực thi trên 72.648 IOC"],
            [
                ["Số IOC trước -> sau làm sạch", f"{cnt['raw_rows']:,} -> {cnt['clean_rows']:,} (0 dòng loại bỏ)"],
                ["Duplicate ID / Exact URL", f"{cnt['duplicate_id_rows']} / {cnt['duplicate_exact_url_rows']}"],
                ["Thiếu metadata (tags / last_online)", f"{miss['tags']:,} / {miss['last_online']:,}"],
                ["Bất thường (anomaly)", f"{cnt['anomaly_rows']:,} (gồm {m['timestamp_anomalies']['last_online_after_snapshot']} last_online > snapshot)"],
                ["Thời gian thực thi in-memory", f"{d['sec']:.3f}s (Read-only, không ghi đè data/)"],
            ],
        )
        print(f"\n{_c('Ví dụ dữ liệu sau chuẩn hóa & gắn cờ bất thường:', 'bold', 'cyan')}")
        ex_anom = d["anom_df"].head(2)
        ex_clean = d["clean_df"].head(2)
        rows_ex = []
        for _, r in ex_clean.iterrows():
            rows_ex.append([r["id"], defang_url(r["url"])[:36], r["host_offline"], r["url_status_clean"], "Hợp lệ"])
        for _, r in ex_anom.iterrows():
            rows_ex.append([r["id"], defang_url(r["url"])[:36], "—", r["url_status"], r["anomaly_reason"]])
        _print_table(["ID", "URL (Defanged)", "Host tách được", "Status", "Ghi chú QA"], rows_ex)

    def _stage_3() -> None:
        _print_banner("GIAI ĐOẠN 3/8: TRÍCH XUẤT 5 ĐẶC TRƯNG TRÊN 72.648 IOC")
        if "s3" not in state:
            if "s2" not in state:
                _stage_2()
            bundle = engine.ensure_standard_loaded()
            t0 = time.perf_counter()
            scored = compute_scores(state["s2"]["clean_df"], bundle["snapshot_utc"], bundle["base_cfg"])
            feat_df = extract_m1_features(scored)
            state["s3"] = {
                "scored": scored,
                "feat_df": feat_df,
                "sec": time.perf_counter() - t0,
            }
        d = state["s3"]
        print(f"Đã tính thật 5 đặc trưng cho {len(d['scored']):,} IOC trong {d['sec']:.3f}s:")
        print("  • Freshness = 2^(-age_days / 7.0)  (hl=7d)  • Status: online=1.0, offline=0.2")
        print("  • Tags: 0.0..1.0 theo độ phủ tag               • LastOnline: 1.0/0.0   • Provenance: 1.0")
        sc = d["scored"].head(5)
        ft = d["feat_df"].head(5)
        rows_f = []
        for i in range(len(sc)):
            r_s = sc.iloc[i]
            r_f = ft.iloc[i]
            rows_f.append([
                str(r_s["id"]),
                f"{float(r_f['freshness_score']):.4f}",
                f"{float(r_f['status_score']):.1f}",
                f"{float(r_f['tags_score']):.2f}",
                f"{float(r_f['has_last_online']):.0f}",
                f"{float(r_f['provenance_score']):.1f}",
            ])
        print(f"\n{_c('Bảng 5 IOC đại diện sau trích xuất đặc trưng:', 'bold', 'cyan')}")
        _print_table(["ID", "Freshness", "Status", "Tags", "LastOn", "Provenance"], rows_f, right_align={1, 2, 3, 4, 5})

    def _stage_4() -> None:
        _print_banner("GIAI ĐOẠN 4/8: ƯỚC LƯỢNG TRỌNG SỐ SHANNON ENTROPY (DEV/EVAL 50/50)")
        if "s4" not in state:
            if "s3" not in state:
                _stage_3()
            feat_df = state["s3"]["feat_df"]
            t0 = time.perf_counter()
            dev_df = feat_df.sample(frac=0.5, random_state=42)
            eval_df = feat_df.drop(dev_df.index)
            fit_dev = fit_entropy_weights(dev_df, M1_FEATURE_SPECS)
            fit_eval = fit_entropy_weights(eval_df, M1_FEATURE_SPECS)
            cfg_saved = json.loads((FR_DIR / "models" / "model_config.json").read_text(encoding="utf-8"))
            state["s4"] = {
                "n_dev": len(dev_df),
                "n_eval": len(eval_df),
                "fit_dev": fit_dev["weights"],
                "fit_eval": fit_eval["weights"],
                "saved": cfg_saved["m1_entropy_fit_dev"]["weights"],
                "sec": time.perf_counter() - t0,
            }
        d = state["s4"]
        print(f"Tách ngẫu nhiên không rò rỉ (seed=42): dev_split = {d['n_dev']:,} IOC | eval_split = {d['n_eval']:,} IOC ({d['sec']:.3f}s)")
        print("Lưu ý: Đây là ước lượng trọng số Entropy phi giám sát theo độ phân tán, KHÔNG phải supervised ML training.")
        rows_w = []
        for k in M1_FEATURE_SPECS.keys():
            w_d = float(d["fit_dev"][k])
            w_s = float(d["saved"][k])
            w_e = float(d["fit_eval"][k])
            rows_w.append([k, f"{w_d:.6f}", f"{w_s:.6f}", f"{w_e:.6f}", f"{abs(w_d - w_s):.1e}"])
        _print_table(["Đặc trưng", "Fit dev (live)", "Lưu model_config", "Kiểm tra eval", "Sai lệch"], rows_w, right_align={1, 2, 3, 4})

    def _stage_5() -> None:
        _print_banner("GIAI ĐOẠN 5/8: CHẠY MÔ HÌNH S0, S1, M1 & M2 TRÊN 72.648 IOC")
        if "s5" not in state:
            if "s4" not in state:
                _stage_4()
            scored = state["s3"]["scored"]
            w_dev = state["s4"]["fit_dev"]
            t0 = time.perf_counter()
            s0_r = rank_dataframe(scored, "freshness_score", "rank")
            s1_r = rank_dataframe(scored, "priority_score", "rank")
            m1_r = rank_m1(scored, weights=w_dev, feature_specs=M1_FEATURE_SPECS)
            m2_r = rerank_diversity(m1_r, max_per_host=2)
            state["s5"] = {
                "s0": s0_r,
                "s1": s1_r,
                "m1": m1_r,
                "m2": m2_r,
                "sec": time.perf_counter() - t0,
            }
        d = state["s5"]
        print(f"Đã xếp hạng toàn bộ 72.648 IOC qua 4 mô hình trong {d['sec']:.3f}s:")
        sum_rows = []
        for nm, df_r in [("S0_Baseline", d["s0"]), ("S1_Balanced", d["s1"]), ("M1_Entropy_TOPSIS", d["m1"]), ("M2_Diversity_Cap2", d["m2"])]:
            t100 = df_r.head(100)
            sum_rows.append([
                nm,
                f"{float(t100['freshness_score'].mean()):.6f}",
                str(int(t100["host_offline"].nunique())),
                f"{float((t100['tag_count'].astype(int) > 0).mean()):.2f}",
                f"{float((t100['url_status_clean'] == 'online').mean()):.2f}",
            ])
        _print_table(["Mô hình", "Fresh@100", "Unique Host@100", "Tags@100", "Online@100"], sum_rows, right_align={1, 2, 3, 4})

        m1_ranks = dict(zip(d["m1"]["id"].astype(str), d["m1"]["rank"].astype(int)))
        print(f"\n{_c('Top 10 IOC đại diện của M2 (Diversity Cap=2):', 'bold', 'cyan')}")
        _print_table(
            ["M2", "M1", "ID", "Host", "URL (Defanged)", "Freshness"],
            [
                [f"#{r['rank']}", f"#{m1_ranks[str(r['id'])]}", str(r["id"]), str(r["host_offline"]), defang_url(str(r["url"]))[:36], f"{float(r['freshness_score']):.4f}"]
                for _, r in d["m2"].head(10).iterrows()
            ],
            right_align={0, 1, 5},
        )

    def _stage_6() -> None:
        _print_banner("GIAI ĐOẠN 6/8: ĐÁNH GIÁ THỰC NGHIỆM (BIỂU ĐỒ TERMINAL TỪ ARTIFACT)")
        bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")
        models_4 = [("S0", "S0_Baseline"), ("S1", "S1_Balanced"), ("M1", "M1_Entropy_TOPSIS"), ("M2", "M2_Diversity_Cap2")]
        _print_vertical_bar_chart(
            "[6A] So sánh Unique Host@100 (N = 72.648 IOC)",
            [(s, float(bench.loc[f, "unique_host_top100"]), _MODEL_COLORS[f], f"{int(bench.loc[f, 'unique_host_top100'])} host") for s, f in models_4],
            y_max=100.0,
            y_fmt="{:.0f}",
            height=6,
        )
        _print_braille_line_chart(
            "[6B] Mean Freshness@100 (thang 0.970–0.995)",
            [s for s, _ in models_4],
            [("Freshness@100", [float(bench.loc[f, "mean_freshness_top100"]) for _, f in models_4], "cyan")],
            y_min=0.970,
            y_max=0.995,
            y_fmt="{:.3f}",
            plot_rows=5,
        )
        stab = pd.read_csv(FR_DIR / "tables" / "04_stability_3_seeds.csv")
        err_items = []
        for s, f in [("M2", "M2_Diversity_Cap2"), ("M1", "M1_Entropy_TOPSIS"), ("S0", "S0_Baseline"), ("S1", "S1_Balanced")]:
            vals = stab.loc[stab["mo_hinh"] == f, "unique_host_top100"].astype(float).tolist()
            mv = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - mv) ** 2 for v in vals) / len(vals))
            err_items.append((s, mv, sd, _MODEL_COLORS[f]))
        _print_errorbar_vertical_chart(
            "[6C] Độ ổn định Unique Host@100 qua 3 seed (42, 102, 202 — Mean ± SD)",
            err_items,
            y_max=100.0,
            height=6,
        )

    def _stage_7() -> None:
        _print_banner("GIAI ĐOẠN 7/8: KIỂM CHỨNG ĐỘC LẬP 100 IOC (VIRUSTOTAL & THREATFOX)")
        audit_sum = pd.read_csv(FR_DIR / "audit" / "audit_summary_by_stratum.csv", dtype=str, keep_default_na=False)
        gt = pd.read_csv(FR_DIR / "audit" / "ground_truth_status.csv", dtype=str, keep_default_na=False).set_index("metric")
        _print_table(
            ["Tầng mẫu", "Số IOC", "Supported", "Inconclusive", "Contradicted"],
            [[r.get("stratum", r.iloc[0]), r.get("total", r.iloc[1]), r.get("supported", r.iloc[2]), r.get("inconclusive", r.iloc[3]), r.get("contradicted", r.iloc[4])] for _, r in audit_sum.iterrows()],
            right_align={1, 2, 3, 4},
        )
        print(f"\nTổng hợp ({gt.loc['total_audit_sample', 'value']} IOC): "
              f"{_c(gt.loc['verified_supported', 'value'] + ' supported', 'green')} | "
              f"{_c(gt.loc['inconclusive_pending', 'value'] + ' inconclusive', 'yellow')} | "
              f"{gt.loc['verified_contradicted', 'value']} contradicted | "
              f"72.548 IOC còn lại = NOT_CHECKED")
        print(textwrap.fill("Phân biệt khoa học: 92/100 là tỷ lệ bằng chứng thụ động hỗ trợ trên mẫu phân tầng 100 IOC, KHÔNG phải Accuracy, Precision hay FPR toàn feed.", width=_term_width()))

    def _stage_8() -> None:
        _print_banner("GIAI ĐOẠN 8/8: TÁI LẬP ARTIFACT & KIỂM THỬ CHÍNH THỨC")
        if "s5" not in state:
            _stage_5()
        bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")
        m1_fresh = float(state["s5"]["m1"].head(100)["freshness_score"].mean())
        m2_hosts = int(state["s5"]["m2"].head(100)["host_offline"].nunique())
        b_m1_fresh = float(bench.loc["M1_Entropy_TOPSIS", "mean_freshness_top100"])
        b_m2_hosts = int(bench.loc["M2_Diversity_Cap2", "unique_host_top100"])
        match_ok = abs(m1_fresh - b_m1_fresh) < 1e-6 and m2_hosts == b_m2_hosts
        status_lbl = _c("[KHỚP 100%]", "green") if match_ok else _c("[LỆCH]", "red")
        _print_table(
            ["Chỉ tiêu đối chiếu tái lập", "Live Pipeline", "Artifact gốc", "Trạng thái"],
            [
                ["M1 Mean Freshness@100", f"{m1_fresh:.6f}", f"{b_m1_fresh:.6f}", "KHỚP" if abs(m1_fresh - b_m1_fresh) < 1e-6 else "LỆCH"],
                ["M2 Unique Host@100", str(m2_hosts), str(b_m2_hosts), "KHỚP" if m2_hosts == b_m2_hosts else "LỆCH"],
            ],
            right_align={1, 2},
        )
        print(f"Kết luận đối chiếu: {status_lbl} với final_research/tables/03_benchmark_s0_to_m2.csv")
        if interactive:
            ans = input("\nNhấn [t] để chạy 42 kiểm thử chính thức (demo_check.py), hoặc [Enter] để kết thúc: ").strip().lower()
            if ans == "t":
                res = subprocess.run([sys.executable, "-B", str(DEMO_DIR / "demo_check.py")], cwd=str(BASE_DIR))
                print(f"Mã thoát demo_check.py: {res.returncode}")
        else:
            print("Lệnh kiểm thử chính thức: python -B final_research/demo/demo_check.py")

    stages = [_stage_1, _stage_2, _stage_3, _stage_4, _stage_5, _stage_6, _stage_7, _stage_8]
    if not interactive:
        t_all = time.perf_counter()
        for fn in stages:
            fn()
        print(f"\n[DONE] Hoàn tất trình diễn toàn bộ 8 giai đoạn pipeline trong {time.perf_counter() - t_all:.3f}s.")
        return

    idx = 0
    while 0 <= idx < len(stages):
        stages[idx]()
        if idx == len(stages) - 1:
            cmd = input(_c("\n[8/8] [b] Quay lại | [p] Đổi tham số / IOC | [Enter/q] Về menu chính: ", "dim")).strip().lower()
            if cmd == "b":
                idx -= 1
            elif cmd == "p":
                sess.top_k = _prompt_int("Top-K", sess.top_k, 1, 1000)
                sess.max_per_host = _prompt_int("M2 max_per_host", sess.max_per_host, 1, 50)
                new_hl = _prompt_float("Half-life (ngày)", sess.half_life_days, 0.5, 365.0)
                if abs(new_hl - sess.half_life_days) > 1e-9:
                    sec = sess.recompute_sandbox(engine, half_life_days=new_hl)
                    print(f"[SANDBOX] Đã tính lại toàn bộ pipeline trong {sec:.3f}s.")
            else:
                break
        else:
            cmd = input(_c(f"\n[{idx + 1}/8] [Enter] Tiếp | [b] Quay lại | [s] Bỏ qua | [p] Đổi tham số / IOC | [q] Thoát về menu: ", "dim")).strip().lower()
            if cmd == "q":
                break
            if cmd == "b":
                idx = max(0, idx - 1)
            elif cmd == "s":
                idx = min(len(stages) - 1, idx + 2)
            elif cmd == "p":
                new_q = input(f"IOC ID/URL/host cần tra cứu nhanh (Enter = {sess.last_ioc_query}): ").strip()
                if new_q:
                    sess.last_ioc_query = new_q
                    master = sess.active_master(engine)
                    kind, row, matches = _find_ioc_row(master, new_q)
                    if row is None:
                        print(_c(f"[NOT_FOUND] Không tìm thấy '{new_q}' trong snapshot hiện tại.", "yellow"))
                    else:
                        if kind == "host_multi" and matches is not None:
                            row = _pick_ioc_from_matches(matches, new_q)
                        print(f"[IOC #{row['id']}] Host={row['host_offline']} | Fresh={float(row['freshness_score']):.6f} | M1={float(row['m1_score']):.6f} (#{int(row['rank_M1'])}) | M2=#{int(row['rank_M2'])}")
                else:
                    sess.top_k = _prompt_int("Top-K", sess.top_k, 1, 1000)
                    sess.max_per_host = _prompt_int("M2 max_per_host", sess.max_per_host, 1, 50)
            else:
                idx += 1


def step_1_view_data(engine: IOCLabEngine) -> None:
    _print_banner("1. THÔNG TIN TẬP DỮ LIỆU URLHAUS (72.648 IOC)")
    bundle = engine.ensure_standard_loaded()
    manifest = json.loads((FR_DIR / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    sm = manifest["snapshot_manifest"]
    eda = manifest["eda_summary"]

    rows = [
        ["Nguồn gốc", sm["header_metadata"]["source_name"].rstrip(" #")],
        ["Snapshot UTC", bundle["snapshot_utc"]],
        ["SHA-256 (raw)", sm["sha256"][:32] + "..."],
        ["Tổng số IOC sạch", f"{bundle['total_rows']:,}"],
        ["Số unique hosts", f"{bundle['unique_hosts']:,}"],
        ["Online / Offline", f"{sm['status_distribution_clean']['online']:,} / {sm['status_distribution_clean']['offline']:,}"],
        ["Thiếu tags / last_online", f"{eda['tags_missing_count']:,} ({eda['tags_missing_pct']}%) / {eda['last_online_missing_count']:,} ({eda['last_online_missing_pct']}%)"],
        ["Bất thường (anomaly)", f"{bundle['anomaly_rows']:,} (gồm {sm['timestamp_anomalies']['last_online_after_snapshot']} last_online > snapshot)"],
        ["Tuổi IOC (Min / Med / Max)", f"{eda['age_days_stats']['min']} / {eda['age_days_stats']['median']} / {eda['age_days_stats']['max']} ngày"],
    ]
    _print_table(["Chỉ mục dữ liệu", "Giá trị xác minh"], rows)

    print("\nTop 5 host tập trung nhiều IOC nhất:")
    top_h = [[h["host"], f"{h['count']:,}", f"{h['pct']}%"] for h in eda["top_10_hosts"][:5]]
    _print_table(["Host", "Số IOC", "Tỷ lệ"], top_h, right_align={1, 2})


def step_2_run_models(engine: IOCLabEngine) -> None:
    _print_banner("2. CHẠY LẠI PIPELINE MÔ HÌNH S0 / S1 / M1 / M2 TRÊN 72.648 IOC")
    bundle = engine.ensure_standard_loaded()
    clean_df = pd.read_csv(BASE_DIR / "data" / "urlhaus_clean.csv", dtype=str, keep_default_na=False)
    base_cfg = bundle["base_cfg"]
    m1_weights = bundle["m1_weights"]
    snap_utc = bundle["snapshot_utc"]

    rss_start = _get_process_rss_mb()
    t0 = time.perf_counter()
    scored = compute_scores(clean_df, snap_utc, base_cfg)
    t_score = time.perf_counter() - t0

    t1 = time.perf_counter()
    s0_r = rank_dataframe(scored, "freshness_score", "rank")
    t_s0 = time.perf_counter() - t1

    t2 = time.perf_counter()
    s1_r = rank_dataframe(scored, "priority_score", "rank")
    t_s1 = time.perf_counter() - t2

    t3 = time.perf_counter()
    m1_r = rank_m1(scored, weights=m1_weights, feature_specs=M1_FEATURE_SPECS)
    t_m1 = time.perf_counter() - t3

    t4 = time.perf_counter()
    m2_r = rerank_diversity(m1_r, max_per_host=2)
    t_m2 = time.perf_counter() - t4

    total_sec = time.perf_counter() - t0
    rss_end = _get_process_rss_mb()

    print(f"Tổng thời gian tính lại 72.648 IOC: {total_sec:.4f}s | RSS hiện tại: {rss_end:.2f} MB (delta {max(0.0, rss_end - rss_start):.2f} MB)")
    print(f"Chi tiết: compute_scores={t_score:.3f}s | S0={t_s0:.3f}s | S1={t_s1:.3f}s | M1={t_m1:.3f}s | M2={t_m2:.3f}s")

    print("\nTrọng số M1 Entropy (fit trên dev_split 36.324 IOC):")
    w_rows = [[k, f"{v:.6f}"] for k, v in m1_weights.items()]
    _print_table(["Đặc trưng", "Trọng số w_j"], w_rows, right_align={1})

    def _stats(name: str, df_r: pd.DataFrame) -> list[str]:
        top100 = df_r.head(100)
        return [
            name,
            f"{top100['freshness_score'].mean():.6f}",
            str(int(top100["host_offline"].nunique())),
            f"{(top100['url_status_clean'] == 'online').mean():.2f}",
            f"{(top100['tag_count'].astype(int) > 0).mean():.2f}",
        ]

    print("\nKết quả tái lập trực tiếp tại Top-100:")
    _print_table(
        ["Mô hình", "Mean Freshness@100", "Unique Host@100", "Online@100", "Tags Cov@100"],
        [_stats("S0_Baseline", s0_r), _stats("S1_Balanced", s1_r), _stats("M1_Entropy_TOPSIS", m1_r), _stats("M2_Diversity_Cap2", m2_r)],
        right_align={1, 2, 3, 4},
    )


def step_3_analyze_ioc(engine: IOCLabEngine, query: str | None = None) -> None:
    _print_banner("3. PHÂN TÍCH CHI TIẾT IOC (ID / URL / IP / DOMAIN)")
    if query is None:
        query = input("Nhập IOC ID, URL, IP hoặc domain (Enter để dùng mẫu 3947060): ").strip() or "3947060"

    q_clean = query.strip()
    if q_clean.isdigit():
        try:
            detail = engine.analyze_ioc(q_clean)
            match_note = f"Khớp chính xác theo ID={q_clean}"
        except KeyError as exc:
            print(f"[NOT_FOUND] {exc}")
            return
    else:
        try:
            lk = engine.lookup_ioc(q_clean)
        except ValueError as exc:
            print(f"[INPUT_ERROR] {exc}")
            return
        if lk["status"] == "NOT_FOUND":
            print(f"[NOT_FOUND] Không tìm thấy {lk['normalized_defanged']} ({lk['input_type']}) trong {lk['total_searched']:,} IOC.")
            print("Ghi chú: Không tự tạo điểm, timestamp hoặc bằng chứng cho IOC chưa có trong dữ liệu.")
            return
        detail = engine.analyze_ioc(lk["id"])
        if lk["input_type"] == "url":
            match_note = f"Exact URL match (ID={lk['id']})"
        else:
            match_note = f"Khớp theo host ({lk['input_type']}): tìm thấy {lk['host_match_count']} IOC cùng host, hiển thị IOC hạng M1 cao nhất"

    print(f"Kết quả tra cứu: {match_note}")
    kv = [
        ["ID / URL (Defanged)", f"#{detail['id']} | {detail['url_defanged']}"],
        ["Host / Reporter", f"{detail['host_offline']} | {detail['reporter']}"],
        ["Trạng thái / Tuổi", f"{detail['url_status']} | {detail['age_days']:.2f} ngày (Freshness = {detail['scores']['freshness_s0']:.6f})"],
        ["Tags / Bất thường", f"{detail['tags_clean'] or '(thiếu)'} | {detail['anomaly_reason'] or 'Không'}"],
        ["Điểm S1 / TOPSIS M1", f"S1={detail['scores']['priority_s1']:.6f} | M1={detail['scores']['topsis_m1']:.6f}"],
        ["Thứ hạng S0 / S1 / M1 / M2", f"#{detail['ranks']['S0']} / #{detail['ranks']['S1']} / #{detail['ranks']['M1']} / #{detail['ranks']['M2']}"],
        ["Xác minh độc lập (Audit)", f"{detail['evidence_verdict']} ({detail['evidence_source']}) — {detail['evidence_reason']}"],
    ]
    _print_table(["Thuộc tính IOC", "Giá trị"], kv)

    print("\nChi tiết 5 đặc trưng M1 (Entropy + TOPSIS):")
    m1_rows = [
        [x["feature"], f"{x['raw_value']:.4f}", f"{x['l2_norm']:.2f}", f"{x['normalized_z']:.6f}", f"{x['entropy_weight']:.6f}", f"{x['weighted_v']:.6f}"]
        for x in detail["m1_breakdown"]
    ]
    _print_table(["Đặc trưng", "Giá trị", "L2 Norm", "z_ij", "Trọng số w_j", "v_ij"], m1_rows, right_align={1, 2, 3, 4, 5})
    print("Lưu ý: Điểm TOPSIS phản ánh mức độ ưu tiên theo Freshness/Metadata, không kết luận IOC an toàn hay độc hại.")


def step_4_compare_m1_m2(engine: IOCLabEngine, top_k: int | None = None, cap: int | None = None) -> None:
    _print_banner("4. SO SÁNH M1 (ENTROPY–TOPSIS) VÀ M2 (DIVERSITY RERANKING)")
    if top_k is None:
        raw_k = input("Nhập Top-K (mặc định 100): ").strip()
        top_k = int(raw_k) if raw_k.isdigit() else 100
    if cap is None:
        raw_c = input("Nhập Max IOC / Host cap (mặc định 2): ").strip()
        cap = int(raw_c) if raw_c.isdigit() else 2

    res = engine.recompute_m2(top_k=top_k, max_per_host=cap)
    m = res["metrics"]
    print(f"Tham số: Top-K={res['top_k']} | Max/Host={res['max_per_host']} | Thời gian: {res['elapsed_ms']} ms | Giữ {res['kept_count']} | Đẩy {res['dropped_count']} | Thêm {res['added_count']}")

    _print_table(
        ["Chỉ số đánh giá", f"M1 (Top-{res['top_k']})", f"M2 Cap={res['max_per_host']} (Top-{res['top_k']})", "Chênh lệch"],
        [
            ["Unique Hosts", str(m["m1_unique_hosts"]), str(m["m2_unique_hosts"]), f"{m['m2_unique_hosts'] - m['m1_unique_hosts']:+d}"],
            ["Mean Freshness", f"{m['m1_mean_freshness']:.6f}", f"{m['m2_mean_freshness']:.6f}", f"{m['m2_mean_freshness'] - m['m1_mean_freshness']:+.6f}"],
            ["Tags Coverage", f"{m['m1_tags_cov']:.4f}", f"{m['m2_tags_cov']:.4f}", f"{m['m2_tags_cov'] - m['m1_tags_cov']:+.4f}"],
            ["Online Ratio", f"{m['m1_online_ratio']:.4f}", f"{m['m2_online_ratio']:.4f}", f"{m['m2_online_ratio'] - m['m1_online_ratio']:+.4f}"],
        ],
        right_align={1, 2, 3},
    )

    if res["dropped_sample"]:
        print("\nTop 10 IOC bị đẩy khỏi Top-K M1:")
        _print_table(
            ["ID", "URL (Defanged)", "Host", "M1", "M2"],
            [[x["id"], x["url_defanged"][:48], x["host_offline"], f"#{x['rank_M1']}", f"#{x['rank_M2']}"] for x in res["dropped_sample"][:10]],
            right_align={3, 4},
        )
    if res["added_sample"]:
        print("\nTop 10 IOC được bổ sung vào Top-K M2:")
        _print_table(
            ["ID", "URL (Defanged)", "Host", "M1", "M2"],
            [[x["id"], x["url_defanged"][:48], x["host_offline"], f"#{x['rank_M1']}", f"#{x['rank_M2']}"] for x in res["added_sample"][:10]],
            right_align={3, 4},
        )


def _show_chart_eda() -> None:
    _print_banner("BIỂU ĐỒ EDA DỮ LIỆU URLHAUS (N = 72.648 IOC)")
    manifest = json.loads((FR_DIR / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    eda = manifest["eda_summary"]
    total_n = int(eda["total_clean_rows"])
    age_df = pd.read_csv(FR_DIR / "tables" / "11_age_bucket_analysis.csv")

    age_items = [
        (
            str(r["age_bucket"]),
            float(r["pct_of_total"]),
            "blue" if str(r["age_bucket"]) in ("<=1d", "1-7d") else ("cyan" if str(r["age_bucket"]) == "7-30d" else "dim"),
            f"{float(r['pct_of_total']):.1f}%",
        )
        for _, r in age_df.iterrows()
    ]
    _print_vertical_bar_chart(
        f"[Biểu đồ 1A] Phân bố nhóm tuổi IOC (đơn vị: % tổng {total_n:,} IOC)",
        age_items,
        y_max=45.0,
        y_fmt="{:.0f}%",
        height=8,
    )

    st_counts = eda["status_counts"]
    meta_items = [
        ("online", int(st_counts["online"]) / 1000.0, "green", f"{int(st_counts['online']):,}"),
        ("offline", int(st_counts["offline"]) / 1000.0, "cyan", f"{int(st_counts['offline']):,}"),
        ("no_tags", int(eda["tags_missing_count"]) / 1000.0, "yellow", f"{int(eda['tags_missing_count']):,}"),
        ("no_last_on", int(eda["last_online_missing_count"]) / 1000.0, "red", f"{int(eda['last_online_missing_count']):,}"),
    ]
    _print_vertical_bar_chart(
        "[Biểu đồ 1B] Trạng thái & Thiếu hụt Metadata (đơn vị: nghìn IOC)",
        meta_items,
        y_max=48.0,
        y_fmt="{:.0f}k",
        height=8,
    )


def _show_chart_entropy() -> None:
    _print_banner("TRỌNG SỐ ENTROPY M1 vs S1 & ABLATION STUDY")
    s1_cfg = json.loads((BASE_DIR / "config" / "scoring_config.json").read_text(encoding="utf-8"))["weights"]
    m1_cfg = json.loads((FR_DIR / "models" / "model_config.json").read_text(encoding="utf-8"))["m1_entropy_fit_dev"]["weights"]
    cats = ["Fresh", "Status", "Tags", "LastOn", "Prov"]
    s1_vals = [float(s1_cfg["freshness"]), float(s1_cfg["status"]), float(s1_cfg["tags"]), 0.0, float(s1_cfg["provenance"])]
    m1_vals = [float(m1_cfg["freshness_score"]), float(m1_cfg["status_score"]), float(m1_cfg["tags_score"]), float(m1_cfg["has_last_online"]), float(m1_cfg["provenance_score"])]
    _print_grouped_vertical_bar_chart(
        "[Biểu đồ 2A] So sánh trọng số S1 thủ công vs M1 Entropy (5 đặc trưng)",
        cats,
        s1_vals,
        m1_vals,
        y_max=0.55,
        height=8,
    )

    ab = pd.read_csv(FR_DIR / "tables" / "06_ablation_m1.csv")
    ab_rows = [
        (
            str(r["mo_hinh"]),
            float(r["unique_host_top100"]),
            "green" if int(r["unique_host_top100"]) >= 30 else ("blue" if str(r["mo_hinh"]) == "M1_Full" else "cyan"),
            f"{int(r['unique_host_top100']):2d} host | ρ={float(r['spearman_rho_vs_s0']):.4f} | Tags={float(r['tags_coverage_top100']):.2f}",
        )
        for _, r in ab.iterrows()
    ]
    _print_bar_chart(
        "[Biểu đồ 2B] Ablation M1: Ảnh hưởng loại từng đặc trưng lên Unique Host@100",
        ab_rows,
        max_val=float(max(int(ab["unique_host_top100"].max()), 1)),
        label_w=23,
    )


def _show_chart_benchmark() -> None:
    _print_banner("BENCHMARK S0 / S1 / M1 / M2 & TRADE-OFF TÁCH THANG ĐO")
    bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")
    models_4 = [("S0", "S0_Baseline"), ("S1", "S1_Balanced"), ("M1", "M1_Entropy_TOPSIS"), ("M2", "M2_Diversity_Cap2")]

    host_items = [
        (short, float(bench.loc[full, "unique_host_top100"]), _MODEL_COLORS[full], f"{int(bench.loc[full, 'unique_host_top100'])} host")
        for short, full in models_4
    ]
    _print_vertical_bar_chart(
        "[Biểu đồ 3A] So sánh Unique Host@100 giữa S0, S1, M1 và M2 (đơn vị: số host)",
        host_items,
        y_max=100.0,
        y_fmt="{:.0f}",
        height=7,
    )

    x_m4 = [s for s, _ in models_4]
    fresh_series = [("Mean Freshness@100 (thang 0.970–0.995)", [float(bench.loc[f, "mean_freshness_top100"]) for _, f in models_4], "cyan")]
    _print_braille_line_chart(
        "[Biểu đồ 3B] Đường Mean Freshness@100 (thang đo riêng 0.970–0.995)",
        x_m4,
        fresh_series,
        y_min=0.970,
        y_max=0.995,
        y_fmt="{:.3f}",
        plot_rows=6,
    )

    tags_series = [("Tags Coverage@100 (thang 0.50–1.00)", [float(bench.loc[f, "tags_coverage_top100"]) for _, f in models_4], "yellow")]
    _print_braille_line_chart(
        "[Biểu đồ 3C] Đường Tags Coverage@100 (thang đo riêng 0.50–1.00 — tách trục với Freshness)",
        x_m4,
        tags_series,
        y_min=0.50,
        y_max=1.00,
        y_fmt="{:.2f}",
        plot_rows=6,
    )


def _show_chart_sensitivity() -> None:
    _print_banner("SENSITIVITY HALF-LIFE & ĐỘ ỔN ĐỊNH 3 SEED")
    models_4 = [("S0", "S0_Baseline"), ("S1", "S1_Balanced"), ("M1", "M1_Entropy_TOPSIS"), ("M2", "M2_Diversity_Cap2")]
    hl_df = pd.read_csv(FR_DIR / "tables" / "07_sensitivity_halflife.csv")
    hl_days = sorted(hl_df["half_life_days"].unique())
    hl_labels = [f"{int(d)}d" for d in hl_days]
    hl_series = []
    for short, full in models_4:
        vals = [float(hl_df.loc[(hl_df["half_life_days"] == d) & (hl_df["mo_hinh"] == full), "mean_freshness_top100"].iloc[0]) for d in hl_days]
        hl_series.append((short, vals, _MODEL_COLORS[full]))
    _print_braille_line_chart(
        "[Biểu đồ 4A] Độ nhạy Half-life (3d → 7d → 14d): Mean Freshness@100",
        hl_labels,
        hl_series,
        y_min=0.955,
        y_max=1.000,
        y_fmt="{:.3f}",
        plot_rows=7,
    )

    stab = pd.read_csv(FR_DIR / "tables" / "04_stability_3_seeds.csv")
    err_items = []
    for short, full in [("M2", "M2_Diversity_Cap2"), ("M1", "M1_Entropy_TOPSIS"), ("S0", "S0_Baseline"), ("S1", "S1_Balanced")]:
        vals = stab.loc[stab["mo_hinh"] == full, "unique_host_top100"].astype(float).tolist()
        mean_v = sum(vals) / len(vals)
        sd_v = math.sqrt(sum((v - mean_v) ** 2 for v in vals) / len(vals))
        err_items.append((short, mean_v, sd_v, _MODEL_COLORS[full]))
    _print_errorbar_vertical_chart(
        "[Biểu đồ 4B] Độ ổn định Unique Host@100 qua 3 seed (42, 102, 202 — Mean ± SD)",
        err_items,
        y_max=100.0,
        height=7,
    )


def _show_chart_audit() -> None:
    _print_banner("KIỂM CHỨNG ĐỘC LẬP 100 IOC (VIRUSTOTAL & THREATFOX)")
    audit_sum = pd.read_csv(FR_DIR / "audit" / "audit_summary_by_stratum.csv", dtype=str, keep_default_na=False)
    _print_table(
        ["Tầng mẫu", "Số IOC", "Supported", "Inconclusive", "Contradicted"],
        [[r.get("stratum", r.iloc[0]), r.get("total", r.iloc[1]), r.get("supported", r.iloc[2]), r.get("inconclusive", r.iloc[3]), r.get("contradicted", r.iloc[4])] for _, r in audit_sum.iterrows()],
        right_align={1, 2, 3, 4},
    )
    print(textwrap.fill("Tổng hợp: 92 supported | 8 inconclusive | 0 contradicted | 72.548 IOC còn lại = NOT_CHECKED. Lưu ý: đây là tỷ lệ bằng chứng thụ động trên mẫu 100 IOC, KHÔNG phải Accuracy hay FPR toàn feed.", width=_term_width()))
    png_line = "[Tùy chọn] Ảnh PNG gốc: " + ", ".join(f"final_research/figures/{p.name}" for p in sorted((FR_DIR / "figures").glob("*.png")))
    print(textwrap.fill(png_line, width=_term_width()))


def step_5_evidence_and_results(pause: bool = False) -> None:
    def _next_screen(idx: int) -> None:
        if pause:
            input(_c(f"\n[Màn hình {idx}/4] Nhấn Enter để tiếp tục...", "dim"))

    _show_chart_eda()
    _next_screen(1)
    _show_chart_entropy()
    _next_screen(2)
    _show_chart_benchmark()
    _next_screen(3)
    _show_chart_sensitivity()
    _show_chart_audit()
    _next_screen(4)


def step_6_export_results(
    engine: IOCLabEngine,
    fmt: str | None = None,
    model: str | None = None,
    top_k: int | None = None,
    out_dir: Path | None = None,
) -> list[Path]:
    _print_banner("6. XUẤT KẾT QUẢ AN TOÀN (CSV / JSON) VÀO THƯ MỤC DEMO RIÊNG")
    if fmt is None:
        fmt = (input("Định dạng (csv/json/both, mặc định both): ").strip().lower() or "both")
    if model is None:
        model = (input("Mô hình (S0/S1/M1/M2, mặc định M2): ").strip().upper() or "M2")
    if model not in ("S0", "S1", "M1", "M2"):
        model = "M2"
    if top_k is None:
        raw_k = input("Top-K (mặc định 100): ").strip()
        top_k = int(raw_k) if raw_k.isdigit() else 100

    target_dir = out_dir or CLI_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    if fmt in ("csv", "both"):
        csv_txt = engine.export_safe_csv(model=model, top_k=top_k)
        p_csv = target_dir / f"dt132_{model}_top{top_k}.csv"
        p_csv.write_bytes(csv_txt.encode("utf-8-sig"))
        saved.append(p_csv)
        print(f"[OK] Đã xuất CSV an toàn (defanged + anti-injection): {p_csv}")

    if fmt in ("json", "both"):
        q_res = engine.query_iocs(sort_by=f"rank_{model}", page=1, page_size=min(100, max(1, top_k)))
        m2_res = engine.recompute_m2(top_k=top_k, max_per_host=2)
        payload = {
            "snapshot_utc": q_res["snapshot_utc"],
            "model": model,
            "top_k": top_k,
            "m2_summary": m2_res["metrics"],
            "items_preview": q_res["items"],
        }
        p_json = target_dir / f"dt132_{model}_top{top_k}.json"
        p_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        saved.append(p_json)
        print(f"[OK] Đã xuất JSON an toàn: {p_json}")

    return saved


def run_auto(engine: IOCLabEngine, top_k: int = 100, cap: int = 2, ioc_query: str = "3947060") -> None:
    t_all = time.perf_counter()
    step_1_view_data(engine)
    step_2_run_models(engine)
    step_3_analyze_ioc(engine, ioc_query)
    step_3_analyze_ioc(engine, "github.com")
    step_4_compare_m1_m2(engine, top_k=top_k, cap=cap)
    step_5_evidence_and_results()
    step_6_export_results(engine, fmt="both", model="M2", top_k=top_k)
    print(f"\n[DONE] Hoàn tất chạy tự động toàn bộ demo CLI trong {time.perf_counter() - t_all:.3f}s.")


def menu_1_data_prep(engine: IOCLabEngine, session: ResearchSession) -> None:
    raw_path = BASE_DIR / "data" / "urlhaus_raw.csv"
    while True:
        _print_banner(f"1. DỮ LIỆU & TIỀN XỬ LÝ {session.status_tag()}")
        print("  [1] Xem tổng quan raw/clean (72.648 IOC, 18.340 host, thiếu metadata)")
        print("  [2] Chạy lại tiền xử lý ingest_and_clean trong RAM (read-only)")
        print("  [3] Lọc danh sách bất thường (anomaly) hoặc thiếu metadata (tags / last_online)")
        print("  [4] Nhập IOC ID/URL để xem bản ghi trước/sau tiền xử lý")
        print("  [5] Nạp CSV sandbox hoặc Reset về snapshot chuẩn")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-5, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "1":
            step_1_view_data(engine)
        elif sub == "2":
            t0 = time.perf_counter()
            with tempfile.TemporaryDirectory() as tmpd:
                tp = Path(tmpd)
                manifest = ingest_and_clean(
                    raw_csv_path=raw_path,
                    clean_csv_path=tp / "clean.csv",
                    stats_csv_path=tp / "stats.csv",
                    anomalies_csv_path=tp / "anom.csv",
                    manifest_json_path=tp / "manifest.json",
                )
            cnt = manifest["counts"]
            miss = manifest["missing_or_none"]
            _print_table(
                ["Chỉ mục ingest_and_clean (RAM)", "Kết quả"],
                [
                    ["Số IOC trước -> sau", f"{cnt['raw_rows']:,} -> {cnt['clean_rows']:,}"],
                    ["Duplicate ID / URL", f"{cnt['duplicate_id_rows']} / {cnt['duplicate_exact_url_rows']}"],
                    ["Thiếu tags / last_online", f"{miss['tags']:,} / {miss['last_online']:,}"],
                    ["Bất thường (anomaly)", f"{cnt['anomaly_rows']:,} (last_online>snap: {manifest['timestamp_anomalies']['last_online_after_snapshot']})"],
                    ["Thời gian xử lý", f"{time.perf_counter() - t0:.3f}s (không ghi đè data/)"],
                ],
            )
        elif sub == "3":
            master = session.active_master(engine)
            f_mode = input("Lọc [a]nômaly (959) | thiếu [t]ags | thiếu [l]ast_online: ").strip().lower()
            if f_mode == "a":
                sub_df = master.loc[master["anomaly_reason"].astype(str).str.strip() != ""]
                lbl = "Bất thường (anomaly_reason != '')"
            elif f_mode == "t":
                sub_df = master.loc[master["tag_count"].astype(int) == 0]
                lbl = "Thiếu tags (tag_count == 0)"
            elif f_mode == "l":
                sub_df = master.loc[master["has_last_online"].astype(int) == 0]
                lbl = "Thiếu last_online (has_last_online == 0)"
            else:
                print(_c("[CẢNH BÁO] Tùy chọn lọc không hợp lệ.", "yellow"))
                continue
            limit_n = _prompt_int("Số dòng hiển thị", 10, 1, 30)
            print(f"\n{lbl}: Tổng {len(sub_df):,} IOC (hiển thị {min(limit_n, len(sub_df))} dòng đầu):")
            _print_table(
                ["ID", "Host", "Status", "Tags", "Anomaly/QA"],
                [
                    [str(r["id"]), str(r["host_offline"]), str(r["url_status_clean"]), str(r["tags_clean"]) or "—", str(r["anomaly_reason"]) or "OK"]
                    for _, r in sub_df.head(limit_n).iterrows()
                ],
            )
        elif sub == "4":
            q = input(f"Nhập IOC ID hoặc URL (Enter = gợi ý {session.last_ioc_query}): ").strip() or session.last_ioc_query
            master = session.active_master(engine)
            kind, row, matches = _find_ioc_row(master, q)
            if row is None:
                print(_c(f"[NOT_FOUND] Không tìm thấy '{q}'.", "yellow"))
                continue
            if kind == "host_multi" and matches is not None:
                row = _pick_ioc_from_matches(matches, q)
            hdr_idx = _find_header_line_index(raw_path)
            raw_df = pd.read_csv(raw_path, skiprows=hdr_idx, dtype=str, keep_default_na=False, encoding="utf-8")
            raw_df.columns = [c.lstrip("# ").strip() for c in raw_df.columns]
            raw_m = raw_df.loc[raw_df["id"].astype(str) == str(row["id"])]
            raw_tags = str(raw_m.iloc[0]["tags"]) if not raw_m.empty else "—"
            raw_last = str(raw_m.iloc[0]["last_online"]) if not raw_m.empty else "—"
            _print_table(
                ["Thuộc tính", "Trước tiền xử lý (Raw)", "Sau tiền xử lý (Clean)"],
                [
                    ["ID", str(row["id"]), str(row["id"])],
                    ["URL (Defanged)", defang_url(str(row["url"]))[:36], defang_url(str(row["url"]))[:36]],
                    ["Host", "(chưa tách)", str(row["host_offline"])],
                    ["Status", str(row["url_status"]), str(row["url_status_clean"])],
                    ["Tags", raw_tags or "None", str(row["tags_clean"]) or "—"],
                    ["Last Online", raw_last or "None", "Có" if int(row["has_last_online"]) == 1 else "Thiếu (0)"],
                    ["Cờ Anomaly", "(chưa kiểm)", str(row["anomaly_reason"]) or "Hợp lệ"],
                ],
            )
        elif sub == "5":
            act = input("Chọn [c] Nạp file CSV sandbox | [r] Reset về snapshot chuẩn: ").strip().lower()
            if act == "r":
                session.reset_to_standard(engine)
                print(_c("[OK] Đã reset về snapshot chuẩn (72.648 IOC, half-life=7d, cap=2).", "green"))
            elif act == "c":
                fpath = input("Nhập đường dẫn file CSV UTF-8: ").strip().strip('"')
                p = Path(fpath)
                if not p.exists() or not p.is_file():
                    print(_c(f"[LỖI] Không tìm thấy file: {fpath}", "red"))
                    continue
                snap_in = input("Snapshot UTC (Enter nếu CSV có '# Last updated:'): ").strip()
                try:
                    info = engine.import_sandbox_csv(p.read_bytes(), snapshot_utc_input=snap_in, refit_entropy=True)
                    session.sandbox_master = None
                    print(_c(f"[SANDBOX] Đã nạp {info['total_rows']:,} IOC (snapshot {info['snapshot_utc']}).", "green"))
                except Exception as exc:
                    print(_c(f"[LỖI] {exc}", "red"))
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def menu_2_feature_extract(engine: IOCLabEngine, session: ResearchSession) -> None:
    while True:
        _print_banner(f"2. TRÍCH XUẤT 5 ĐẶC TRƯNG {session.status_tag()}")
        q = input(f"Nhập IOC ID/URL/IP/domain ([h] đổi half-life={session.half_life_days:g}d, [m] về menu, Enter = {session.last_ioc_query}): ").strip()
        if q.lower() in ("m", "q"):
            return
        if q.lower() == "h":
            new_hl = _prompt_float("Half-life mới (ngày)", session.half_life_days, 0.5, 365.0)
            sec = session.recompute_sandbox(engine, half_life_days=new_hl)
            print(f"[SANDBOX] Đã tính lại 5 đặc trưng & xếp hạng cho 72.648 IOC trong {sec:.3f}s.")
            continue
        if not q:
            q = session.last_ioc_query
        session.last_ioc_query = q
        master = session.active_master(engine)
        kind, row, matches = _find_ioc_row(master, q)
        if row is None:
            print(_c(f"[NOT_FOUND] Không tìm thấy '{q}' trong snapshot hiện tại.", "yellow"))
            continue
        if kind == "host_multi" and matches is not None:
            row = _pick_ioc_from_matches(matches, q)

        age_days = float(row["age_days"])
        fresh_val = float(row["freshness_score"])
        _print_table(
            ["Đặc trưng", "Giá trị tính thật", "Giải thích công thức"],
            [
                ["1. freshness_score", f"{fresh_val:.6f}", f"2^(-{age_days:.2f}d / {session.half_life_days:g}d) (tuổi={age_days:.2f} ngày)"],
                ["2. status_score", f"{float(row['status_score']):.2f}", f"url_status='{row['url_status_clean']}' (online=1.0, offline=0.2)"],
                ["3. tags_score", f"{float(row['tags_score']):.2f}", f"tag_count={int(row['tag_count'])} ({row['tags_clean'] or 'không tag'})"],
                ["4. has_last_online", f"{int(row['has_last_online'])}", "1 nếu có last_online hợp lệ, 0 nếu thiếu"],
                ["5. provenance_score", f"{float(row['provenance_score']):.2f}", "Nguồn URLhaus chuẩn hoá = 1.0"],
            ],
            right_align={1},
        )
        print(f"IOC #{row['id']} | Host: {row['host_offline']} | URL: {defang_url(str(row['url']))[:48]}")


def menu_3_entropy_weights(engine: IOCLabEngine, session: ResearchSession) -> None:
    cfg_saved = json.loads((FR_DIR / "models" / "model_config.json").read_text(encoding="utf-8"))
    saved_w = cfg_saved["m1_entropy_fit_dev"]["weights"]
    while True:
        _print_banner(f"3. ƯỚC LƯỢNG TRỌNG SỐ SHANNON ENTROPY {session.status_tag()}")
        print("Lưu ý: Đây là ước lượng trọng số Entropy phi giám sát theo độ phân tán, KHÔNG phải supervised ML training.")
        print("  [1] Fit Entropy trên dev_split chuẩn (36.324 IOC, seed=42)")
        print("  [2] Fit Entropy trên eval_split chuẩn (36.324 IOC)")
        print("  [3] Fit Entropy trên dữ liệu/sandbox hiện tại (72.648 IOC)")
        print("  [4] Reset trọng số về chuẩn dev_standard (model_config.json)")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-4, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "4":
            session.weights_dict = None
            session.weights_source = "dev_standard"
            if abs(session.half_life_days - 7.0) <= 1e-9:
                session.sandbox_master = None
            else:
                session.recompute_sandbox(engine)
            print(_c("[OK] Đã đưa trọng số về cấu hình chuẩn dev_standard.", "green"))
            continue

        master = session.active_master(engine)
        t0 = time.perf_counter()
        if sub == "1":
            sub_df = master.loc[master["split"].astype(str) == "dev"] if "split" in master.columns else master.sample(frac=0.5, random_state=42)
            src_name = "dev_live"
        elif sub == "2":
            sub_df = master.loc[master["split"].astype(str) == "eval"] if "split" in master.columns else master.sample(frac=0.5, random_state=42)
            src_name = "eval_live"
        elif sub == "3":
            sub_df = master
            src_name = "sandbox_full"
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))
            continue

        fit_res = fit_entropy_weights(extract_m1_features(sub_df), M1_FEATURE_SPECS)
        elapsed = time.perf_counter() - t0
        print(f"Đã fit Entropy trên {len(sub_df):,} IOC trong {elapsed:.3f}s:")
        _print_table(
            ["Đặc trưng", f"Fit ({src_name})", "Chuẩn (model_config)", "Sai lệch"],
            [
                [k, f"{float(fit_res['weights'][k]):.6f}", f"{float(saved_w[k]):.6f}", f"{abs(float(fit_res['weights'][k]) - float(saved_w[k])):.1e}"]
                for k in M1_FEATURE_SPECS.keys()
            ],
            right_align={1, 2, 3},
        )
        apply_ans = input("Áp dụng bộ trọng số vừa fit vào Sandbox? (y/N): ").strip().lower()
        if apply_ans == "y":
            sec = session.recompute_sandbox(engine, weights_dict=fit_res["weights"], weights_source=src_name)
            print(_c(f"[SANDBOX] Đã áp dụng trọng số '{src_name}' và xếp hạng lại 72.648 IOC trong {sec:.3f}s.", "green"))


def menu_4_run_models(engine: IOCLabEngine, session: ResearchSession) -> None:
    while True:
        _print_banner(f"4. CHẠY MÔ HÌNH S0 / S1 / M1 / M2 {session.status_tag()}")
        print("  [1] Chạy cả 4 mô hình (S0, S1, M1, M2) trên toàn bộ 72.648 IOC")
        print("  [2] Xem Top-K theo mô hình tự chọn (S0 / S1 / M1 / M2)")
        print("  [3] Đổi tham số Top-K / max_per_host")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-3, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "3":
            session.top_k = _prompt_int("Top-K mới", session.top_k, 1, 1000)
            new_cap = _prompt_int("M2 max_per_host mới", session.max_per_host, 1, 50)
            if new_cap != session.max_per_host or session.is_sandbox:
                sec = session.recompute_sandbox(engine, max_per_host=new_cap)
                print(f"[SANDBOX] Đã xếp hạng lại 72.648 IOC với cap={new_cap} trong {sec:.3f}s.")
            continue
        if sub == "1":
            sec = session.recompute_sandbox(engine) if session.is_sandbox else 0.0
            master = session.active_master(engine)
            if not session.is_sandbox:
                t0 = time.perf_counter()
                _ = engine.recompute_m2(top_k=session.top_k, max_per_host=session.max_per_host)
                sec = time.perf_counter() - t0
            rows = []
            for lbl, rcol in [("S0_Baseline", "rank_S0"), ("S1_Balanced", "rank_S1"), ("M1_Entropy_TOPSIS", "rank_M1"), (f"M2_Cap{session.max_per_host}", "rank_M2")]:
                t_k = master.sort_values(rcol).head(session.top_k)
                rows.append([
                    lbl,
                    f"{float(t_k['freshness_score'].mean()):.6f}",
                    str(int(t_k["host_offline"].nunique())),
                    f"{float((t_k['tag_count'].astype(int) > 0).mean()):.2f}",
                    f"{float((t_k['url_status_clean'] == 'online').mean()):.2f}",
                ])
            print(f"Kết quả trên {len(master):,} IOC tại Top-{session.top_k} (thời gian: {sec:.3f}s):")
            _print_table(["Mô hình", f"Fresh@{session.top_k}", f"UniqueHost@{session.top_k}", f"Tags@{session.top_k}", f"Online@{session.top_k}"], rows, right_align={1, 2, 3, 4})
        elif sub == "2":
            m_name = (input("Chọn mô hình (S0 / S1 / M1 / M2, Enter = M2): ").strip().upper() or "M2")
            if m_name not in ("S0", "S1", "M1", "M2"):
                print(_c("[CẢNH BÁO] Chỉ hỗ trợ S0, S1, M1 hoặc M2.", "yellow"))
                continue
            k_show = _prompt_int("Số dòng muốn hiển thị", min(15, session.top_k), 1, 50)
            master = session.active_master(engine)
            sub_top = master.sort_values(f"rank_{m_name}").head(k_show)
            _print_table(
                [m_name, "M1", "ID", "Host", "URL (Defanged)", "Freshness"],
                [
                    [f"#{int(r[f'rank_{m_name}'])}", f"#{int(r['rank_M1'])}", str(r["id"]), str(r["host_offline"]), defang_url(str(r["url"]))[:36], f"{float(r['freshness_score']):.4f}"]
                    for _, r in sub_top.iterrows()
                ],
                right_align={0, 1, 5},
            )
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def menu_5_lookup_ioc(engine: IOCLabEngine, session: ResearchSession) -> None:
    while True:
        _print_banner(f"5. TRA CỨU & PHÂN TÍCH IOC {session.status_tag()}")
        q = input(f"Nhập IOC ID / URL / IP / domain ([m] về menu, Enter = gợi ý {session.last_ioc_query}): ").strip()
        if q.lower() in ("m", "q"):
            return
        if not q:
            q = session.last_ioc_query
        session.last_ioc_query = q

        master = session.active_master(engine)
        kind, row, matches = _find_ioc_row(master, q)
        if row is not None:
            match_desc = {"id": "Khớp IOC ID", "url": "Khớp chính xác URL", "host_single": "Khớp duy nhất Host (IP/domain)", "host_multi": "Khớp theo Host (nhiều IOC)"}.get(kind, kind)
            if kind == "host_multi" and matches is not None:
                row = _pick_ioc_from_matches(matches, q)
            print(f"\n[FOUND — {match_desc}] ID=#{row['id']} | Host={row['host_offline']} | URL={defang_url(str(row['url']))[:48]}")
            _print_table(
                ["Thông số", "Giá trị"],
                [
                    ["Freshness (S0) / Priority (S1)", f"{float(row['freshness_score']):.6f} (#{int(row['rank_S0'])}) / {float(row['priority_score']):.6f} (#{int(row['rank_S1'])})"],
                    ["M1 TOPSIS / M2 Diversity", f"{float(row['m1_score']):.6f} (#{int(row['rank_M1'])}) / Rank M2 = #{int(row['rank_M2'])}"],
                    ["Trạng thái & Tuổi", f"{row['url_status_clean']} | {float(row['age_days']):.2f} ngày (half-life={session.half_life_days:g}d)"],
                    ["Tags / Anomaly", f"{row['tags_clean'] or '—'} | {row['anomaly_reason'] or 'Hợp lệ'}"],
                    ["Audit Evidence (100 IOC mẫu)", f"{row['evidence_verdict']} ({row['evidence_source']})"],
                ],
            )
            continue

        print(_c(f"[NOT_FOUND] Không tìm thấy '{q}' trong {len(master):,} IOC.", "yellow"))
        ans = input("Thử tính điểm Sandbox cho IOC mới này? (y/N): ").strip().lower()
        if ans != "y":
            continue
        d_add = input("  dateadded (UTC, vd 2026-10-09 12:00:00, bỏ trống nếu thiếu): ").strip()
        st = input("  url_status (online/offline, bỏ trống nếu thiếu): ").strip()
        tg = input("  tags (tùy chọn, vd Mozi,elf): ").strip()
        lo = input("  last_online (UTC, tùy chọn): ").strip()
        snap = input("  snapshot_utc (UTC, vd 2026-10-09T17:02:07Z, bỏ trống nếu thiếu): ").strip()
        try:
            ev = engine.evaluate_new_ioc_sandbox(q, dateadded=d_add, url_status=st, tags=tg, last_online=lo, snapshot_utc=snap)
        except ValueError as exc:
            print(_c(f"[LỖI INPUT] {exc}", "red"))
            continue
        if ev["status"] == "INSUFFICIENT_DATA":
            print(_c(f"[INSUFFICIENT_DATA] {ev['message']}", "yellow"))
        else:
            sc = ev["scores"]
            print(_c(f"[SANDBOX RESULT] {ev['normalized_defanged']} | Freshness={sc['freshness_s0']} | S1={sc['priority_s1']} | M1={sc['topsis_m1']}", "green"))
            print("Lưu ý: IOC mới chưa có audit verdict độc lập (evidence = NOT_CHECKED).")


def menu_6_sandbox_experiments(engine: IOCLabEngine, session: ResearchSession) -> None:
    bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")
    while True:
        _print_banner(f"6. THỰC NGHIỆM THAM SỐ SANDBOX {session.status_tag()}")
        print("  [1] Thay đổi Top-K, max_per_host, half-life & tính lại toàn bộ pipeline trong RAM")
        print("  [2] So sánh kết quả Sandbox hiện tại với Benchmark chuẩn (03_benchmark_s0_to_m2.csv)")
        print("  [3] Reset toàn bộ tham số về chuẩn (Top-K=100, cap=2, half-life=7d)")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-3, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "3":
            session.reset_to_standard(engine)
            print(_c("[OK] Đã reset về cấu hình chuẩn.", "green"))
            continue
        if sub == "1":
            new_k = _prompt_int("Top-K", session.top_k, 1, 1000)
            new_cap = _prompt_int("M2 max_per_host", session.max_per_host, 1, 50)
            new_hl = _prompt_float("Half-life (ngày)", session.half_life_days, 0.5, 365.0)
            session.top_k = new_k
            sec = session.recompute_sandbox(engine, half_life_days=new_hl, max_per_host=new_cap)
            print(_c(f"[SANDBOX] Đã tính lại Freshness, đặc trưng và M1/M2 trên 72.648 IOC trong {sec:.3f}s.", "green"))
            sub = "2"
        if sub == "2":
            master = session.active_master(engine)
            rows = []
            for lbl, bkey, rcol in [("S0", "S0_Baseline", "rank_S0"), ("S1", "S1_Balanced", "rank_S1"), ("M1", "M1_Entropy_TOPSIS", "rank_M1"), ("M2", "M2_Diversity_Cap2", "rank_M2")]:
                tk = master.sort_values(rcol).head(session.top_k)
                sb_host = int(tk["host_offline"].nunique())
                sb_fresh = float(tk["freshness_score"].mean())
                sb_tags = float((tk["tag_count"].astype(int) > 0).mean())
                std_host = int(bench.loc[bkey, "unique_host_top100"])
                std_fresh = float(bench.loc[bkey, "mean_freshness_top100"])
                rows.append([
                    lbl,
                    f"{sb_host} / {sb_fresh:.4f} / {sb_tags:.2f}",
                    f"{std_host} / {std_fresh:.4f} / {float(bench.loc[bkey, 'tags_coverage_top100']):.2f}",
                    f"{sb_host - std_host:+d} host",
                ])
            _print_table(
                ["Mô hình", f"SANDBOX (K={session.top_k}, cap={session.max_per_host}, hl={session.half_life_days:g}d)", "CHUẨN (K=100, cap=2, hl=7d)", "Chênh Host"],
                rows,
                right_align={3},
            )
            print(textwrap.fill("Cảnh báo phương pháp: Không so sánh trực tiếp điểm TOPSIS thô giữa các tập tham chiếu khác nhau (chuẩn hóa phụ thuộc tập dữ liệu).", width=_term_width()))
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def menu_7_charts_and_audit() -> None:
    while True:
        _print_banner("7. BIỂU ĐỒ TERMINAL & KIỂM CHỨNG ĐỘC LẬP")
        print("  [1] Nhóm EDA (Phân bố 5 nhóm tuổi IOC + Trạng thái/Thiếu metadata)")
        print("  [2] Nhóm Trọng số Entropy (S1 vs M1) & Ablation Study")
        print("  [3] Nhóm Benchmark Trade-off (Unique Host@100, Freshness@100, Tags@100)")
        print("  [4] Nhóm Sensitivity Half-life (3d/7d/14d) & Độ ổn định 3 seed (Mean ± SD)")
        print("  [5] Audit độc lập 100 IOC (VirusTotal v3 & ThreatFox)")
        print("  [a] Hiển thị tất cả 5 nhóm | [m] Quay về menu chính")
        sub = input("Chọn nhóm biểu đồ (1-5, a, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "1":
            _show_chart_eda()
        elif sub == "2":
            _show_chart_entropy()
        elif sub == "3":
            _show_chart_benchmark()
        elif sub == "4":
            _show_chart_sensitivity()
        elif sub == "5":
            _show_chart_audit()
        elif sub == "a":
            step_5_evidence_and_results(pause=True)
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def menu_8_export_safe(engine: IOCLabEngine, session: ResearchSession) -> None:
    while True:
        _print_banner(f"8. XUẤT KẾT QUẢ CSV/JSON AN TOÀN {session.status_tag()}")
        print("  [1] Xuất CSV/JSON theo cấu hình hiện tại vào final_research/demo/cli_output/")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub != "1":
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))
            continue
        fmt = (input("Định dạng (csv / json / both, Enter = both): ").strip().lower() or "both")
        if fmt not in ("csv", "json", "both"):
            fmt = "both"
        model = (input("Mô hình (S0 / S1 / M1 / M2, Enter = M2): ").strip().upper() or "M2")
        if model not in ("S0", "S1", "M1", "M2"):
            model = "M2"
        k_exp = _prompt_int("Top-K xuất file", session.top_k, 1, 1000)

        CLI_OUT_DIR.mkdir(parents=True, exist_ok=True)
        master = session.active_master(engine)
        sub_df = master.sort_values(f"rank_{model}").head(k_exp).copy()
        suffix = f"_sandbox_hl{session.half_life_days:g}_cap{session.max_per_host}" if session.is_sandbox else ""
        if fmt in ("csv", "both"):
            if not session.is_sandbox:
                csv_txt = engine.export_safe_csv(model=model, top_k=k_exp)
            else:
                cols = ["id", f"rank_{model}", "host_offline", "url_status_clean", "freshness_score", "m1_score", "tags_clean"]
                out_df = sub_df[cols].copy()
                out_df["url_defanged"] = sub_df["url"].map(lambda u: defang_url(str(u)))
                csv_txt = out_df.to_csv(index=False)
            p_csv = CLI_OUT_DIR / f"dt132_{model}_top{k_exp}{suffix}.csv"
            p_csv.write_bytes(csv_txt.encode("utf-8-sig"))
            print(f"[OK] Đã xuất CSV an toàn: {p_csv}")
        if fmt in ("json", "both"):
            snap = engine.get_active_bundle()["snapshot_utc"]
            payload = {
                "snapshot_utc": snap,
                "mode": "SANDBOX" if session.is_sandbox else "STANDARD",
                "half_life_days": session.half_life_days,
                "max_per_host": session.max_per_host,
                "weights_source": session.weights_source,
                "model": model,
                "top_k": k_exp,
                "unique_hosts_in_top_k": int(sub_df["host_offline"].nunique()),
                "mean_freshness_top_k": round(float(sub_df["freshness_score"].mean()), 6),
                "items_preview": [
                    {
                        "id": str(r["id"]),
                        "rank": int(r[f"rank_{model}"]),
                        "host_offline": str(r["host_offline"]),
                        "url_defanged": defang_url(str(r["url"])),
                        "freshness_score": round(float(r["freshness_score"]), 6),
                        "m1_score": round(float(r["m1_score"]), 6),
                    }
                    for _, r in sub_df.head(20).iterrows()
                ],
            }
            p_json = CLI_OUT_DIR / f"dt132_{model}_top{k_exp}{suffix}.json"
            p_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[OK] Đã xuất JSON an toàn: {p_json}")


def menu_9_repro_and_tests(engine: IOCLabEngine) -> None:
    while True:
        _print_banner("9. KIỂM THỬ & TÁI LẬP ARTIFACT CHÍNH THỨC")
        print("  [1] Kiểm tra SHA-256 dữ liệu gốc & đối chiếu live pipeline với 03_benchmark_s0_to_m2.csv")
        print("  [2] Chạy bộ kiểm thử chính thức (python -B final_research/demo/demo_check.py)")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-2, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "1":
            raw_sha = compute_sha256(BASE_DIR / "data" / "urlhaus_raw.csv")
            cfg_sha = compute_sha256(FR_DIR / "models" / "model_config.json")
            manifest = json.loads((FR_DIR / "data" / "data_manifest.json").read_text(encoding="utf-8"))
            exp_raw_sha = manifest["snapshot_manifest"].get("raw_sha256", raw_sha)
            bundle = engine.ensure_standard_loaded()
            master = bundle["master"]
            bench = pd.read_csv(FR_DIR / "tables" / "03_benchmark_s0_to_m2.csv").set_index("mo_hinh")
            m1_f = float(master.sort_values("rank_M1").head(100)["freshness_score"].mean())
            m2_h = int(master.sort_values("rank_M2").head(100)["host_offline"].nunique())
            b_f = float(bench.loc["M1_Entropy_TOPSIS", "mean_freshness_top100"])
            b_h = int(bench.loc["M2_Diversity_Cap2", "unique_host_top100"])
            _print_table(
                ["Hạng mục tái lập", "Giá trị hiện tại", "Giá trị chuẩn", "Trạng thái"],
                [
                    ["SHA-256 urlhaus_raw.csv", raw_sha[:18] + "…", exp_raw_sha[:18] + "…", "KHỚP" if raw_sha == exp_raw_sha else "LỆCH"],
                    ["SHA-256 model_config.json", cfg_sha[:18] + "…", "(bất biến)", "OK"],
                    ["M1 Mean Freshness@100", f"{m1_f:.6f}", f"{b_f:.6f}", "KHỚP" if abs(m1_f - b_f) < 1e-6 else "LỆCH"],
                    ["M2 Unique Host@100", str(m2_h), str(b_h), "KHỚP" if m2_h == b_h else "LỆCH"],
                ],
            )
        elif sub == "2":
            print("Đang chạy bộ kiểm thử chính thức demo_check.py...")
            res = subprocess.run([sys.executable, "-B", str(DEMO_DIR / "demo_check.py")], cwd=str(BASE_DIR))
            status_msg = _c("[PASS] Toàn bộ kiểm thử chính thức đạt.", "green") if res.returncode == 0 else _c(f"[FAIL] Mã thoát {res.returncode}", "red")
            print(status_msg)
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def _render_10seed_results(
    detail_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    parity_ok: bool | None = None,
) -> None:
    _print_banner("THỰC NGHIỆM ỔN ĐỊNH 10 SEED (42..902, N_sample = 24.216 IOC/seed)")
    key_metrics = [
        ("mean_freshness_top100", "Freshness@100", 6),
        ("unique_host_top100", "Unique Host@100", 2),
        ("tags_coverage_top100", "Tags Cov@100", 4),
        ("online_ratio_top100", "Online@100", 4),
        ("spearman_rho_vs_s0", "Spearman vs S0", 4),
        ("overlap_vs_s0_top100", "Overlap@100 vs S0", 2),
    ]
    short_m = {
        "S0_Baseline": "S0",
        "S1_Balanced": "S1",
        "M1_Entropy_TOPSIS": "M1",
        "M2_Diversity_Cap2": "M2",
    }
    rows: list[list[str]] = []
    for m_col, m_label, dec in key_metrics:
        for mod in BENCH_MODELS_4:
            sub = summary_df[(summary_df["mo_hinh"] == mod) & (summary_df["chi_so"] == m_col)]
            if sub.empty:
                continue
            r = sub.iloc[0]
            rows.append([
                m_label,
                short_m.get(mod, mod),
                f"{float(r['mean']):.{dec}f}",
                f"{float(r['sd']):.{dec}f}",
                f"{float(r['min']):.{dec}f}",
                f"{float(r['max']):.{dec}f}",
                f"{float(r['cv_pct']):.2f}%",
            ])
    _print_table(
        ["Chỉ số", "Mô hình", "Mean", "SD", "Min", "Max", "CV%"],
        rows,
        right_align={2, 3, 4, 5, 6},
    )

    # Biểu đồ cột có errorbar (Mean ± SD) cho Unique Host@100 qua 10 seed
    uh_items = []
    for mod in BENCH_MODELS_4:
        sub = summary_df[(summary_df["mo_hinh"] == mod) & (summary_df["chi_so"] == "unique_host_top100")]
        if not sub.empty:
            r = sub.iloc[0]
            uh_items.append((short_m.get(mod, mod), float(r["mean"]), float(r["sd"]), _MODEL_COLORS.get(mod, "blue")))
    _print_errorbar_vertical_chart(
        "BIỂU ĐỒ 10 SEED: UNIQUE HOST@100 (MEAN ± SD, 10 SEED)",
        uh_items,
        y_max=100.0,
        height=9,
    )

    # Biểu đồ thanh ngang cho Freshness@100
    f_items = []
    for mod in BENCH_MODELS_4:
        sub = summary_df[(summary_df["mo_hinh"] == mod) & (summary_df["chi_so"] == "mean_freshness_top100")]
        if not sub.empty:
            r = sub.iloc[0]
            f_items.append((
                f"{short_m.get(mod, mod)} Freshness@100",
                float(r["mean"]),
                _MODEL_COLORS.get(mod, "blue"),
                f"{float(r['mean']):.4f} ± {float(r['sd']):.4f} [{float(r['min']):.4f}..{float(r['max']):.4f}]",
            ))
    _print_bar_chart("BIỂU ĐỒ 10 SEED: MEAN FRESHNESS@100 (MEAN ± SD [MIN..MAX])", f_items, max_val=1.0)

    # Biểu đồ đường Braille qua 10 seed cho Unique Host@100
    seeds_str = [str(s) for s in sorted(detail_df["seed"].unique().tolist())]
    series_uh = []
    for mod in BENCH_MODELS_4:
        sub = detail_df[detail_df["mo_hinh"] == mod].sort_values("seed")
        if not sub.empty:
            series_uh.append((short_m.get(mod, mod), sub["unique_host_top100"].astype(float).tolist(), _MODEL_COLORS.get(mod, "blue")))
    _print_braille_line_chart(
        "BIẾN THIÊN UNIQUE HOST@100 QUA 10 SEED (42..902)",
        seeds_str,
        series_uh,
        y_min=35.0,
        y_max=95.0,
        y_fmt="{:.0f}",
        plot_rows=8,
    )

    if parity_ok is not None:
        tag = _c("KHỚP 100% (sai lệch = 0.0)", "green") if parity_ok else _c("CÓ SAI LỆCH", "red")
        print(f"  Đối chiếu 3 seed gốc (42, 102, 202) với 04_stability_3_seeds.csv: {tag}")
    print(_c(
        "  [Lưu ý khoa học] Thực nghiệm 10 seed kiểm chứng độ ổn định chọn mẫu ngẫu nhiên (sampling stability) "
        "trên cùng 1 snapshot tĩnh (2026-10-09 UTC), KHÔNG chứng minh độ ổn định xuyên thời gian.",
        "yellow",
    ))


def _render_perf_benchmark_results(report: dict, summary_df: pd.DataFrame) -> None:
    env = report["environment"]
    cpu = env["cpu"]
    ram = env["ram"]
    audit = env["source_audit"]
    cold = report["cold_probe"]

    _print_banner("XÁC MINH MÔI TRƯỜNG CPU/GPU & BENCHMARK HIỆU NĂNG (72.648 IOC)")
    _print_table(
        ["Thành phần môi trường", "Thông số xác minh thực tế"],
        [
            ["CPU", f"{cpu['name']} ({cpu['physical_cores']} nhân / {cpu['logical_threads']} luồng, {cpu['max_clock_mhz']} MHz)"],
            ["RAM hệ thống", f"Tổng {ram['total_gb']} GB (khả dụng lúc đo: {ram['available_gb']} GB)"],
            ["GPU phần cứng trên máy", ", ".join(env.get("gpu_hardware_present", [])) or "Không phát hiện"],
            ["Hệ điều hành & Python", f"{env['os_platform']} | Python {env['python_version']} ({env['architecture']})"],
            ["Thư viện lõi", ", ".join(f"{k}={v}" for k, v in env["libraries_core"].items())],
            ["Thư viện GPU/DL", ", ".join(f"{k}={v}" for k, v in env["libraries_gpu_ml"].items())],
            ["Quét source pipeline", f"{len(audit['files_scanned'])} file | GPU API hits = {audit['gpu_api_references_found']} -> {audit['confirmed_execution_device']}"],
            ["Cold subprocess overhead", f"Tổng tiến trình lạnh: {cold['subprocess_total_wall_sec']:.3f}s (khởi động + import: {cold['import_time_sec']:.3f}s)"],
        ],
    )

    stage_rows: list[list[str]] = []
    for _, r in summary_df.iterrows():
        stage_rows.append([
            str(r["stage_label"]),
            str(r["cache_mode"]),
            f"{float(r['cold_wall_sec']):.4f}s",
            f"{float(r['wall_mean_sec']):.4f}s",
            f"{float(r['wall_median_sec']):.4f}s",
            f"{float(r['wall_sd_sec']):.4f}s",
            f"[{float(r['wall_min_sec']):.3f}..{float(r['wall_max_sec']):.3f}]",
            f"{float(r['cpu_mean_sec']):.4f}s",
            f"{float(r['peak_traced_ram_mean_mb']):.1f} / {float(r['rss_after_mean_mb']):.0f} MB",
        ])
    _print_table(
        ["Giai đoạn (N=72.648)", "Cache", "Cold", "Mean", "Median", "SD", "Min..Max", "CPU Mean", "Peak / RSS"],
        stage_rows,
        right_align={2, 3, 4, 5, 6, 7, 8},
    )

    # Biểu đồ thanh ngang 6 giai đoạn chính (giây)
    key_ids = [
        ("1a_read_raw_csv", "1. Đọc Raw CSV"),
        ("2_preprocess_validate", "2. Tiền xử lý"),
        ("3_extract_5_features", "3. Trích 5 đặc trưng"),
        ("4_fit_entropy_dev", "4. Fit Entropy (dev)"),
        ("5_all_models_cached", "5. S0+S1+M1+M2 (cached)"),
        ("6b_e2e_from_clean", "6b. End-to-End (clean)"),
        ("6a_e2e_from_raw", "6a. End-to-End (raw)"),
    ]
    s_idx = summary_df.set_index("stage_id")
    bar_stages = []
    max_s = float(summary_df["wall_mean_sec"].max()) if len(summary_df) else 1.0
    for sid, lbl in key_ids:
        if sid in s_idx.index:
            r = s_idx.loc[sid]
            w_s = float(r["wall_mean_sec"])
            clr = "green" if w_s < 1.0 else "yellow"
            bar_stages.append((lbl, w_s, clr, f"{w_s:.4f}s (CPU {float(r['cpu_mean_sec']):.4f}s)"))
    _print_bar_chart("BIỂU ĐỒ PHÂN RÃ THỜI GIAN PIPELINE (WARM MEAN, 10 LẦN ĐO)", bar_stages, max_val=max_s)

    # Biểu đồ chi tiết từng mô hình (ms)
    mod_ids = [
        ("5a_S0_cached", "S0_Baseline (cached)", "cyan"),
        ("5b_S1_cached", "S1_Balanced (cached)", "yellow"),
        ("5c_M1_cached", "M1 TOPSIS+sort (cached)", "blue"),
        ("5d_M2_rerank_only", "M2 rerank only", "green"),
        ("5e_M2_no_cache", "M2 độc lập (no-cache)", "red"),
    ]
    bar_mods = []
    for sid, lbl, clr in mod_ids:
        if sid in s_idx.index:
            r = s_idx.loc[sid]
            ms = float(r["wall_mean_sec"]) * 1000.0
            bar_mods.append((lbl, ms, clr, f"{ms:.1f} ms (<1s)" if ms < 1000.0 else f"{ms:.1f} ms (>1s)"))
    _print_bar_chart("CHI TIẾT SCORING/RANKING TỪNG MÔ HÌNH (MS)", bar_mods, max_val=max(1000.0, max(x[1] for x in bar_mods)))

    print(_c("  Giải thích kỹ thuật vì sao Scoring/Ranking 72.648 IOC dưới 1 giây (CPU-only):", "bold", "cyan"))
    for line in report["explanation"]["why_scoring_ranking_under_1s"]:
        print(f"    {line}")
    print(_c(f"  [Ranh giới kết luận] {report['explanation']['honesty_boundary']}", "yellow"))


def menu_10_stability_and_benchmark() -> None:
    tab_10_detail = FR_DIR / "tables" / "16_stability_10_seeds.csv"
    tab_10_sum = FR_DIR / "tables" / "17_stability_10_seeds_summary.csv"
    tab_perf_sum = FR_DIR / "tables" / "19_perf_benchmark_summary.csv"
    rep_perf_json = FR_DIR / "models" / "env_and_perf_report.json"

    while True:
        _print_banner("10. THỰC NGHIỆM 10 SEED & BENCHMARK HIỆU NĂNG CPU/GPU")
        print("  [1] Xem kết quả thực nghiệm 10 seed đã lưu (42..902)")
        print("  [2] Chạy lại thực nghiệm 10 seed trực tiếp (cập nhật artifact 10 seed)")
        print("  [3] Xem báo cáo CPU/GPU & Benchmark hiệu năng 6 giai đoạn đã lưu")
        print("  [4] Chạy lại Benchmark hiệu năng ngay trong Terminal (1 cold + N warm runs)")
        print("  [m] Quay về menu chính")
        sub = input("Chọn thao tác (1-4, m): ").strip().lower()
        if sub in ("m", "q", "0"):
            return
        if sub == "1":
            if tab_10_detail.exists() and tab_10_sum.exists():
                _render_10seed_results(pd.read_csv(tab_10_detail), pd.read_csv(tab_10_sum))
            else:
                print(_c("[THÔNG BÁO] Chưa có artifact 10 seed. Hãy chọn [2] để chạy mới.", "yellow"))
        elif sub == "2":
            print("Đang chạy thực nghiệm 10 seed (42..902) trên S0/S1/M1/M2 (vui lòng chờ ~15-30s)...")
            res = run_10seed_experiment(BASE_DIR, seeds=SEEDS_10, max_per_host=2, save_artifacts=True)
            _render_10seed_results(res["detail_df"], res["summary_df"], parity_ok=res["parity_3seed_ok"])
        elif sub == "3":
            if tab_perf_sum.exists() and rep_perf_json.exists():
                rep = json.loads(rep_perf_json.read_text(encoding="utf-8"))
                _render_perf_benchmark_results(rep, pd.read_csv(tab_perf_sum))
            else:
                print(_c("[THÔNG BÁO] Chưa có artifact benchmark hiệu năng. Hãy chọn [4] để chạy mới.", "yellow"))
        elif sub == "4":
            n_runs = _prompt_int("Số lần đo warm run độc lập (khuyến nghị >= 10)", 10, 1, 30)
            print(f"Đang chạy 1 cold subprocess + {n_runs} warm runs độc lập trên 72.648 IOC...")
            res_p = run_performance_benchmark(BASE_DIR, n_runs=n_runs, save_artifacts=True)
            _render_perf_benchmark_results(res_p["report"], res_p["summary_df"])
        else:
            print(_c("[CẢNH BÁO] Lựa chọn không hợp lệ.", "yellow"))


def run_interactive(engine: IOCLabEngine) -> None:
    engine.ensure_standard_loaded()
    session = ResearchSession()
    while True:
        print(f"\n--- DT132 | CÔNG CỤ NGHIÊN CỨU TƯƠNG TÁC {session.status_tag()} ---")
        print("  1. Dữ liệu & tiền xử lý (Raw/Clean, rerun RAM, lọc anomaly/missing, xem trước/sau)")
        print("  2. Trích xuất đặc trưng (Chọn IOC bất kỳ, tính & giải thích 5 đặc trưng)")
        print("  3. Ước lượng trọng số (Fit Entropy trên dev/eval/sandbox & so sánh cấu hình gốc)")
        print("  4. Chạy mô hình (Chọn S0/S1/M1/M2, Top-K & cap trên toàn bộ 72.648 IOC)")
        print("  5. Tra cứu IOC (ID/URL/IP/domain, host vs URL, đánh giá Sandbox IOC mới)")
        print("  6. Thực nghiệm Sandbox (Đổi Top-K, cap, half-life; tính lại & so sánh chuẩn)")
        print("  7. Biểu đồ & kiểm chứng (Chọn từng nhóm EDA, Entropy, Trade-off, Sensitivity, Audit)")
        print("  8. Xuất CSV/JSON an toàn (Theo mô hình, Top-K & cấu hình hiện tại)")
        print("  9. Kiểm thử & tái lập (Kiểm tra hash/config & chạy test chính thức)")
        print(" 10. Thực nghiệm 10 seed & Benchmark hiệu năng CPU/GPU (42..902, 6 giai đoạn)")
        print("  0. Trình diễn tuần tự (8 giai đoạn pipeline, cho phép bỏ qua/quay lại/đổi tham số)")
        print("  q. Thoát")
        choice = input("Chọn chức năng (0-10, q): ").strip().lower()
        if choice == "0":
            step_0_presentation(engine, interactive=True, session=session)
        elif choice == "1":
            menu_1_data_prep(engine, session)
        elif choice == "2":
            menu_2_feature_extract(engine, session)
        elif choice == "3":
            menu_3_entropy_weights(engine, session)
        elif choice == "4":
            menu_4_run_models(engine, session)
        elif choice == "5":
            menu_5_lookup_ioc(engine, session)
        elif choice == "6":
            menu_6_sandbox_experiments(engine, session)
        elif choice == "7":
            menu_7_charts_and_audit()
        elif choice == "8":
            menu_8_export_safe(engine, session)
        elif choice == "9":
            menu_9_repro_and_tests(engine)
        elif choice == "10":
            menu_10_stability_and_benchmark()
        elif choice in ("q", "exit"):
            print("Đã thoát DT132 Demo CLI.")
            break
        else:
            print("Lựa chọn không hợp lệ, vui lòng chọn 0–10 hoặc q.")


def main() -> None:
    global _FORCE_COLOR
    _setup_utf8()
    _enable_windows_ansi()
    parser = argparse.ArgumentParser(description="DT132 | ĐÁNH GIÁ CHẤT LƯỢNG THREAT FEED (CLI)")
    parser.add_argument("--presentation", action="store_true", help="Trình diễn toàn bộ 8 giai đoạn pipeline nghiên cứu")
    parser.add_argument("--auto", action="store_true", help="Chạy tự động tuần tự 6 bước demo")
    parser.add_argument("--stability-10", action="store_true", help="Hiển thị (hoặc chạy lại với --rerun) thực nghiệm 10 seed")
    parser.add_argument("--benchmark", action="store_true", help="Hiển thị (hoặc chạy lại với --rerun) báo cáo CPU/GPU & benchmark hiệu năng")
    parser.add_argument("--rerun", action="store_true", help="Chạy lại thực tế thay vì đọc artifact đã lưu cho --stability-10 / --benchmark")
    parser.add_argument("--runs", type=int, default=10, help="Số lần đo warm run cho --benchmark --rerun (mặc định 10)")
    parser.add_argument("--ioc", default="3947060", help="IOC ID/URL/IP/domain dùng cho chế độ --auto")
    parser.add_argument("--top-k", type=int, default=100, help="Top-K cho chế độ --auto")
    parser.add_argument("--cap", type=int, default=2, help="Host cap M2 cho chế độ --auto")
    parser.add_argument("--no-color", action="store_true", help="Tắt màu ANSI")
    parser.add_argument("--force-color", action="store_true", help="Bắt buộc bật màu ANSI")
    args = parser.parse_args()

    if args.no_color:
        _FORCE_COLOR = False
    elif args.force_color:
        _FORCE_COLOR = True

    if args.stability_10 or args.benchmark:
        if args.stability_10:
            if args.rerun or not (FR_DIR / "tables" / "17_stability_10_seeds_summary.csv").exists():
                res10 = run_10seed_experiment(BASE_DIR, seeds=SEEDS_10, max_per_host=2, save_artifacts=True)
                _render_10seed_results(res10["detail_df"], res10["summary_df"], parity_ok=res10["parity_3seed_ok"])
            else:
                _render_10seed_results(
                    pd.read_csv(FR_DIR / "tables" / "16_stability_10_seeds.csv"),
                    pd.read_csv(FR_DIR / "tables" / "17_stability_10_seeds_summary.csv"),
                )
        if args.benchmark:
            if args.rerun or not (FR_DIR / "models" / "env_and_perf_report.json").exists():
                resp = run_performance_benchmark(BASE_DIR, n_runs=max(1, args.runs), save_artifacts=True)
                _render_perf_benchmark_results(resp["report"], resp["summary_df"])
            else:
                rep = json.loads((FR_DIR / "models" / "env_and_perf_report.json").read_text(encoding="utf-8"))
                _render_perf_benchmark_results(rep, pd.read_csv(FR_DIR / "tables" / "19_perf_benchmark_summary.csv"))
        return

    engine = IOCLabEngine(BASE_DIR)
    if args.presentation:
        step_0_presentation(engine, interactive=False)
    elif args.auto:
        run_auto(engine, top_k=args.top_k, cap=args.cap, ioc_query=args.ioc)
    else:
        run_interactive(engine)


if __name__ == "__main__":
    main()
