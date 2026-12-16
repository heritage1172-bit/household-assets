"""一次性脚本：将 项目说明文档.md 转换为带可点击目录的 PDF"""

import os
import re
from fpdf import FPDF

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
md_path = os.path.join(BASE_DIR, "项目说明文档.md")
pdf_path = os.path.join(BASE_DIR, "项目说明文档.pdf")
FONT_PATH = "/Library/Fonts/Arial Unicode.ttf"

class Doc(FPDF):
    def __init__(self):
        super().__init__("P", "mm", "A4")
        self.add_font("CN", "", FONT_PATH)
        self.add_font("CN", "B", FONT_PATH)
        self.set_auto_page_break(True, 18)
        self.pw = 210 - 24 - 24  # usable page width
        self.toc = []  # (indent, title, link_id)

    # ── helpers ──
    def hr(self):
        self.ln(3)
        y = self.get_y()
        self.set_draw_color(229, 231, 235)
        self.line(self.l_margin, y, self.l_margin + self.pw, y)
        self.ln(3)

    def para(self, txt):
        self.set_font("CN", "", 9.5)
        self.set_x(self.l_margin)
        self.multi_cell(self.pw, 5, txt)

    def bullet(self, txt, indent=6):
        self.set_font("CN", "", 9.5)
        self.set_x(self.l_margin + indent)
        self.cell(4, 5, "•")
        self.multi_cell(self.pw - indent - 4, 5, txt)

    def code_block(self, lines):
        self.ln(2)
        self.set_fill_color(30, 41, 59)
        self.set_text_color(226, 232, 240)
        self.set_font("CN", "", 8)
        h = 4.2
        bh = len(lines) * h + 4
        if self.get_y() + bh > self.h - self.b_margin:
            self.add_page()
        y0 = self.get_y()
        self.rect(self.l_margin, y0, self.pw, bh, "F")
        self.set_xy(self.l_margin + 2, y0 + 2)
        for line in lines:
            self.set_x(self.l_margin + 2)
            self.cell(self.pw - 4, h, line.rstrip())
            self.ln(h)
        self.set_text_color(51, 51, 51)
        self.ln(3)

    def blockquote(self, txt):
        self.set_font("CN", "", 9)
        self.set_text_color(75, 85, 99)
        self.set_x(self.l_margin)
        self.set_fill_color(37, 99, 235)
        self.rect(self.l_margin, self.get_y(), 1.5, 5, "F")
        self.set_x(self.l_margin + 4)
        self.multi_cell(self.pw - 4, 5, txt)
        self.set_text_color(51, 51, 51)

    def table(self, headers, rows):
        self.ln(2)
        self.set_font("CN", "", 8)
        max_w = [self.get_string_width(str(h)) for h in headers]
        for row in rows:
            for i, c in enumerate(row):
                if i < len(max_w):
                    w = self.get_string_width(str(c))
                    if w > max_w[i]:
                        max_w[i] = w
        total = sum(max_w) or 1
        avail = self.pw - 2 * len(headers)
        cw = [avail * w / total + 2 for w in max_w]
        need_h = (len(rows) + 1) * 5.5 + 4
        if self.get_y() + need_h > self.h - self.b_margin:
            self.add_page()
        self.set_font("CN", "B", 8)
        self.set_fill_color(37, 99, 235)
        self.set_text_color(255, 255, 255)
        for i, h in enumerate(headers):
            self.cell(cw[i], 5.5, str(h), border=0, fill=True)
        self.ln()
        self.set_font("CN", "", 7.5)
        self.set_text_color(51, 51, 51)
        for j, row in enumerate(rows):
            self.set_fill_color(248, 250, 252) if j % 2 == 0 else self.set_fill_color(255, 255, 255)
            for i, cell in enumerate(row):
                if i < len(cw):
                    self.cell(cw[i], 5, str(cell), border=0, fill=True)
            self.ln()
        self.ln(3)

    # ── headings with link targets ──
    def h1(self, txt, link_id):
        self.ln(4)
        self.set_link(link_id, page=self.page)
        self.set_font("CN", "B", 20)
        self.set_text_color(30, 58, 95)
        self.set_x(self.l_margin)
        self.multi_cell(self.pw, 9, txt)
        y = self.get_y() + 0.5
        self.set_draw_color(37, 99, 235)
        self.set_line_width(0.5)
        self.line(self.l_margin, y, self.l_margin + self.pw, y)
        self.set_text_color(51, 51, 51)
        self.ln(5)

    def h2(self, txt, link_id):
        self.ln(4)
        self.set_link(link_id, page=self.page)
        self.set_font("CN", "B", 14)
        self.set_text_color(30, 64, 175)
        self.set_x(self.l_margin)
        self.multi_cell(self.pw, 7, txt)
        y = self.get_y() + 0.3
        self.set_draw_color(209, 213, 219)
        self.set_line_width(0.2)
        self.line(self.l_margin, y, self.l_margin + self.pw, y)
        self.set_text_color(51, 51, 51)
        self.ln(2)

    def h3(self, txt, link_id):
        self.ln(2)
        self.set_link(link_id, page=self.page)
        self.set_font("CN", "B", 12)
        self.set_text_color(55, 65, 81)
        self.set_x(self.l_margin)
        self.multi_cell(self.pw, 6, txt)
        self.set_text_color(51, 51, 51)
        self.ln(1)

    # ── TOC page ──
    def render_toc(self):
        self.add_page()
        self.ln(12)
        self.set_font("CN", "B", 24)
        self.set_text_color(30, 58, 95)
        self.set_x(self.l_margin)
        self.cell(self.pw, 12, "目  录", align="C")
        self.ln(14)
        y = self.get_y()
        self.set_draw_color(37, 99, 235)
        self.set_line_width(0.4)
        self.line(self.l_margin + 40, y, self.l_margin + self.pw - 40, y)
        self.ln(10)
        for indent, title, link_id in self.toc:
            if self.get_y() > self.h - self.b_margin - 10:
                self.add_page()
            self.set_font("CN", "", 11)
            self.set_text_color(37, 99, 235)
            self.set_x(self.l_margin + (8 if indent else 0))
            self.cell(self.pw, 7.5, title)
            self.ln(7.5)
        self.set_text_color(51, 51, 51)


def build(md_file, out_file):
    with open(md_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    # Phase 1: pre-scan headings, create link IDs
    link_map = {}
    for line in lines:
        for prefix, level in [("### ", 3), ("## ", 2), ("# ", 1)]:
            if line.startswith(prefix) and not (prefix == "# " and line.startswith("## ")):
                title = line[len(prefix):].strip()
                if title not in link_map:
                    link_map[title] = None  # placeholder, fill below
                break

    pdf = Doc()
    pdf.set_left_margin(24)
    pdf.set_right_margin(24)

    # Pre-create all links so TOC can reference them
    for title in link_map:
        link_map[title] = pdf.add_link()

    # Collect TOC entries
    for line in lines:
        if line.startswith("## "):
            title = line[3:].strip()
            pdf.toc.append((1, title, link_map.get(title)))
        elif line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
            pdf.toc.append((0, title, link_map.get(title)))

    # Phase 2: render TOC page then content
    pdf.render_toc()

    i = 0
    while i < len(lines):
        line = lines[i]

        # headings
        if line.startswith("# ") and not line.startswith("## "):
            pdf.h1(line[2:].strip(), link_map.get(line[2:].strip()))
            i += 1; continue
        if line.startswith("## "):
            pdf.h2(line[3:].strip(), link_map.get(line[3:].strip()))
            i += 1; continue
        if line.startswith("### "):
            pdf.h3(line[4:].strip(), link_map.get(line[4:].strip()))
            i += 1; continue

        if line.strip() == "---":
            pdf.hr(); i += 1; continue

        if line.startswith("> "):
            pdf.blockquote(line[2:].strip()); i += 1; continue

        if line.startswith("```"):
            i += 1
            cl = []
            while i < len(lines) and not lines[i].startswith("```"):
                cl.append(lines[i]); i += 1
            pdf.code_block(cl); i += 1; continue

        if "|" in line and line.strip().startswith("|"):
            tl = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip().startswith("|"):
                tl.append(lines[i]); i += 1
            rows = []
            for t in tl:
                cells = [c.strip() for c in t.strip().split("|")]
                cells = [c for c in cells if c]
                if cells and not all(re.match(r"^[-:]+$", c) for c in cells):
                    rows.append(cells)
            if rows:
                pdf.table(rows[0], rows[1:])
            continue

        bm = re.match(r"^(-|\d+\.)\s+(.+)$", line.strip())
        if bm:
            pdf.bullet(bm.group(2)); i += 1; continue

        if line.startswith("  - ") or line.startswith("    - "):
            pdf.bullet(re.sub(r"^\s+-\s+", "", line.strip()), indent=12)
            i += 1; continue

        if line.strip() == "":
            pdf.ln(2); i += 1; continue

        txt = re.sub(r"\*\*(.+?)\*\*", r"\1", line.strip())
        txt = re.sub(r"`([^`]+)`", r"\1", txt)
        txt = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", txt)
        pdf.para(txt); i += 1

    pdf.output(out_file)
    print(f"PDF 已生成: {out_file}")
    print(f"大小: {os.path.getsize(out_file) / 1024:.1f} KB | 页数: {pdf.pages_count} | 目录: {len(pdf.toc)} 项")


if __name__ == "__main__":
    build(md_path, pdf_path)
