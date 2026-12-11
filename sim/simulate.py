"""Симуляція вимірювального тракту BlastTag (тиск): хвиля Фрідлендера -> інерція сенсора MPXH6400A (tau ~1 мс)
-> шум + 12-біт АЦП @ 20 кГц -> корекція інерції (як у прошивці). Будує графік і таблицю похибок.
Запуск: python simulate.py <out.png>
"""
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FS, TAU = 20000.0, 0.0010
PRE, N = 400, 2000
LSB = 0.12          # кПа на відлік (7.3 мВ/кПа після дільника, АЦП 12 біт / 3.6 В)
NOISE = 0.30        # кПа СКВ (сенсор + живлення), оцінка
YEL, RED = 27.6, 68.9
rng = np.random.default_rng(7)

def friedlander(ps, tpos_ms, t_ms):
    x = ps * (1 - t_ms / tpos_ms) * np.exp(-1.2 * t_ms / tpos_ms)
    return np.where(t_ms < 0, 0.0, x)

def sensor(x):
    y = np.zeros_like(x); dt = 1 / FS
    for i in range(1, len(x)):
        y[i] = y[i - 1] + (x[i] - y[i - 1]) * dt / (TAU + dt)
    return y

def adc(y):
    return np.round((y + rng.normal(0, NOISE, y.shape)) / LSB) * LSB

def correct(y, smooth=3):
    """Етап 1 (в реальному часі): x = y + tau*dy/dt; похідна по ковзному середньому 3 відліків."""
    k = np.ones(smooth) / smooth
    ys = np.convolve(y, k, mode="same")
    dy = np.gradient(ys) * FS
    return ys + TAU * dy

from scipy.optimize import least_squares
def fit(y):
    """Етап 2 (після події): підгонка моделі Фрідлендера, пропущеної через модель сенсора."""
    t = (np.arange(N) - PRE) / FS * 1000
    model = lambda p: sensor(friedlander(p[0], p[1], t - p[2]))
    p0 = [max(correct(y).max(), 1.0), 3.0, 0.0]
    r = least_squares(lambda p: model(p) - y, p0, bounds=([0, 0.3, -1], [500, 20, 1]))
    return r.x

def run(ps, tpos):
    t = (np.arange(N) - PRE) / FS * 1000
    x = friedlander(ps, tpos, t)
    y = adc(sensor(x))
    xc = correct(y)
    return t, x, y, xc

cases = [(12, 4.0, "Далекий розрив: 12 кПа, t+ 4 мс"),
         (35, 3.0, "Середня дистанція: 35 кПа (>4 psi)"),
         (90, 2.0, "Близький розрив: 90 кПа (>10 psi)")]

fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), dpi=150, sharey=False)
rows = []
for ax, (ps, tp, title) in zip(axes, cases):
    peaks_raw, peaks_cor, peaks_fit = [], [], []
    for _ in range(60):
        t, x, y, xc = run(ps, tp)
        pf = fit(y)
        peaks_raw.append(y.max()); peaks_cor.append(xc.max()); peaks_fit.append(pf[0])
    rows.append((ps, tp, np.mean(peaks_raw), np.mean(peaks_cor), np.std(peaks_cor), np.mean(peaks_fit), np.std(peaks_fit)))
    xf = friedlander(pf[0], pf[1], t - pf[2])
    ax.plot(t, x, color="#222", lw=2.2, label="справжня хвиля")
    ax.plot(t, y, color="#d9822b", lw=1.3, label="сирий сенсор (інерція 1 мс)")
    ax.plot(t, xc, color="#2b7bd9", lw=1.0, alpha=0.8, label="етап 1: корекція в реальному часі")
    ax.plot(t, xf, color="#1a9e55", lw=1.6, ls=(0, (4, 2)), label="етап 2: підгонка моделі")
    ax.axhline(YEL, color="#e0b400", ls="--", lw=1); ax.axhline(RED, color="#d0342c", ls="--", lw=1)
    ax.text(11.8, YEL, " 4 psi", va="bottom", ha="right", fontsize=8, color="#a08000")
    ax.text(11.8, RED, " 10 psi", va="bottom", ha="right", fontsize=8, color="#a0241c")
    ax.set_xlim(-2, 12); ax.set_ylim(-0.25 * ps, max(ps * 1.25, YEL * 1.2))
    ax.set_title(title, fontsize=10); ax.set_xlabel("час, мс"); ax.grid(alpha=0.25)
axes[0].set_ylabel("надлишковий тиск, кПа")
axes[0].legend(fontsize=8, loc="upper right")
fig.suptitle("BlastTag: корекція інерції сенсора повертає справжній пік (симуляція, 20 кГц, 12 біт, шум 0.3 кПа)", fontsize=11)
fig.tight_layout()
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "sim.png")

print("Ps, кПа | t+, мс | сирий пік | етап 1 ± СКВ | етап 2 (фіт) ± СКВ")
for ps, tp, r, c, s, f, fs in rows:
    print(f"{ps:6.0f} | {tp:4.1f} | {r:6.1f} ({100*(r-ps)/ps:+.0f}%) | {c:6.1f} ± {s:.1f} ({100*(c-ps)/ps:+.1f}%) | {f:6.1f} ± {fs:.1f} ({100*(f-ps)/ps:+.1f}%)")
