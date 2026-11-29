"""Build the written report (docs/report/report.docx) with python-docx.

    python docs/report/build_report.py            # figures + report.docx
    powershell -ExecutionPolicy Bypass -File docs/report/export_pdf.ps1   # update TOC, export report.pdf

If results/ablation_results.csv exists (scripts/collect_results.py), the result tables,
the results figure and the per-run discussion are filled in automatically.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import make_figures  # noqa: E402

FIG = HERE / "figures"
SFIG = ROOT / "docs" / "slides" / "figures"
INK, PLUM, MAGENTA, CORAL = "1A1423", "3D1E4F", "B5367A", "E8553F"
TINT, MUTED, LINE = "F5F0F7", "6B6275", "D9CFE0"
HEAD, BODY = "Cambria", "Calibri"


# =================================================================== helpers
class Report:
    def __init__(self):
        self.doc = Document()
        self.fig_no = 0
        self.tab_no = 0
        self._setup()

    # ---------------------------------------------------------- styles
    def _setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.2)
        st = d.styles
        normal = st["Normal"]
        normal.font.name, normal.font.size = BODY, Pt(11)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY)
        pf = normal.paragraph_format
        pf.space_after, pf.line_spacing = Pt(6), 1.15
        for name, size, color, before, after in [("Heading 1", 18, PLUM, 18, 8), ("Heading 2", 14, INK, 14, 6),
                                                 ("Heading 3", 12, MAGENTA, 10, 4), ("Title", 30, INK, 0, 6)]:
            s = st[name]
            s.font.name, s.font.size, s.font.bold = HEAD, Pt(size), True
            s.font.color.rgb = RGBColor.from_string(color)
            rpr = s.element.get_or_add_rPr()
            rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts")
                rpr.append(rf)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), HEAD)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(before), Pt(after)
            s.paragraph_format.keep_with_next = True
        for name in ("List Bullet", "List Number"):
            st[name].font.name, st[name].font.size = BODY, Pt(11)
            st[name].paragraph_format.space_after = Pt(3)
        cap = st["Caption"]
        cap.font.name, cap.font.size, cap.font.italic, cap.font.bold = BODY, Pt(9.5), True, False
        cap.font.color.rgb = RGBColor.from_string(MUTED)
        cap.paragraph_format.space_after = Pt(10)
        from docx.enum.style import WD_STYLE_TYPE
        for lvl, indent in ((1, 0.0), (2, 0.5)):
            ts = st.add_style(f"toc {lvl}", WD_STYLE_TYPE.PARAGRAPH)
            ts.element.set(qn("w:styleId"), f"TOC{lvl}")
            ts.base_style = normal
            ts.paragraph_format.space_after = Pt(2 if lvl == 2 else 3)
            ts.paragraph_format.space_before = Pt(4 if lvl == 1 else 0)
            ts.paragraph_format.left_indent = Cm(indent)
            ts.font.bold = lvl == 1
        self._footer()

    def _footer(self):
        footer = self.doc.sections[0].footer
        p = footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("Tăng cường tiếng nói: khảo sát và nghiên cứu ablation MP-SENet   ·   trang ")
        r.font.size, r.font.color.rgb = Pt(9), RGBColor.from_string(MUTED)
        self._field(p, "PAGE", size=9)

    @staticmethod
    def _field(p, instr, size=None):
        run = p.add_run()
        if size:
            run.font.size = Pt(size)
            run.font.color.rgb = RGBColor.from_string(MUTED)
        for tag, extra in (("w:fldChar", {"w:fldCharType": "begin"}), ("w:instrText", None),
                           ("w:fldChar", {"w:fldCharType": "separate"}), ("w:t", None),
                           ("w:fldChar", {"w:fldCharType": "end"})):
            el = OxmlElement(tag)
            if extra:
                for k, v in extra.items():
                    el.set(qn(k), v)
            if tag == "w:instrText":
                el.set(qn("xml:space"), "preserve")
                el.text = f" {instr} "
            if tag == "w:t":
                el.text = "1" if instr == "PAGE" else "Nhấp chuột phải → Update Field để tạo mục lục."
            run._r.append(el)

    # ---------------------------------------------------------- inline markup
    def _runs(self, p, text, size=None, color=None):
        """**bold**, *italic*, `code` inline markup; write a backslash before * for a literal asterisk."""
        text = text.replace("\\*", "\x00")
        for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text):
            if not part:
                continue
            part = part.replace("\x00", "*")
            if part.startswith("**"):
                r = p.add_run(part[2:-2])
                r.bold = True
            elif part.startswith("`"):
                r = p.add_run(part[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt((size or 11) - 1)
                r.font.color.rgb = RGBColor.from_string(MAGENTA)
                continue
            elif part.startswith("*"):
                r = p.add_run(part[1:-1])
                r.italic = True
            else:
                r = p.add_run(part)
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = RGBColor.from_string(color)
        return p

    # ---------------------------------------------------------- blocks
    def h1(self, t):
        self.doc.add_heading(t, level=1)

    def h2(self, t):
        self.doc.add_heading(t, level=2)

    def h3(self, t):
        self.doc.add_heading(t, level=3)

    def p(self, text, align=None, size=None, color=None, after=None):
        para = self._runs(self.doc.add_paragraph(), text, size, color)
        if align == "center":
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if after is not None:
            para.paragraph_format.space_after = Pt(after)
        return para

    def bullets(self, items, numbered=False):
        for it in items:
            self._runs(self.doc.add_paragraph(style="List Number" if numbered else "List Bullet"), it)

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def figure(self, name, caption, width_cm=15.5):
        para = self.doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.paragraph_format.space_after = Pt(2)
        src = name if isinstance(name, Path) else FIG / name
        para.add_run().add_picture(str(src), width=Cm(width_cm))
        self.fig_no += 1
        c = self.doc.add_paragraph(style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._runs(c, f"**Hình {self.fig_no}.** {caption}")
        return self.fig_no

    def table(self, rows, widths_cm, caption=None, highlight=(), size=10, center_from=2, center_cols=None):
        if caption:
            self.tab_no += 1
            c = self.doc.add_paragraph(style="Caption")
            c.paragraph_format.keep_with_next = True
            c.paragraph_format.space_after = Pt(3)
            self._runs(c, f"**Bảng {self.tab_no}.** {caption}")
        t = self.doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for i, row in enumerate(rows):
            tr = t.rows[i]
            if i == 0:  # repeat header row on page breaks
                trPr = tr._tr.get_or_add_trPr()
                h = OxmlElement("w:tblHeader")
                h.set(qn("w:val"), "true")
                trPr.append(h)
            cant = OxmlElement("w:cantSplit")
            tr._tr.get_or_add_trPr().append(cant)
            for j, val in enumerate(row):
                cell = tr.cells[j]
                cell.width = Cm(widths_cm[j])
                fill = PLUM if i == 0 else ("FBE3D6" if i in highlight else ("FFFFFF" if i % 2 else TINT))
                self._shade(cell, fill)
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_after = Pt(1)
                cp.paragraph_format.space_before = Pt(1)
                cp.paragraph_format.line_spacing = 1.0
                if i > 0 and (j in center_cols if center_cols is not None else j >= center_from):
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self._runs(cp, str(val), size=size, color="FFFFFF" if i == 0 else INK)
                if i == 0:
                    for r in cp.runs:
                        r.bold = True
        self._borders(t)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(4)
        return t

    def callout(self, title, text, fill=TINT):
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cell = t.rows[0].cells[0]
        cell.width = Cm(16.4)
        self._shade(cell, fill)
        cp = cell.paragraphs[0]
        cp.paragraph_format.space_before = Pt(4)
        self._runs(cp, f"**{title}**", color=MAGENTA)
        items = text if isinstance(text, list) else [text]
        for it in items:
            q = cell.add_paragraph()
            q.paragraph_format.space_after = Pt(3)
            self._runs(q, it)
        self._borders(t, color=fill)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def code(self, lines):
        t = self.doc.add_table(rows=1, cols=1)
        cell = t.rows[0].cells[0]
        cell.width = Cm(16.4)
        self._shade(cell, "F3F0F5")
        first = True
        for ln in lines:
            q = cell.paragraphs[0] if first else cell.add_paragraph()
            first = False
            q.paragraph_format.space_after = Pt(0)
            q.paragraph_format.line_spacing = 1.0
            r = q.add_run(ln)
            r.font.name, r.font.size = "Consolas", Pt(9)
            r.font.color.rgb = RGBColor.from_string(INK)
        self._borders(t, color="E2D9E6")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    @staticmethod
    def _shade(cell, fill):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill)
        tcPr.append(shd)

    @staticmethod
    def _borders(table, color=LINE):
        tblPr = table._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{edge}")
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "4")
            e.set(qn("w:color"), color)
            b.append(e)
        tblPr.append(b)
        mar = OxmlElement("w:tblCellMar")
        for side, v in (("left", 90), ("right", 90), ("top", 30), ("bottom", 30)):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:w"), str(v))
            e.set(qn("w:type"), "dxa")
            mar.append(e)
        tblPr.append(mar)

    def toc(self):
        para = self.doc.add_paragraph()
        self._field(para, 'TOC \\o "1-2" \\h \\z \\u')

    def save(self, path):
        self.doc.save(path)


# ================================================================== content
# ================================================================== content
def fnum(v, n=2):
    try:
        return f"{float(v):.{n}f}"
    except (TypeError, ValueError):
        return "–"


VI_DESC = make_figures.VI_DESC


def vi_desc(row):
    key = "noisy" if row["run"] == "noisy" else row["run"].split("_")[0]
    return VI_DESC.get(key, row.get("description", ""))


# Ablations we ran: one per main design idea of MP-SENet (training signal, phase, backbone).
ABLATIONS = [
    ("a01", "Bỏ metric discriminator (không GAN)", "Mức tăng PESQ là thật, hay mô hình chỉ đang “học tủ” theo metric?"),
    ("a02", "Bỏ các loss pha anti-wrapping", "Decoder pha có học được pha hữu ích khi không được giám sát trực tiếp?"),
    ("a03", "Decoder chỉ biên độ; dùng lại pha nhiễu", "Luận điểm chính của bài báo: ước lượng pha tường minh có đáng không?"),
    ("a04", "BiLSTM thay cho Conformer", "Attention + tích chập so với mô hình hồi quy (recurrent)"),
]
# Implemented and configured (configs/ablation/), but not run within our compute budget.
FUTURE_ABLATIONS = [
    ("a05", "Bỏ loss nhất quán STFT", "Phổ dự đoán có cần là một STFT hợp lệ không?"),
    ("a06", "Bỏ loss L1 miền thời gian và loss phức", "Các loss trên dạng sóng và miền phức có đóng góp gì?"),
    ("a07", "Một decoder ánh xạ trực tiếp ra phổ phức", "Biên độ + pha song song so với ánh xạ phức"),
    ("a08", "Không nén biên độ (c = 1)", "Nén dải động có giúp ích không?"),
    ("a09", "2 thay vì 4 khối TS-Conformer", "Cần độ sâu bao nhiêu? Chất lượng so với tốc độ"),
    ("a10", "Mask sigmoid thường (β = 1, độ dốc cố định)", "Cho mask khuếch đại (giá trị > 1) có giúp ích?"),
    ("p03", "Kết hợp P1 + P2", "Hai cải tiến đề xuất có cộng dồn hiệu quả?"),
]


# Noisy-input reference row: the standard VoiceBank-DEMAND figures reported in the literature
# (we did not re-measure it), used when results/ has no "noisy" run.
NOISY_LIT = {"run": "noisy", "pesq": "1.97", "csig": "3.35", "cbak": "2.44", "covl": "2.63", "stoi": "0.91",
             "si_sdr": "", "n_params_M": "", "rtf": ""}


def build(out_docx: Path, results_csv: Path, data_root: Path):
    rows = make_figures.make_all(results_csv, data_root)
    sys.path.insert(0, str(ROOT / "docs" / "slides"))
    import make_slide_figures  # explanatory figures shared with the slides
    global SFIG
    SFIG = make_slide_figures.make_all()
    R = Report()

    # ------------------------------------------------------------ cover
    for _ in range(3):
        R.p("")
    R.p("XỬ LÝ TIẾNG NÓI · ĐỒ ÁN CUỐI KỲ · HƯỚNG NGHIÊN CỨU", size=11, color=MAGENTA, after=10)
    t = R.doc.add_paragraph(style="Title")
    t.add_run("Tăng cường tiếng nói")
    R.p("Tổng quan các phương pháp gần đây và nghiên cứu ablation trên MP-SENet", size=17, color=PLUM, after=28)
    R.p("Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM · Chương trình Thạc sĩ", size=11, color=MUTED, after=2)
    R.p("Giảng viên: PGS.TS. Đinh Điền, TS. Châu Thành Đức", size=11, color=MUTED, after=2)
    R.p(f"Tháng {date.today().month} năm {date.today().year}", size=11, color=MUTED, after=24)
    R.p("**Thành viên nhóm và phân công**", size=12, after=4)
    R.table([["Thành viên", "MSHV", "Công việc chính", "Tỉ lệ"],
             ["Châu Kiến Đạt", "25C15036", "Khảo sát tài liệu (Chương 3), cài đặt lại mô hình, lên ý tưởng các thí nghiệm ablation, slide, viết báo cáo", "50%"],
             ["Nguyễn Vĩ Khang", "25C15043", "Cài đặt lại mô hình, chạy ablation trên HPC, đánh giá (Chương 5–8), video", "50%"]],
            [3.4, 2.6, 8.4, 1.8], size=10.5, center_from=3)
    R.p("Mã nguồn và hướng dẫn dữ liệu: https://github.com/KhangNV0701/HCMUS-SpeechProcessing", size=10, color=MUTED)
    R.page_break()

    # ------------------------------------------------------------ TOC
    h = R.doc.add_paragraph()
    r = h.add_run("Mục lục")
    r.font.name, r.font.size, r.bold = HEAD, Pt(20), True
    r.font.color.rgb = RGBColor.from_string(PLUM)
    R.toc()
    R.page_break()

    # ------------------------------------------------------------ summary
    R.h1("Tóm tắt")
    R.p("**Tăng cường tiếng nói (speech enhancement)** là bài toán loại nhiễu nền khỏi bản ghi tiếng nói. Đồ án gồm "
        "bốn phần.")
    R.bullets([
        "**Chương 3** khảo sát sáu bài báo gần đây ở IEEE/ACM TASLP, Interspeech, NeurIPS và ICLR. Các phương pháp hiện "
        "nay chia làm ba nhóm: mô hình *discriminative* dự đoán phổ sạch trong một lần chạy, mô hình *diffusion* sinh "
        "tiếng sạch qua nhiều bước, và mô hình dựa trên *language model* dự đoán token âm thanh sạch.",
        "**Chương 4** là demo. Mô hình đã huấn luyện làm sạch các bản ghi nhiễu trong tập test, cho nghe và so "
        "spectrogram trước/sau. Checkpoint chính thức của tác giả MP-SENet được chạy song song để đối chiếu; mọi đầu ra "
        "chấm bằng cùng bộ metric.",
        "**Chương 5 và 6** cài đặt lại MP-SENet (2.05 M tham số) và chạy bốn ablation, mỗi ablation bỏ hoặc thay đúng "
        "một thành phần chính. Sáu ablation khác đã cài đặt nhưng chưa chạy.",
        "**Chương 7** đề xuất hai thay đổi ở khâu huấn luyện, không làm tăng chi phí suy luận: loss STFT đa phân giải "
        "(multi-resolution STFT) và perceptual contrast stretching (PCS) cho mục tiêu huấn luyện. Cả hai đã cài đặt và "
        "kiểm thử nhưng chưa kịp huấn luyện và đánh giá.",
    ])
    if rows:
        base = next((r for r in rows if r["run"] == "a00_baseline"), None)
        noisy = next((r for r in rows if r["run"] == "noisy"), NOISY_LIT)
        abl = sorted([r for r in rows if r["run"].startswith("a") and r is not base], key=lambda r: float(r["pesq"]))
        order = " > ".join(f"{vi_desc(r)} ({r['run'].split('_')[0]}, {float(r['pesq']) - float(base['pesq']):+.3f})"
                           for r in abl) if base else ""
        R.callout("Kết quả chính", [
            (f"Sau chỉ 5 epoch, baseline đạt **PESQ {fnum(base['pesq'], 3)}**, STOI {fnum(base['stoi'], 3)} và "
             f"SI-SDR {fnum(base['si_sdr'], 1)} dB trên tập test VoiceBank-DEMAND (đầu vào nhiễu: PESQ "
             f"{fnum(noisy['pesq'], 2)}; bài báo: 3.50 sau khi huấn luyện đầy đủ).") if base else "",
            f"Mọi ablation đều làm giảm chất lượng. Thứ tự theo mức giảm PESQ: {order}."])
    else:
        R.callout("Trạng thái thí nghiệm",
                  "Toàn bộ mã nguồn, cấu hình và script chạy job đã sẵn sàng. Các bảng kết quả ở Chương 6 và 7 sẽ "
                  "được điền tự động khi các lần huấn luyện trên cụm HPC hoàn tất "
                  "(`python docs/report/build_report.py`).")

    # ------------------------------------------------------------ 1 intro
    R.h1("1  Giới thiệu")
    R.h2("1.1  Bài toán")
    R.p("Micro hiếm khi chỉ thu được giọng người nói. Tiếng xe, tiếng quạt, người khác nói chuyện và tiếng vang trong "
        "phòng đều lọt vào. **Tăng cường tiếng nói một kênh (single-channel speech enhancement)** khôi phục tiếng nói "
        "sạch *s* từ bản ghi nhiễu *y = s + n*, chỉ với bản ghi đó. Khi chạy thực tế không có tín hiệu sạch để tham "
        "chiếu.")
    R.figure("fig_spectrogram.png", "Spectrogram biểu diễn năng lượng theo thời gian (trục x) và tần số (trục y). Tiếng "
             "nói hiện lên thành các vạch ngang sáng xếp chồng, gọi là họa âm (harmonics); nhiễu lấp vào khoảng trống giữa chúng. Tăng cường tiếng nói đưa hình bên "
             "trái về gần hình bên phải.")
    R.p("Bài toán xuất hiện trong nhiều ứng dụng:")
    R.bullets(["gọi điện thoại, gọi video, máy trợ thính;",
               "tiền xử lý cho nhận dạng tiếng nói (ASR), xác minh người nói và phát hiện từ khóa, vốn đều kém đi khi "
               "có nhiễu;",
               "làm sạch kho dữ liệu text-to-speech (TTS) thu thập từ Internet."])
    R.h2("1.2  Nội dung đồ án")
    R.bullets(["Khảo sát các công trình gần đây và so sánh phương pháp trên cùng một benchmark (Chương 3).",
               "Xây dựng demo làm sạch tiếng nói, đối chiếu với mô hình chính thức của MP-SENet (Chương 4).",
               "Cài đặt lại MP-SENet và phân tích từng thành phần (Chương 5).",
               "Thiết kế và chạy ablation, mỗi lần thay đổi một yếu tố (Chương 6).",
               "Đề xuất và cài đặt hai cải tiến; việc đánh giá để lại do hết thời gian tính toán (Chương 7).",
               "Đóng gói thành một repository tái lập được (Chương 8)."], numbered=True)

    # ------------------------------------------------------------ 2 background
    R.h1("2  Kiến thức nền tảng")
    R.h2("2.1  Từ dạng sóng đến spectrogram")
    R.p("Phần lớn hệ thống hiện nay làm việc trên **biến đổi Fourier thời gian ngắn (short-time Fourier transform, "
        "STFT)**. Tín hiệu được cắt thành các khung ngắn chồng lên nhau, ở đây dài 25 ms và dịch 6.25 ms mỗi lần. Mỗi "
        "khung thành một phổ gồm **biên độ (magnitude)**, tức mỗi tần số to bao nhiêu, và **pha (phase)**, tức mỗi tần "
        "số đang ở vị trí nào trong chu kỳ. Ở 16 kHz với FFT 400 điểm, mỗi khung có 201 bin tần số. STFT ngược (iSTFT) "
        "biến spectrogram trở lại dạng sóng. Trong báo cáo, một **ô** của spectrogram là giao của một khung thời gian "
        "và một bin tần số.")
    R.p("Khi nói một nguyên âm, dây thanh rung với một tần số cơ bản F0 (khoảng 100–250 Hz tùy giọng). Rung động này "
        "tạo ra năng lượng ở F0 và ở các bội số của nó (2·F0, 3·F0, …). Các tần số đó gọi là **họa âm**; trên "
        "spectrogram chúng là những vạch ngang song song, uốn lên xuống theo cao độ giọng nói.")
    R.p("Hệ thống cũ chỉ làm sạch biên độ và dùng lại pha nhiễu, vì pha trông như ngẫu nhiên và khó dự đoán. MP-SENet "
        "và một số công trình gần đây ước lượng cả pha và đạt chất lượng cao hơn.")
    R.h2("2.2  Masking và mapping")
    R.p("Có hai cách dự đoán tiếng sạch. **Masking** dự đoán cho mỗi ô thời gian–tần số một hệ số, thường trong khoảng "
        "0 đến 1, rồi nhân với biên độ nhiễu; ô bị nhiễu lấn át nhận hệ số nhỏ. **Mapping** dự đoán thẳng phổ sạch, "
        "dưới dạng biên độ hoặc phần thực và phần ảo.")
    R.h2("2.3  Đo chất lượng")
    R.p("Các bài báo trong báo cáo đều dùng benchmark **VoiceBank-DEMAND** [11]: 11,572 cặp nhiễu/sạch để huấn luyện từ "
        "28 người nói và 824 cặp test từ 2 người nói chưa gặp, trộn với nhiễu ghi âm thật ở SNR 0–15 dB (huấn luyện) và "
        "2.5–17.5 dB (test). Mọi metric dưới đây đều càng cao càng tốt.")
    R.table([["Metric", "Khoảng giá trị", "Ý nghĩa"],
             ["PESQ (wide-band)", "1 – 4.5", "Chất lượng tiếng nói cảm nhận (ITU-T P.862.2), metric chính để so sánh "
              "giữa các bài báo."],
             ["STOI / ESTOI", "0 – 1", "Mức độ dễ hiểu (intelligibility) của tiếng nói."],
             ["CSIG", "1 – 5", "Điểm ý kiến dự đoán cho độ méo tiếng nói [12]."],
             ["CBAK", "1 – 5", "Điểm ý kiến dự đoán cho mức khó chịu của nhiễu nền [12]."],
             ["COVL", "1 – 5", "Điểm ý kiến dự đoán cho chất lượng tổng thể [12]."],
             ["SSNR, SI-SDR", "dB", "Độ trung thực của dạng sóng so với tín hiệu sạch."]],
            [3.4, 2.4, 10.6], caption="Các metric khách quan", center_cols=(1,))

    # ------------------------------------------------------------ 3 survey
    R.h1("3  Khảo sát tài liệu")
    R.h2("3.1  Các bài báo gần đây tập trung vào đâu")
    R.p("Từ 2022 đến 2025, nghiên cứu tăng cường tiếng nói một kênh xoay quanh ba vấn đề. Phần lớn hệ thống cũ chỉ làm "
        "sạch biên độ rồi ghép lại với pha nhiễu, nên ở SNR thấp tiếng nói vẫn rè; **pha** vì thế trở thành đối tượng "
        "được ước lượng riêng. **Hàm mục tiêu** là vấn đề kế tiếp: MSE hay L1 không khớp với cảm nhận của người nghe, "
        "còn PESQ không lấy đạo hàm được để làm loss. Cuối cùng là **tổng quát hóa**. Mô hình học ánh xạ trực tiếp từ "
        "nhiễu sang sạch đạt điểm cao trên benchmark nhưng kém đi khi gặp loại nhiễu lạ, nên các mô hình sinh "
        "(diffusion, language model) được quan tâm trở lại.")
    R.p("Đồ án bám vào hai vấn đề đầu thông qua MP-SENet, mô hình vừa ước lượng pha tường minh vừa học theo metric cảm "
        "nhận. Vấn đề tổng quát hóa được bàn ở Mục 3.9 cho trường hợp tiếng Việt.")
    R.p("Số liệu trong chương là số do tác giả công bố, phần lớn trên VoiceBank-DEMAND (Mục 2.3). Chúng không được đo "
        f"lại trong cùng điều kiện nên chỉ dùng để so sánh tương đối. Hình {R.fig_no + 1} đặt các bài báo theo thời gian.")
    R.figure("fig_timeline.png", "Dòng thời gian các bài báo trong chương.", width_cm=15.5)

    def pros_cons(pros, cons):
        R.table([["Ưu điểm", "Nhược điểm"]] + [[pros[i] if i < len(pros) else "", cons[i] if i < len(cons) else ""]
                                                for i in range(max(len(pros), len(cons)))],
                [8.2, 8.2], size=10, center_from=9)

    R.h2("3.2  Ba hướng giải bài toán hiện nay")
    R.p(f"Các phương pháp hiện nay chia thành ba hướng (Hình {R.fig_no + 1}).")
    R.figure("fig_taxonomy.png", "Ba nhóm phương pháp tăng cường tiếng nói, với các mô hình tiêu biểu cùng ưu điểm (+) "
             "và nhược điểm (−) chính.")
    R.p("**Hướng discriminative** trên miền thời gian–tần số học ánh xạ trực tiếp từ nhiễu sang sạch, dưới dạng mask "
        "hoặc ánh xạ phổ, và chạy một lần cho mỗi câu. MetricGAN+, CMGAN, MP-SENet, SEMamba và DeepFilterNet thuộc hướng "
        "này. Mô hình nhỏ, nhanh, có PESQ cao nhất trên benchmark chuẩn. Đầu ra lại nghiêng về đáp án trung bình, nên "
        "đôi khi làm méo tiếng nói và kém bền với nhiễu lạ.")
    R.p("**Mô hình sinh dạng diffusion** (SGMSE+, StoRM, DOSE) học phân phối tiếng sạch rồi sinh lại qua nhiều bước khử "
        "nhiễu nhỏ, có điều kiện theo bản ghi nhiễu. Đầu ra tự nhiên và tổng quát hóa tốt. Đổi lại là tốc độ và nguy cơ "
        "ảo giác, nên các bài mới tập trung giảm số bước.")
    R.p("**Hướng thứ ba** dùng language model trên token rời rạc, đại diện là GenSE. Tiếng nói được chuyển thành token "
        "ngữ nghĩa và token âm học, rồi language model sinh token sạch. Đây là hướng bền nhất với các loại méo vì mô "
        "hình hiểu nội dung, nhưng cũng lớn nhất, chậm nhất và có thể đổi từ hoặc đổi giọng.")

    R.h2("3.3  Một số phương pháp nổi bật")
    R.p("Mục này điểm qua các phương pháp tiêu biểu cho từng hướng: CMGAN thuộc hướng discriminative; SGMSE+, "
        "StoRM và DOSE thuộc hướng diffusion; GenSE thuộc hướng language model. Cuối mục là một số công trình liên "
        "quan khác. MP-SENet, bài báo mà đồ án tái hiện, được trình bày riêng từ Mục 3.4.")

    R.h3("CMGAN")
    R.p("CMGAN [1] nhắm vào hai điểm yếu của các mô hình miền thời gian–tần số trước nó: chỉ nhìn được ngữ cảnh cục bộ, "
        "và học bằng loss khoảng cách vốn không phản ánh cảm nhận của người nghe.")
    R.p("Đầu vào gồm ba kênh của phổ nhiễu: biên độ nén, phần thực và phần ảo. Sau dense encoder là bốn khối two-stage "
        "Conformer. Mỗi khối chạy một Conformer dọc trục thời gian rồi một Conformer dọc trục tần số, nhờ vậy mỗi ô của "
        "spectrogram thấy được cả câu nói theo hai chiều. Mô hình có hai decoder. Decoder mask làm sạch biên độ rồi ghép "
        "với pha nhiễu; decoder phức dự đoán phần dư thực/ảo cộng thêm vào, và pha chỉ được sửa qua phần dư này. Khi "
        "huấn luyện, một metric discriminator học dự đoán PESQ và kéo generator về phía điểm PESQ cao "
        f"(Hình {R.fig_no + 1}).")
    R.figure("paper_cmgan.png", "Kiến trúc CMGAN: (a) generator, (b) khối two-stage Conformer, (c) metric "
             "discriminator. Trích Fig. 2 trong [1].", width_cm=15.5)
    R.p("Trên VoiceBank-DEMAND, CMGAN đạt PESQ 3.41, CSIG 4.63, CBAK 3.94, COVL 4.12, SSNR 11.10 dB, STOI 0.96 với "
        "1.83 M tham số. Bản tạp chí đánh giá thêm khử vang và siêu phân giải, kèm DNSMOS trên nhiều tập dữ liệu.")
    pros_cons(["Chất lượng cao so với kích thước mô hình.", "Conformer thời gian–tần số nắm được ngữ cảnh xa.",
               "Được đánh giá trên khử nhiễu, khử vang và siêu phân giải."],
              ["Pha vẫn xuất phát từ pha nhiễu, chỉ được sửa gián tiếp qua nhánh phức.",
               "Chi phí attention tăng bậc hai theo độ dài câu; không causal.",
               "Tính PESQ cho discriminator làm huấn luyện chậm."])

    R.h3("SGMSE+")
    R.p("Mô hình học ánh xạ trực tiếp thường thuộc lòng các loại nhiễu trong tập huấn luyện. SGMSE+ [3] chọn cách khác: "
        "học phân phối của tiếng nói sạch.")
    R.p("Quá trình xuôi là một phương trình vi phân ngẫu nhiên (SDE) trong miền STFT phức. Spectrogram sạch bị kéo dần "
        f"về phía bản ghi nhiễu y và cộng thêm nhiễu Gauss tăng dần (Hình {R.fig_no + 1}). Mạng NCSN++, một U-Net đa độ "
        "phân giải khoảng 65 M tham số, học ước lượng score: hướng cần dịch chuyển để trạng thái hiện tại giống tiếng "
        "sạch hơn. Lúc suy luận, mô hình xuất phát từ y cộng nhiễu Gauss rồi chạy ngược bằng bộ lấy mẫu "
        "predictor-corrector. Khác diffusion thông thường, điểm xuất phát là chính bản ghi nhiễu chứ không phải nhiễu "
        "thuần.")
    R.figure("paper_sgmse.png", "Quá trình diffusion trên spectrogram: chiều xuôi thêm nhiễu vào tiếng sạch, chiều ngược "
             "sinh lại tiếng sạch từng bước. Trích Fig. 1 trong [3].", width_cm=9.5)
    R.p("Với 30 bước ngược, SGMSE+ đạt PESQ 2.93, ESTOI 0.87, SI-SDR 17.3 dB trên VoiceBank-DEMAND, thấp hơn các mô hình "
        "discriminative. Bù lại, khi huấn luyện trên một kho và kiểm tra trên kho khác, SGMSE+ giữ chất lượng tốt hơn, "
        "và được chấm cao nhất trong thí nghiệm nghe của bài. Cùng framework cũng cho kết quả tốt khi khử vang.")
    pros_cons(["Đầu ra tự nhiên, tổng quát hóa tốt.", "Cùng framework khử được tiếng vang."],
              ["Chậm: khoảng 60 lần chạy mạng 65 M tham số cho mỗi câu.",
               "Có thể ảo giác ra tiếng thở hoặc âm giống âm vị ở SNR thấp.",
               "PESQ thấp hơn các mô hình discriminative tốt nhất."])

    R.h3("StoRM")
    R.p("Mô hình dự đoán không ảo giác nhưng hay làm méo tiếng nói. Mô hình diffusion nghe tự nhiên nhưng chậm, và ở SNR "
        "thấp có thể sinh ra tiếng thở hoặc âm vị không có trong bản ghi. StoRM [4] ghép hai cách lại.")
    storm_fig = R.fig_no + 2
    R.p("Mạng dự đoán D_θ chạy một lần, cho ước lượng D(y). Ước lượng này được cộng nhiễu Gauss làm điểm xuất phát, rồi "
        "mô hình diffusion chạy vài bước ngược để tái sinh các chi tiết bị méo "
        f"(Hình {R.fig_no + 1}). Hình {storm_fig} giải thích vì sao cách này hiệu quả. Mô hình dự đoán trả về trung bình "
        "E[x|y] của mọi đáp án hợp lý, và điểm trung bình đó có thể nằm ngoài vùng tiếng nói hợp lý. Mô hình sinh tới "
        "được vùng hợp lý nhưng phải đi đường dài. StoRM tới điểm trung bình trước, sau đó chỉ cần một bước ngắn.")
    R.figure("paper_storm_pipeline.png", "Quy trình suy luận của StoRM: dự đoán, thêm nhiễu, rồi diffusion ngược. Trích "
             "Fig. 4 trong [4].", width_cm=15)
    R.figure("paper_storm_posterior.png", "Ba cách suy luận trên cùng phân phối hậu nghiệm p(x|y): mô hình dự đoán, mô "
             "hình sinh và StoRM. Trích Fig. 5 trong [4].", width_cm=14)
    R.p("Tác giả báo cáo StoRM loại được lỗi phát âm và tiếng thở giả của diffusion thuần, khử nhiễu tốt hơn trong điều "
        "kiện khó, và giảm chi phí tính toán khoảng một bậc độ lớn nhờ cần ít bước lấy mẫu hơn mà không mất chất lượng. "
        "Kết quả được kiểm chứng bằng cả metric khách quan và thí nghiệm nghe.")
    pros_cons(["Không còn lỗi phát âm và tiếng thở giả của diffusion thuần.", "Lấy mẫu nhanh hơn nhiều so với SGMSE+."],
              ["Phải huấn luyện và chạy hai mạng.", "Vẫn chậm hơn một mô hình discriminative đơn lẻ."])

    R.h3("DOSE")
    R.p("Diffusion có điều kiện cho tăng cường tiếng nói gặp hai vấn đề: mô hình có xu hướng bỏ qua bản ghi nhiễu (sụp "
        "đổ điều kiện), và cần rất nhiều bước lấy mẫu.")
    R.p(f"DOSE [5] giữ nguyên kiến trúc mạng và thêm hai kỹ thuật (Hình {R.fig_no + 1}). Khi huấn luyện, mẫu trung gian "
        "x_t bị tắt ngẫu nhiên với xác suất p, buộc mạng dựa vào y để dự đoán thẳng tiếng sạch. Khi suy luận, mô hình "
        "bắt đầu từ bản ghi nhiễu đã khuếch tán nhẹ thay vì nhiễu Gauss thuần, nên chỉ cần hai bước.")
    R.figure("paper_dose.png", "DOSE: huấn luyện với dropout (trái) và lấy mẫu hai bước với prior thích nghi (phải). "
             "Trích Figure 1 trong [5].", width_cm=14)
    R.p("Theo tác giả, DOSE cho tiếng nói ổn định hơn, bám điều kiện tốt hơn và nhanh hơn các mô hình diffusion trước, "
        "trên cả VoiceBank (cùng miền) lẫn CHiME-4 (lệch miền). Checkpoint VoiceBank trong mã nguồn chính thức đạt PESQ "
        "khoảng 2.54, STOI 0.93, CSIG 3.84, CBAK 3.24, COVL 3.18, tức PESQ thấp hơn các mô hình discriminative gần 1 "
        "điểm.")
    pros_cons(["Rất ít bước lấy mẫu.", "Dùng tín hiệu điều kiện tốt hơn; gắn được vào nhiều mô hình diffusion."],
              ["PESQ thấp hơn rõ so với mô hình discriminative tốt nhất.", "Khó tinh chỉnh hơn."])

    R.h3("GenSE")
    R.p("Người nghe đoán được từ bị nhiễu che nhờ ngữ cảnh. GenSE [6] đưa thông tin ngữ nghĩa đó vào mô hình bằng cách "
        "coi khử nhiễu là bài toán language modelling trên token rời rạc.")
    R.p(f"Bản ghi nhiễu được chuyển thành hai loại token (Hình {R.fig_no + 1}): token ngữ nghĩa lấy từ WavLM kết hợp "
        "K-means, và token âm học từ codec SimCodec có một bộ lượng tử. Tầng N2S dịch token ngữ nghĩa nhiễu thành token "
        "ngữ nghĩa sạch. Tầng S2S sinh token âm học sạch, lấy token của chính câu nhiễu làm gợi ý (token chain "
        "prompting) để giữ âm sắc người nói. Decoder của SimCodec dựng lại dạng sóng.")
    R.figure("paper_gense.png", "Mô hình phân cấp của GenSE: N2S sinh token ngữ nghĩa sạch, S2S sinh token âm học sạch. "
             "Trích Figure 1 trong [6].", width_cm=12)
    R.p("Tác giả báo cáo GenSE tốt hơn các hệ thống hiện có về chất lượng và khả năng tổng quát hóa, đo bằng DNSMOS, độ "
        "giống người nói và thử nghiệm nghe trên dữ liệu nhiễu nặng. Bài không có PESQ trên thiết lập tương đương "
        "VoiceBank-DEMAND nên không đưa được vào cùng bảng so sánh.")
    pros_cons(["Bền với nhiều loại méo.", "Dùng được ngữ nghĩa; giữ âm sắc người nói."],
              ["Lớn và chậm (giải mã tự hồi quy).",
               "Có thể đổi từ hoặc đổi giọng; PESQ và các metric intrusive phạt điều này."])

    R.h3("Các công trình liên quan khác")
    R.bullets(["**MetricGAN+** [7] huấn luyện bộ ước lượng mask BLSTM cùng một discriminator học PESQ, đạt PESQ 3.15. "
               "Metric discriminator và sigmoid học được trong CMGAN và MP-SENet đều bắt nguồn từ đây.",
               "**DeepFilterNet** [8], cùng các bản v2 và v3, tăng cường full-band 48 kHz theo thời gian thực bằng hệ số "
               "khuếch đại theo dải ERB kết hợp deep filtering. Độ phức tạp rất thấp.",
               "**SEMamba** [9] thay các Conformer của MP-SENet bằng khối Mamba, có chi phí tăng tuyến tính theo độ dài "
               "câu. PESQ 3.55, lên 3.69 khi thêm perceptual contrast stretching (PCS). Cải tiến thứ hai ở Chương 7 dựa "
               "trên PCS."])

    R.h2("3.4  Bài báo được chọn: MP-SENet")
    R.p("Phần còn lại của chương tập trung vào MP-SENet [2] (Interspeech 2023), bài báo mà nhóm cài đặt lại, chạy demo "
        "và làm ablation ở các chương sau. Mục này tóm tắt ý tưởng và kết quả của bài báo; Chương 5 đi sâu vào từng "
        "thành phần.")
    R.p("Pha trông như ngẫu nhiên và chỉ được biểu diễn trong khoảng (−π, π]: vượt quá π thì quay về −π, giống kim đồng hồ qua số 12 lại về số 1 (hiện tượng wrapping). Vì vậy các mô hình trước MP-SENet [2] hoặc giữ nguyên "
        "pha nhiễu, hoặc sửa pha gián tiếp qua phổ phức. Khi nhiễu mạnh, biên độ đã sạch mà pha còn sai thì tiếng nói "
        "vẫn rè.")
    R.p("MP-SENet giữ encoder và TS-Conformer giống CMGAN, đổi đầu vào thành hai kênh (biên độ nén và pha), và thay hai "
        f"decoder bằng hai nhánh song song (Hình {R.fig_no + 1}). Nhánh biên độ cho mask qua sigmoid học được với "
        "β = 2, nên mask vừa giảm vừa khuếch đại được năng lượng. Nhánh pha dự đoán cặp (r, i) cho mỗi ô rồi lấy góc "
        "bằng atan2, nên pha đầu ra luôn hợp lệ. Để học pha, bài báo dùng loss anti-wrapping trên pha tức thời, group "
        "delay và tần số góc tức thời, đo sai số theo cung ngắn nhất trên vòng tròn. Các loss còn lại gồm biên độ, phổ "
        "phức, dạng sóng và metric discriminator.")
    R.figure("paper_mpsenet.png", "Kiến trúc và cách huấn luyện MP-SENet; phần mờ chỉ dùng khi huấn luyện. Trích Fig. 1 "
             "trong [2].", width_cm=15)
    R.p("MP-SENet đạt PESQ 3.50, CSIG 4.73, CBAK 3.95, COVL 4.22, STOI 0.96 trên VoiceBank-DEMAND với khoảng 2.05 M "
        "tham số. So với CMGAN, mô hình chỉ lớn hơn khoảng 0.2 M tham số nhưng cao hơn ở mọi metric chất lượng. Bản mở "
        "rộng [13] thêm loss nhất quán STFT và backbone TF-Transformer, đạt PESQ 3.60 trên VoiceBank-DEMAND và 3.62 trên "
        "DNS Challenge, và áp dụng cho cả khử vang lẫn tăng băng thông.")
    pros_cons(["PESQ cao nhất trong các mô hình cùng cỡ lúc công bố.", "Ước lượng pha trực tiếp và ổn định.",
               "Có mã nguồn và checkpoint chính thức."],
              ["Nhiều loss với trọng số chọn tay, không rõ loss nào quan trọng (Chương 6 kiểm tra điều này).",
               "Không causal; chỉ huấn luyện trên các loại nhiễu của VoiceBank-DEMAND.",
               "Metric GAN có thể overfit theo PESQ."])

    R.h2("3.5  So sánh MP-SENet với các phương pháp khác")
    R.p(f"Trên VoiceBank-DEMAND (Hình {R.fig_no + 1}, Bảng {R.tab_no + 1}), các mô hình discriminative dẫn đầu PESQ. Các "
        "mô hình diffusion chấp nhận PESQ thấp hơn để đổi lấy độ bền khi dữ liệu lệch miền.")
    R.figure("fig_reported_pesq.png", "PESQ do các tác giả công bố trên tập test VoiceBank-DEMAND.", width_cm=14)
    R.table([["Mô hình", "Nơi công bố", "Nhóm", "PESQ", "CSIG", "CBAK", "COVL", "Tham số"],
             ["Đầu vào nhiễu", "–", "–", "1.97", "3.35", "2.44", "2.63", "–"],
             ["MetricGAN+", "Interspeech'21", "Dự đoán", "3.15", "4.14", "3.16", "3.64", "–"],
             ["SGMSE+", "TASLP'23", "Diffusion", "2.93", "–", "–", "–", "~65 M"],
             ["DOSE (checkpoint)", "NeurIPS'23", "Diffusion", "2.54", "3.84", "3.24", "3.18", "–"],
             ["CMGAN", "TASLP'24", "Dự đoán", "3.41", "4.63", "3.94", "4.12", "1.83 M"],
             ["MP-SENet", "Interspeech'23", "Dự đoán", "3.50", "4.73", "3.95", "4.22", "2.05 M"],
             ["SEMamba (+PCS)", "SLT'24", "Dự đoán", "3.55 (3.69)", "–", "–", "–", "~2 M"]],
            [3.1, 2.6, 2.2, 2.0, 1.4, 1.4, 1.4, 1.6], highlight=(6,),
            caption="Kết quả công bố trên VoiceBank-DEMAND (\"–\" = không báo cáo trong thiết lập tương đương)",
            center_from=3)
    R.p(f"PESQ không phản ánh chi phí. Với ngân sách tính toán của một đồ án, số lần chạy mạng và kích thước mô hình quan "
        f"trọng không kém (Bảng {R.tab_no + 1}).")
    R.table([["Mô hình", "Xử lý pha", "Lần chạy mạng / câu", "Kích thước", "Điểm mạnh chính", "Điểm yếu chính"],
             ["CMGAN", "gián tiếp (phần dư phức)", "1", "1.83 M", "nhỏ, PESQ cao", "pha còn phụ thuộc pha nhiễu"],
             ["MP-SENet", "tường minh (atan2)", "1", "2.05 M", "PESQ cao nhất cùng cỡ, có checkpoint",
              "không causal, nhiều loss chọn tay"],
             ["SGMSE+", "ngầm trong phổ phức", "~60", "~65 M", "tổng quát hóa, tự nhiên", "chậm, có thể ảo giác"],
             ["StoRM", "ngầm trong phổ phức", "1 + vài bước", "2 mạng", "ít ảo giác, ít bước hơn SGMSE+",
              "phải huấn luyện hai mạng"],
             ["DOSE", "miền dạng sóng", "2", "tùy backbone", "rất ít bước", "PESQ thấp"],
             ["GenSE", "không trực tiếp (token)", "giải mã tự hồi quy", "lớn", "bền với nhiều loại méo",
              "có thể đổi từ, đổi giọng"]],
            [2.0, 2.9, 2.3, 1.9, 3.7, 3.6], highlight=(2,), caption="So sánh định tính các phương pháp", size=9,
            center_cols=(2, 3))

    R.h2("3.6  Vì sao chọn MP-SENet")
    R.p("Nhóm chọn MP-SENet làm mô hình chính của đồ án. Trong các mô hình có mã nguồn công khai ở cùng cỡ, MP-SENet có "
        "PESQ cao nhất (3.50) và hơn CMGAN ở mọi metric chất lượng.")
    R.p("Chi phí là lý do thứ hai. Mô hình có 2.05 M tham số và chạy một lần cho mỗi câu, nên một GPU đủ để huấn luyện "
        "nhiều lần chạy ablation. SGMSE+ cần khoảng 60 lần chạy một mạng 65 M tham số cho mỗi câu, còn GenSE là language "
        "model lớn; cả hai vượt xa ngân sách của đồ án.")
    R.p("Tác giả công bố cả mã nguồn lẫn checkpoint, nên bản cài đặt lại của nhóm so được trực tiếp với mô hình gốc bằng "
        "cùng bộ metric. MP-SENet cũng gom phần lớn ý tưởng đang được dùng (TF-Conformer, pha tường minh, metric GAN, "
        "loss đa miền) và là nền của SEMamba. Biết thành phần nào của MP-SENet thực sự có tác dụng thì kết luận dùng "
        "được cho cả các mô hình đi sau.")

    R.h2("3.7  MP-SENet xử lý và chạy như thế nào")
    R.p("Khi suy luận, một file ghi âm đi qua năm bước (chi tiết từng khối ở Chương 5):")
    R.bullets(["**Bước 1.** Đọc file, resample về 16 kHz, chuẩn hóa âm lượng về RMS đơn vị và lưu lại hệ số.",
               "**Bước 2.** STFT với cửa sổ 25 ms, bước 6.25 ms (FFT 400 điểm), được 201 bin tần số; tách biên độ và "
               "pha, nén biên độ bằng lũy thừa 0.3.",
               "**Bước 3.** Xếp biên độ nén và pha thành tensor 2 kênh, đưa qua dense encoder (giảm 201 xuống 100 bin) "
               "và bốn khối TS-Conformer.",
               "**Bước 4.** Decoder biên độ cho mask trong khoảng (0, 2) để nhân với biên độ nén; decoder pha cho pha "
               "qua atan2.",
               "**Bước 5.** Giải nén biên độ, ghép với pha thành phổ phức, iSTFT ra dạng sóng, chia lại hệ số âm lượng "
               "rồi ghi file."])
    R.p("Lúc huấn luyện, mỗi bước lấy một batch đoạn 2 giây và chạy generator. PESQ thật được tính trên CPU cho từng câu "
        "để cập nhật metric discriminator, sau đó generator được cập nhật bằng tổng có trọng số của các loss: biên độ, "
        "pha anti-wrapping, phổ phức, dạng sóng, nhất quán STFT và metric. Checkpoint được chọn theo PESQ trên hai người "
        "nói validation tách riêng; tập test 824 câu chỉ dùng một lần ở cuối.")
    R.p("Các lệnh làm sạch một file, chấm điểm toàn bộ tập test và mở notebook nghe so sánh nằm ở Chương 4. Kết quả gồm "
        "file wav đã làm sạch, metric của từng câu (`per_file.csv`), giá trị trung bình (`summary.json`: PESQ, CSIG, "
        "CBAK, COVL, SSNR, STOI, ESTOI, SI-SDR) và spectrogram trước/sau trong notebook. Mỗi lần chạy chỉ huấn luyện 5 "
        "epoch nên điểm tuyệt đối thấp hơn 3.50 của bài báo. So sánh giữa các lần chạy vẫn công bằng vì cùng ngân sách "
        "(Chương 6).")

    R.h2("3.8  Vì sao dùng MP-SENet cho demo")
    R.p("MP-SENet chạy một lần cho mỗi câu nên làm sạch được một file ghi âm ngay lúc trình bày, kể cả trên CPU. Với "
        "diffusion, mỗi câu cần hàng chục lần chạy mạng và người xem phải chờ.")
    R.p("Checkpoint của tác giả cho phép đặt ba thứ cạnh nhau: bản ghi nhiễu, đầu ra mô hình của nhóm và đầu ra mô hình "
        "gốc, tất cả chấm bằng cùng bộ metric. Các thành phần của mô hình cũng tách bạch (decoder pha, metric "
        "discriminator, backbone), nên demo cho nghe được hậu quả khi bỏ từng phần, ví dụ tiếng rè khi thay decoder pha "
        "bằng pha nhiễu (a03).")

    R.h2("3.9  Tăng cường tiếng nói cho tiếng Việt")
    R.p("Tiếng nói tiếng Việt ngoài đời thực hiếm khi sạch, và các hệ thống hiện có kém đi rõ rệt khi gặp điều kiện thực "
        "tế. Bản PhoWhisper-small [14], thuộc họ mô hình ASR tiếng Việt tốt nhất lúc công bố, có WER 6.33% trên VIVOS "
        "(tiếng đọc, thu trong phòng yên tĩnh) nhưng 32.96% trên VLSP 2020 Task-2 (tiếng nói tự nhiên). Cuộc gọi di động "
        "còn khó hơn: tín hiệu băng hẹp 8 kHz, chịu méo do codec, mất gói, nhiễu nền và tiếng vang [17]. Đó là những "
        "đầu vào mà một mô hình tăng cường tiếng nói cho tiếng Việt phải xử lý.")
    R.p("Các nghiên cứu trong nước hiện xử lý nhiễu theo hai cách, cả hai đều nằm bên trong một bài toán khác. Cách thứ "
        "nhất là làm cho mô hình chịu được nhiễu. Nguyễn Thu Phương và cộng sự [15] trộn 200 giờ tiếng sạch với 2000 giờ "
        "nhiễu thực tế của Việt Nam (tiếng người nói chồng, nhạc, giao thông, thiết bị văn phòng) ở sáu mức SNR từ 0 đến "
        "15 dB để huấn luyện mô hình âm học cho ASR. VLSP 2021 tổ chức bài toán xác minh người nói trong môi trường nhiễu "
        "với 50 giờ dữ liệu từ hơn 1,300 người nói [16]. Cách thứ hai là làm sạch dữ liệu trước khi dùng: hệ thống TTS "
        "Smartcall tại VLSP 2020 và 2021 tiền xử lý dữ liệu nhiễu thu từ Internet rồi mới huấn luyện [20]. Ở cả hai "
        "cách, chất lượng của chính tiếng nói sau xử lý không được đo; thước đo là WER, độ chính xác xác minh hay chất "
        "lượng giọng tổng hợp.")
    R.p("Việc đo chất lượng tiếng nói tiếng Việt đã có bước đầu. Bài toán đánh giá chất lượng tiếng nói (SQA) của VLSP "
        "2025 [17] dùng 9,431 mẫu tiếng Việt ba miền được truyền qua mạng di động thật từ 2G đến 5G, chấm nhãn bằng "
        "POLQA, một chuẩn cùng họ với PESQ. Đội đứng đầu dùng HuBERT để dự đoán điểm mà không cần tín hiệu tham chiếu. "
        "Những mô hình dự đoán như vậy có thể dùng để kiểm tra một mô hình tăng cường tiếng nói có làm tăng chất lượng "
        "cảm nhận trên tiếng Việt hay không, kể cả khi không có bản sạch để so.")
    R.p("Chưa có bộ cặp nhiễu/sạch tiếng Việt nào được dùng rộng rãi như VoiceBank-DEMAND, và tăng cường tiếng nói cũng "
        "chưa xuất hiện như một shared task riêng trong các kỳ VLSP nêu trên. Các mô hình tăng cường tiếng nói dùng cho "
        "tiếng Việt vì thế đang được huấn luyện và đánh giá trên tiếng Anh. **Thanh điệu** là khác biệt lớn nhất. Tiếng "
        "Việt có sáu thanh, phân biệt nhau bằng đường cao độ, nên một mô hình làm méo cao độ hoặc pha có thể làm đổi "
        "nghĩa từ (ma, má, mà, mả, mã, mạ). Ước lượng pha tường minh như MP-SENet vì vậy càng đáng giá với tiếng Việt, "
        "và kết quả cần được đánh giá bằng cả WER của ASR tiếng Việt chứ không chỉ PESQ.")
    R.p(f"Dựng một benchmark tiếng Việt không đòi hỏi thu âm mới (Bảng {R.tab_no + 1}). VIVOS [18] thu trong phòng yên "
        "tĩnh nên dùng được làm tiếng sạch. Bud500 [19] rộng hơn về giọng vùng miền nhưng lấy từ nguồn công khai như "
        "podcast và sách nói, cần lọc trước khi dùng làm tiếng sạch. Nhiễu thực tế có thể thu theo cách của [15] hoặc "
        "lấy từ DEMAND, MUSAN, rồi trộn ở các mức SNR như VoiceBank-DEMAND. Đây là hướng phát triển số 5 ở Mục 3.10.")
    R.table([["Tài nguyên", "Vai trò với tăng cường tiếng nói", "Quy mô", "Ghi chú"],
             ["VIVOS [18]", "nguồn tiếng sạch", "15 giờ", "tiếng đọc, thu trong phòng yên tĩnh"],
             ["Bud500 [19]", "nguồn tiếng sạch (cần lọc)", "~500 giờ", "giọng ba miền, lấy từ podcast, sách nói"],
             ["Nhiễu thực tế [15]", "nguồn nhiễu", "2000 giờ", "tiếng người, nhạc, giao thông, văn phòng"],
             ["VLSP 2021 SV [16]", "kiểm tra tác vụ sau tăng cường", "50 giờ, >1,300 người nói",
              "xác minh người nói trong môi trường nhiễu"],
             ["VLSP 2025 SQA [17]", "đánh giá chất lượng cảm nhận", "9,431 mẫu, 8 kHz", "mạng di động 2G–5G, nhãn POLQA"],
             ["PhoWhisper [14]", "đo WER sau tăng cường", "tinh chỉnh trên 844 giờ", "mô hình ASR tiếng Việt mã nguồn mở"]],
            [3.2, 4.4, 3.4, 5.4], caption="Tài nguyên tiếng Việt cho tăng cường tiếng nói", size=9.5, center_cols=(2,))

    R.h2("3.10  Hướng phát triển")
    R.p(f"Ba hướng đầu trong Bảng {R.tab_no + 1} đã có phần cài đặt trong repository; hai hướng sau là việc tiếp theo.")
    R.table([["Hướng phát triển", "Làm gì", "Phương pháp và cách đánh giá"],
             ["1. Tìm thành phần nào quan trọng", "Bỏ hoặc thay từng thành phần: metric GAN, loss pha, decoder pha, "
              "backbone, nén biên độ, độ sâu.", "Ablation một yếu tố mỗi lần (a01–a10), cùng seed và ngân sách; so "
              "ΔPESQ, SI-SDR, STOI; kiểm định cặp trên điểm từng câu (Chương 6)."],
             ["2. Cải tiến khâu huấn luyện", "Thêm loss STFT đa phân giải (P1); làm sắc mục tiêu bằng PCS (P2); kết hợp "
              "hai cách (P3).", "Kiến trúc không đổi nên chi phí suy luận giữ nguyên; so với baseline a00 trên cùng tập "
              "test (Chương 7)."],
             ["3. Backbone nhẹ và nhanh hơn", "Thay TS-Conformer bằng khối Mamba như SEMamba; giảm số khối từ 4 xuống 2 "
              "(a09).", "Đo PESQ cùng số tham số và real-time factor; chi phí Mamba tăng tuyến tính theo độ dài câu."],
             ["4. Chạy thời gian thực", "Chuyển mô hình sang causal để dùng trong cuộc gọi, máy trợ thính.",
              "Tích chập causal, attention theo khối với độ nhìn trước giới hạn, STFT theo luồng; đo độ trễ và mức giảm "
              "PESQ so với bản không causal."],
             ["5. Dữ liệu mới, tiếng Việt", "Huấn luyện và đánh giá ngoài VoiceBank-DEMAND; xây tập nhiễu/sạch tiếng "
              "Việt.", "Trộn tiếng Việt sạch (ví dụ VIVOS) với nhiễu DEMAND/MUSAN ở SNR 0–15 dB, fine-tune từ "
              "checkpoint; huấn luyện thêm trên DNS-Challenge và test chéo kho; đo cả WER của ASR tiếng Việt sau tăng "
              "cường."]],
            [3.6, 5.6, 7.2], caption="Các hướng phát triển từ MP-SENet", size=9.5, center_from=9)
    R.p("Ngoài ra có thể ghép với hướng sinh theo kiểu StoRM: dùng MP-SENet đã huấn luyện làm mạng dự đoán, rồi huấn "
        "luyện một mô hình diffusion nhỏ chạy vài bước để tái sinh chi tiết. Tốc độ và PESQ của MP-SENet được giữ, và "
        "hiện tượng tiếng nghe đục, mất chi tiết do mô hình chọn đáp án trung bình có thể giảm.")

    # ------------------------------------------------------------ 4 demo
    R.h1("4  Demo")
    R.p("Demo gồm ba phần. Mọi đầu ra đều được chấm bằng cùng một đoạn mã metric nên phép so sánh là công bằng.")
    R.bullets(["**Mô hình của chúng tôi:** `python -m se.enhance` làm sạch một file wav hoặc cả thư mục bằng một "
               "checkpoint đã huấn luyện (ví dụ baseline a00); `python -m se.evaluate` chấm điểm toàn bộ tập test.",
               "**So sánh bằng tai nghe:** `notebooks/demo.ipynb` tăng cường một vài câu test bằng baseline và các "
               "checkpoint ablation, phát lại âm thanh, hiển thị spectrogram và metric cho từng câu. Thiếu ước lượng "
               "pha nghe ra rõ hơn là nhìn vào PESQ.",
               "**Mô hình chính thức (tham chiếu):** `scripts/demo_official_mpsenet.sh` tải mã nguồn và checkpoint "
               "VoiceBank-DEMAND của tác giả, tăng cường 824 file test và chấm bằng metric của nhóm để làm mốc tham "
               "chiếu."])
    R.code(["python -m se.enhance  --ckpt runs/a00_baseline/checkpoints/best.pt --input noisy.wav --output out/",
            "python -m se.evaluate --ckpt runs/a00_baseline/checkpoints/best.pt --save_wavs",
            "jupyter notebook notebooks/demo.ipynb",
            "bash scripts/demo_official_mpsenet.sh data/voicebank_demand_16k"])

    # ------------------------------------------------------------ 5 method
    R.h1("5  Phân tích chuyên sâu MP-SENet")
    R.p("Chương này đi qua từng phần của MP-SENet theo đúng thứ tự dữ liệu chảy qua mô hình: đầu vào, encoder, các khối "
        "TS-Conformer, hai decoder, rồi đến sáu hàm loss dùng để huấn luyện. Mỗi phần đi kèm một hình minh họa. Các hình "
        "minh họa dùng tín hiệu tổng hợp để giải thích cơ chế, không phải đầu ra thật của mô hình.")
    R.h2("5.1  Tổng quan kiến trúc")
    R.p(f"Hình {R.fig_no + 1} cho thấy toàn bộ mô hình. Ý tưởng chính rất gọn: một encoder dùng chung đọc phổ nhiễu, sau "
        "đó tách làm hai nhánh song song, một nhánh lo biên độ và một nhánh lo pha. Các hệ thống cũ chỉ làm sạch biên độ "
        "rồi dùng lại pha của tín hiệu nhiễu; MP-SENet ước lượng pha riêng. Bản cài đặt lại của chúng tôi có "
        "**2,047,000 tham số**, khớp với con số 2.05 M trong bài báo.")
    R.figure("fig_architecture.png", "MP-SENet. Một encoder dùng chung và bốn khối TS-Conformer cấp dữ liệu cho hai "
             "decoder song song: một cho biên độ, một cho pha. iSTFT ghép chúng thành dạng sóng đã làm sạch.")

    R.h2("5.2  Đầu vào: biên độ nén và pha")
    R.p(f"Tín hiệu nhiễu được biến đổi STFT (FFT 400 điểm, hop 100, tức khung 25 ms dịch 6.25 ms). Mỗi ô "
        f"thời gian–tần số khi đó có hai con số: biên độ và pha. MP-SENet xếp chúng thành hai kênh của một ảnh "
        f"201 × T (Hình {R.fig_no + 1}).")
    R.figure(SFIG / "fig_input.png", "Từ dạng sóng nhiễu đến hai kênh đầu vào: biên độ nén |Y|^0.3 và pha ∠Y.")
    R.bullets(["**Vì sao nén biên độ?** Phổ tiếng nói trải trên một dải âm lượng rất rộng: nguyên âm to hơn phụ âm "
               "hàng trăm lần. Nâng biên độ lên mũ 0.3 kéo các vùng nhỏ lên gần các vùng lớn, nên những âm như /s/, /f/ "
               "hay hơi thở không bị mạng và loss bỏ qua.",
               "**Vì sao pha khó?** Nhìn kênh pha trong hình: gần như toàn là nhiễu, không có cấu trúc rõ như kênh biên "
               "độ. Đây là lý do các phương pháp cũ bỏ qua pha, và cũng là chỗ MP-SENet muốn cải thiện."])

    R.h2("5.3  Dense encoder")
    R.p("Encoder bắt đầu bằng một lớp tích chập 1×1 đưa 2 kênh lên 64 kênh, sau đó là một DenseBlock 4 lớp và cuối cùng "
        "là một lớp tích chập có bước 2 theo trục tần số.")
    R.figure(SFIG / "fig_dilation.png", "Vùng nhìn của DenseBlock theo thời gian. Với kernel 3 và dilation 1, 2, 4, 8, "
             "một điểm ở lớp trên cùng nhìn được 31 khung đầu vào, khoảng 0.2 giây.", width_cm=12)
    R.bullets(["**Kết nối dense:** mỗi lớp nhận đặc trưng của tất cả các lớp trước nó, nên thông tin chi tiết ở các lớp "
               "đầu không bị mất đi.",
               "**Dilation tăng dần:** lớp sau nhìn xa gấp đôi lớp trước. Chỉ với 4 lớp nhỏ, mô hình đã nhìn được khoảng "
               "0.2 giây, đủ dài để thấy một âm tiết, mà số tham số không tăng.",
               "**Thu nhỏ tần số:** lớp tích chập bước 2 giảm 201 bin xuống 100 bin, giúp các khối Conformer phía sau "
               "nhẹ đi khoảng một nửa."])

    R.h2("5.4  Khối TS-Conformer")
    R.p(f"Phần lõi của mô hình là bốn khối *two-stage* Conformer nối tiếp. Mỗi khối gồm hai Conformer: một đọc "
        f"spectrogram theo chiều thời gian, một đọc theo chiều tần số (Hình {R.fig_no + 1}).")
    R.figure(SFIG / "fig_tf_grid.png", "Hai cách đọc cùng một feature map. Trái: mỗi bin tần số là một chuỗi theo thời "
             "gian. Phải: mỗi khung là một chuỗi theo tần số.")
    R.bullets(["**Theo thời gian:** mô hình theo dõi một tần số thay đổi thế nào qua các khung, ví dụ một họa âm đi "
               "lên theo ngữ điệu, hay chỗ một âm bắt đầu và kết thúc.",
               "**Theo tần số:** trong cùng một khung, mô hình nhìn thấy các họa âm của cùng một giọng nói, vốn "
               "cách đều nhau, nên phân biệt được họa âm của tiếng nói với nhiễu.",
               "**Bên trong mỗi Conformer:** nửa feed-forward → multi-head self-attention (4 head, nắm quan hệ xa) → "
               "tích chập depthwise kernel 31 (nắm chi tiết cục bộ) → nửa feed-forward → LayerNorm, đều có kết nối "
               "residual. Lặp bốn khối như vậy giúp thông tin hai chiều được trộn kỹ dần."])
    R.figure("fig_tfblock.png", "Một khối TS-Conformer: Conformer thời gian rồi Conformer tần số, kích thước feature "
             "map được giữ nguyên.", width_cm=15)

    R.h2("5.5  Hai decoder song song")
    R.p(f"Sau các khối TS-Conformer, biểu diễn chung được đưa vào hai decoder. Cả hai đều có một DenseBlock và một "
        f"lớp tích chập chuyển vị đưa 100 bin trở lại 201 bin, nhưng đầu ra thì khác nhau (Hình {R.fig_no + 1}).")
    R.figure(SFIG / "fig_mask_demo.png", "Decoder biên độ học một mặt nạ: biên độ nhiễu nhân với mask cho ra biên độ đã "
             "làm sạch. Màu đỏ là chỗ bị giảm (nhiễu), màu xanh là chỗ được giữ hoặc tăng.")
    R.bullets(["**Decoder biên độ** không vẽ lại phổ từ đầu mà học một *mặt nạ* (mask) cho từng ô, rồi nhân với biên độ "
               "nhiễu. Mask đi qua một sigmoid có hệ số β = 2 và độ dốc học được riêng cho từng tần số, nên giá trị nằm "
               "trong khoảng 0 đến 2. Nhờ vậy mô hình không chỉ giảm được nhiễu mà còn tăng được những phần tiếng nói "
               "bị nhiễu lấp mất (mask > 1), như đường cong ở hình cuối của mục này.",
               "**Decoder pha** dự đoán hai số (r, i) cho mỗi ô, coi như một điểm trên mặt phẳng, rồi lấy góc của điểm "
               "đó bằng atan2 (Hình bên dưới). Cách này khéo ở chỗ: nếu hồi quy thẳng giá trị góc, mạng sẽ gặp bước "
               "nhảy đột ngột ở ±π; còn lấy góc của một điểm thì kết quả luôn là một pha hợp lệ, không có bước nhảy."])
    R.figure(SFIG / "fig_phase_circle.png", "Decoder pha dự đoán điểm (r, i); pha là góc của điểm đó.", width_cm=7)
    R.figure("fig_compression_mask.png", "Trái: nén biên độ với các hệ số c khác nhau. Phải: sigmoid thường chỉ giảm "
             "được năng lượng (tối đa 1), còn sigmoid học được với β = 2 cho phép khuếch đại.")
    R.p("Cuối cùng, biên độ được giải nén (mũ 1/0.3), ghép với pha thành phổ phức Ŝ, rồi đi qua iSTFT để ra dạng sóng ŝ.")

    R.h2("5.6  Các hàm loss")
    R.p(f"MP-SENet được huấn luyện bằng tổng có trọng số của sáu loss (Hình {R.fig_no + 1}). Mỗi loss nhìn kết quả từ một "
        "góc khác nhau: magnitude gánh phần lớn việc học, các loss còn lại bù vào những gì magnitude không thấy được.")
    R.figure("fig_losses.png", "Sáu hàm loss và trọng số của chúng trong loss tổng.", width_cm=13.5)
    R.p("Trong các công thức dưới đây, S và s là phổ và dạng sóng sạch, Ŝ và ŝ là đầu ra của mô hình, c = 0.3 là hệ số "
        "nén.")

    R.h3("Loss 1 · Magnitude (trọng số 0.9)")
    R.p("**L_mag = MSE(|S|^c, |Ŝ|^c).** Lấy hiệu bình phương giữa biên độ nén của bản sạch và của mô hình ở từng ô rồi "
        "lấy trung bình. Đây là loss quan trọng nhất: biên độ sai thì nghe sẽ còn nhiễu, hoặc ngược lại bị mất tiếng. "
        "Vì làm trên biên độ đã nén, các vùng năng lượng nhỏ cũng được tính đến chứ không bị các vùng to lấn át.")
    R.figure(SFIG / "fig_loss_mag.png", "Loss magnitude: so biên độ sạch với biên độ của mô hình; bản đồ bên phải là sai "
             "số bình phương ở từng ô, MSE là trung bình của bản đồ này.")

    R.h3("Loss 2 · Complex (trọng số 0.1)")
    R.p("**L_com = 2 · MSE(S_c, Ŝ_c)**, trong đó S_c là phần thực và phần ảo đã nén. Mỗi ô của spectrogram là một số phức, "
        "tức một điểm trên mặt phẳng. Loss này đo khoảng cách giữa hai điểm S và Ŝ, nên nó phạt cả sai biên độ lẫn sai "
        "pha. Điểm đáng chú ý là ở hình bên phải: biên độ đã đúng mà pha sai thì vẫn bị phạt. Nó hỗ trợ loss pha bằng một "
        "cách nhìn đơn giản hơn.")
    R.figure(SFIG / "fig_loss_complex.png", "Loss complex đo khoảng cách giữa hai điểm trên mặt phẳng phức.", width_cm=13)

    R.h3("Loss 3 · Time (trọng số 0.2)")
    R.p("**L_time = L1(s, ŝ).** Sau khi ghép các khung lại bằng iSTFT, ta so trực tiếp hai dạng sóng. Loss này bắt được "
        "những lỗi chỉ lộ ra khi ghép khung, chẳng hạn tiếng lách cách ở chỗ nối giữa hai khung, mà các loss trên phổ "
        "không thấy.")
    R.figure(SFIG / "fig_loss_time.png", "Loss time: phần tô màu giữa hai dạng sóng là phần bị phạt.", width_cm=13)

    R.h3("Loss 4 · Consistency (trọng số 0.1)")
    R.p("**L_cons = 2 · MSE(Ŝ, Ŝ'), với Ŝ' = STFT(iSTFT(Ŝ)).** Điều này nghe hơi lạ: không phải spectrogram nào cũng là "
        "STFT của một dạng sóng thật, vì các khung STFT chồng lên nhau nên phải ăn khớp với nhau. Nếu đem Ŝ đi iSTFT rồi "
        "STFT lại mà ra một phổ khác, nghĩa là Ŝ \"không nhất quán\": thứ ta thật sự nghe được là Ŝ', không phải Ŝ. "
        "Loss này ép mô hình chỉ dự đoán những phổ nhất quán.")
    R.figure(SFIG / "fig_loss_consistency.png", "Loss consistency: Ŝ đi qua iSTFT rồi STFT thành Ŝ'; bản đồ bên phải là "
             "phần không nhất quán bị phạt.")

    R.h3("Loss 5 · Pha anti-wrapping (trọng số 0.3)")
    R.p("Pha chỉ xác định theo bội số của 2π: lệch đúng 2π thực ra là không lệch gì. Nếu dùng loss thông thường, mô hình "
        "sẽ bị phạt rất nặng cho những sai số không có thật này. MP-SENet dùng hàm anti-wrapping "
        "**f_AW(x) = |x − 2π · round(x / 2π)|**, bỏ đi các bội số 2π trước khi so sánh, và áp dụng ở ba mức (Hình "
        f"{R.fig_no + 1}): pha tức thời ở từng ô (IP), sai phân giữa hai tần số kề nhau (group delay, GD) và sai phân "
        "giữa hai khung kề nhau (instantaneous angular frequency, IAF).")
    R.figure(SFIG / "fig_phase_diff.png", "Ba mức so sánh pha: từng ô (IP), theo tần số (GD) và theo thời gian (IAF).",
             width_cm=10)
    R.figure("fig_phase_wrapping.png", "Vì sao pha cần một loss đặc biệt. Trái: loss thông thường (xám) phạt nặng sai số "
             "2π, hàm anti-wrapping (đỏ) coi nó bằng không. Phải: pha đo được luôn bị đưa về khoảng (−π, π].")

    R.h3("Loss 6 · Metric GAN (trọng số 0.05)")
    R.p("PESQ là thước đo ta quan tâm nhất, nhưng nó không lấy đạo hàm được nên không dùng trực tiếp làm loss. Cách giải "
        f"quyết là dạy thêm một mạng nhỏ, discriminator D, bắt chước điểm PESQ (Hình {R.fig_no + 1}). D nhận biên độ sạch "
        "và biên độ của mô hình, rồi dự đoán điểm PESQ đã chuẩn hóa Q = (PESQ − 1) / 3.5 ∈ [0, 1]. D được huấn luyện với "
        "**L_D = (D(S, S) − 1)² + (D(S, Ŝ) − Q)²**, còn generator được huấn luyện để **D(S, Ŝ) → 1**, tức được chấm điểm cao "
        "nhất. PESQ thật được tính trên CPU ở mỗi bước, nên đây cũng là phần làm chậm huấn luyện nhất (Mục 6.5).")
    R.figure(SFIG / "fig_metricgan.png", "Metric GAN: discriminator học dự đoán PESQ, generator học để được chấm cao.")

    R.h2("5.7  Thiết lập huấn luyện")
    R.table([["Thiết lập", "Giá trị"],
             ["Tần số lấy mẫu / STFT", "16 kHz; FFT 400, hop 100, cửa sổ Hann 400 (25 ms / 6.25 ms)"],
             ["Đoạn huấn luyện", "cắt ngẫu nhiên 2 s, batch size 4"],
             ["Optimizer", "AdamW, learning rate 5·10⁻⁴, β = (0.8, 0.99); learning rate × 0.99 sau mỗi epoch"],
             ["Thời lượng huấn luyện", "5 epoch cho mọi lần chạy (giới hạn tài nguyên), một GPU NVIDIA P100; xem Mục 6.2"],
             ["Kích thước mô hình", "64 kênh, 4 khối TS-Conformer, 4 attention head, kernel tích chập 31"],
             ["Chọn mô hình", "PESQ tốt nhất trên tập người nói validation được tách riêng"],
             ["Chuẩn hóa đầu vào", "mỗi câu nhiễu được chuẩn hóa về RMS đơn vị; đầu ra được scale ngược lại"]],
            [4.6, 11.8], caption="Cấu hình huấn luyện (`configs/base.yaml`).", center_from=9)

    R.h2("5.8  So với CMGAN và SEMamba: mạnh và yếu ở đâu?")
    R.p("Hai mô hình gần MP-SENet nhất là CMGAN (tiền thân, cùng backbone Conformer và metric GAN) và SEMamba (xây dựng "
        "trực tiếp trên MP-SENet). Cả ba được đánh giá trên cùng benchmark VoiceBank-DEMAND và có cùng cỡ khoảng 2 M tham "
        "số, nên so sánh với nhau là hợp lý.")
    R.table([["Tiêu chí", "CMGAN", "MP-SENet", "SEMamba"],
             ["Ước lượng pha", "gián tiếp (qua nhánh phức)", "tường minh", "tường minh"],
             ["Backbone", "Conformer", "Conformer", "Mamba"],
             ["Khi câu dài", "chậm dần (attention bậc hai)", "chậm dần (attention bậc hai)", "vẫn nhanh (tuyến tính)"],
             ["Cài đặt", "PyTorch tiêu chuẩn", "PyTorch tiêu chuẩn", "cần kernel CUDA riêng"],
             ["Tham số", "1.83 M", "2.05 M", "khoảng 2 M"],
             ["PESQ công bố", "3.41", "3.50", "3.55 (3.69 với PCS)"]],
            [3.2, 4.4, 4.4, 4.4], highlight=(), caption="MP-SENet đặt cạnh hai mô hình gần nó nhất (số liệu công bố).",
            size=10, center_from=1)
    R.p("**Điểm mạnh của MP-SENet:**")
    R.bullets(["Học pha trực tiếp. Với cùng backbone và cùng metric GAN, chỉ riêng việc thêm decoder pha đã đưa PESQ từ "
               "3.41 (CMGAN) lên 3.50. Thí nghiệm a03 của chúng tôi cũng thấy điều tương tự: bỏ decoder pha làm mất "
               "0.095 PESQ.",
               "Chỉ cần PyTorch tiêu chuẩn, dễ cài đặt và chạy lại. Chúng tôi huấn luyện được trên GPU P100 đời cũ mà "
               "không cần kernel đặc biệt.",
               "Là nền tảng của SEMamba, nên những gì ablation cho thấy về MP-SENet (ví dụ vai trò của metric GAN và "
               "decoder pha) vẫn có ích cho các mô hình sau."])
    R.p("**Điểm yếu của MP-SENet:**")
    R.bullets(["Attention có chi phí bậc hai theo độ dài câu, nên câu càng dài càng chậm và tốn bộ nhớ. Đây đúng là chỗ "
               "SEMamba cải thiện bằng khối Mamba.",
               "PESQ thấp hơn SEMamba (3.50 so với 3.55, hay 3.69 khi SEMamba dùng PCS). PCS cũng là động lực cho đề xuất "
               "P2 của chúng tôi ở Chương 7.",
               "Huấn luyện tốn kém vì metric GAN phải tính PESQ thật trên CPU ở mỗi bước. Trong thí nghiệm của chúng tôi, "
               "bỏ GAN rút ngắn mỗi epoch khoảng 16%."])


    # ------------------------------------------------------------ 6 ablation
    R.h1("6  Nghiên cứu ablation")
    R.h2("6.1  Ý tưởng")
    R.p("**Nghiên cứu ablation** bỏ hoặc thay một thành phần mỗi lần và đo xem mô hình kém đi (hoặc tốt lên) bao nhiêu. "
        "Mức giảm càng lớn thì thành phần đó càng quan trọng. Mọi thí nghiệm dùng cùng dữ liệu, seed, số epoch và quy tắc "
        "chọn mô hình; chỉ một thiết lập thay đổi.")
    R.p("Do giới hạn GPU, chúng tôi chọn **bốn ablation kiểm tra các ý tưởng chính của MP-SENet**: metric GAN (tín hiệu "
        "huấn luyện), các loss pha và decoder pha (luận điểm cốt lõi của bài báo), và backbone Conformer (kiến trúc). Sáu "
        "ablation còn lại đã được cài đặt và liệt kê ở Mục 6.6 như hướng phát triển.")
    R.h2("6.2  Quy trình")
    R.p("Mỗi lần chạy huấn luyện **5 epoch**, ngắn hơn nhiều so với bài báo, nên điểm tuyệt đối thấp hơn PESQ 3.50 đã "
        "công bố. Vì mọi lần chạy có cùng ngân sách, seed và quy tắc chọn mô hình, *chênh lệch* giữa các lần chạy vẫn là "
        "một phép so sánh công bằng; các chênh lệch nhỏ cần được đọc thận trọng (Mục 6.5). Các lần chạy được "
        "thực hiện lần lượt trên một GPU NVIDIA P100 của cụm HPC, mất khoảng 47–61 phút mỗi epoch.")
    R.figure("fig_split.png", "Chia dữ liệu. Hai người nói trong tập huấn luyện được tách ra làm validation, nên tập "
             "test chỉ được dùng một lần, cho kết quả cuối cùng. (Mã gốc chọn mô hình trên tập test, làm kết quả bị "
             "thổi phồng nhẹ.)", width_cm=14)
    R.figure("fig_pipeline.png", "Quy trình thí nghiệm. Mỗi cấu hình kế thừa `base.yaml` và đổi một khóa; các lần chạy "
             "được gửi thành một SLURM job array; kết quả được tổng hợp thành bảng và hình.", width_cm=15.5)
    R.h2("6.3  Các thí nghiệm")
    R.table([["ID", "Thay đổi", "Câu hỏi cần trả lời"]] + [list(a) for a in ABLATIONS],
            [1.2, 6.6, 8.6], caption="Bốn ablation đã chạy. a00 là baseline đầy đủ.", size=10, center_from=9)
    R.h2("6.4  Kết quả")
    if rows:
        R.p("**Đọc các metric thế nào.** Trước khi xem bảng, cần hiểu mỗi con số nói gì. Tất cả đều càng cao càng tốt, "
            f"và Hình {R.fig_no + 1} đặt từng metric lên thang đo riêng của nó để thấy mô hình đã đi được bao xa so với "
            "tín hiệu nhiễu ban đầu.")
        R.bullets(["**PESQ (1 – 4.5):** chất lượng nghe được, được thiết kế để chấm gần giống người nghe thật. Đây là "
                   "con số chính mà mọi bài báo đều báo cáo.",
                   "**CSIG, CBAK, COVL (1 – 5):** ba điểm dự đoán ý kiến người nghe, lần lượt về độ méo của tiếng nói, "
                   "mức khó chịu của nhiễu nền còn lại, và ấn tượng chung khi nghe cả câu.",
                   "**STOI (0 – 1):** người nghe có hiểu được lời nói không. Với VoiceBank-DEMAND, ngay cả tín hiệu nhiễu "
                   "đã khá dễ hiểu (0.91), nên metric này ít thay đổi.",
                   "**SI-SDR (dB):** dạng sóng của mô hình giống bản sạch đến đâu, không phụ thuộc âm lượng. Khác với "
                   "PESQ, nó đo độ trung thực tín hiệu chứ không đo cảm nhận."])
        R.figure(SFIG / "fig_metric_scales.png", "Mỗi metric trên thang đo riêng: đầu vào nhiễu (xám, số liệu công bố) "
                 "và baseline của chúng tôi sau 5 epoch (xanh).", width_cm=12.5)
        base = next((r for r in rows if r["run"] == "a00_baseline"), None)
        trows = [["Lần chạy", "Mô tả", "PESQ", "ΔPESQ", "CSIG", "CBAK", "COVL", "STOI", "SI-SDR"]]
        hl = []
        if not any(r["run"] == "noisy" for r in rows):
            trows.append(["noisy", "Đầu vào nhiễu (số liệu công bố)", NOISY_LIT["pesq"], "–", NOISY_LIT["csig"],
                          NOISY_LIT["cbak"], NOISY_LIT["covl"], NOISY_LIT["stoi"], "–"])
        for r in rows:
            if r["run"].startswith("p"):
                continue
            dp = f"{float(r['pesq']) - float(base['pesq']):+.3f}" if base and r["run"] != "noisy" else "–"
            trows.append([r["run"].split("_")[0], vi_desc(r), fnum(r["pesq"], 3), dp, fnum(r["csig"]),
                          fnum(r["cbak"]), fnum(r["covl"]), fnum(r["stoi"], 3), fnum(r["si_sdr"])])
            if r["run"] == "a00_baseline":
                hl.append(len(trows) - 1)
        R.table(trows, [1.4, 4.8, 1.5, 1.5, 1.4, 1.4, 1.4, 1.5, 1.5], highlight=tuple(hl), size=9,
                caption="Kết quả ablation trên 824 câu test. ΔPESQ so với baseline đầy đủ (a00).")
        R.figure("fig_results.png", "PESQ của từng lần chạy trên tập test. Đường nét đứt là baseline đầy đủ (a00).")
        if (FIG / "fig_val_curves.png").exists() and results_csv.with_name("val_curves.csv").exists():
            vc_fig = R.figure("fig_val_curves.png", "PESQ trên tập validation (p226, p287) sau mỗi epoch. Mọi đường "
                              "vẫn đang đi lên ở epoch 5, nên các mô hình chưa hội tụ.")
        if base:
            ab = sorted([r for r in rows if r["run"].startswith("a") and r is not base], key=lambda r: float(r["pesq"]))
            R.p("**Các thành phần mà khi bỏ đi gây thiệt hại nhiều nhất (theo ΔPESQ):**")
            R.bullets([f"**{r['run'].split('_')[0]}** ({vi_desc(r)}): "
                       f"{float(r['pesq']) - float(base['pesq']):+.3f} PESQ, "
                       f"{float(r['si_sdr']) - float(base['si_sdr']):+.2f} dB SI-SDR" for r in ab])
    else:
        R.table([["Lần chạy", "Mô tả", "PESQ", "ΔPESQ", "CSIG", "CBAK", "COVL", "STOI", "SI-SDR"],
                 ["noisy", VI_DESC["noisy"], *["TBD"] * 7], ["a00", VI_DESC["a00"], *["TBD"] * 7]] +
                [[a[0], a[1], *["TBD"] * 7] for a in ABLATIONS],
                [1.4, 4.8, 1.5, 1.5, 1.4, 1.4, 1.4, 1.5, 1.5], highlight=(2,), size=9,
                caption="Kết quả ablation trên 824 câu test (sẽ được điền tự động).")
        R.callout("Đang chờ kết quả", "Các lần huấn luyện đang chạy trên cụm HPC. Sau khi chạy "
                  "`scripts/collect_results.py`, build lại báo cáo này sẽ điền bảng, thêm hình kết quả và liệt kê các "
                  "thành phần quan trọng nhất.")
    if rows:
        R.h2("6.5  Phân tích kết quả")
        R.p("**Tổng quan.** Sau chỉ 5 epoch, baseline đạt PESQ 3.172, STOI 0.949 và SI-SDR 19.1 dB: cao hơn đầu vào "
            "nhiễu (PESQ 1.97 theo công bố) hơn 1.2 điểm PESQ, dù còn thấp hơn 3.50 của bài báo vốn được huấn luyện "
            "lâu hơn nhiều. **Mọi ablation đều làm giảm chất lượng**, tức cả bốn thành phần được kiểm tra đều có đóng "
            "góp. Từ đó chúng tôi kết luận thứ tự mức độ quan trọng như sau (lưu ý: chỉ sau 5 epoch, xem phần Hạn "
            "chế):")
        R.bullets([
            "**Backbone Conformer (a04, −0.166 PESQ).** Thay Conformer bằng BiLSTM gây mức giảm lớn nhất, rõ nhất ở "
            "CSIG (−0.18) và COVL (−0.19), tức tiếng nói bị méo nhiều hơn. Đường validation của a04 thấp hơn hẳn ngay "
            "từ epoch đầu (1.97 so với 2.27) và vẫn kém nhất ở epoch 5: attention giúp mô hình học nhanh hơn và tốt "
            "hơn. Đổi lại, bản BiLSTM nhỏ hơn (1.75 M so với 2.05 M tham số) và suy luận nhanh gần gấp đôi "
            "(RTF 0.022 so với 0.040).",
            "**Metric GAN (a01, −0.123 PESQ).** Bỏ discriminator làm PESQ, CBAK và COVL giảm khoảng 0.1, và trái với "
            "giả thuyết ban đầu, SI-SDR cũng giảm 0.54 dB. Như vậy ở ngân sách này GAN không chỉ “học tủ” theo PESQ mà "
            "còn cải thiện độ trung thực dạng sóng. STOI gần như không đổi (0.948 so với 0.949). Bỏ GAN giúp mỗi epoch "
            "nhanh hơn khoảng 16% (51 so với 61 phút) vì không phải tính PESQ cho discriminator.",
            "**Decoder pha (a03, −0.095 PESQ).** Dùng lại pha nhiễu làm giảm PESQ và SI-SDR (−0.38 dB), xác nhận luận "
            "điểm chính của MP-SENet: ước lượng pha tường minh có ích. Cần lưu ý a03 ít hơn 0.38 M tham số vì bỏ hẳn "
            "decoder pha, nên một phần chênh lệch có thể đến từ dung lượng mô hình.",
            "**Loss pha anti-wrapping (a02, −0.036 PESQ).** Đây là thành phần ảnh hưởng ít nhất; CSIG và SI-SDR gần "
            "như bằng baseline. So với a03, có thể thấy *đường đi* pha tường minh trong kiến trúc quan trọng hơn bản "
            "thân các loss pha: khi không có loss pha, decoder pha vẫn được giám sát gián tiếp qua loss phức, loss "
            "thời gian và loss nhất quán STFT."])
        R.p("**Hạn chế.**")
        R.bullets([
            "Mỗi cấu hình chỉ chạy một seed và 5 epoch. Đường validation của mọi lần chạy vẫn đang tăng ở epoch 5 "
            + (f"(Hình {vc_fig})" if (FIG / "fig_val_curves.png").exists() else "")
            + ". Vì vậy thứ tự trên **chưa chắc chắn** và có thể thay đổi khi huấn luyện đủ lâu.",
            "Chênh lệch khoảng ±0.03 PESQ nằm trong dao động giữa các lần chạy trên benchmark này, nên vị trí của a02 "
            "(−0.036) là kém chắc chắn nhất; để khẳng định cần thêm 2–3 seed và kiểm định cặp (paired test) trên điểm "
            "từng câu (`per_file.csv`).",
            "Dòng đầu vào nhiễu trong Bảng kết quả lấy từ số liệu công bố của benchmark, không do chúng tôi đo lại.",
            "Hai cải tiến đề xuất (Chương 7) chưa được đánh giá."])
    else:
        R.h2("6.5  Kỳ vọng và cách đọc các con số")
    R.bullets(["**a03 (pha nhiễu)** được kỳ vọng gây một trong những mức giảm lớn nhất, vì pha tường minh là đóng góp "
               "chính của bài báo. Khác biệt thường *nghe* thấy rõ hơn (tiếng rè, giống robot) là thấy trong PESQ.",
               "**a01 (không GAN)** được kỳ vọng làm giảm PESQ nhưng có thể *tăng* SI-SDR: discriminator tối ưu chất "
               "lượng cảm nhận chứ không phải độ chính xác dạng sóng. So sánh cả hai metric cho biết GAN có chỉ đang "
               "khớp theo PESQ hay không.",
               "**a02 (không loss pha)** cho biết decoder pha có cần giám sát trực tiếp không; kết hợp với a03, nó tách "
               "được giá trị của các *loss* pha với giá trị của *decoder* pha.",
               "**a04 (BiLSTM)** cho biết bao nhiêu phần chất lượng đến từ attention.",
               "Chênh lệch khoảng **±0.03 PESQ** nằm trong dao động giữa các lần chạy trên benchmark này. Với các trường "
               "hợp sát nhau, nên chạy lại với 2–3 seed và làm kiểm định cặp (paired test) trên điểm từng câu "
               "(`per_file.csv`). Sau chỉ 5 epoch mô hình vẫn đang cải thiện, nên chúng tôi coi các chênh lệch dưới "
               "khoảng 0.05 PESQ là chưa kết luận được."] if not rows else [])
    R.h2("6.6  Hướng phát triển")
    R.p("Các thí nghiệm sau đã được cài đặt đầy đủ (mỗi thí nghiệm một file cấu hình trong `configs/ablation/`) và có "
        "thể chạy bằng cùng script (`EXPERIMENTS=configs/experiments_full.txt`), nhưng chưa vừa với ngân sách tính toán "
        "của chúng tôi:")
    R.table([["ID", "Thay đổi", "Câu hỏi cần trả lời"]] + [list(a) for a in FUTURE_ABLATIONS],
            [1.2, 6.6, 8.6], caption="Đã cài đặt nhưng chưa chạy: hướng phát triển.", size=10, center_from=9)

    # ------------------------------------------------------------ 7 improvements
    R.h1("7  Đề xuất cải tiến")
    R.p("Cả hai đề xuất chỉ thay đổi khâu **huấn luyện**, nên mô hình sau huấn luyện chạy nhanh đúng bằng baseline. "
        "Cả hai đã được cài đặt và kiểm thử (unit test, chạy thử end-to-end), nhưng **do hết thời gian tính toán, "
        "chúng chưa được huấn luyện và đánh giá** trên HPC; phần này trình bày ý tưởng và kế hoạch đánh giá.")
    R.h2("7.1  P1: loss STFT đa phân giải (multi-resolution STFT)")
    R.p("**Vấn đề.** Khi tính STFT, độ dài cửa sổ quyết định ta nhìn rõ cái gì. Cửa sổ ngắn cho biết chính xác lúc một âm "
        "bắt đầu nhưng nhòe về tần số; cửa sổ dài tách rõ từng họa âm nhưng nhòe về thời gian. Hình "
        f"{R.fig_no + 1} cho thấy cùng một tín hiệu có vài tiếng lách cách ngắn: ở cửa sổ 256 điểm các tiếng lách cách "
        "hiện rõ thành vạch đứng, còn ở 1024 điểm chúng bị nhòe ra nhưng các họa âm lại sắc nét. Không có cửa sổ nào thấy "
        "hết mọi thứ.")
    R.figure(SFIG / "fig_mrstft.png", "Cùng một tín hiệu ở ba độ phân giải STFT: cửa sổ ngắn rõ về thời gian, cửa sổ dài "
             "rõ về tần số.")
    R.p("Mọi loss trên phổ của MP-SENet đều dùng duy nhất một cửa sổ 25 ms (400 điểm). Những lỗi mà cửa sổ này nhìn không "
        "rõ, như tiếng vọng trước (pre-echo) hay phần đầu âm bị nhòe, có thể lọt qua mà không bị phạt.")
    R.p("**Đề xuất.** Cộng thêm một loss so sánh dạng sóng của mô hình với bản sạch ở ba độ phân giải cùng lúc (FFT 256, "
        "512 và 1024 điểm). Ở mỗi độ phân giải, loss gồm spectral convergence (sai số tương đối của biên độ) và khoảng cách "
        "giữa log-biên độ; ba kết quả được lấy trung bình. Loss này quen thuộc trong các mô hình tổng hợp tiếng nói như "
        "Parallel WaveGAN. Trọng số chọn là 0.1 (`loss.mrstft=0.1`), ngang với các loss phụ khác.")
    R.p("**Vì sao không tốn thêm khi dùng?** Loss chỉ tồn tại lúc huấn luyện. Mô hình sau khi huấn luyện giữ nguyên kiến "
        "trúc, nên tốc độ suy luận không đổi.")
    R.h2("7.2  P2: perceptual contrast stretching (PCS)")
    R.p("**Ý tưởng.** Thay vì đổi mô hình hay loss, PCS đổi *mục tiêu* mà mô hình học theo: phổ sạch được kéo giãn độ "
        "tương phản một chút trước khi dùng làm đích. Cụ thể, log-biên độ log(1 + |S|) được nhân với một hệ số g(f) phụ "
        f"thuộc tần số, từ 1.0 đến 1.4 (Hình {R.fig_no + 2}).")
    R.figure(SFIG / "fig_pcs_demo.png", "Mục tiêu huấn luyện trước và sau PCS. Hình bên phải là phần được tăng thêm, tập "
             "trung ở dải 0.4–4.4 kHz.")
    R.figure("fig_pcs.png", "Hệ số kéo giãn g(f) của PCS theo tần số (FFT 400 điểm ở 16 kHz).", width_cm=13)
    R.p("**Vì sao lại là dải 0.4–4.4 kHz?** Hệ số được lấy từ hàm mức độ quan trọng theo dải (band importance) của Speech "
        "Intelligibility Index: đây là các dải đóng góp nhiều nhất vào việc nghe hiểu lời nói, nên được kéo mạnh nhất "
        "(1.4); các dải rất thấp và rất cao gần như giữ nguyên.")
    R.p("**Vì sao đáng thử?** SEMamba báo cáo PCS giúp tăng khoảng 0.14 PESQ trên backbone Mamba (3.55 lên 3.69). Câu hỏi "
        "của chúng tôi là hiệu quả này có giữ nguyên khi backbone là Conformer như MP-SENet không. Giống P1, PCS chỉ "
        "đổi dữ liệu huấn luyện (`data.pcs=true`), không đổi mô hình và không làm chậm suy luận.")
    R.h2("7.3  Trạng thái và kế hoạch đánh giá")
    R.p("Mỗi đề xuất chạy đúng như các ablation (cùng dữ liệu, seed, 5 epoch, quy tắc chọn mô hình) bằng một lệnh, "
        "ví dụ `sbatch --array=5-6 slurm/ablation_array.sbatch`. Kết quả sẽ được điền tự động vào bảng dưới đây. "
        "Dựa trên phân tích ở Mục 6.5, chúng tôi kỳ vọng P1 giúp nhiều nhất cho CSIG và SI-SDR (các lỗi theo thời "
        "gian), còn P2 chủ yếu tăng PESQ như báo cáo của SEMamba.")
    prow = [["Lần chạy", "Thay đổi", "PESQ", "ΔPESQ so với a00", "STOI", "SI-SDR"],
            ["p01", "+ loss multi-resolution STFT", "chưa chạy", "–", "–", "–"],
            ["p02", "+ mục tiêu PCS", "chưa chạy", "–", "–", "–"]]
    if rows:
        rmap = {r["run"].split("_")[0]: r for r in rows}
        b = rmap.get("a00")
        for row in prow[1:]:
            r = rmap.get(row[0])
            if r:
                row[2:] = [fnum(r["pesq"], 3), f"{float(r['pesq']) - float(b['pesq']):+.3f}" if b else "–",
                           fnum(r["stoi"], 3), fnum(r["si_sdr"])]
    R.table(prow, [1.6, 5.6, 2.0, 3.0, 2.0, 2.2], caption="Các cải tiến đề xuất trên tập test (chưa đánh giá).")
    R.h2("7.4  Các ý tưởng khác (chưa cài đặt)")
    R.bullets(["**Đánh giá P1 và P2**, rồi **kết hợp P1 + P2** (cấu hình `p03`) nếu mỗi đề xuất có ích khi đứng riêng.",
               "**Huấn luyện lâu hơn** cho baseline và đề xuất tốt nhất, để so sánh với các con số đã công bố.",
               "**Khối Mamba** thay cho Conformer: chi phí tuyến tính theo độ dài câu (SEMamba).",
               "**Phiên bản causal / streaming** với chunked attention, để dùng thời gian thực trong cuộc gọi và máy trợ "
               "thính.",
               "**Dữ liệu tiếng Việt:** xây dựng một tập nhiễu/sạch tiếng Việt (ví dụ VIVOS trộn với nhiễu DEMAND/MUSAN) "
               "và fine-tune.",
               "**Tổng quát hóa:** huấn luyện hoặc test trên dữ liệu DNS-Challenge lớn hơn."])

    # ------------------------------------------------------------ 8 repo
    R.h1("8  Cài đặt và khả năng tái lập")
    R.p("Mã nguồn được tổ chức như một repository nghiên cứu Python tiêu chuẩn: file cấu hình, một package trong `src/`, "
        "các script, file job SLURM và unit test.")
    R.table([["Thư mục", "Nội dung"],
             ["configs/", "`base.yaml` (baseline), `ablation/a01…a10, p01…p03` (mỗi file một thay đổi), `debug.yaml`"],
             ["src/se/", "nạp dữ liệu, mô hình, loss, metric, `train.py`, `evaluate.py`, `enhance.py`"],
             ["scripts/", "tải dữ liệu, tổng hợp kết quả, demo mô hình chính thức, chấm điểm một thư mục bất kỳ"],
             ["slurm/", "chạy đơn lẻ, job array cho mọi thí nghiệm, multi-GPU, baseline đầu vào nhiễu"],
             ["notebooks/", "notebook demo: nghe và so sánh các lần chạy ablation"],
             ["tests/", "unit test cho kích thước tensor, loss, metric và cấu hình"],
             ["docs/", "tổng quan tài liệu, thiết kế ablation, slide và báo cáo này (cả hai được sinh tự động)"]],
            [3.4, 13.0], caption="Cấu trúc repository.", center_from=9)
    R.p("Tái lập toàn bộ chỉ cần năm lệnh:")
    cmds = [("pip install -e \".[dev]\" && pytest -q", "cài đặt và chạy test"),
            ("python scripts/prepare_vbd.py --out data", "tải + resample VoiceBank-DEMAND"),
            ("sbatch --array=0-6%1 slurm/ablation_array.sbatch", "huấn luyện + đánh giá 7 lần chạy"),
            ("python scripts/collect_results.py", "bảng và biểu đồ kết quả"),
            ("python docs/report/build_report.py", "build lại báo cáo này")]
    R.code([f"{c:<52}# {d}" for c, d in cmds])
    R.p("Các kiểm tra đã thực hiện: cả 21 unit test đều qua; một lần chạy thử end-to-end trên dữ liệu tổng hợp hoàn tất "
        "huấn luyện, bước discriminator, lưu checkpoint và đánh giá trên tập test; mô hình đầy đủ có 2.047 M tham số, "
        "khớp với bài báo. Job huấn luyện tự động tiếp tục từ checkpoint cuối nếu chạm giới hạn thời gian của cụm. PESQ "
        "cho discriminator được tính song song trên nhiều tiến trình CPU để tăng tốc huấn luyện.")

    # ------------------------------------------------------------ 9 conclusion
    R.h1("9  Kết luận")
    R.p("Tăng cường tiếng nói đã đi từ các mask biên độ đơn giản đến các mô hình ước lượng pha tường minh, học từ metric "
        "cảm nhận, và gần đây là sinh tiếng nói bằng diffusion hoặc language model. Các mô hình discriminative như "
        "MP-SENet vẫn cho điểm tốt nhất trên benchmark chuẩn so với kích thước, trong khi mô hình sinh bền vững hơn trong "
        "điều kiện chưa gặp.")
    R.p("Kết quả ablation sau 5 epoch cho thấy **backbone Conformer** (−0.166 PESQ khi thay bằng BiLSTM) và **metric "
        "GAN** (−0.123 PESQ, đồng thời giảm SI-SDR) là hai thành phần đóng góp nhiều nhất, tiếp theo là **decoder pha "
        "tường minh** (−0.095). Các loss pha anti-wrapping ảnh hưởng ít nhất (−0.036) vì các loss khác vẫn giám sát "
        "pha gián tiếp. Do mới huấn luyện 5 epoch với một seed, thứ tự này chưa chắc chắn. Nếu cần một mô hình nhẹ hơn, bỏ loss pha là lựa chọn ít rủi ro nhất, "
        "còn thay Conformer bằng BiLSTM nhanh gấp đôi nhưng mất nhiều chất lượng nhất.")
    R.p("Chúng tôi đã cài đặt lại MP-SENet, xây dựng một framework ablation tái lập được hoàn toàn, chạy bốn ablation "
        "một yếu tố cho các ý tưởng chính (sáu ablation khác đã sẵn sàng để chạy), và đề xuất hai cải tiến chỉ ở khâu "
        "huấn luyện (đã cài đặt, chưa kịp đánh giá). Nghiên cứu cho thấy *những* thành phần nào trong số rất nhiều thành phần của MP-SENet thực sự tạo "
        "nên hiệu năng của nó, từ đó gợi ý thực tế cho việc xây dựng mô hình nhỏ hơn hoặc nhanh hơn và áp dụng cho ngôn "
        "ngữ mới như tiếng Việt.")

    # ------------------------------------------------------------ appendix + refs
    R.h1("Phụ lục A  Phân công công việc")
    R.table([["Thành viên", "MSHV", "Công việc", "Tỉ lệ"],
             ["Châu Kiến Đạt", "25C15036", "Khảo sát tài liệu (sáu bài báo) và so sánh; cài đặt lại mô hình; lên ý tưởng "
              "các thí nghiệm ablation; slide; viết toàn bộ báo cáo", "50%"],
             ["Nguyễn Vĩ Khang", "25C15043", "Cài đặt lại mô hình, cấu hình, huấn luyện trên HPC, metric đánh giá, phân tích "
              "ablation, cải tiến đề xuất; quay video thuyết trình", "50%"]],
            [3.2, 2.6, 8.8, 1.8], center_from=3)

    R.h1("Tài liệu tham khảo")
    refs = [
        "S. Abdulatif, R. Cao, B. Yang. CMGAN: Conformer-based metric-GAN for monaural speech enhancement. IEEE/ACM TASLP, 32, 2024.",
        "Y.-X. Lu, Y. Ai, Z.-H. Ling. MP-SENet: A speech enhancement model with parallel denoising of magnitude and phase spectra. Interspeech 2023.",
        "J. Richter, S. Welker, J.-M. Lemercier, B. Lay, T. Gerkmann. Speech enhancement and dereverberation with diffusion-based generative models. IEEE/ACM TASLP, 31, 2023.",
        "J.-M. Lemercier, J. Richter, S. Welker, T. Gerkmann. StoRM: A diffusion-based stochastic regeneration model for speech enhancement and dereverberation. IEEE/ACM TASLP, 31, 2023.",
        "W. Tai, Y. Lei, F. Zhou, G. Trajcevski, T. Zhong. DOSE: Diffusion dropout with adaptive prior for speech enhancement. NeurIPS 2023.",
        "J. Yao, H. Liu, C. Chen, Y. Hu, E. S. Chng, L. Xie. GenSE: Generative speech enhancement via language models using hierarchical modeling. ICLR 2025.",
        "S.-W. Fu et al. MetricGAN+: An improved version of MetricGAN for speech enhancement. Interspeech 2021.",
        "H. Schröter, A. N. Escalante-B., T. Rosenkranz, A. Maier. DeepFilterNet: A low complexity speech enhancement framework for full-band audio based on deep filtering. ICASSP 2022.",
        "R. Chao et al. An investigation of incorporating Mamba for speech enhancement. IEEE SLT 2024.",
        "R. Yamamoto, E. Song, J.-M. Kim. Parallel WaveGAN: A fast waveform generation model based on generative adversarial networks with multi-resolution spectrogram. ICASSP 2020.",
        "C. Valentini-Botinhao, X. Wang, S. Takaki, J. Yamagishi. Investigating RNN-based speech enhancement methods for noise-robust text-to-speech. SSW 2016.",
        "Y. Hu, P. C. Loizou. Evaluation of objective quality measures for speech enhancement. IEEE TASLP, 16(1), 2008.",
        "Y.-X. Lu, Y. Ai, Z.-H. Ling. Explicit estimation of magnitude and phase spectra in parallel for high-quality speech enhancement. arXiv:2308.08926, 2023.",
        "T.-T. Le, L. T. Nguyen, D. Q. Nguyen. PhoWhisper: Automatic speech recognition for Vietnamese. ICLR 2024 Tiny Papers.",
        "Nguyễn Thu Phương, Nguyễn Thị Dung, Nguyễn Quốc Bảo. Improving acoustic modeling for Vietnamese speech recognition via noise modeling. Tạp chí Khoa học, 54(4A), 83–91, 2025.",
        "VLSP 2021 – SV challenge: Vietnamese speaker verification in noisy environments. VNU Journal of Science: Computer Science and Communication Engineering, 38(1), 2022.",
        "B. T. Ta, M. T. Le, Q. T. Le, V. H. Do. VLSP 2025 shared task: Speech quality assessment for Vietnamese telecommunication. VLSP 2025.",
        "H.-T. Luong, H.-Q. Vu. A non-expert Kaldi recipe for Vietnamese speech recognition system. WLSI/OIAF4HLT 2016.",
        "A. Pham, K. L. Tran, L. Nguyen, T. D. Cao, P. Phan, D. A. Nguyen. Bud500: A comprehensive Vietnamese ASR dataset. 2024.",
        "B. H. Le, V. H. Nguyen, B. Q. Dam et al. TTS – VLSP 2021: Development of Smartcall Vietnamese text-to-speech. VNU Journal of Science: Computer Science and Communication Engineering, 38(1), 2022.",
    ]
    for i, ref in enumerate(refs, 1):
        q = R.doc.add_paragraph()
        q.paragraph_format.left_indent = Cm(0.8)
        q.paragraph_format.first_line_indent = Cm(-0.8)
        q.paragraph_format.space_after = Pt(4)
        r = q.add_run(f"[{i}]  {ref}")
        r.font.size = Pt(10)

    out_docx.parent.mkdir(parents=True, exist_ok=True)
    R.save(out_docx)
    print(f"[report] {R.fig_no} figures, {R.tab_no} captioned tables -> {out_docx} "
          f"(results: {'filled' if rows else 'pending'})")



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "results" / "ablation_results.csv"))
    ap.add_argument("--data", default=str(ROOT / "data" / "voicebank_demand_16k"))
    ap.add_argument("--out", default=str(HERE / "report.docx"))
    a = ap.parse_args()
    build(Path(a.out), Path(a.results), Path(a.data))


if __name__ == "__main__":
    main()
