#!/usr/bin/env python3
"""
Strixagon Monitor — PDF Trend Report generator.
Requires: reportlab >= 3.6
"""

import os
import re
from collections import Counter
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as rl_canvas

# ── Palette ────────────────────────────────────────────────────────────────────
BG     = colors.HexColor("#0D0D0D")
PANEL  = colors.HexColor("#111111")
PANEL2 = colors.HexColor("#161616")
GOLD   = colors.HexColor("#C8972A")
GOLDD  = colors.HexColor("#5A3F0D")   # dim gold for BG accents
TEXT   = colors.HexColor("#E8E8E8")
TEXT2  = colors.HexColor("#8A8A8A")
TEXT3  = colors.HexColor("#444444")
GREEN  = colors.HexColor("#22C55E")
RED    = colors.HexColor("#EF4444")
AMBER  = colors.HexColor("#F59E0B")
WHITE  = colors.HexColor("#FFFFFF")

PAGE_W, PAGE_H = A4   # 595.28 × 841.89 pt

# ── Stop words ─────────────────────────────────────────────────────────────────
_STOP = {
    "the","a","an","and","or","but","in","on","at","to","for","of","with",
    "by","from","up","about","into","over","after","is","are","was","were",
    "be","been","being","have","has","had","do","does","did","will","would",
    "could","should","may","might","shall","can","not","no","nor","so","yet",
    "as","if","then","than","that","this","these","those","it","its",
    "he","she","they","we","you","i","me","him","her","us","them",
    "who","which","what","when","where","how","why","all","each","every",
    "more","most","other","some","such","new","also","just","like","only",
    "own","same","too","very","s","t","re","ve","ll","d","m","their","our",
    "your","my","his","its","than","because","between","during","before",
    "after","while","since","until","unless","although","though","even",
    "still","already","now","here","there","out","off","down","back",
    "one","two","three","four","five","six","seven","eight","nine","ten",
    "says","said","say","via","per","can","gets","get","got","going","goes",
}

# ── Risk descriptions ──────────────────────────────────────────────────────────
_RISK = {
    "LOW": (
        "LOW RISK — Minimal online activity detected for this target. "
        "The volume of mentions is within normal background noise levels. "
        "No immediate action required. Continue scheduled monitoring at the "
        "configured frequency."
    ),
    "MEDIUM": (
        "MEDIUM RISK — Elevated online activity detected for this target. "
        "The volume and/or negative sentiment of mentions warrants attention. "
        "Review the listed results carefully and consider increasing monitoring "
        "frequency. Escalate if the upward trend continues."
    ),
    "HIGH": (
        "HIGH RISK — Significant online activity detected. High volume of "
        "mentions and/or strong negative sentiment indicates elevated public "
        "exposure. Immediate review and response planning is recommended. "
        "Consider activating crisis communication protocols."
    ),
}

_ALERT_BG = {
    "LOW":    colors.Color(0.133, 0.773, 0.369, alpha=0.13),
    "MEDIUM": colors.Color(0.961, 0.620, 0.043, alpha=0.13),
    "HIGH":   colors.Color(0.937, 0.267, 0.267, alpha=0.13),
}
_ALERT_FG = {"LOW": GREEN, "MEDIUM": AMBER, "HIGH": RED}


# ── Keyword extractor ──────────────────────────────────────────────────────────

def _extract_keywords(results: list, top_n: int = 20) -> list:
    text = " ".join(
        (r.get("title") or "") + " " + (r.get("body") or "")
        for r in results
    ).lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    words = [w for w in text.split() if len(w) >= 3 and w not in _STOP]
    return Counter(words).most_common(top_n)


# ── PDF builder ────────────────────────────────────────────────────────────────

class _PDF:
    def __init__(self, path: str):
        self.c   = rl_canvas.Canvas(path, pagesize=A4)
        self.mx  = 22 * mm          # margin x (pts)
        self.my  = 18 * mm          # margin y bottom (pts)
        self.cw  = PAGE_W - 2 * self.mx   # content width
        self.y   = PAGE_H - 20 * mm  # current Y (decreases downward)

    # ── Low-level primitives ───────────────────────────────────────────────────

    def _fill_bg(self):
        self.c.setFillColor(BG)
        self.c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    def _page_footer(self):
        self.c.setFont("Helvetica", 7)
        self.c.setFillColor(TEXT3)
        self.c.drawCentredString(
            PAGE_W / 2, 9 * mm,
            "STRIXAGON INTELLIGENCE MONITOR  ·  CONFIDENTIAL  ·  AUTHORIZED USE ONLY"
        )

    def _new_page(self):
        self._page_footer()
        self.c.showPage()
        self._fill_bg()
        self.y = PAGE_H - 20 * mm

    def _check(self, needed_pt: float):
        """Trigger a page break if `needed_pt` points won't fit."""
        if self.y - needed_pt < self.my + 4 * mm:
            self._new_page()

    def _sw(self, text: str, font: str, size: float) -> float:
        return pdfmetrics.stringWidth(text, font, size)

    def _wrap(self, text: str, font: str, size: float, max_w: float) -> list:
        words = str(text).split()
        lines, cur = [], []
        for w in words:
            probe = " ".join(cur + [w])
            if self._sw(probe, font, size) <= max_w:
                cur.append(w)
            else:
                if cur:
                    lines.append(" ".join(cur))
                cur = [w]
        if cur:
            lines.append(" ".join(cur))
        return lines or [""]

    # ── Section heading ────────────────────────────────────────────────────────

    def _heading(self, title: str):
        self._check(18 * mm)
        self.y -= 4 * mm
        # Gold label
        self.c.setFont("Helvetica-Bold", 11)
        self.c.setFillColor(GOLD)
        self.c.drawString(self.mx, self.y, title)
        self.y -= 2.5 * mm
        # Underline: thick gold left segment + dim full line
        self.c.setFillColor(GOLD)
        self.c.rect(self.mx, self.y, 28 * mm, 1.2, fill=1, stroke=0)
        self.c.setFillColor(GOLDD)
        self.c.rect(self.mx + 29 * mm, self.y, self.cw - 29 * mm, 0.4, fill=1, stroke=0)
        self.y -= 7 * mm

    # ── Text helpers ───────────────────────────────────────────────────────────

    def _text(self, text: str, font="Helvetica", size=9.0,
              color=None, indent=0):
        self._check(size * 2)
        self.c.setFont(font, size)
        self.c.setFillColor(color or TEXT2)
        self.c.drawString(self.mx + indent, self.y, str(text))
        self.y -= size * 1.65

    def _para(self, text: str, font="Helvetica", size=9.5,
              color=None, indent=0):
        leading = size * 1.6
        for line in self._wrap(text, font, size, self.cw - indent):
            self._check(leading + 2)
            self.c.setFont(font, size)
            self.c.setFillColor(color or TEXT2)
            self.c.drawString(self.mx + indent, self.y, line)
            self.y -= leading

    def _gap(self, h_mm=4):
        self.y -= h_mm * mm

    # ── Horizontal bar ─────────────────────────────────────────────────────────

    def _bar(self, label: str, pct: float, bar_color,
             label_color=None, show_label=True):
        self._check(10 * mm)
        lbl_w = 25 * mm
        pct_w = 12 * mm
        bar_h = 6 * mm
        bar_w = self.cw - lbl_w - pct_w
        bx = self.mx + lbl_w
        by = self.y - bar_h + 1 * mm

        if show_label:
            self.c.setFont("Helvetica-Bold", 9)
            self.c.setFillColor(label_color or TEXT2)
            self.c.drawString(self.mx, by + 1.5 * mm, label)

        # Track
        self.c.setFillColor(PANEL2)
        self.c.roundRect(bx, by, bar_w, bar_h, 1.5, fill=1, stroke=0)

        # Fill
        if pct > 0:
            self.c.setFillColor(bar_color)
            self.c.roundRect(bx, by, max(3, bar_w * pct), bar_h, 1.5, fill=1, stroke=0)

        # Percentage
        self.c.setFont("Helvetica-Bold", 9)
        self.c.setFillColor(bar_color)
        self.c.drawRightString(
            self.mx + self.cw, by + 1.5 * mm,
            f"{int(round(pct * 100))}%"
        )

        self.y -= 9 * mm

    # ── Cover page ─────────────────────────────────────────────────────────────

    def cover(self, query: str, generated_at: str):
        self._fill_bg()

        # Outer gold border frame
        self.c.setStrokeColor(GOLDD)
        self.c.setLineWidth(0.7)
        self.c.rect(9 * mm, 9 * mm, PAGE_W - 18 * mm, PAGE_H - 18 * mm, fill=0)
        self.c.setLineWidth(0.25)
        self.c.rect(11 * mm, 11 * mm, PAGE_W - 22 * mm, PAGE_H - 22 * mm, fill=0)

        # CONFIDENTIAL diagonal watermark
        self.c.saveState()
        self.c.translate(PAGE_W / 2, PAGE_H / 2)
        self.c.rotate(35)
        self.c.setFillColor(colors.Color(0.70, 0.05, 0.05, alpha=0.07))
        self.c.setFont("Helvetica-Bold", 90)
        self.c.drawCentredString(0, 30, "CONFIDENTIAL")
        self.c.restoreState()

        # ── Top area ──────────────────────────────────────────────────────────
        cy = PAGE_H - 28 * mm

        # Eyebrow
        self.c.setFont("Helvetica", 8.5)
        self.c.setFillColor(TEXT3)
        self.c.drawCentredString(PAGE_W / 2, cy, "STRIXAGON  ·  INTELLIGENCE MONITOR")
        cy -= 6 * mm

        # Thin separator
        self.c.setStrokeColor(GOLDD)
        self.c.setLineWidth(0.4)
        self.c.line(32 * mm, cy, PAGE_W - 32 * mm, cy)
        cy -= 14 * mm

        # Main title — two lines
        self.c.setFont("Helvetica-Bold", 30)
        self.c.setFillColor(GOLD)
        self.c.drawCentredString(PAGE_W / 2, cy, "INTELLIGENCE")
        cy -= 11 * mm
        self.c.setFont("Helvetica-Bold", 30)
        self.c.setFillColor(WHITE)
        self.c.drawCentredString(PAGE_W / 2, cy, "TREND REPORT")
        cy -= 9 * mm

        # Heavy gold rule
        self.c.setStrokeColor(GOLD)
        self.c.setLineWidth(2.2)
        self.c.line(38 * mm, cy, PAGE_W - 38 * mm, cy)
        cy -= 16 * mm

        # "TARGET / SUBJECT" label
        self.c.setFont("Helvetica", 8)
        self.c.setFillColor(TEXT3)
        self.c.drawCentredString(PAGE_W / 2, cy, "TARGET  /  SUBJECT")
        cy -= 10 * mm

        # Target name — large
        qname = query.upper()
        font_size = 26
        while self._sw(qname, "Helvetica-Bold", font_size) > PAGE_W - 50 * mm and font_size > 14:
            font_size -= 1
        self.c.setFont("Helvetica-Bold", font_size)
        self.c.setFillColor(WHITE)
        self.c.drawCentredString(PAGE_W / 2, cy, qname)
        cy -= 8 * mm

        # Thin gold rule under target
        self.c.setStrokeColor(GOLDD)
        self.c.setLineWidth(0.5)
        self.c.line(48 * mm, cy, PAGE_W - 48 * mm, cy)
        cy -= 16 * mm

        # Date / window
        self.c.setFont("Helvetica", 9)
        self.c.setFillColor(TEXT2)
        self.c.drawCentredString(PAGE_W / 2, cy, f"Generated: {generated_at}")
        cy -= 6 * mm
        self.c.setFont("Helvetica", 8)
        self.c.setFillColor(TEXT3)
        self.c.drawCentredString(PAGE_W / 2, cy, "Analysis covers 24-hour rolling window across all monitored sources")
        cy -= 20 * mm

        # CONFIDENTIAL badge
        bw, bh = 58 * mm, 9 * mm
        bx = (PAGE_W - bw) / 2
        self.c.setFillColor(colors.Color(0.72, 0.05, 0.05, alpha=0.18))
        self.c.roundRect(bx, cy - bh + 3 * mm, bw, bh, 3, fill=1, stroke=0)
        self.c.setStrokeColor(colors.Color(0.80, 0.10, 0.10, alpha=0.55))
        self.c.setLineWidth(0.6)
        self.c.roundRect(bx, cy - bh + 3 * mm, bw, bh, 3, fill=0)
        self.c.setFont("Helvetica-Bold", 9.5)
        self.c.setFillColor(RED)
        self.c.drawCentredString(PAGE_W / 2, cy - bh + 5.5 * mm, "C O N F I D E N T I A L")

        # Footer disclaimer
        self.c.setFont("Helvetica", 7)
        self.c.setFillColor(TEXT3)
        self.c.drawCentredString(
            PAGE_W / 2, 18 * mm,
            "This report is generated automatically by Strixagon Intelligence Monitor."
            "  For authorized use only."
        )
        self._page_footer()

    # ── Executive summary ──────────────────────────────────────────────────────

    def executive_summary(self, data: dict):
        self._heading("EXECUTIVE SUMMARY")

        query     = data.get("query", "—")
        total     = data.get("total", 0)
        alert     = data.get("alert_level", "LOW")
        trend_dir = data.get("trend", {}).get("direction", "flat")
        sc        = data.get("sentiment_counts", {})
        tot_sent  = max(1, sum(sc.values()))
        dom_sent  = max(sc, key=sc.get) if sc else "neutral"

        dir_label  = {
            "rising": "Rising ↑", "falling": "Falling ↓",
            "stable": "Stable →", "flat": "Stable →", "unknown": "Unknown",
        }.get(trend_dir, trend_dir.capitalize())
        sent_label = {"positive": "Positive", "negative": "Negative",
                      "neutral": "Neutral"}.get(dom_sent, dom_sent.capitalize())

        bullets = [
            (f'Target "{query}" was mentioned {total} time{"s" if total != 1 else ""} '
             f"across monitored sources in the last 24 hours."),
            f"Trend direction: {dir_label}.",
            (f"Overall sentiment: {sent_label}  "
             f"(Positive {int(sc.get('positive', 0) / tot_sent * 100)}%  ·  "
             f"Negative {int(sc.get('negative', 0) / tot_sent * 100)}%  ·  "
             f"Neutral {int(sc.get('neutral', 0) / tot_sent * 100)}%)."),
            f"Alert level: {alert}.",
        ]

        for bullet in bullets:
            self._check(14 * mm)
            # Gold dot
            self.c.setFillColor(GOLD)
            self.c.circle(self.mx + 2.5 * mm, self.y + 0.5 * mm, 1.8, fill=1, stroke=0)
            self._para(bullet, indent=8 * mm, color=TEXT, size=10)
            self._gap(1.5)

        # Alert badge
        self._gap(3)
        self._check(14 * mm)
        alert_fg = _ALERT_FG.get(alert, TEXT2)
        alert_bg = _ALERT_BG.get(alert, colors.Color(0.3, 0.3, 0.3, alpha=0.13))
        bw, bh = 52 * mm, 9 * mm
        self.c.setFillColor(alert_bg)
        self.c.roundRect(self.mx, self.y - bh + 2 * mm, bw, bh, 3, fill=1, stroke=0)
        self.c.setStrokeColor(alert_fg)
        self.c.setLineWidth(0.5)
        self.c.roundRect(self.mx, self.y - bh + 2 * mm, bw, bh, 3, fill=0)
        self.c.setFont("Helvetica-Bold", 10.5)
        self.c.setFillColor(alert_fg)
        self.c.drawString(self.mx + 4 * mm, self.y - bh + 4.2 * mm, f"ALERT LEVEL: {alert}")
        self.y -= bh + 3 * mm

    # ── Sentiment section ──────────────────────────────────────────────────────

    def sentiment_section(self, data: dict):
        self._gap(3)
        self._heading("SENTIMENT ANALYSIS")
        sc    = data.get("sentiment_counts", {})
        total = max(1, sum(sc.values()))
        self._bar("Positive", sc.get("positive", 0) / total, GREEN, GREEN)
        self._bar("Negative", sc.get("negative", 0) / total, RED,   RED)
        self._bar("Neutral",  sc.get("neutral",  0) / total, TEXT3, TEXT2)
        self._gap(1)
        self._text(
            f"Based on {total} result{'s' if total != 1 else ''} analyzed.",
            size=8.5, color=TEXT3
        )

    # ── Top 5 results ──────────────────────────────────────────────────────────

    def top_results(self, data: dict):
        self._gap(3)
        self._heading("TOP 5 RESULTS")
        results = data.get("results", [])[:5]
        if not results:
            self._text("No results available.", color=TEXT3)
            return

        for idx, r in enumerate(results, 1):
            title     = (r.get("title") or "(no title)")[:95]
            source    = r.get("source", "")
            time_str  = r.get("time_str", "")
            sentiment = (r.get("sentiment") or "neutral").capitalize()
            url       = (r.get("url") or "")[:75]
            sent_fg   = {"Positive": GREEN, "Negative": RED}.get(sentiment, TEXT3)

            title_lines = self._wrap(title, "Helvetica-Bold", 9.5, self.cw - 14 * mm)
            url_lines   = self._wrap(url, "Courier", 7.5, self.cw - 14 * mm)
            row_h = (len(title_lines) * 11 + len(url_lines) * 9 + 26)  # pts

            self._check(row_h + 4)

            row_y = self.y
            # Row background panel
            self.c.setFillColor(PANEL)
            self.c.roundRect(self.mx, row_y - row_h + 4, self.cw, row_h, 3, fill=1, stroke=0)
            # Left accent stripe
            self.c.setFillColor(GOLD)
            self.c.roundRect(self.mx, row_y - row_h + 4, 2.5, row_h, 1.5, fill=1, stroke=0)

            # Index number
            self.c.setFont("Helvetica-Bold", 18)
            self.c.setFillColor(GOLDD)
            self.c.drawString(self.mx + 5 * mm, row_y - row_h / 2 - 5, str(idx))

            cx = self.mx + 14 * mm
            cy = row_y - 8

            # Title lines
            for i, line in enumerate(title_lines):
                self.c.setFont("Helvetica-Bold", 9.5)
                self.c.setFillColor(TEXT)
                self.c.drawString(cx, cy - i * 11, line)
            cy -= len(title_lines) * 11 + 3

            # Meta: source · date · SENTIMENT
            self.c.setFont("Helvetica", 8)
            self.c.setFillColor(TEXT3)
            meta = f"{source}  ·  {time_str}"
            self.c.drawString(cx, cy, meta)
            mx2 = cx + self._sw(meta, "Helvetica", 8) + 5
            self.c.setFont("Helvetica-Bold", 7.5)
            self.c.setFillColor(sent_fg)
            self.c.drawString(mx2, cy, sentiment.upper())
            cy -= 9

            # URL
            for line in url_lines:
                self.c.setFont("Courier", 7.5)
                self.c.setFillColor(GOLDD)
                self.c.drawString(cx, cy, line)
                cy -= 9

            self.y = row_y - row_h - 3
            self._gap(1.5)

    # ── Keywords ───────────────────────────────────────────────────────────────

    def keywords(self, data: dict):
        self._gap(3)
        self._heading("MOST REPEATED KEYWORDS")
        kws = _extract_keywords(data.get("results", []), 20)
        if not kws:
            self._text("Not enough data for keyword analysis.", color=TEXT3)
            return

        col_w  = (self.cw - 5 * mm) / 2
        item_h = 6.8 * mm
        gap    = 1.5 * mm
        row_y  = None

        for i, (word, count) in enumerate(kws):
            col = i % 2
            if col == 0:
                self._check(item_h + gap)
                row_y = self.y
            x = self.mx + col * (col_w + 5 * mm)

            # Row background
            self.c.setFillColor(PANEL)
            self.c.roundRect(x, row_y - item_h, col_w, item_h - 1 * mm, 2, fill=1, stroke=0)

            # Rank
            self.c.setFont("Helvetica-Bold", 8)
            self.c.setFillColor(GOLDD)
            self.c.drawString(x + 2 * mm, row_y - item_h + 2.2 * mm, f"{i+1:2d}.")

            # Word
            self.c.setFont("Helvetica-Bold", 9)
            self.c.setFillColor(TEXT)
            self.c.drawString(x + 9 * mm, row_y - item_h + 2.2 * mm, word)

            # Count badge
            cs   = str(count)
            cbw  = self._sw(cs, "Helvetica-Bold", 8) + 3.5 * mm
            cbx  = x + col_w - cbw - 1.5 * mm
            self.c.setFillColor(GOLDD)
            self.c.roundRect(cbx, row_y - item_h + 1 * mm, cbw, 4.5 * mm, 1.5, fill=1, stroke=0)
            self.c.setFont("Helvetica-Bold", 8)
            self.c.setFillColor(GOLD)
            self.c.drawCentredString(cbx + cbw / 2, row_y - item_h + 2.2 * mm, cs)

            if col == 1 or i == len(kws) - 1:
                self.y = row_y - item_h - gap

    # ── Source breakdown ───────────────────────────────────────────────────────

    def source_breakdown(self, data: dict):
        self._gap(4)
        self._heading("SOURCE BREAKDOWN")
        sc = data.get("source_counts", {})
        if not sc:
            self._text("No source data.", color=TEXT3)
            return

        total = max(1, sum(sc.values()))
        src_colors = {
            "Reddit":       colors.HexColor("#FF6534"),
            "Google News":  colors.HexColor("#5B9EF6"),
            "Hacker News":  colors.HexColor("#FF7733"),
        }
        for src, cnt in sorted(sc.items(), key=lambda x: -x[1]):
            self._bar(src, cnt / total, src_colors.get(src, TEXT2),
                      src_colors.get(src, TEXT2))

        self._gap(1)
        self._text(
            f"Total sources scanned: {len(sc)}  ·  Total results: {total}",
            size=8.5, color=TEXT3
        )

    # ── Risk assessment ────────────────────────────────────────────────────────

    def risk_assessment(self, data: dict):
        self._gap(4)
        self._heading("RISK ASSESSMENT")
        alert    = data.get("alert_level", "LOW")
        alert_fg = _ALERT_FG.get(alert, TEXT2)
        alert_bg = _ALERT_BG.get(alert, colors.Color(0.3, 0.3, 0.3, alpha=0.13))
        text     = _RISK.get(alert, "")

        self._check(32 * mm)

        # Large badge
        bw, bh = 48 * mm, 12 * mm
        self.c.setFillColor(alert_bg)
        self.c.roundRect(self.mx, self.y - bh + 3 * mm, bw, bh, 4, fill=1, stroke=0)
        self.c.setStrokeColor(alert_fg)
        self.c.setLineWidth(1)
        self.c.roundRect(self.mx, self.y - bh + 3 * mm, bw, bh, 4, fill=0)
        self.c.setFont("Helvetica-Bold", 15)
        self.c.setFillColor(alert_fg)
        self.c.drawCentredString(self.mx + bw / 2, self.y - bh + 5.5 * mm, alert)
        self.y -= bh + 5 * mm

        self._para(text, color=TEXT2, size=10)
        self._gap(5)
        self._text(
            f"Report generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            size=8, color=TEXT3
        )

    # ── Finalize ───────────────────────────────────────────────────────────────

    def save(self):
        self._page_footer()
        self.c.save()


# ── Public API ─────────────────────────────────────────────────────────────────

def generate(data: dict, reports_dir: str) -> str:
    """
    Build a PDF report for the given scan data dict (from run_monitor).
    Returns the absolute path of the saved PDF.
    """
    os.makedirs(reports_dir, exist_ok=True)

    query    = data.get("query", "report")
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_q   = re.sub(r"[^\w\-]", "_", query)[:40]
    filename = f"report_{safe_q}_{ts}.pdf"
    path     = os.path.join(reports_dir, filename)

    generated_at = datetime.now().strftime("%B %d, %Y  ·  %H:%M")

    pdf = _PDF(path)

    # ── Page 1: Cover ──────────────────────────────────────────────────────────
    pdf.cover(query, generated_at)
    pdf.c.showPage()

    # ── Pages 2+: Content ──────────────────────────────────────────────────────
    pdf._fill_bg()
    pdf.y = PAGE_H - 20 * mm

    pdf.executive_summary(data)
    pdf.sentiment_section(data)
    pdf.top_results(data)
    pdf.keywords(data)
    pdf.source_breakdown(data)
    pdf.risk_assessment(data)

    pdf.save()
    return path
