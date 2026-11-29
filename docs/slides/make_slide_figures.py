"""Explanatory figures for the architecture and loss slides (docs/slides/figures/*.png).

    python docs/slides/make_slide_figures.py

Called automatically by build_slides.py. Labels are in Vietnamese; colours match the deck.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "report"))
import make_figures as mf  # noqa: E402  (palette, rcParams, diagram helpers)
from make_figures import AMBER, CORAL, GREY, INK, MAGENTA, MUTED, PLUM, TINT, canvas, link, node  # noqa: E402

plt = mf.plt
OUT = HERE / "figures"


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ signals
def _signals(sr=16000, seconds=1.6, seed=3):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    f0 = 140 + 25 * np.sin(2 * np.pi * 1.3 * t)
    ph = 2 * np.pi * np.cumsum(f0) / sr
    env = np.clip(np.sin(2 * np.pi * 2.2 * t) + 0.3, 0, None)
    clean = sum(np.sin(k * ph) / k for k in range(1, 25)) * env * 0.1
    noise = 0.05 * np.convolve(rng.standard_normal(len(t)), np.ones(6) / 6, "same")
    return t, clean, clean + noise


def _stft(x, n_fft=400, hop=100):
    win = np.hanning(n_fft)
    frames = [x[i:i + n_fft] * win for i in range(0, len(x) - n_fft, hop)]
    return np.fft.rfft(np.array(frames), axis=1).T  # (F, T)


def _between(fig, a, b, label, size=24):
    """Put a symbol centred in the gap between two axes (figure coordinates)."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    inv = fig.transFigure.inverted()
    pa = a.get_position()
    x1 = inv.transform(a.get_tightbbox(r))[1][0]   # right edge of a, incl. tick labels
    x0 = inv.transform(b.get_tightbbox(r))[0][0]   # left edge of b, incl. y-label
    fig.text((x1 + x0) / 2, (pa.y0 + pa.y1) / 2, label, fontsize=size, fontweight="bold", color=INK,
             ha="center", va="center")


def _spec(ax, img, title, cmap="magma", vmin=None, vmax=None):
    ax.imshow(img, origin="lower", aspect="auto", cmap=cmap, vmin=vmin, vmax=vmax,
              extent=[0, img.shape[1] * 100 / 16000, 0, 8])
    ax.set_title(title, fontsize=12)
    ax.set_xlabel("thời gian (s)", fontsize=10)
    ax.tick_params(labelsize=9)


# ------------------------------------------------------------ architecture
def fig_input():
    """Noisy waveform -> STFT -> compressed magnitude and phase (the two input channels)."""
    t, _, noisy = _signals()
    Y = _stft(noisy)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0), gridspec_kw={"width_ratios": [1, 1.15, 1.15]})
    axes[0].plot(t, noisy, color=PLUM, lw=0.6)
    axes[0].set_title("Dạng sóng nhiễu y", fontsize=12)
    axes[0].set_xlabel("thời gian (s)", fontsize=10)
    axes[0].set_yticks([])
    axes[0].tick_params(labelsize=9)
    _spec(axes[1], np.abs(Y) ** 0.3, "Kênh 1: biên độ nén |Y|^0.3")
    axes[1].set_ylabel("tần số (kHz)", fontsize=10)
    _spec(axes[2], np.angle(Y), "Kênh 2: pha ∠Y", cmap="twilight")
    axes[2].set_yticks([])
    fig.tight_layout(w_pad=4.5)
    _between(fig, axes[0], axes[1], "→", size=26)
    save(fig, "fig_input.png")


def fig_dilation():
    """Receptive field of the dilated DenseBlock along time (kernel 3, dilations 1, 2, 4, 8)."""
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    n = 33
    xs = np.arange(n)
    dil = [1, 2, 4, 8]
    cols = [PLUM, MAGENTA, CORAL, AMBER]
    centre = n // 2
    active = {centre}
    for lvl in range(4, -1, -1):
        y = lvl
        ax.scatter(xs, [y] * n, s=14, color="#D9CFE0", zorder=1)
        if lvl == 0:
            break
        d = dil[lvl - 1]
        nxt = set()
        for c in active:
            for k in (-d, 0, d):
                ax.plot([c, c + k], [y, y - 1], color=cols[lvl - 1], lw=1.2, alpha=0.9, zorder=2)
                nxt.add(c + k)
        ax.scatter(sorted(active), [y] * len(active), s=26, color=cols[lvl - 1], zorder=3)
        active = nxt
    ax.scatter(sorted(active), [0] * len(active), s=26, color=INK, zorder=3)
    for lvl, d in enumerate(dil, 1):
        ax.text(-1.2, lvl, f"lớp {lvl}\n(d = {d})", ha="right", va="center", fontsize=9.5, color=cols[lvl - 1])
    ax.text(-1.2, 0, "đầu vào", ha="right", va="center", fontsize=9.5, color=INK)
    lo, hi = min(active), max(active)
    ax.annotate("", (lo - 0.3, -0.55), (hi + 0.3, -0.55), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.2))
    ax.text(centre, -0.95, "vùng nhìn: 31 khung ≈ 0.2 s", ha="center", fontsize=10.5, color=INK, fontweight="bold")
    ax.set_xlim(-6.5, n)
    ax.set_ylim(-1.3, 4.5)
    ax.axis("off")
    save(fig, "fig_dilation.png")


def fig_tf_grid():
    """Time-Conformer reads each frequency row as a sequence; frequency-Conformer reads each frame column."""
    T, F = 14, 8
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.3))
    for ax, mode in zip(axes, ("time", "freq")):
        for i in range(T):
            for j in range(F):
                hit = (mode == "time" and j == 3) or (mode == "freq" and i == 6)
                fc = (MAGENTA if mode == "time" else PLUM) if hit else TINT
                ax.add_patch(plt.Rectangle((i, j), 0.92, 0.92, fc=fc, ec="white"))
        if mode == "time":
            ax.annotate("", (T + 0.6, 3.45), (-0.6, 3.45), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.8))
            ax.set_title("Conformer thời gian: mỗi bin tần số là một chuỗi T khung", fontsize=11.5)
        else:
            ax.annotate("", (6.45, F + 0.6), (6.45, -0.6), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.8))
            ax.set_title("Conformer tần số: mỗi khung là một chuỗi F bin", fontsize=11.5)
        ax.set_xlim(-1, T + 1)
        ax.set_ylim(-1, F + 1)
        ax.set_xlabel("thời gian (khung)", fontsize=10)
        ax.set_ylabel("tần số (bin)", fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
    fig.tight_layout(w_pad=3)
    save(fig, "fig_tf_grid.png")


def fig_mask_demo():
    """Noisy compressed magnitude x mask = enhanced compressed magnitude."""
    _, clean, noisy = _signals()
    C, Y = np.abs(_stft(clean)) ** 0.3, np.abs(_stft(noisy)) ** 0.3
    mask = np.clip(C / (Y + 1e-8), 0, 2)
    vmax = float(np.percentile(Y, 99.5))
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0))
    _spec(axes[0], Y, "Biên độ nhiễu |Y|^0.3", vmin=0, vmax=vmax)
    axes[0].set_ylabel("tần số (kHz)", fontsize=10)
    axes[1].imshow(mask, origin="lower", aspect="auto", cmap="RdYlGn", vmin=0, vmax=2,
                        extent=[0, mask.shape[1] * 100 / 16000, 0, 8])
    axes[1].set_title("Mask (0 = bỏ, 1 = giữ, 2 = khuếch đại)", fontsize=12)
    axes[1].set_xlabel("thời gian (s)", fontsize=10)
    axes[1].tick_params(labelsize=9)
    _spec(axes[2], Y * mask, "Biên độ tăng cường |Ŝ|^0.3", vmin=0, vmax=vmax)
    for ax in axes[1:]:
        ax.set_yticks([])
    fig.tight_layout(w_pad=4.0)
    _between(fig, axes[0], axes[1], "×", size=28)
    _between(fig, axes[1], axes[2], "=", size=28)
    save(fig, "fig_mask_demo.png")


def fig_phase_circle():
    """The phase decoder predicts (r, i); the phase is the angle of that point, always valid."""
    fig, ax = plt.subplots(figsize=(4.0, 3.6))
    th = np.linspace(0, 2 * np.pi, 300)
    ax.plot(np.cos(th), np.sin(th), color=GREY, lw=1.4)
    ax.axhline(0, color="#D9CFE0", lw=1)
    ax.axvline(0, color="#D9CFE0", lw=1)
    r, i = -0.55, 0.62
    ang = np.arctan2(i, r)
    ax.annotate("", (r, i), (0, 0), arrowprops=dict(arrowstyle="-|>", color=AMBER, lw=2.4))
    arc = np.linspace(0, ang, 80)
    ax.plot(0.28 * np.cos(arc), 0.28 * np.sin(arc), color=CORAL, lw=2)
    ax.plot([r, r], [0, i], color=MUTED, ls=":", lw=1.2)
    ax.plot([0, r], [i, i], color=MUTED, ls=":", lw=1.2)
    ax.scatter([r], [i], color=AMBER, s=50, zorder=3)
    ax.text(r - 0.05, i + 0.12, "(r, i)", fontsize=12, fontweight="bold", color=INK, ha="center")
    ax.text(0.32, 0.36, "∠Ŝ = atan2(i, r)", fontsize=11.5, color=CORAL, fontweight="bold")
    ax.text(1.12, -0.12, "r", fontsize=11, color=MUTED)
    ax.text(0.05, 1.1, "i", fontsize=11, color=MUTED)
    ax.set_xlim(-1.3, 1.6)
    ax.set_ylim(-1.25, 1.3)
    ax.set_aspect("equal")
    ax.axis("off")
    save(fig, "fig_phase_circle.png")


# ------------------------------------------------------------------- losses
def _pill(ax, x, y, w, h, label, fc, tc="white", fs=10):
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.18", fc=fc, ec="none",
                                zorder=4))
    ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", color=tc, fontsize=fs, fontweight="bold",
            zorder=5, linespacing=1.25)


def _cmp(ax, p, q, color=INK):
    ax.annotate("", q, p, arrowprops=dict(arrowstyle="<->", color=color, lw=1.5, ls="--"), zorder=3)


def _istft(Z, n_fft=400, hop=100, length=None):
    win = np.hanning(n_fft)
    frames = np.fft.irfft(Z.T, n=n_fft, axis=1) * win
    out = np.zeros(hop * (frames.shape[0] - 1) + n_fft)
    norm = np.zeros_like(out)
    for k, fr in enumerate(frames):
        out[k * hop:k * hop + n_fft] += fr
        norm[k * hop:k * hop + n_fft] += win ** 2
    out /= np.maximum(norm, 1e-8)
    return out[:length] if length else out


def _estimate():
    """A plausible imperfect model output: clean spectrum with some residual noise and smearing."""
    t, clean, noisy = _signals()
    C, Y = _stft(clean), _stft(noisy)
    rng = np.random.default_rng(7)
    mask = np.clip(np.abs(C) / (np.abs(Y) + 1e-8), 0, 2)
    mask = np.clip(mask + 0.18 * rng.standard_normal(mask.shape), 0, 2)
    S_hat = mask * np.abs(Y) * np.exp(1j * (np.angle(C) + 0.35 * rng.standard_normal(C.shape)))
    return t, clean, C, S_hat


def fig_loss_mag():
    _, _, C, S_hat = _estimate()
    A, B = np.abs(C) ** 0.3, np.abs(S_hat) ** 0.3
    vmax = float(np.percentile(A, 99.5))
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0))
    _spec(axes[0], A, "Sạch |S|^0.3", vmin=0, vmax=vmax)
    axes[0].set_ylabel("tần số (kHz)", fontsize=10)
    _spec(axes[1], B, "Mô hình |Ŝ|^0.3", vmin=0, vmax=vmax)
    _spec(axes[2], (A - B) ** 2, "Sai số bình phương từng ô", cmap="Reds", vmin=0,
          vmax=float(np.percentile((A - B) ** 2, 99)))
    for ax in axes[1:]:
        ax.set_yticks([])
    fig.tight_layout(w_pad=4.0)
    _between(fig, axes[0], axes[1], "vs", size=16)
    _between(fig, axes[1], axes[2], "→", size=24)
    save(fig, "fig_loss_mag.png")


def fig_loss_complex():
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.9))
    cases = [((0.75, 0.45), (0.45, 0.62), "Sai cả biên độ lẫn pha"),
             ((0.8, 0.35), (0.25, 0.83), "Biên độ đúng, chỉ sai pha")]
    for ax, (S, H, ttl) in zip(axes, cases):
        th = np.linspace(0, 2 * np.pi, 200)
        ax.axhline(0, color="#D9CFE0", lw=1)
        ax.axvline(0, color="#D9CFE0", lw=1)
        rad = np.hypot(*S)
        ax.plot(rad * np.cos(th), rad * np.sin(th), color="#E6DDEB", lw=1, ls=":")
        ax.annotate("", S, (0, 0), arrowprops=dict(arrowstyle="-|>", color=PLUM, lw=2.4))
        ax.annotate("", H, (0, 0), arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=2.4))
        ax.annotate("", H, S, arrowprops=dict(arrowstyle="<->", color=AMBER, lw=2.2, ls="--"))
        ax.text(S[0] + 0.04, S[1] - 0.07, "S (sạch)", color=PLUM, fontsize=11, fontweight="bold")
        ax.text(H[0] - 0.05, H[1] + 0.06, "Ŝ (mô hình)", color=CORAL, fontsize=11, fontweight="bold", ha="right")
        mid = ((S[0] + H[0]) / 2 + 0.05, (S[1] + H[1]) / 2 + 0.03)
        ax.text(*mid, "khoảng cách\nbị phạt", color="#B7791F", fontsize=10, fontweight="bold")
        ax.set_title(ttl, fontsize=12)
        ax.set_xlim(-0.15, 1.15)
        ax.set_ylim(-0.15, 1.05)
        ax.set_aspect("equal")
        ax.set_xlabel("phần thực", fontsize=10)
        ax.set_ylabel("phần ảo", fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.tight_layout(w_pad=3)
    save(fig, "fig_loss_complex.png")


def fig_loss_time():
    t, clean, C, S_hat = _estimate()
    est = _istft(S_hat, length=len(clean))
    sr = 16000
    a, b = int(0.62 * sr), int(0.66 * sr)
    tt = t[a:b] * 1000
    fig, ax = plt.subplots(figsize=(9, 3.2))
    ax.fill_between(tt, clean[a:b], est[a:b], color=AMBER, alpha=0.45, label="|s − ŝ| (phần bị phạt)")
    ax.plot(tt, clean[a:b], color=PLUM, lw=2, label="s (sạch)")
    ax.plot(tt, est[a:b], color=CORAL, lw=1.6, ls="--", label="ŝ (mô hình)")
    ax.set_xlabel("thời gian (ms)", fontsize=10)
    ax.set_yticks([])
    ax.legend(frameon=False, fontsize=10.5, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.2))
    ax.set_title("Phóng to 40 ms dạng sóng", fontsize=12, loc="left")
    save(fig, "fig_loss_time.png")


def fig_loss_consistency():
    t, clean, C, S_hat = _estimate()
    S_re = _stft(_istft(S_hat, length=len(clean)))
    n = min(S_hat.shape[1], S_re.shape[1])
    A, B = np.abs(S_hat[:, :n]) ** 0.3, np.abs(S_re[:, :n]) ** 0.3
    vmax = float(np.percentile(A, 99.5))
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0))
    _spec(axes[0], A, "Ŝ mô hình dự đoán", vmin=0, vmax=vmax)
    axes[0].set_ylabel("tần số (kHz)", fontsize=10)
    _spec(axes[1], B, "Ŝ' = STFT(iSTFT(Ŝ))", vmin=0, vmax=vmax)
    D = np.abs(S_hat[:, :n] - S_re[:, :n])
    _spec(axes[2], D, "|Ŝ − Ŝ'|: phần không nhất quán", cmap="Reds", vmin=0, vmax=float(np.percentile(D, 99.5)))
    for ax in axes[1:]:
        ax.set_yticks([])
    fig.tight_layout(w_pad=4.0)
    _between(fig, axes[0], axes[1], "→", size=24)
    _between(fig, axes[1], axes[2], "→", size=24)
    save(fig, "fig_loss_consistency.png")


def fig_phase_diff():
    """IP compares each bin; GD compares neighbours along frequency; IAF compares neighbours along time."""
    rng = np.random.default_rng(1)
    T, F = 9, 6
    pha = rng.uniform(-np.pi, np.pi, (F, T))
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    ax.imshow(pha, origin="lower", cmap="twilight", aspect="equal", extent=[0, T, 0, F], vmin=-np.pi, vmax=np.pi)
    for i in range(T + 1):
        ax.axvline(i, color="white", lw=1.2)
    for j in range(F + 1):
        ax.axhline(j, color="white", lw=1.2)
    ax.add_patch(plt.Rectangle((1, 3), 1, 1, fill=False, ec=CORAL, lw=3))
    ax.text(1.5, 4.35, "IP", ha="center", fontsize=12, fontweight="bold", color=CORAL)
    ax.annotate("", (4.5, 3.75), (4.5, 1.25), arrowprops=dict(arrowstyle="<->", color=AMBER, lw=3))
    ax.text(4.95, 2.5, "GD", fontsize=12, fontweight="bold", color=AMBER, va="center")
    ax.annotate("", (8.75, 4.5), (6.25, 4.5), arrowprops=dict(arrowstyle="<->", color=MAGENTA, lw=3))
    ax.text(7.5, 4.95, "IAF", fontsize=12, fontweight="bold", color=MAGENTA, ha="center")
    ax.set_xlabel("thời gian (khung)", fontsize=10)
    ax.set_ylabel("tần số (bin)", fontsize=10)
    ax.set_xticks([])
    ax.set_yticks([])
    save(fig, "fig_phase_diff.png")


def fig_metricgan():
    """The discriminator learns to predict PESQ; the generator is trained to make that prediction 1."""
    fig, ax = canvas(11, 3.9, (0, 11), (0, 3.9))
    node(ax, 0.2, 2.45, 1.6, 0.8, "S sạch", fc=TINT, tc=INK, fs=11)
    node(ax, 0.2, 1.2, 1.6, 0.8, "Ŝ dự đoán", fc=PLUM, fs=11)
    node(ax, 2.7, 1.6, 2.0, 1.25, "Discriminator D", "mạng CNN nhỏ", fc=MAGENTA, fs=11)
    node(ax, 5.6, 1.75, 2.0, 0.95, "D(S, Ŝ)", "điểm dự đoán", fc=TINT, tc=INK, fs=11)
    node(ax, 0.2, 0.0, 2.6, 0.75, "PESQ(s, ŝ) trên CPU", fc=GREY, tc=INK, fs=10.5)
    node(ax, 3.4, 0.0, 2.6, 0.75, "Q = (PESQ − 1) / 3.5", fc=AMBER, tc=INK, fs=10.5)
    link(ax, (1.82, 2.85), (2.68, 2.45))
    link(ax, (1.82, 1.6), (2.68, 2.0))
    link(ax, (4.72, 2.22), (5.58, 2.22))
    link(ax, (2.82, 0.38), (3.38, 0.38))
    _cmp(ax, (6.02, 0.55), (6.6, 1.73), color=AMBER)
    _pill(ax, 6.75, 0.7, 2.5, 0.62, "D học: D(S, Ŝ) ≈ Q\nD(S, S) ≈ 1", AMBER, tc=INK, fs=9.5)
    ax.annotate("", (1.0, 2.02), (7.6, 2.72), arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=1.8,
                                                             connectionstyle="arc3,rad=0.35"))
    _pill(ax, 7.75, 2.5, 3.15, 0.7, "Generator học: đẩy D(S, Ŝ) → 1\n(điểm PESQ cao nhất)", CORAL, fs=9.5)
    save(fig, "fig_metricgan.png")


def fig_metric_scales():
    """Each metric on its own scale: noisy input (published) vs our baseline a00."""
    import csv
    ours = {"pesq": 3.172, "csig": 4.446, "cbak": 3.743, "covl": 3.871, "stoi": 0.949, "si_sdr": 19.12}
    res = HERE.parents[1] / "results" / "ablation_results.csv"
    if res.exists():
        with open(res, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["run"] == "a00_baseline":
                    ours = {k: float(r[k]) for k in ours}
    rows = [("PESQ", 1, 4.5, 1.97, ours["pesq"], "{:.2f}"), ("CSIG", 1, 5, 3.35, ours["csig"], "{:.2f}"),
            ("CBAK", 1, 5, 2.44, ours["cbak"], "{:.2f}"), ("COVL", 1, 5, 2.63, ours["covl"], "{:.2f}"),
            ("STOI", 0, 1, 0.91, ours["stoi"], "{:.3f}"), ("SI-SDR (dB)", 0, 25, None, ours["si_sdr"], "{:.1f}")]
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for k, (name, lo, hi, noisy, val, fmt) in enumerate(rows):
        y = len(rows) - 1 - k
        ax.plot([0, 1], [y, y], color="#E6DDEB", lw=9, solid_capstyle="round", zorder=1)
        if noisy is not None:
            xn = (noisy - lo) / (hi - lo)
            ax.scatter([xn], [y], s=90, color=GREY, zorder=3)
            ax.text(xn, y - 0.36, fmt.format(noisy), ha="center", fontsize=9, color=MUTED)
            ax.annotate("", ((val - lo) / (hi - lo) - 0.015, y), (xn + 0.015, y),
                        arrowprops=dict(arrowstyle="-|>", color=mf.GOOD, lw=1.6), zorder=2)
        xv = (val - lo) / (hi - lo)
        ax.scatter([xv], [y], s=110, color=mf.GOOD, zorder=4)
        ax.text(xv, y + 0.24, fmt.format(val), ha="center", fontsize=10, color=mf.GOOD, fontweight="bold")
        ax.text(-0.04, y, name, ha="right", va="center", fontsize=11, fontweight="bold", color=INK)
        xn_ = (noisy - lo) / (hi - lo) if noisy is not None else None
        if xn_ is None or xn_ > 0.1:
            ax.text(0, y - 0.36, f"{lo:g}", ha="center", fontsize=8.5, color=MUTED)
        if xn_ is None or xn_ < 0.88:
            ax.text(1, y - 0.36, f"{hi:g}", ha="center", fontsize=8.5, color=MUTED)
    ax.scatter([], [], s=80, color=GREY, label="đầu vào nhiễu (số liệu công bố)")
    ax.scatter([], [], s=80, color=mf.GOOD, label="baseline của nhóm (5 epoch)")
    ax.legend(frameon=False, fontsize=9.5, loc="upper center", bbox_to_anchor=(0.45, 1.12), ncol=2)
    ax.set_xlim(-0.32, 1.05)
    ax.set_ylim(-0.75, len(rows) - 0.4)
    ax.axis("off")
    save(fig, "fig_metric_scales.png")


def fig_mrstft():
    """The same signal at three STFT resolutions: no single window shows everything."""
    sr = 16000
    t, clean, _ = _signals()
    x = clean.copy()
    for c in (0.30, 0.31, 0.80, 0.81, 1.30):  # short clicks = transients
        i = int(c * sr)
        x[i:i + 40] += 0.35 * np.hanning(40)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0))
    names = [(256, "FFT 256: rõ thời điểm, nhòe tần số"), (512, "FFT 512: dung hòa hai bên"),
             (1024, "FFT 1024: rõ các họa âm, nhòe thời điểm")]
    for ax, (n_fft, ttl) in zip(axes, names):
        Z = _stft(x[int(0.2 * sr):int(0.95 * sr)], n_fft=n_fft, hop=n_fft // 4)
        ax.imshow(np.abs(Z) ** 0.3, origin="lower", aspect="auto", cmap="magma",
                  extent=[0.2, 0.95, 0, 8])
        ax.set_ylim(0, 4)
        ax.set_title(ttl, fontsize=11.5)
        ax.set_xlabel("thời gian (s)", fontsize=10)
        ax.tick_params(labelsize=9)
    axes[0].set_ylabel("tần số (kHz)", fontsize=10)
    for ax in axes[1:]:
        ax.set_yticks([])
    fig.tight_layout(w_pad=1.5)
    save(fig, "fig_mrstft.png")


def fig_pcs_demo():
    """Training target before and after perceptual contrast stretching."""
    sys.path.insert(0, str(HERE.parents[1] / "src"))
    from se.utils.pcs import pcs400_gains
    _, clean, _ = _signals()
    C = np.abs(_stft(clean * 4.0))
    g = pcs400_gains(C.shape[0]).numpy()[:, None]
    A, B = np.log1p(C), g * np.log1p(C)
    vmax = float(np.percentile(B, 99.5))
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0))
    _spec(axes[0], A, "Mục tiêu gốc: log(1 + |S|)", vmin=0, vmax=vmax)
    _spec(axes[1], B, "Sau PCS: nhân thêm hệ số g(f)", vmin=0, vmax=vmax)
    _spec(axes[2], B - A, "Phần được tăng thêm", cmap="Reds", vmin=0, vmax=float(np.percentile(B - A, 99.5)))
    axes[2].axhspan(0.4, 4.4, color=AMBER, alpha=0.12)
    axes[2].text(1.55, 4.55, "0.4–4.4 kHz: tăng mạnh nhất", ha="right", fontsize=9.5, color="#B7791F",
                 fontweight="bold")
    axes[0].set_ylabel("tần số (kHz)", fontsize=10)
    for ax in axes[1:]:
        ax.set_yticks([])
    fig.tight_layout(w_pad=3.5)
    _between(fig, axes[0], axes[1], "→", size=24)
    _between(fig, axes[1], axes[2], "=", size=24)
    save(fig, "fig_pcs_demo.png")


def make_all():
    for fn in (fig_input, fig_dilation, fig_tf_grid, fig_mask_demo, fig_phase_circle,
               fig_loss_mag, fig_loss_complex, fig_loss_time, fig_loss_consistency,
               fig_phase_diff, fig_metricgan, fig_metric_scales, fig_mrstft, fig_pcs_demo):
        fn()
    return OUT


if __name__ == "__main__":
    print(f"[slide figures] {make_all()}")
