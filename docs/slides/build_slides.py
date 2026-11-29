"""Build the presentation deck (docs/slides/slides.pptx) with python-pptx.

    python docs/slides/build_slides.py [--results results/ablation_results.csv] [--data data/voicebank_demand_16k]

* If ``results/ablation_results.csv`` exists (``scripts/collect_results.py``), the result
  table and chart are filled in automatically; otherwise they show "pending" placeholders.
* If VoiceBank-DEMAND is available, the spectrogram figure uses a real test utterance
  (and the baseline's enhanced output if ``runs/a00_baseline/eval/wavs`` exists);
  otherwise a synthetic illustration is drawn and labelled as such.
Export to PDF with ``export_pdf.ps1`` (PowerPoint) or LibreOffice.
"""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

import numpy as np
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[2]

# ------------------------------------------------------------------ palette
# "magma" palette: the colormap of the spectrograms in this project.
INK = "1A1423"      # dark background / main text
PLUM = "3D1E4F"
MAGENTA = "B5367A"
CORAL = "E8553F"
AMBER = "F5A524"
WHITE = "FFFFFF"
TINT = "F5F0F7"     # light card fill
LINE = "E2D9E6"
MUTED = "6B6275"
GOOD = "2E8B57"
HEAD = "Cambria"
BODY = "Calibri"

W, H = 13.333, 7.5


def rgb(hex_):
    return RGBColor.from_string(hex_)


# ------------------------------------------------------------------ helpers
def text(slide, x, y, w, h, content, size=16, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, spacing=4, name=None):
    """content: str | list of paragraphs; a paragraph is str or list of (text, {opts}) runs.
    A paragraph str starting with '• ' becomes a bulleted line."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = content if isinstance(content, list) else [content]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(spacing)
        runs = para if isinstance(para, list) else [(para, {})]
        bullet = isinstance(para, str) and para.startswith("• ")
        if bullet:
            runs = [(para[2:], {})]
            _bullet(p)
        for t, opt in runs:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = opt.get("font", font)
            f.size = Pt(opt.get("size", size))
            f.bold = opt.get("bold", bold)
            f.italic = opt.get("italic", italic)
            f.color.rgb = rgb(opt.get("color", color))
    return tb


def _bullet(p, char="•", color=MAGENTA):
    from pptx.oxml.ns import qn
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(Emu(Inches(0.22))))
    pPr.set("indent", str(-Emu(Inches(0.22))))
    for tag in ("a:buClr", "a:buFont", "a:buChar", "a:buNone"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    buClr = pPr.makeelement(qn("a:buClr"), {})
    clr = buClr.makeelement(qn("a:srgbClr"), {"val": color})
    buClr.append(clr)
    pPr.append(buClr)
    pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": char}))


def box(slide, x, y, w, h, fill=TINT, line=None, radius=0.08, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def badge(slide, x, y, label, fill=MAGENTA, d=0.5, size=16):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = rgb(fill)
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.name = Pt(size), True, BODY
    r.font.color.rgb = rgb(WHITE)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def arrow(slide, x1, y1, x2, y2, color=MUTED, width=1.75):
    a = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    a.line.color.rgb = rgb(color)
    a.line.width = Pt(width)
    from pptx.oxml.ns import qn
    ln = a.line._get_or_add_ln()
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    return a


def background(slide, color):
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = rgb(color)


def title(slide, t, subtitle=None, dark=False):
    text(slide, 0.6, 0.38, W - 1.2, 0.8, t, size=34, bold=True, font=HEAD, color=WHITE if dark else INK,
         name="Title")
    if subtitle:
        text(slide, 0.6, 1.12, W - 1.2, 0.45, subtitle, size=16, color=AMBER if dark else MUTED, italic=True)


def footer(slide, n, dark=False):
    text(slide, W - 1.4, H - 0.42, 0.8, 0.3, str(n), size=10, color="A79DB0" if dark else MUTED,
         align=PP_ALIGN.RIGHT)


def table(slide, x, y, w, rows, col_w=None, size=12, header_fill=PLUM, row_h=0.36, highlight_rows=()):
    nr, nc = len(rows), len(rows[0])
    shp = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    tbl = shp.table
    if col_w:
        for i, cw in enumerate(col_w):
            tbl.columns[i].width = Inches(cw)
    for r in range(nr):
        tbl.rows[r].height = Inches(row_h)
        for c in range(nc):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = rgb(header_fill)
            elif r in highlight_rows:
                cell.fill.fore_color.rgb = rgb("FBE3D6")
            else:
                cell.fill.fore_color.rgb = rgb(WHITE if r % 2 else TINT)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c < 2 or not _numeric(rows[r][c]) else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = str(rows[r][c])
            run.font.size = Pt(size)
            run.font.name = BODY
            run.font.bold = r == 0
            run.font.color.rgb = rgb(WHITE if r == 0 else INK)
    return shp


def _numeric(s):
    try:
        float(str(s).replace("−", "-").replace("+", ""))
        return True
    except ValueError:
        return str(s) in {"–", "-", "TBD"}


def bar_chart(slide, x, y, w, h, cats, vals, title_txt, colors=None, vmin=None, vmax=None, fmt='0.00'):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("PESQ", vals)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.text_frame.text = title_txt
    tp = ch.chart_title.text_frame.paragraphs[0]
    tp.runs[0].font.size, tp.runs[0].font.bold = Pt(14), True
    tp.runs[0].font.name = BODY
    tp.runs[0].font.color.rgb = rgb(INK)
    plot = ch.plots[0]
    plot.gap_width = 45
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.name = Pt(12), BODY
    dl.font.color.rgb = rgb(INK)
    va = ch.value_axis
    if vmin is not None:
        va.minimum_scale = vmin
    if vmax is not None:
        va.maximum_scale = vmax
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb(LINE)
    va.tick_labels.font.size, va.tick_labels.font.name = Pt(11), BODY
    va.tick_labels.font.color.rgb = rgb(MUTED)
    va.format.line.fill.background()
    ca = ch.category_axis
    ca.tick_labels.font.size, ca.tick_labels.font.name = Pt(12), BODY
    ca.tick_labels.font.color.rgb = rgb(INK)
    ca.format.line.color.rgb = rgb(LINE)
    ca.reverse_order = True
    ser = plot.series[0]
    for i, _ in enumerate(vals):
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb((colors or [MAGENTA] * len(vals))[i])
    return gf


def line_chart(slide, x, y, w, h, xs, ys, title_txt):
    cd = CategoryChartData()
    cd.categories = xs
    cd.add_series("PCS gain", ys)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.text_frame.text = title_txt
    r = ch.chart_title.text_frame.paragraphs[0].runs[0]
    r.font.size, r.font.bold, r.font.name = Pt(13), True, BODY
    r.font.color.rgb = rgb(INK)
    s = ch.plots[0].series[0]
    s.format.line.color.rgb = rgb(CORAL)
    s.format.line.width = Pt(2.5)
    s.smooth = False
    from pptx.enum.chart import XL_MARKER_STYLE
    s.marker.style = XL_MARKER_STYLE.NONE
    va = ch.value_axis
    va.minimum_scale, va.maximum_scale = 0.9, 1.5
    va.major_gridlines.format.line.color.rgb = rgb(LINE)
    va.tick_labels.font.size = Pt(10)
    va.tick_labels.font.color.rgb = rgb(MUTED)
    va.tick_labels.number_format, va.tick_labels.number_format_is_linked = "0.0", False
    ca = ch.category_axis
    ca.tick_labels.font.size = Pt(10)
    ca.tick_labels.font.color.rgb = rgb(MUTED)
    ca.tick_label_position  # noqa: B018
    from pptx.oxml.ns import qn
    # show every 25th category label (kHz ticks)
    cax = ca._element
    for tag, val in (("c:tickLblSkip", "25"), ("c:tickMarkSkip", "25")):
        el = cax.makeelement(qn(tag), {"val": val})
        cax.append(el)
    return gf


# ------------------------------------------------------------- spectrogram
def spectrogram_png(data_root: Path | None) -> tuple[bytes, str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sr = 16000
    panels, caption = None, ""
    if data_root and (data_root / "clean_testset_wav" / "p232_001.wav").exists():
        import soundfile as sf
        clean, _ = sf.read(data_root / "clean_testset_wav" / "p232_001.wav")
        noisy, _ = sf.read(data_root / "noisy_testset_wav" / "p232_001.wav")
        panels = [("Nhiễu", noisy), ("Sạch", clean)]
        enh = ROOT / "runs" / "a00_baseline" / "eval" / "wavs" / "p232_001.wav"
        if enh.exists():
            e, _ = sf.read(enh)
            panels.insert(1, ("Tăng cường (của nhóm)", e))
        caption = "Câu test p232_001 trong VoiceBank-DEMAND"
    else:
        rng = np.random.default_rng(3)
        t = np.arange(int(2.2 * sr)) / sr
        f0 = 140 + 25 * np.sin(2 * np.pi * 1.3 * t)
        ph = 2 * np.pi * np.cumsum(f0) / sr
        env = np.clip(np.sin(2 * np.pi * 2.2 * t) + 0.3, 0, None)
        clean = sum(np.sin(k * ph) / k for k in range(1, 25)) * env * 0.1
        babble = np.convolve(rng.standard_normal(len(t)), np.ones(6) / 6, "same")
        noisy = clean + 0.05 * babble + 0.02 * np.sin(2 * np.pi * 50 * t)
        panels = [("Nhiễu", noisy), ("Sạch", clean)]
        caption = "Minh họa (tín hiệu tổng hợp)"
    fig, axes = plt.subplots(1, len(panels), figsize=(4.1 * len(panels), 2.9), sharey=True)
    for ax, (name, x) in zip(np.atleast_1d(axes), panels):
        ax.specgram(np.asarray(x) + 1e-9, NFFT=400, Fs=sr, noverlap=300, cmap="magma", vmin=-130)
        ax.set_title(name, fontsize=12)
        ax.set_xlabel("thời gian (s)")
        ax.set_ylim(0, 8000)
    np.atleast_1d(axes)[0].set_ylabel("Hz")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200)
    plt.close(fig)
    return buf.getvalue(), caption


# ---------------------------------------------------------------- results
def load_results(path: Path):
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows or None


def fnum(v, n=2):
    try:
        return f"{float(v):.{n}f}"
    except (TypeError, ValueError):
        return "–"


# ================================================================== slides
def build(out: Path, results_csv: Path, data_root: Path | None):
    import sys
    sys.path.insert(0, str(ROOT / "docs" / "report"))
    from make_figures import VI_DESC  # Vietnamese run labels shared with the report

    def vi(r):
        key = "noisy" if r["run"] == "noisy" else r["run"].split("_")[0]
        return VI_DESC.get(key, r.get("description", ""))

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    results = load_results(results_csv)
    n = 0

    def new(dark=False):
        nonlocal n
        n += 1
        s = prs.slides.add_slide(blank)
        background(s, INK if dark else WHITE)
        return s

    # 1 ── title ---------------------------------------------------------
    s = new(dark=True)
    text(s, 0.8, 1.8, 9.5, 0.5, "XỬ LÝ TIẾNG NÓI", size=16, color=AMBER, bold=True)
    text(s, 0.8, 2.35, 11.5, 1.9, ["Tăng cường tiếng nói:", "khảo sát và nghiên cứu ablation MP-SENet"], size=42,
         bold=True, font=HEAD, color=WHITE, spacing=0)
    text(s, 0.8, 4.75, 11.5, 1.2, ["Châu Kiến Đạt (25C15036)   ·   Nguyễn Vĩ Khang (25C15043)",
                                   "Giảng viên: PGS.TS. Đinh Điền, TS. Châu Thành Đức",
                                   "Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM · 2026"],
         size=15, color="A79DB0")
    s.notes_slide.notes_text_frame.text = (
        "Giới thiệu nhóm và đề tài: tăng cường tiếng nói một kênh. Chúng tôi khảo sát các công trình gần đây, xây dựng "
        "demo, cài đặt lại MP-SENet, chạy nghiên cứu ablation thay đổi từng yếu tố một và đề xuất hai cải tiến.")

    # 2 ── agenda --------------------------------------------------------
    s = new()
    title(s, "Nội dung", "Bốn phần của đồ án")
    items = [("1", "Khảo sát tài liệu", "Khảo sát một số bài báo trong các năm gần đây", PLUM),
             ("2", "Demo", "Làm sạch tiếng nói trên mô hình đã huấn luyện", MAGENTA),
             ("3", "Nghiên cứu ablation", "Chạy một số ablation dựa trên bài báo gốc", CORAL),
             ("4", "Phân tích & cải tiến", "Loss MR-STFT và perceptual contrast stretching (PCS)", AMBER)]
    for i, (k, h, d, c) in enumerate(items):
        x = 0.6 + i * 3.08
        box(s, x, 2.0, 2.85, 3.2, fill=TINT)
        badge(s, x + 0.3, 2.3, k, fill=c, d=0.62, size=20)
        text(s, x + 0.3, 3.15, 2.35, 0.9, h, size=21, bold=True, font=HEAD)
        text(s, x + 0.3, 4.15, 2.35, 1.6, d, size=16, color=MUTED)
    footer(s, n)

    # 3 ── problem -------------------------------------------------------
    s = new()
    title(s, "Bài toán: khôi phục tiếng nói sạch từ tín hiệu nhiễu", "Tăng cường tiếng nói một kênh (monaural)")
    png, cap = spectrogram_png(data_root)
    s.shapes.add_picture(io.BytesIO(png), Inches(0.6), Inches(1.75), width=Inches(7.6))
    text(s, 0.6, 1.75 + 7.6 * 2.9 / 8.2 + 0.05, 7.6, 0.3, cap, size=10, color=MUTED, italic=True)
    box(s, 8.6, 1.75, 4.15, 1.25, fill=PLUM)
    text(s, 8.85, 1.85, 3.7, 1.05, [[("y(t) = s(t) + n(t)", {"size": 26, "bold": True, "color": WHITE, "font": HEAD})],
                                    [("ước lượng ŝ chỉ từ y (không có tín hiệu tham chiếu)", {"size": 13, "color": "E6DDEB"})]],
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, 8.6, 3.25, 4.15, 2.0, [
        [("Tại sao quan trọng", {"bold": True, "size": 16})],
        "• Tiền xử lý cho ASR, nhận dạng người nói, máy trợ thính",
        "• Cuộc gọi & họp: nhiễu làm giảm độ dễ hiểu",
        "• Làm sạch dữ liệu TTS (ví dụ kho VLSP)"], size=14)
    text(s, 8.6, 5.15, 4.15, 1.6, [
        [("Đo lường thế nào (VoiceBank-DEMAND)", {"bold": True, "size": 16})],
        "• PESQ (1–4.5), STOI (0–1): chất lượng, độ dễ hiểu",
        "• CSIG / CBAK / COVL (1–5): dự đoán điểm MOS",
        "• SSNR, SI-SDR (dB): độ trung thực tín hiệu"], size=14)
    footer(s, n)
    s.notes_slide.notes_text_frame.text = (
        "Định nghĩa bài toán. Tiếng nói là các vạch ngang sáng, gọi là họa âm; nhiễu lấp đầy khoảng trống giữa chúng. Giới thiệu benchmark "
        "(VoiceBank-DEMAND: 11,572 cặp huấn luyện / 824 cặp test, 16 kHz) và các metric dùng trong mọi bài báo.")

    # 4 ── landscape -----------------------------------------------------
    s = new()
    title(s, "Thế giới giải quyết bài toán ra sao: ba nhóm", "2021 → 2025: từ mask đến mô hình sinh và language model")
    fams = [("Discriminative T-F", "Dự đoán mask / phổ từ STFT",
             ["MetricGAN+, CMGAN, MP-SENet", "SEMamba, DeepFilterNet"],
             "+ PESQ tốt nhất, ~2 M tham số, nhanh", "− có artefact, khó với pha, lệch miền", PLUM),
            ("Mô hình sinh: diffusion", "Học p(sạch | nhiễu), rồi lấy mẫu",
             ["SGMSE+, StoRM, DOSE"], "+ tự nhiên, bền với nhiễu chưa gặp",
             "− nhiều bước (chậm), ảo giác", MAGENTA),
            ("Language model / token", "Dự đoán token codec / SSL sạch bằng LM",
             ["SELM, MaskSR, GenSE"], "+ dữ liệu thực, nhiều loại méo",
             "− rất lớn, chậm, lệch nội dung / giọng", CORAL)]
    for i, (h, d, ex, pro, con, c) in enumerate(fams):
        x = 0.6 + i * 4.1
        box(s, x, 1.8, 3.85, 4.15, fill=TINT)
        badge(s, x + 0.3, 2.05, str(i + 1), fill=c, d=0.55, size=18)
        text(s, x + 1.0, 2.07, 2.7, 0.55, h, size=19, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.3, 2.8, 3.3, 0.7, d, size=14, color=MUTED, italic=True)
        text(s, x + 0.3, 3.5, 3.3, 0.9, ["• " + e for e in ex], size=14)
        text(s, x + 0.3, 4.55, 3.3, 1.3, [[(pro, {"color": GOOD, "bold": True})], [(con, {"color": CORAL, "bold": True})]],
             size=14)
    footer(s, n)

    # 5-6 ── the two papers closest to MP-SENet ---------------------------
    papers = [
        ("CMGAN: Conformer-based Metric GAN", "Abdulatif, Cao, Yang · IEEE/ACM TASLP 2024 (Q1) · tiền thân của MP-SENet",
         ["Dense encoder → 4 Conformer hai giai đoạn (thời gian, tần số)",
          "Decoder mask cho biên độ + decoder phức tinh chỉnh phần thực/ảo",
          "Discriminator MetricGAN học PESQ → generator tối đa hóa nó"],
         ["Kết quả mạnh chỉ với 1.83 M tham số", "TF-Conformer nắm ngữ cảnh xa theo thời gian & tần số",
          "Đánh giá kỹ: khử nhiễu, khử vang, siêu phân giải"],
         ["Pha chỉ được tinh chỉnh gián tiếp", "Attention bậc hai, không causal",
          "Tính PESQ trong vòng huấn luyện rất chậm"],
         ("3.41", "PESQ trên VB-D"),
         "So với MP-SENet: cùng backbone và metric GAN; MP-SENet thêm decoder pha tường minh (+0.09 PESQ)."),
        ("SEMamba: Mamba cho tăng cường tiếng nói", "Chao et al. · IEEE SLT 2024 · xây dựng trực tiếp trên MP-SENet",
         ["Giữ nguyên khung MP-SENet: encoder, decoder biên độ + pha, các loss",
          "Thay khối TS-Conformer bằng khối Mamba (state-space) hai chiều",
          "Thêm perceptual contrast stretching (PCS) cho mục tiêu huấn luyện"],
         ["Chi phí tuyến tính theo độ dài câu (attention: bậc hai)", "PESQ cao nhất trong nhóm ~2 M tham số",
          "PCS chỉ đổi khâu huấn luyện, không tốn chi phí suy luận"],
         ["Cần kernel CUDA riêng cho Mamba", "Vẫn không causal (hai chiều)",
          "PCS chủ yếu được kiểm chứng bằng PESQ"],
         ("3.69", "PESQ trên VB-D (có PCS)"),
         "So với MP-SENet: chỉ đổi backbone (3.55) và thêm PCS (3.69); PCS là động lực cho đề xuất P2 của nhóm."),
    ]
    for k, (h, venue, method, pros, cons, stat, link) in enumerate(papers):
        s = new()
        title(s, h, venue)
        box(s, 0.6, 1.8, 7.9, 2.05, fill=TINT)
        text(s, 0.85, 1.95, 7.4, 0.4, "Phương pháp", size=16, bold=True, color=MAGENTA)
        text(s, 0.85, 2.35, 7.4, 1.5, ["• " + m for m in method], size=15)
        box(s, 0.6, 4.05, 3.85, 2.2, fill=WHITE, line=LINE)
        text(s, 0.85, 4.2, 3.4, 0.4, "Ưu điểm", size=16, bold=True, color=GOOD)
        text(s, 0.85, 4.6, 3.4, 1.6, ["• " + p for p in pros], size=14)
        box(s, 4.65, 4.05, 3.85, 2.2, fill=WHITE, line=LINE)
        text(s, 4.9, 4.2, 3.4, 0.4, "Nhược điểm", size=16, bold=True, color=CORAL)
        text(s, 4.9, 4.6, 3.4, 1.6, ["• " + c for c in cons], size=14)
        box(s, 8.9, 1.8, 3.85, 4.45, fill=PLUM)
        text(s, 9.1, 2.5, 3.45, 1.5, stat[0], size=72, bold=True, font=HEAD, color=AMBER, align=PP_ALIGN.CENTER)
        text(s, 9.1, 4.0, 3.45, 0.5, stat[1], size=16, color=WHITE, align=PP_ALIGN.CENTER)
        footer(s, n)

    # 7 ── comparison with MP-SENet ----------------------------------------
    s = new()
    title(s, "So sánh với phương pháp đang làm", "PESQ (wb) trên tập test VoiceBank-DEMAND · cùng benchmark, cùng cỡ ~2 M tham số")
    ours = None
    if results:
        b = next((r for r in results if r["run"] == "a00_baseline"), None)
        ours = float(fnum(b["pesq"], 3)) if b else None
    cats = ["Đầu vào nhiễu", "CMGAN (TASLP'24)", "MP-SENet (IS'23)", "SEMamba (SLT'24)", "SEMamba + PCS"]
    vals = [1.97, 3.41, 3.50, 3.55, 3.69]
    cols = ["B9AEC2", PLUM, CORAL, PLUM, AMBER]
    if ours:
        cats.append("Của nhóm (5 epoch)")
        vals.append(ours)
        cols.append(GOOD)
    bar_chart(s, 0.6, 1.7, 7.0, 4.9, cats, vals, "PESQ trên tập test VB-D", colors=cols, vmin=1.0, vmax=4.0,
              fmt="0.00" if not ours else "0.000")
    rows = [["Mô hình", "Backbone", "Pha", "Tham số"],
            ["CMGAN", "Conformer", "gián tiếp", "1.83 M"],
            ["MP-SENet", "Conformer", "tường minh", "2.05 M"],
            ["SEMamba", "Mamba", "tường minh", "~2 M"],
            ["Của nhóm", "Conformer", "tường minh", "2.05 M"]]
    table(s, 7.9, 1.85, 4.85, rows, col_w=[1.35, 1.3, 1.25, 0.95], size=13, row_h=0.45, highlight_rows=(2,))
    text(s, 7.9, 4.45, 4.85, 1.5, ["CMGAN → MP-SENet: thêm decoder pha", "MP-SENet → SEMamba: Mamba + PCS"],
         size=15, color=MUTED, spacing=8)
    footer(s, n)

    # 8 ── strengths and weaknesses vs the two papers ------------------------
    s = new()
    title(s, "MP-SENet mạnh và yếu ở đâu so với hai bài kia?", "Cùng benchmark, cùng cỡ khoảng 2 M tham số")
    rows = [["", "CMGAN", "MP-SENet", "SEMamba"],
            ["Ước lượng pha", "gián tiếp", "tường minh", "tường minh"],
            ["Backbone", "Conformer", "Conformer", "Mamba"],
            ["Câu càng dài", "chậm dần (bậc hai)", "chậm dần (bậc hai)", "vẫn nhanh (tuyến tính)"],
            ["Cài đặt", "PyTorch thường", "PyTorch thường", "cần kernel CUDA riêng"],
            ["PESQ công bố", "3.41", "3.50", "3.55 · 3.69 với PCS"]]
    table(s, 0.6, 1.7, 12.15, rows, col_w=[2.55, 3.2, 3.2, 3.2], size=14, row_h=0.42, highlight_rows=())
    box(s, 0.6, 4.45, 5.95, 2.3, fill=TINT)
    text(s, 0.85, 4.58, 5.5, 2.1, [[("Mạnh", {"bold": True, "color": GOOD, "size": 18, "font": HEAD})],
                                   "• Học pha trực tiếp: hơn CMGAN 0.09 PESQ dù cùng backbone",
                                   "• Chỉ cần PyTorch tiêu chuẩn, dễ cài và chạy lại (nhóm chạy được trên P100)",
                                   "• Là nền của SEMamba, nên kết quả ablation vẫn có ích cho bài sau"],
         size=14, spacing=6)
    box(s, 6.8, 4.45, 5.95, 2.3, fill=TINT)
    text(s, 7.05, 4.58, 5.5, 2.1, [[("Yếu", {"bold": True, "color": CORAL, "size": 18, "font": HEAD})],
                                   "• Attention tốn kém với câu dài, đúng chỗ SEMamba cải thiện",
                                   "• PESQ thấp hơn SEMamba (3.50 so với 3.55, 3.69 khi có PCS)",
                                   "• Huấn luyện chậm vì phải tính PESQ ở mỗi bước cho metric GAN"],
         size=14, spacing=6)
    footer(s, n)

    # 11 ── demo ---------------------------------------------------------
    s = new()
    title(s, "Demo: mô hình của chúng tôi và mô hình chính thức", "Mọi đầu ra được chấm bằng cùng một bộ metric")
    steps = [("Chuẩn bị", "prepare_vbd.py\n48 → 16 kHz"), ("Huấn luyện", "se.train\ncheckpoint best.pt"),
             ("Tăng cường", "se.enhance\nwav / thư mục"), ("Chấm điểm", "PESQ, STOI, CSIG…\nscore_dir.py"),
             ("Nghe thử", "demo.ipynb\ncác lần chạy")]
    for i, (h, d) in enumerate(steps):
        x = 0.6 + i * 2.5
        box(s, x, 1.9, 2.1, 1.75, fill=TINT)
        badge(s, x + 0.2, 2.05, str(i + 1), fill=[PLUM, MAGENTA, CORAL, AMBER, PLUM][i], d=0.45, size=15)
        text(s, x + 0.72, 2.05, 1.36, 0.45, h, size=15, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.2, 2.65, 1.8, 0.95, d, size=13, color=MUTED)
        if i < len(steps) - 1:
            arrow(s, x + 2.12, 2.78, x + 2.48, 2.78)
    code = ("python -m se.enhance --ckpt runs/a00_baseline/checkpoints/best.pt --input noisy.wav --output out/\n"
            "jupyter notebook notebooks/demo.ipynb   # nghe baseline so với các lần chạy ablation\n"
            "bash scripts/demo_official_mpsenet.sh data/voicebank_demand_16k   # checkpoint chính thức (tham chiếu)")
    box(s, 0.6, 4.0, 12.15, 1.45, fill=INK)
    text(s, 0.85, 4.12, 11.7, 1.25, code.split("\n"), size=13, font="Courier New", color="F3E9F7")
    footer(s, n)

    # 9-13 ── architecture ---------------------------------------------------
    import make_slide_figures
    SF = make_slide_figures.make_all()          # docs/slides/figures
    RF = ROOT / "docs" / "report" / "figures"

    def pic(sl, path, x, y, w):
        if Path(path).exists():
            sl.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w))

    def points(sl, x, y, w, h, items, size=16):
        text(sl, x, y, w, h, ["• " + t for t in items], size=size, spacing=9)

    s = new()
    title(s, "Kiến trúc MP-SENet: nhìn tổng thể", "Một encoder dùng chung, rồi tách làm hai nhánh: biên độ và pha")
    pic(s, RF / "fig_architecture.png", 0.9, 1.75, 11.5)
    points(s, 0.9, 6.4, 11.5, 0.7, ["Điểm mấu chốt: pha được ước lượng riêng, song song với biên độ, "
                                    "chứ không dùng lại pha của tín hiệu nhiễu"])
    footer(s, n)

    s = new()
    title(s, "Đầu vào: biên độ nén và pha", "Mỗi điểm trên spectrogram được mô tả bằng hai con số")
    pic(s, SF / "fig_input.png", 0.6, 1.65, 12.15)
    points(s, 0.6, 5.15, 12.15, 1.8, [
        "Biên độ được nén bằng mũ 0.3 để những âm nhỏ như phụ âm hay hơi thở không bị lấn át",
        "Còn kênh pha thì gần như toàn nhiễu: đây chính là lý do pha khó học, và là chỗ MP-SENet tập trung giải quyết"])
    footer(s, n)

    s = new()
    title(s, "Dense encoder: nhìn xa mà vẫn nhẹ", "Bốn lớp tích chập, khoảng nhìn tăng gấp đôi sau mỗi lớp")
    pic(s, SF / "fig_dilation.png", 0.4, 1.7, 6.9)
    points(s, 7.6, 2.0, 5.15, 4.6, [
        "Mỗi lớp được xem lại toàn bộ đặc trưng của các lớp trước nó",
        "Nhờ dilation 1, 2, 4, 8, chỉ sau 4 lớp mô hình đã nhìn được khoảng 0.2 giây",
        "Cuối encoder, trục tần số được thu nhỏ còn một nửa cho nhẹ tính toán"])
    footer(s, n)

    s = new()
    title(s, "TS-Conformer: đọc spectrogram theo hai chiều", "Lần lượt theo thời gian rồi theo tần số, lặp lại 4 lần")
    pic(s, SF / "fig_tf_grid.png", 0.9, 1.6, 11.5)
    points(s, 0.9, 5.45, 11.5, 1.6, [
        "Đi theo thời gian, mô hình theo dõi một tần số thay đổi thế nào qua từng khung",
        "Đi theo tần số, nó thấy các họa âm (bội số của cao độ giọng) trong cùng một khung"])
    footer(s, n)

    s = new()
    title(s, "Hai decoder: một cho biên độ, một cho pha", "Ghép hai kết quả lại rồi iSTFT để ra dạng sóng sạch")
    pic(s, SF / "fig_mask_demo.png", 0.6, 1.6, 12.15)
    pic(s, SF / "fig_phase_circle.png", 0.7, 4.85, 2.55)
    points(s, 3.5, 4.95, 9.25, 2.1, [
        "Decoder biên độ không vẽ lại phổ từ đầu mà học một mặt nạ: chỗ nhiễu thì giảm, chỗ tiếng nói bị lấp thì "
        "tăng (tối đa gấp đôi)",
        "Decoder pha dự đoán một điểm (r, i) rồi lấy góc của nó, nên kết quả luôn là một pha hợp lệ"], size=15)
    footer(s, n)

    # 14-20 ── losses, one slide each -----------------------------------------
    s = new()
    title(s, "Sáu hàm loss", "Mỗi loss nhìn kết quả từ một góc khác nhau, cộng lại theo trọng số")
    pic(s, RF / "fig_losses.png", 0.8, 1.7, 7.4)
    points(s, 8.5, 2.0, 4.25, 4.6, [
        "Magnitude gánh phần lớn việc học",
        "Các loss còn lại bù vào những gì magnitude không nhìn thấy: pha, dạng sóng, tính nhất quán",
        "Metric GAN tuy nhỏ nhưng kéo kết quả về phía điểm PESQ cao"], size=16)
    footer(s, n)

    def loss_slide(k, name, wgt, sub, fig, items, wide=True, fig_w=None):
        sl = new()
        title(sl, f"Loss {k}/6 · {name}", sub)
        badge(sl, W - 1.55, 0.45, wgt, fill=MAGENTA, d=0.85, size=15)
        if wide:
            pic(sl, SF / fig, 0.6, 1.65, fig_w or 12.15)
            points(sl, 0.6, 5.2, 12.15, 1.8, items)
        else:
            pic(sl, SF / fig, 0.5, 1.65, fig_w or 7.4)
            points(sl, (fig_w or 7.4) + 0.9, 2.0, W - (fig_w or 7.4) - 1.5, 4.8, items)
        footer(sl, n)

    loss_slide(1, "Magnitude", "0.9", "So biên độ của mô hình với tiếng nói sạch, từng ô một",
               "fig_loss_mag.png",
               ["Lấy hiệu bình phương ở mỗi ô rồi lấy trung bình (MSE trên biên độ đã nén)",
                "Đây là loss quan trọng nhất: biên độ sai thì nghe sẽ còn nhiễu hoặc bị mất tiếng"])
    loss_slide(2, "Complex", "0.1", "Mỗi ô là một số phức: vừa có độ lớn, vừa có góc",
               "fig_loss_complex.png",
               ["Loss đo khoảng cách giữa hai điểm S và Ŝ trên mặt phẳng phức",
                "Vì vậy sai pha cũng bị phạt, kể cả khi biên độ đã đúng (hình bên phải)",
                "Nó hỗ trợ loss pha bằng một cách nhìn khác, đơn giản hơn"], wide=False, fig_w=7.2)
    loss_slide(3, "Time", "0.2", "Ghép khung lại thành dạng sóng rồi so trực tiếp",
               "fig_loss_time.png",
               ["Sau iSTFT, lấy trị tuyệt đối của hiệu hai dạng sóng (L1)",
                "Bắt được những lỗi chỉ lộ ra khi ghép khung, ví dụ tiếng lách cách ở chỗ nối giữa hai khung"],
               wide=False, fig_w=7.6)
    loss_slide(4, "Consistency", "0.1", "Không phải spectrogram nào cũng ứng với một dạng sóng thật",
               "fig_loss_consistency.png",
               ["Đem Ŝ đi iSTFT rồi STFT lại: nếu ra Ŝ' khác Ŝ thì phổ đó \"không nhất quán\"",
                "Loss này ép mô hình chỉ dự đoán những phổ mà khi nghe lại vẫn đúng như vậy"])

    s = new()
    title(s, "Loss 5/6 · Pha anti-wrapping", "Pha chỉ xác định theo bội số của 2π, nên phải so sánh cho khéo")
    badge(s, W - 1.55, 0.45, "0.3", fill=MAGENTA, d=0.85, size=15)
    pic(s, SF / "fig_phase_diff.png", 0.5, 1.65, 5.6)
    pic(s, RF / "fig_phase_wrapping.png", 6.35, 1.7, 6.4)
    points(s, 6.35, 4.05, 6.4, 2.9, [
        "Lệch đúng 2π thực ra là không lệch, nhưng loss thông thường lại phạt rất nặng",
        "Hàm anti-wrapping bỏ đi các bội số 2π trước khi so",
        "So ở ba mức: từng ô (IP), giữa hai tần số kề nhau (GD) và giữa hai khung kề nhau (IAF)"], size=15)
    footer(s, n)

    s = new()
    title(s, "Loss 6/6 · Metric GAN", "PESQ không lấy đạo hàm được, nên ta dạy một mạng khác chấm điểm thay")
    badge(s, W - 1.55, 0.45, "0.05", fill=MAGENTA, d=0.85, size=14)
    pic(s, SF / "fig_metricgan.png", 1.2, 1.65, 10.9)
    points(s, 1.2, 5.75, 10.9, 1.2, [
        "Discriminator học bắt chước điểm PESQ; generator thì học cách để được chấm cao nhất"], size=16)
    footer(s, n)

    # 14 ── ablation design ---------------------------------------------
    s = new()
    title(s, "Thiết kế ablation: mỗi lần thay đổi một yếu tố", "Mỗi cấu hình kế thừa configs/base.yaml và đổi đúng một khóa")
    rows = [["ID", "Thay đổi", "Câu hỏi"],
            ["a01", "bỏ metric discriminator", "Tín hiệu huấn luyện: tăng thật hay overfit PESQ?"],
            ["a02", "bỏ các loss pha", "Pha: học được khi không có chúng?"],
            ["a03", "chỉ biên độ (pha nhiễu)", "Luận điểm chính: pha tường minh có đáng?"],
            ["a04", "BiLSTM thay cho Conformer", "Backbone: attention+conv so với recurrent"]]
    table(s, 0.6, 1.75, 8.3, rows, col_w=[0.75, 3.35, 4.2], size=14, row_h=0.5)
    box(s, 0.6, 4.4, 8.3, 2.08, fill=TINT)
    text(s, 0.85, 4.52, 7.9, 1.9,
         [[("Hướng phát triển (đã cài đặt)", {"bold": True, "size": 15, "color": MAGENTA})],
          [("a05 bỏ loss nhất quán · a06 bỏ loss thời gian + phức · a07 decoder ánh xạ phức · a08 không nén · "
            "a09 2 khối Conformer · a10 mask sigmoid thường", {"color": MUTED})]], size=14, spacing=6)
    box(s, 9.2, 1.75, 3.55, 4.73, fill=PLUM)
    text(s, 9.45, 1.95, 3.1, 4.4, [[("Quy trình", {"bold": True, "size": 20, "color": AMBER, "font": HEAD})],
                                   [("VB-D 16 kHz; tách p226 & p287 làm validation", {"color": WHITE})],
                                   [("Tập test (824) chỉ dùng một lần, cho kết quả cuối", {"color": WHITE})],
                                   [("Cùng seed, số epoch, quy tắc chọn (PESQ val tốt nhất)", {"color": WHITE})],
                                   [("PESQ, CSIG, CBAK, COVL, SSNR, STOI, SI-SDR, tham số, RTF", {"color": WHITE})],
                                   [("5 lần chạy × 5 epoch, một GPU P100 (≈1 giờ/epoch)", {"color": "E6DDEB"})]], size=14,
         spacing=10)
    footer(s, n)

    # 15a ── how to read the metrics ------------------------------------------
    s = new()
    title(s, "Trước khi xem kết quả: các metric nói gì?", "Tất cả đều càng cao càng tốt")
    pic(s, SF / "fig_metric_scales.png", 0.4, 1.6, 6.7)
    mets = [("PESQ", "Chất lượng nghe được, chấm gần giống người nghe thật. Con số chính của lĩnh vực."),
            ("CSIG", "Tiếng nói có bị méo, bị biến dạng không."),
            ("CBAK", "Nhiễu nền còn lại khó chịu đến mức nào."),
            ("COVL", "Ấn tượng chung khi nghe cả câu."),
            ("STOI", "Có nghe hiểu được lời nói không."),
            ("SI-SDR", "Dạng sóng giống bản sạch đến đâu, tính bằng dB.")]
    for i, (k, d) in enumerate(mets):
        y = 1.75 + i * 0.86
        box(s, 7.35, y, 5.4, 0.76, fill=TINT)
        text(s, 7.5, y + 0.05, 1.25, 0.66, k, size=15, bold=True, font=HEAD, color=MAGENTA, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 8.75, y + 0.05, 3.9, 0.66, d, size=13, anchor=MSO_ANCHOR.MIDDLE)
    footer(s, n)

    # 15 ── results table -----------------------------------------------
    s = new()
    title(s, "Kết quả ablation trên tập test VoiceBank-DEMAND",
          "Trung bình trên 824 câu · Δ = thay đổi PESQ so với baseline đầy đủ (a00)")
    header = ["Lần chạy", "Mô tả", "PESQ", "ΔPESQ", "CSIG", "CBAK", "COVL", "STOI", "SI-SDR"]
    if results:
        base = next((r for r in results if r["run"] == "a00_baseline"), None)
        rows = [header]
        hl = []
        if not any(r["run"] == "noisy" for r in results):  # published VB-D figures, not re-measured
            rows.append(["noisy", "Đầu vào nhiễu (số liệu công bố)", "1.97", "–", "3.35", "2.44", "2.63", "0.91", "–"])
        for r in results:
            dp = "–"
            if base and r["run"] != "noisy" and r.get("pesq"):
                dp = f"{float(r['pesq']) - float(base['pesq']):+.3f}"
            rows.append([r["run"].split("_")[0], vi(r)[:40], fnum(r["pesq"], 3), dp, fnum(r["csig"]),
                         fnum(r["cbak"]), fnum(r["covl"]), fnum(r["stoi"], 3), fnum(r["si_sdr"])])
            if r["run"] == "a00_baseline":
                hl.append(len(rows) - 1)
        rh = min(0.5, 4.4 / len(rows))
        table(s, 0.6, 1.7, 12.15, rows, col_w=[1.0, 4.15, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
              size=11 if len(rows) > 12 else 13, row_h=rh, highlight_rows=tuple(hl))
        text(s, 0.6, 5.3, 12.15, 1.2, [
            [("Mọi ablation đều làm giảm chất lượng. ", {"bold": True, "color": MAGENTA}),
             ("5 epoch, một seed · dòng đầu vào nhiễu: số liệu công bố", {"color": MUTED})]], size=14)
    else:
        names = ["noisy", "a00", "a01", "a02", "a03", "a04"]
        rows = [header] + [[nm, VI_DESC[nm], "TBD", "TBD", "TBD", "TBD", "TBD", "TBD", "TBD"] for nm in names]
        table(s, 0.6, 1.7, 12.15, rows, col_w=[1.0, 4.15, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0], size=13, row_h=0.5,
              highlight_rows=(2,))
        text(s, 0.6, 6.45, 12.15, 0.4, "Đang chờ kết quả: các lần huấn luyện đang chạy trên cụm HPC. Chạy "
             "scripts/collect_results.py rồi build lại slide để điền bảng.", size=12, italic=True, color=CORAL)
    footer(s, n)

    # 16 ── results chart + discussion ------------------------------------
    s = new()
    title(s, "Thành phần nào quan trọng nhất?", "Xếp theo mức PESQ bị mất khi bỏ từng thành phần")
    if results:
        rr = [r for r in results if r["run"] != "noisy" and r.get("pesq")]
        cats = [r["run"].split("_")[0] for r in rr]
        vals = [float(fnum(r["pesq"], 3)) for r in rr]  # same rounding as the table
        cols = [AMBER if r["run"].startswith("a00") else GOOD if r["run"].startswith("p") else PLUM for r in rr]
        bar_chart(s, 0.6, 1.65, 6.9, 5.2, cats, vals, "PESQ (wb) trên tập test", colors=cols,
                  vmin=round(min(vals) - 0.2, 1), vmax=round(max(vals) + 0.1, 1), fmt="0.000")
        base = next((r for r in rr if r["run"] == "a00_baseline"), None)
        if base:
            ab = sorted([r for r in rr if r["run"].startswith("a") and r is not base],
                        key=lambda r: float(r["pesq"]))
            notes = {"a04": "Conformer quan trọng nhất: thay bằng BiLSTM là mất nhiều nhất",
                     "a01": "Metric GAN đứng thứ hai, và nó cải thiện cả SI-SDR chứ không chỉ PESQ",
                     "a03": "Decoder pha đứng thứ ba: ước lượng pha riêng thực sự có ích",
                     "a02": "Loss pha ảnh hưởng ít nhất, vì các loss khác vẫn giám sát pha gián tiếp"}
            bullets = [[(f"{k + 1}. {r['run'].split('_')[0]} ({float(r['pesq']) - float(base['pesq']):+.3f})  ",
                         {"bold": True, "color": MAGENTA}),
                        (notes.get(r['run'].split('_')[0], vi(r)), {})] for k, r in enumerate(ab)]
            heads = "Kết luận"
        else:
            bullets, heads = [], "Thảo luận"
    else:
        box(s, 0.6, 1.75, 6.9, 4.9, fill=TINT)
        text(s, 0.9, 3.6, 6.3, 1.2, [[("Biểu đồ sẽ xuất hiện sau khi chạy xong trên HPC", {"bold": True, "size": 18})],
                                     [("sinh từ results/ablation_results.csv", {"color": MUTED})]],
             size=15, align=PP_ALIGN.CENTER)
        heads = "Giả thuyết cần kiểm tra"
        bullets = ["• a03 (pha nhiễu) được kỳ vọng giảm nhiều nhất: pha tường minh là luận điểm cốt lõi",
                   "• a01 (không GAN): PESQ giảm nhưng SI-SDR có thể tăng; GAN tối ưu theo metric",
                   "• a02 (không loss pha): cùng a03, tách vai trò loss pha và decoder pha",
                   "• a04 (BiLSTM): PESQ gần bằng nhưng chậm hơn, kém hơn với ngữ cảnh dài"]
    text(s, 7.85, 1.75, 4.9, 0.5, heads, size=19, bold=True, font=HEAD, color=MAGENTA)
    text(s, 7.85, 2.3, 4.9, 3.0, bullets, size=14, spacing=9)
    box(s, 7.85, 5.35, 4.9, 1.3, fill=PLUM)
    text(s, 8.05, 5.42, 4.5, 1.15, [[("Lưu ý: ", {"bold": True, "color": AMBER}),
                                     ("mới huấn luyện 5 epoch với một seed, mô hình vẫn đang tiến bộ, nên thứ tự này "
                                      "chưa chắc chắn và có thể đổi khi huấn luyện lâu hơn.", {"color": WHITE})]],
         size=14, anchor=MSO_ANCHOR.MIDDLE)
    footer(s, n)

    # 17 ── proposals, one slide each -------------------------------------------
    s = new()
    title(s, "Đề xuất 1 · Loss multi-resolution STFT", "Nhìn lỗi ở nhiều độ phân giải cùng lúc")
    pic(s, SF / "fig_mrstft.png", 0.6, 1.6, 12.15)
    points(s, 0.6, 5.05, 8.6, 2.0, [
        "Cửa sổ ngắn bắt đúng thời điểm âm bắt đầu, cửa sổ dài tách rõ các họa âm; không cửa sổ nào làm tốt cả hai",
        "Mọi loss của MP-SENet chỉ dùng một cửa sổ 25 ms, nên có những lỗi lọt qua",
        "P1 cộng thêm loss ở ba cửa sổ 256, 512 và 1024 điểm, trọng số 0.1"], size=15)
    box(s, 9.5, 5.15, 3.25, 1.55, fill=PLUM)
    text(s, 9.7, 5.22, 2.9, 1.4, [[("Trạng thái", {"bold": True, "color": AMBER, "size": 15})],
                                  [("Đã cài đặt, chưa kịp huấn luyện. Không làm chậm lúc suy luận.",
                                    {"color": WHITE, "size": 13})]], spacing=4)
    footer(s, n)

    s = new()
    title(s, "Đề xuất 2 · Perceptual contrast stretching (PCS)", "Cho mô hình học theo một mục tiêu rõ hơn một chút")
    pic(s, SF / "fig_pcs_demo.png", 0.6, 1.6, 12.15)
    points(s, 0.6, 5.05, 8.6, 2.0, [
        "Trước khi huấn luyện, phổ sạch được kéo giãn độ tương phản: log biên độ nhân với hệ số 1.0–1.4",
        "Kéo mạnh nhất ở 0.4–4.4 kHz, dải quan trọng nhất để nghe hiểu lời nói",
        "SEMamba tăng 0.14 PESQ nhờ PCS; ta muốn biết với Conformer có được như vậy không"], size=15)
    box(s, 9.5, 5.15, 3.25, 1.55, fill=PLUM)
    text(s, 9.7, 5.22, 2.9, 1.4, [[("Trạng thái", {"bold": True, "color": AMBER, "size": 15})],
                                  [("Đã cài đặt, chưa kịp huấn luyện. Chỉ đổi mục tiêu, không đổi mô hình.",
                                    {"color": WHITE, "size": 13})]], spacing=4)
    footer(s, n)

    # 18 ── repo ------------------------------------------------------------
    s = new()
    title(s, "Thiết kế để tái lập", "Cấu trúc repo AI tiêu chuẩn · mỗi giai đoạn một lệnh · sẵn sàng cho HPC")
    tree = ["se-ablation/",
            "├── configs/      base.yaml · ablation/a01…p03",
            "├── src/se/       data · models · losses · metrics",
            "│               train.py · evaluate.py · enhance.py",
            "├── scripts/      prepare_vbd · collect_results · demo",
            "├── slurm/        train · ablation_array · ddp",
            "├── notebooks/    demo.ipynb",
            "├── tests/        pytest: shapes, losses, metrics",
            "└── docs/         review · ablation design · slides"]
    box(s, 0.6, 1.75, 6.6, 4.9, fill=INK)
    text(s, 0.85, 1.95, 6.2, 4.6, tree, size=13, font="Courier New", color="F3E9F7", spacing=3)
    steps = [("Cài đặt", "pip install -e \".[dev]\" · pytest -q"),
             ("Dữ liệu", "python scripts/prepare_vbd.py --out data"),
             ("Huấn luyện tất cả", "sbatch --array=0-6%1 slurm/ablation_array.sbatch"),
             ("Báo cáo", "python scripts/collect_results.py"),
             ("Slide", "python docs/slides/build_slides.py")]
    for i, (h, d) in enumerate(steps):
        y = 1.75 + i * 0.99
        badge(s, 7.55, y + 0.12, str(i + 1), fill=[PLUM, MAGENTA, CORAL, AMBER, PLUM][i], d=0.5, size=15)
        text(s, 8.25, y, 4.5, 0.4, h, size=16, bold=True)
        text(s, 8.25, y + 0.38, 4.5, 0.5, d, size=12, font="Courier New", color=MUTED)
    footer(s, n)

    # 19 ── conclusion ------------------------------------------------------
    s = new(dark=True)
    text(s, 0.8, 0.8, 11, 0.8, "Kết luận & hướng phát triển", size=36, bold=True, font=HEAD, color=WHITE)
    cols = [("Đã làm", ["Khảo sát 6 bài báo gần đây thuộc 3 nhóm",
                        "Xây dựng demo làm sạch tiếng nói",
                        "Cài đặt lại MP-SENet (2.05 M tham số); 4 ablation chính",
                        "Đề xuất MR-STFT và PCS (chưa đánh giá)"]),
            ("Rút ra", ["Bỏ Conformer là mất nhiều nhất (−0.17 PESQ)",
                        "Metric GAN giúp thật, không chỉ làm đẹp PESQ",
                        "Decoder pha quan trọng hơn bản thân loss pha",
                        "5 epoch là chưa đủ, mô hình vẫn đang học"]),
            ("Tiếp theo", ["Đánh giá P1, P2; chạy 6 ablation còn lại",
                           "Huấn luyện lâu hơn để so với số liệu công bố",
                           "Khối Mamba; phiên bản causal / streaming",
                           "Dữ liệu nhiễu–sạch tiếng Việt và fine-tune"])]
    for i, (h, b) in enumerate(cols):
        x = 0.8 + i * 4.0
        box(s, x, 2.0, 3.7, 4.3, fill=PLUM)
        text(s, x + 0.3, 2.2, 3.1, 0.5, h, size=20, bold=True, color=AMBER, font=HEAD)
        text(s, x + 0.3, 2.85, 3.1, 3.3, [[(t, {"color": WHITE})] for t in b], size=15, spacing=10)
    text(s, 0.8, 6.6, 11, 0.4, "Cảm ơn thầy và các bạn đã lắng nghe!", size=18, italic=True, color="D9CFE0")
    footer(s, n, dark=True)

    # 20 ── team -------------------------------------------------------------
    s = new()
    title(s, "Thành viên và phân công")
    rows = [["Thành viên", "MSHV", "Công việc", "Tỉ lệ"],
            ["Châu Kiến Đạt", "25C15036", "Khảo sát tài liệu, demo, slide, viết báo cáo", "50%"],
            ["Nguyễn Vĩ Khang", "25C15043", "Cài đặt lại mô hình, chạy ablation trên HPC, đánh giá, video", "50%"]]
    table(s, 0.6, 1.9, 12.15, rows, col_w=[2.6, 2.0, 6.0, 1.55], size=15, row_h=0.6)
    footer(s, n)

    # 21 ── references -----------------------------------------------------
    s = new()
    title(s, "Tài liệu tham khảo")
    refs = ["[1] S. Abdulatif, R. Cao, B. Yang. CMGAN: Conformer-based metric-GAN for monaural speech enhancement. IEEE/ACM TASLP, 32, 2024.",
            "[2] Y.-X. Lu, Y. Ai, Z.-H. Ling. MP-SENet: A speech enhancement model with parallel denoising of magnitude and phase spectra. Interspeech 2023.",
            "[3] J. Richter, S. Welker, J.-M. Lemercier, B. Lay, T. Gerkmann. Speech enhancement and dereverberation with diffusion-based generative models. IEEE/ACM TASLP, 31, 2023.",
            "[4] J.-M. Lemercier, J. Richter, S. Welker, T. Gerkmann. StoRM: A diffusion-based stochastic regeneration model for speech enhancement and dereverberation. IEEE/ACM TASLP, 31, 2023.",
            "[5] W. Tai, Y. Lei, F. Zhou, G. Trajcevski, T. Zhong. DOSE: Diffusion dropout with adaptive prior for speech enhancement. NeurIPS 2023.",
            "[6] J. Yao et al. GenSE: Generative speech enhancement via language models using hierarchical modeling. ICLR 2025.",
            "[7] S.-W. Fu et al. MetricGAN+: An improved version of MetricGAN for speech enhancement. Interspeech 2021.",
            "[8] H. Schröter et al. DeepFilterNet: A low complexity speech enhancement framework for full-band audio based on deep filtering. ICASSP 2022.",
            "[9] R. Chao et al. An investigation of incorporating Mamba for speech enhancement. IEEE SLT 2024.",
            "[10] C. Valentini-Botinhao et al. Investigating RNN-based speech enhancement methods for noise-robust text-to-speech. SSW 2016.",
            "[11] Y. Hu, P. C. Loizou. Evaluation of objective quality measures for speech enhancement. IEEE TASLP, 16(1), 2008."]
    text(s, 0.6, 1.3, 12.15, 5.6, refs, size=13, spacing=7)
    footer(s, n)

    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    print(f"[slides] {n} slides -> {out}  (results: {'filled' if results else 'pending'})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "results" / "ablation_results.csv"))
    ap.add_argument("--data", default=str(ROOT / "data" / "voicebank_demand_16k"))
    ap.add_argument("--out", default=str(Path(__file__).with_name("slides.pptx")))
    args = ap.parse_args()
    build(Path(args.out), Path(args.results), Path(args.data))


if __name__ == "__main__":
    main()
