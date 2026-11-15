"""Draw the charts for the zoned files and the brightness clock.

The single-choice pictures stay in reports/single_choice.
This writes the pictures to show into reports/.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
CLIPS = ROOT / "clips"
REPORTS = ROOT / "reports"
ZONES = CLIPS / "zones" / "span_results.csv"
TIMING = CLIPS / "timing.csv"

SPREAD = "#5c6570"
ZONED = "#1f4e46"
SETTLED = "#2f5d8c"
TARGET = "#8a3b2c"
ORDINARY = "#5c6570"
COMPILER = "#2f5d8c"
HANDWRITTEN = "#1f4e46"

KERNEL_SERIES = (
    ("brightness_ordinary_c", "Ordinary C", ORDINARY),
    ("brightness_compiler_c", "Optimized C", COMPILER),
    ("brightness_avx2", "Handwritten AVX2", HANDWRITTEN),
)


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def number(row, key):
    text = row[key].strip()
    if not text:
        return None
    return float(text)


def finish(figure, path):
    figure.tight_layout()
    figure.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(figure)
    print(path)


def place_legend(axis, columns):
    axis.legend(frameon=False, ncol=columns, loc="upper center", bbox_to_anchor=(0.5, -0.18))


def clips_in_order(rows):
    clips = []
    for row in rows:
        if row["clip"] not in clips:
            clips.append(row["clip"])
    return clips


def kernel_bars(rows, key, ylabel, title, path):
    clips = clips_in_order(rows)
    positions = list(range(len(clips)))
    width = 0.26
    offsets = (-width, 0.0, width)
    peak = 0.0
    figure, axis = plt.subplots(figsize=(11.2, 4.6))
    for offset, (method, label, color) in zip(offsets, KERNEL_SERIES):
        values = [
            float(row[key])
            for clip in clips
            for row in rows
            if row["clip"] == clip and row["method"] == method
        ]
        peak = max(peak, max(values))
        axis.bar([position + offset for position in positions], values, width=width, color=color, label=label)
    axis.set_xticks(positions, clips)
    axis.set_xlabel("Clip")
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.set_ylim(0, peak * 1.18)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    place_legend(axis, 3)
    finish(figure, path)


def mean_by_method(rows, key):
    totals = {method: [] for method, _label, _color in KERNEL_SERIES}
    for row in rows:
        if row["method"] in totals and row[key].strip():
            totals[row["method"]].append(float(row[key]))
    return {method: sum(values) / len(values) for method, values in totals.items()}


def label_bars(axis, bars, texts):
    for bar, text in zip(bars, texts):
        axis.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            text,
            ha="center",
            va="bottom",
            fontsize=9,
        )


def kernel_summary(rows):
    times = mean_by_method(rows, "median_s")
    speedups = mean_by_method(rows, "speedup_vs_ordinary")
    labels = [label for _method, label, _color in KERNEL_SERIES]
    colors = [color for _method, _label, color in KERNEL_SERIES]
    methods = [method for method, _label, _color in KERNEL_SERIES]
    figure, axes = plt.subplots(1, 2, figsize=(10.6, 4.4))
    time_values = [times[method] for method in methods]
    bars = axes[0].bar(labels, time_values, color=colors, width=0.62)
    label_bars(axes[0], bars, [f"{value:.3f} s" for value in time_values])
    axes[0].set_ylabel("Mean of median seconds")
    clip_count = len({row["clip"] for row in rows})
    axes[0].set_title(f"Time across all {clip_count} clips")
    axes[0].set_ylim(0, max(time_values) * 1.2)
    speedup_values = [speedups[method] for method in methods]
    bars = axes[1].bar(labels, speedup_values, color=colors, width=0.62)
    label_bars(axes[1], bars, [f"{value:.2f}x" for value in speedup_values])
    axes[1].set_ylabel("Mean speedup against ordinary C")
    axes[1].set_title(f"Speedup across all {clip_count} clips")
    axes[1].set_ylim(0, max(speedup_values) * 1.2)
    for axis in axes:
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
        axis.tick_params(axis="x", labelsize=8)
    finish(figure, REPORTS / "kernel_summary.png")


def zoned_rows(group):
    rows = []
    for row in read_rows(ZONES):
        if row["group"] != group or row["encoded"] == "no-spread":
            continue
        if number(row, "zone_ninth") is None:
            continue
        rows.append(row)
    rows.sort(key=lambda row: int(row["clip"]))
    return rows


def three_bars(axis, rows, spread_key, zone_key, settled_key, scale=1.0):
    labels = [row["clip"] for row in rows]
    positions = list(range(len(labels)))
    width = 0.26
    series = (
        (-width, spread_key, SPREAD, "Single, spread-out"),
        (0.0, zone_key, ZONED, "Zoned"),
        (width, settled_key, SETTLED, "Single, settled"),
    )
    for offset, key, color, label in series:
        values = [number(row, key) / scale for row in rows]
        axis.bar([position + offset for position in positions], values, width=width, color=color, label=label)
    axis.set_xticks(positions, labels)
    axis.set_xlabel("Clip")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)


def file_score(rows, filename, title):
    figure, axis = plt.subplots(figsize=(11.2, 4.6))
    three_bars(axis, rows, "spread_ninth", "zone_ninth", "settled_ninth")
    axis.axhline(90, color=TARGET, linewidth=1, label="VMAF 90")
    axis.set_ylabel("9th-worst frame, VMAF")
    axis.set_title(title)
    axis.set_ylim(60, 100)
    place_legend(axis, 4)
    finish(figure, REPORTS / filename)


def file_size(rows, filename, title):
    figure, axis = plt.subplots(figsize=(11.2, 4.6))
    three_bars(axis, rows, "spread_bytes", "zone_bytes", "settled_bytes", scale=1024.0)
    axis.set_ylabel("File size, KB")
    axis.set_title(title)
    place_legend(axis, 3)
    finish(figure, REPORTS / filename)


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    timing = read_rows(TIMING)
    kernel_bars(timing, "median_s", "Median seconds", "Time to sum 899 frame pairs", REPORTS / "kernel_time.png")
    kernel_bars(
        timing,
        "speedup_vs_ordinary",
        "Times the ordinary C speed",
        "Speedup against ordinary C",
        REPORTS / "kernel_speedup.png",
    )
    kernel_summary(timing)
    file_score(zoned_rows("comparison"), "file_score.png", "9th-worst frame, comparison clips")
    file_size(zoned_rows("comparison"), "file_size.png", "File size, comparison clips")
    file_score(zoned_rows("boundary"), "boundary_file_score.png", "9th-worst frame, boundary clips")
    file_size(zoned_rows("boundary"), "boundary_file_size.png", "File size, boundary clips")


if __name__ == "__main__":
    main()
