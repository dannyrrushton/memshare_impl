#!/usr/bin/env python3
"""Figures for the simulator results.

    ./build/memshare_sim --timeline analysis/timeline.csv
    python3 analysis/plot.py analysis/timeline.csv

Writes to analysis/figures/, each in a light and a dark version:

  hit_rates     per-tenant and combined hit rate, memcached vs Memshare (pooled)
  memory        each tenant's memory over time, memcached vs Memshare (pooled)
  misses        share of memcached's misses each Memshare policy removes

Needs matplotlib (pip install -r analysis/requirements.txt).
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401

MB = 1 << 20
BASELINE = "memcached"
MEMSHARE = "pooled"   # the policy shown against memcached in hit_rates and memory
POLICY_LABEL = {
    "static": "Log allocator only\n(static, 100% reserved)",
    "pooled": "Pooled\n(75% reserved)",
    "pooled0": "Pooled\n(nothing reserved)",
    "idletax": "Idle tax\n(100% reserved)",
}

# Two series, the first two slots of a validated categorical palette, stepped per surface.
THEMES = {
    "light": dict(surface="#ffffff", text="#191919", muted="#666666", grid="#e6e6e6",
                  memshare="#257de0", memcached="#f47230"),
    "dark": dict(surface="#0d1117", text="#efefef", muted="#9c9c9c", grid="#262b33",
                 memshare="#338ced", memcached="#e76624"),
}


def load(path: Path):
    """rows[policy][app] -> list of (time_s, used_bytes, target_bytes, gets, hits), in time order."""
    rows: dict[str, dict[str, list[tuple]]] = defaultdict(lambda: defaultdict(list))
    apps: list[str] = []
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["app"] not in apps:
                apps.append(r["app"])
            rows[r["policy"]][r["app"]].append(
                (float(r["time_s"]), int(r["used_bytes"]), int(r["target_bytes"]), int(r["gets"]), int(r["hits"])))
    return rows, apps


def hit_rate(series) -> float:
    _, _, _, gets, hits = series[-1]
    return 100.0 * hits / gets if gets else 0.0


def combined(rows, policy, apps) -> float:
    gets = sum(rows[policy][a][-1][3] for a in apps)
    hits = sum(rows[policy][a][-1][4] for a in apps)
    return 100.0 * hits / gets


def style(ax, t):
    ax.set_facecolor(t["surface"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(t["grid"])
    ax.tick_params(colors=t["muted"], labelsize=10, length=0)
    ax.grid(axis="x", color=t["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def title(fig, t, head, sub):
    fig.text(0.035, 0.955, head, color=t["text"], fontsize=15, fontweight="bold", va="top")
    fig.text(0.035, 0.895, sub, color=t["muted"], fontsize=10.5, va="top")


def legend(fig, t, y=0.83, short=False):
    # Marker + name in text ink: identity never rests on color alone.
    x = 0.035
    names = (("memcached", "memcached"), ("memshare", "Memshare (pooled)")) if short else (
        ("memcached", "memcached (slab allocator, fixed partitions)"),
        ("memshare", "Memshare (pooled, 75% reserved)"))
    for key, name in names:
        fig.lines.append(plt.Line2D([x + 0.006], [y], marker="o", markersize=8, color=t[key],
                                    transform=fig.transFigure, linestyle=""))
        fig.text(x + 0.018, y, name, color=t["text"], fontsize=10, va="center")
        x += 0.20 if short else 0.40


def fig_hit_rates(rows, apps, t, out: Path, size=(12, 7.5), dpi=100):
    labels = apps + ["all tenants"]
    base = [hit_rate(rows[BASELINE][a]) for a in apps] + [combined(rows, BASELINE, apps)]
    mem = [hit_rate(rows[MEMSHARE][a]) for a in apps] + [combined(rows, MEMSHARE, apps)]
    removed = 100 * (1 - (100 - mem[-1]) / (100 - base[-1]))

    fig = plt.figure(figsize=size, dpi=dpi, facecolor=t["surface"])
    title(fig, t, f"Memshare removes {removed:.0f}% of memcached’s cache misses",
          "Hit rate per tenant, same total memory (168 MB), 12M requests of a synthetic five-tenant trace")
    legend(fig, t, short=size[0] < 10)
    ax = fig.add_axes([0.16, 0.09, 0.80, 0.68])
    style(ax, t)
    ys = list(range(len(labels)))[::-1]
    for y, b, m, name in zip(ys, base, mem, labels):
        bold = name == "all tenants"
        ax.plot([b, m], [y, y], color=t["muted"], linewidth=2, solid_capstyle="round", zorder=1)
        for x, key in ((b, "memcached"), (m, "memshare")):
            ax.scatter([x], [y], s=110, color=t[key], edgecolors=t["surface"], linewidths=2, zorder=3)
        weight = "bold" if bold else "normal"
        if abs(b - m) < 0.05:   # the dots coincide: one label
            ax.text(b - 1.0, y, f"{b:.1f}%, no change", ha="right", va="center",
                    color=t["text"], fontsize=10, fontweight=weight)
            continue
        lo, hi = sorted((b, m))
        ax.text(lo - 1.0, y, f"{lo:.1f}%", ha="right", va="center", color=t["text"], fontsize=10, fontweight=weight)
        ax.text(hi + 1.0, y, f"{hi:.1f}%", ha="left", va="center", color=t["text"], fontsize=10, fontweight=weight)
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, fontsize=11.5, color=t["text"])
    for lab in ax.get_yticklabels():
        if lab.get_text() == "all tenants":
            lab.set_fontweight("bold")
    ax.axhline(0.5, color=t["grid"], linewidth=1)
    ax.set_xlim(50, 103)
    ax.set_ylim(-0.6, len(labels) - 0.4)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlabel("hit rate", color=t["muted"], fontsize=10)
    fig.savefig(out, facecolor=t["surface"])
    plt.close(fig)


def fig_memory(rows, apps, t, out: Path):
    fig = plt.figure(figsize=(12, 7.5), dpi=100, facecolor=t["surface"])
    title(fig, t, "Memshare moves memory to the tenants that gain the most hits",
          "Memory each tenant holds over time (MB). Dashed line: the memory it bought. "
          "memcached can never go above it.")
    legend(fig, t)
    cols = 3
    w, h, gx, gy = 0.285, 0.29, 0.035, 0.09
    for i, a in enumerate(apps):
        r, c = divmod(i, cols)
        ax = fig.add_axes([0.06 + c * (w + gx), 0.08 + (1 - r) * (h + gy), w, h])
        style(ax, t)
        ax.grid(axis="y", color=t["grid"], linewidth=0.8)
        ax.grid(axis="x", visible=False)
        bought = rows[BASELINE][a][0][2] / MB
        top = 0
        for key, policy in (("memcached", BASELINE), ("memshare", MEMSHARE)):
            s = rows[policy][a]
            xs = [p[0] / 3600 for p in s]
            ys = [p[1] / MB for p in s]
            top = max(top, max(ys))
            ax.plot(xs, ys, color=t[key], linewidth=2, solid_joinstyle="round")
        ax.axhline(bought, color=t["muted"], linewidth=1.2, linestyle=(0, (4, 3)))
        ax.set_ylim(0, max(top, bought) * 1.15)
        ax.set_title(f"{a}  ·  bought {bought:.0f} MB", loc="left", color=t["text"], fontsize=11.5, pad=6)
        ax.tick_params(labelsize=9)
        ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(1))
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} h"))
    # The sixth cell explains the scenario.
    notes = {
        "steady": "working set larger than its memory",
        "overprov": "small hot working set; over-provisioned",
        "bursty": "hourly 15-minute bursts to new keys",
        "tiny": "tiny items, worst case for slabs",
        "fading": "stops sending requests after 1 h",
    }
    nx, ny = 0.06 + 2 * (w + gx), 0.08 + h - 0.01
    fig.text(nx, ny, "The tenants", color=t["text"], fontsize=11.5, va="top")
    for k, a in enumerate(apps):
        fig.text(nx, ny - 0.045 * (k + 1), f"{a}: {notes.get(a, '')}", color=t["muted"], fontsize=9.5, va="top")
    fig.savefig(out, facecolor=t["surface"])
    plt.close(fig)


def fig_misses(rows, apps, t, out: Path):
    base_miss = 100 - combined(rows, BASELINE, apps)
    policies = [p for p in ("static", "pooled", "pooled0", "idletax") if p in rows]
    vals = [100 * (1 - (100 - combined(rows, p, apps)) / base_miss) for p in policies]
    fig = plt.figure(figsize=(12, 6), dpi=100, facecolor=t["surface"])
    title(fig, t, "Most of the gain comes from the log allocator; sharing adds the rest",
          f"Share of memcached’s misses removed (memcached misses {base_miss:.1f}% of GETs)")
    ax = fig.add_axes([0.24, 0.1, 0.70, 0.70])
    style(ax, t)
    ys = list(range(len(policies)))[::-1]
    ax.barh(ys, vals, height=0.5, color=t["memshare"], edgecolor=t["surface"], linewidth=2)
    for y, v in zip(ys, vals):
        ax.text(v + 0.5, y, f"{v:.1f}%", va="center", color=t["text"], fontsize=11)
    ax.set_yticks(ys)
    ax.set_yticklabels([POLICY_LABEL[p] for p in policies], color=t["text"], fontsize=11)
    ax.set_xlim(0, max(vals) * 1.15)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    fig.savefig(out, facecolor=t["surface"])
    plt.close(fig)


def table(rows, apps) -> str:
    """Markdown table of the same numbers, for readers who can't use the figures."""
    pols = [p for p in ("memcached", "static", "pooled", "pooled0", "idletax") if p in rows]
    lines = ["| tenant | " + " | ".join(pols) + " |", "|---|" + "---:|" * len(pols)]
    for a in apps:
        lines.append(f"| {a} | " + " | ".join(f"{hit_rate(rows[p][a]):.2f}%" for p in pols) + " |")
    lines.append("| **all tenants** | " + " | ".join(f"**{combined(rows, p, apps):.2f}%**" for p in pols) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("timeline", type=Path, help="CSV written by memshare_sim --timeline")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "figures")
    ap.add_argument("--theme", action="append", help="theme name or name:surface=#hex (repeatable)")
    ap.add_argument("--card", action="store_true",
                    help="only hit_rates, drawn at 8x5 in and 150 dpi so its text stays legible when shown small")
    args = ap.parse_args()
    rows, apps = load(args.timeline)
    missing = {BASELINE, MEMSHARE} - rows.keys()
    if missing:
        raise SystemExit(f"timeline has no rows for {', '.join(sorted(missing))}; run all policies")
    args.out.mkdir(parents=True, exist_ok=True)
    themes = {}
    for spec in args.theme or ["light", "dark"]:
        name, _, override = spec.partition(":")
        base = dict(THEMES["dark" if name not in THEMES else name])
        if override.startswith("surface="):
            base["surface"] = override.split("=", 1)[1]
        themes[name] = base
    for name, t in themes.items():
        if args.card:
            fig_hit_rates(rows, apps, t, args.out / f"hit_rates-card-{name}.png", size=(8, 5), dpi=150)
            continue
        fig_hit_rates(rows, apps, t, args.out / f"hit_rates-{name}.png")
        fig_memory(rows, apps, t, args.out / f"memory-{name}.png")
        fig_misses(rows, apps, t, args.out / f"misses-{name}.png")
    print(table(rows, apps))


if __name__ == "__main__":
    main()
