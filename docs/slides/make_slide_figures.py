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
    pa, pb = a.get_position(), b.get_position()
    fig.text((pa.x1 + pb.x0) / 2, (pa.y0 + pa.y1) / 2, label, fontsize=size, fontweight="bold", color=INK,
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


def fig_loss_map():
    """Where each of the six losses compares prediction and target."""
    fig, ax = canvas(12, 4.6, (0, 12), (0, 4.6))
    node(ax, 0.2, 3.6, 2.2, 0.85, "S sạch", "phổ: biên độ, pha, phức", fc=TINT, tc=INK, fs=11)
    node(ax, 3.4, 3.6, 2.4, 0.85, "Discriminator D", "Metric GAN · 0.05", fc=MAGENTA, fs=11)
    node(ax, 6.6, 3.6, 1.8, 0.85, "s sạch", "dạng sóng", fc=TINT, tc=INK, fs=11)
    node(ax, 0.2, 1.7, 2.2, 0.9, "Ŝ dự đoán", "biên độ + pha", fc=PLUM, fs=11)
    node(ax, 3.4, 1.8, 1.3, 0.7, "iSTFT", fc=GREY, tc=INK, fs=11)
    node(ax, 6.6, 1.7, 1.8, 0.9, "ŝ", "dạng sóng dự đoán", fc=PLUM, fs=11)
    node(ax, 9.0, 1.8, 1.2, 0.7, "STFT", fc=GREY, tc=INK, fs=11)
    node(ax, 10.5, 1.7, 1.4, 0.9, "Ŝ'", "phân tích lại", fc=PLUM, fs=11)
    for p, q in [((2.42, 2.15), (3.38, 2.15)), ((4.72, 2.15), (6.58, 2.15)), ((8.42, 2.15), (8.98, 2.15)),
                 ((10.22, 2.15), (10.48, 2.15))]:
        link(ax, p, q)
    link(ax, (2.42, 4.02), (3.38, 4.02), color=MAGENTA)
    link(ax, (2.42, 2.5), (3.9, 3.58), color=MAGENTA)
    _cmp(ax, (1.3, 2.62), (1.3, 3.58))
    _pill(ax, 0.1, 2.76, 2.6, 0.66, "Magnitude 0.9 · Pha 0.3\nComplex 0.1", CORAL, fs=9)
    _cmp(ax, (7.5, 2.62), (7.5, 3.58))
    _pill(ax, 7.7, 2.9, 1.25, 0.42, "Time 0.2", PLUM, fs=10)
    ax.plot([1.3, 1.3, 11.2, 11.2], [1.68, 0.85, 0.85, 1.68], color=INK, ls="--", lw=1.5, zorder=2)
    _pill(ax, 5.2, 0.62, 2.2, 0.46, "Consistency 0.1: Ŝ ≈ Ŝ'", AMBER, tc=INK, fs=10)
    save(fig, "fig_loss_map.png")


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


def make_all():
    for fn in (fig_input, fig_dilation, fig_tf_grid, fig_mask_demo, fig_phase_circle,
               fig_loss_map, fig_phase_diff, fig_metricgan):
        fn()
    return OUT


if __name__ == "__main__":
    print(f"[slide figures] {make_all()}")
