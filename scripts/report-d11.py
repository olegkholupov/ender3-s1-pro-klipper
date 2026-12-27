# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Verify D11 measurements and draw the measured surface without extrapolation."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

base = Path(sys.argv[1])
z = np.loadtxt(base.with_suffix(".csv"), delimiter=",")
samples = np.loadtxt(base.with_name(base.name+"-samples.csv"), delimiter=",", skiprows=1)
assert z.shape == (11, 11) and np.isfinite(z).all() and abs(z).max() <= 1
assert samples.shape == (363, 4) and np.array_equal(samples[:, 0], np.arange(1, 364))
raw = samples[:, 1:].reshape(11, 11, 3, 3).copy()
raw[1::2] = raw[1::2, ::-1]
x, y = np.meshgrid(np.linspace(5, 210, 11), np.linspace(5, 185, 11))
assert np.max(abs(raw[..., 0]-x[..., None])) < .02
assert np.max(abs(raw[..., 1]-y[..., None])) < .02
height = raw[..., 2]
spread = np.ptp(height, axis=2)
assert spread.max() <= .100001
assert abs(np.median(height, axis=2)-z).max() < .00001
plane = np.column_stack((x.ravel(), y.ravel(), np.ones(z.size)))
coef = np.linalg.lstsq(plane, z.ravel(), rcond=None)[0]
residual = z - (plane @ coef).reshape(z.shape)
print("span, residual span, peak spread, median spread", *(round(float(a),6) for a in
      [np.ptp(z), np.ptp(residual), spread.max(), np.median(spread)]))
for idx in (z.argmin(), z.argmax(), spread.argmax()):
    print("X Y Z spread", x.flat[idx], y.flat[idx], z.flat[idx], spread.flat[idx])

fig, axes = plt.subplots(1, 2, figsize=(13, 6), layout="constrained")
for ax, a, title in zip(axes, [z, spread], ["Высота по медиане, мм", "Размах трёх касаний, мм"]):
    plot = ax.pcolormesh(x, y, a, shading="nearest", cmap="viridis")
    for xx, yy, v in zip(x.flat, y.flat, a.flat):
        ax.text(xx, yy, f"{v:.3f}", ha="center", va="center", fontsize=7,
                color="black" if plot.norm(v) > .58 else "white")
    ax.set(title=title, xlabel="X щупа, мм", ylabel="Y щупа, мм", xticks=x[0], yticks=y[:,0])
    ax.tick_params(labelsize=8)
    fig.colorbar(plot, ax=ax, shrink=.7)
fig.suptitle("ABS_100_11   ·   PEI_A   ·   100 °C   ·   передняя кромка внизу")
fig.savefig(base.with_suffix(".png"), dpi=160)
