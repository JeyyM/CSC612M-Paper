"""Damage maps for the twelve comparison clips, scene-cut off.

One opening frame (frame 0) and one page frame (the first settled frame).
Two files: the CRF the spaced frames accepted, and the CRF the page frames accepted.
Squares are 16x16. The bottom 8 rows of a 1080p frame are left out.

pixel_change is the sum of absolute differences in the square.
contrast_drop is original stroke contrast minus compressed stroke contrast.
Stroke contrast is the sum of absolute deviations from the square mean.
"""

import csv
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CLIPS = Path(__file__).resolve().parent
SRC = ROOT / "src"
BUILD = SRC / "build"
OUT = CLIPS / "damage"
FFMPEG = Path(
    r"C:\Users\asus\AppData\Local\Programs\Python\Python313\Lib\site-packages"
    r"\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
)
GCC = Path(r"C:\winlibs\mingw64\bin\gcc.exe")
NASM = Path(r"C:\winlibs\mingw64\bin\nasm.exe")
WIDTH, HEIGHT = 1920, 1080
BLOCKS_X, BLOCKS_Y = WIDTH // 16, HEIGHT // 16


def compile_damage():
    BUILD.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(GCC), "-O2", "-fno-tree-vectorize", "-fno-tree-slp-vectorize",
            "-DDAMAGE_FUNCTION=damage_ordinary_c", "-c",
            "-o", str(BUILD / "damage_ordinary_c.o"), str(SRC / "damage_c.c"),
        ],
        check=True,
    )
    subprocess.run(
        [
            str(GCC), "-O2", "-mavx2", "-ftree-vectorize",
            "-DDAMAGE_FUNCTION=damage_compiler_c", "-c",
            "-o", str(BUILD / "damage_compiler_c.o"), str(SRC / "damage_c.c"),
        ],
        check=True,
    )
    subprocess.run(
        [str(NASM), "-f", "win64", "-o", str(BUILD / "damage_avx2.o"), str(SRC / "damage_avx2.asm")],
        check=True,
    )
    subprocess.run(
        [
            str(GCC), "-O2", "-mavx2", "-o", str(BUILD / "damage_run.exe"),
            str(SRC / "damage_driver.c"),
            str(BUILD / "damage_ordinary_c.o"),
            str(BUILD / "damage_compiler_c.o"),
            str(BUILD / "damage_avx2.o"),
        ],
        check=True,
    )


def gray_frame(video, frame, dest):
    if dest.exists() and dest.stat().st_size == WIDTH * HEIGHT:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video),
            "-vf", f"select=eq(n\\,{frame})",
            "-vframes", "1",
            "-f", "rawvideo", "-pix_fmt", "gray",
            str(dest),
        ],
        check=True,
    )
    if dest.stat().st_size != WIDTH * HEIGHT:
        raise SystemExit(f"{dest} is {dest.stat().st_size} bytes")


def run_pair(orig, comp, prefix):
    change_path = Path(str(prefix) + "_change.bin")
    drop_path = Path(str(prefix) + "_drop.bin")
    expected = BLOCKS_X * BLOCKS_Y * 4
    if (
        change_path.exists()
        and drop_path.exists()
        and change_path.stat().st_size == expected
        and drop_path.stat().st_size == expected
    ):
        change = np.fromfile(change_path, dtype="<u4").reshape(BLOCKS_Y, BLOCKS_X)
        drop = np.fromfile(drop_path, dtype="<i4").reshape(BLOCKS_Y, BLOCKS_X)
        return change, drop
    report = subprocess.run(
        [str(BUILD / "damage_run.exe"), str(orig), str(comp), str(WIDTH), str(HEIGHT), str(prefix)],
        check=True,
        capture_output=True,
        text=True,
    )
    line = report.stdout.strip().splitlines()[-1]
    if line != "mismatches 0":
        raise SystemExit(report.stdout + report.stderr)
    change = np.fromfile(change_path, dtype="<u4").reshape(BLOCKS_Y, BLOCKS_X)
    drop = np.fromfile(drop_path, dtype="<i4").reshape(BLOCKS_Y, BLOCKS_X)
    return change, drop


def load_decisions():
    with (CLIPS / "decisions.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def decisions():
    return [row for row in load_decisions() if row["group"] == "comparison"]


def ensure_damage():
    """Compile when the executable is missing or older than its sources."""
    sources = [SRC / "damage_c.c", SRC / "damage_avx2.asm", SRC / "damage_driver.c"]
    executable = BUILD / "damage_run.exe"
    if executable.exists() and all(
        executable.stat().st_mtime >= source.stat().st_mtime for source in sources
    ):
        return
    compile_damage()


def clip_row(stem):
    with (CLIPS / "decisions.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["clip"] == stem:
                return row
    raise SystemExit(f"no decisions row for clip {stem}")


def ready_pairs(stem):
    """Harsher opening and page for one clip. Missing gray frames are extracted."""
    stem = stem.zfill(2)
    row = clip_row(stem)
    if not row["spread_crf"].strip():
        raise SystemExit(f"clip {stem} has no harsher file")
    page = int(row["settled_frames"].split()[0])
    harsher = int(row["spread_crf"])
    frames = OUT / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    reference = CLIPS / f"{stem}.mkv"
    if not reference.exists():
        raise SystemExit(f"no clip {stem}")
    gray_frame(reference, 0, frames / f"{stem}_opening.raw")
    gray_frame(reference, page, frames / f"{stem}_page.raw")
    video = CLIPS / "work" / stem / "encodes" / f"crf{harsher}.mp4"
    if not video.exists():
        raise SystemExit(f"clip {stem} has no CRF {harsher} file")
    gray_frame(video, 0, frames / f"{stem}_spaced_opening.raw")
    gray_frame(video, page, frames / f"{stem}_spaced_page.raw")
    pairs = (
        ("opening", frames / f"{stem}_opening.raw", frames / f"{stem}_spaced_opening.raw"),
        ("page", frames / f"{stem}_page.raw", frames / f"{stem}_spaced_page.raw"),
    )
    return stem, pairs


def score_pair(method, orig, comp):
    report = subprocess.run(
        [
            str(BUILD / "damage_run.exe"), "--one", method,
            str(orig), str(comp), str(WIDTH), str(HEIGHT),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    values = {}
    for line in report.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            values[parts[0]] = parts[1]
    return values


def print_score(name, values):
    print(name)
    print(f"squares {values['squares']}")
    print(f"sum {float(values['seconds']):.3f} s")
    print(f"mean drop {values['mean_drop']}")


def run_one(stem, method):
    """Run one contrast build on one clip's harsher file. The sheets stay as they are."""
    labels = {
        "ordinary": "Ordinary C",
        "compiler": "Optimized C",
        "avx2": "AVX2",
    }
    stem, pairs = ready_pairs(stem)
    ensure_damage()
    print(
        f"{labels[method]} on clip {stem}, harsher file. contrast.csv is not rewritten.",
        flush=True,
    )
    for name, orig, comp in pairs:
        print_score(name, score_pair(method, orig, comp))


def run_clip(stem):
    """Run all three contrast builds on one clip's harsher file. The sheets stay as they are."""
    labels = (
        ("ordinary", "Ordinary C"),
        ("compiler", "Optimized C"),
        ("avx2", "AVX2"),
    )
    stem, pairs = ready_pairs(stem)
    ensure_damage()
    print(f"clip {stem}, harsher file. contrast.csv is not rewritten.", flush=True)
    for method, label in labels:
        print(label)
        for name, orig, comp in pairs:
            print_score(name, score_pair(method, orig, comp))


def load_gray(path):
    data = np.fromfile(path, dtype=np.uint8)
    if data.size != WIDTH * HEIGHT:
        raise SystemExit(f"{path} has {data.size} bytes")
    return data.reshape(HEIGHT, WIDTH)


def compare_grids(orig, comp, prefix):
    """Run the three builds, keep ordinary C's grids, and require agreement."""
    report = subprocess.run(
        [
            str(BUILD / "damage_run.exe"),
            str(orig),
            str(comp),
            str(WIDTH),
            str(HEIGHT),
            str(prefix),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    lines = [line.strip() for line in report.stdout.splitlines() if line.strip()]
    if not lines or lines[-1] != "mismatches 0":
        raise SystemExit(report.stdout + report.stderr)
    change = np.fromfile(str(prefix) + "_change.bin", dtype="<u4").reshape(BLOCKS_Y, BLOCKS_X)
    drop = np.fromfile(str(prefix) + "_drop.bin", dtype="<i4").reshape(BLOCKS_Y, BLOCKS_X)
    return change, drop


def red_mask(drop):
    """Stretch each square to 16 by 16 pixels. Red is contrast lost, capped at 250."""
    painted = np.repeat(np.repeat(drop, 16, axis=0), 16, axis=1)
    full = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    full[: painted.shape[0], : painted.shape[1]] = painted
    return np.clip(full / 250.0, 0, 1)


def show_frame(axis, gray, red, title):
    axis.imshow(gray, cmap="gray", vmin=0, vmax=255, interpolation="nearest")
    if red is not None:
        tint = np.zeros((gray.shape[0], gray.shape[1], 4), dtype=np.float32)
        tint[..., 0] = 0.75
        tint[..., 3] = red * 0.38
        axis.imshow(tint, interpolation="nearest")
    axis.set_title(title, fontsize=10, pad=5)
    axis.set_xticks([])
    axis.set_yticks([])


def text_window(gray):
    height, width = 360, 640
    step = 80
    best = None
    for y in range(0, gray.shape[0] - height + 1, step):
        for x in range(0, gray.shape[1] - width + 1, step):
            patch = gray[y : y + height, x : x + width].astype(np.float32)
            score = float(np.abs(patch - patch.mean()).mean())
            if best is None or score > best[0]:
                best = (score, y, x)
    return best[1], best[2], height, width


def draw_heatmap(saved, stem, panels):
    fig, axes = plt.subplots(2, 2, figsize=(8.2, 5.4))
    drops = [drop for _title, drop in panels]
    limit = max(abs(int(drop.min())) for drop in drops)
    limit = max(limit, max(int(drop.max()) for drop in drops))
    image = None
    for axis, (title, drop) in zip(axes.ravel(), panels):
        image = axis.imshow(drop, cmap="coolwarm", vmin=-limit, vmax=limit, interpolation="nearest")
        axis.set_title(title, fontsize=9)
        axis.set_xticks([])
        axis.set_yticks([])
    fig.colorbar(image, ax=axes.ravel().tolist(), fraction=0.03, pad=0.02, label="Contrast drop")
    fig.suptitle(f"Clip {stem}. Red means the square lost contrast.", fontsize=11)
    dest = saved / f"{stem}_contrast.png"
    fig.savefig(dest, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return dest


def draw_marks(saved, stem, frames, drops, means):
    opening = load_gray(frames / f"{stem}_opening.raw")
    page = load_gray(frames / f"{stem}_page.raw")
    harsh_open = load_gray(frames / f"{stem}_spaced_opening.raw")
    light_open = load_gray(frames / f"{stem}_pagefile_opening.raw")
    harsh_page = load_gray(frames / f"{stem}_spaced_page.raw")
    light_page = load_gray(frames / f"{stem}_pagefile_page.raw")
    y, x, height, width = text_window(page)
    fig, axes = plt.subplots(3, 3, figsize=(12.6, 11.2))
    show_frame(axes[0, 0], opening, None, "Opening, before")
    show_frame(axes[0, 1], harsh_open, red_mask(drops["harsher opening"]), f"Harsher file. Lost {means['harsher opening']:.1f}")
    show_frame(axes[0, 2], light_open, red_mask(drops["lighter opening"]), f"Lighter file. Lost {means['lighter opening']:.1f}")
    show_frame(axes[1, 0], page, None, "Dense page, before")
    show_frame(axes[1, 1], harsh_page, red_mask(drops["harsher page"]), f"Harsher file. Lost {means['harsher page']:.1f}")
    show_frame(axes[1, 2], light_page, red_mask(drops["lighter page"]), f"Lighter file. Lost {means['lighter page']:.1f}")
    show_frame(axes[2, 0], page[y : y + height, x : x + width], None, "The page, larger")
    show_frame(axes[2, 1], harsh_page[y : y + height, x : x + width], None, "Same spot, harsher file")
    show_frame(axes[2, 2], light_page[y : y + height, x : x + width], None, "Same spot, lighter file")
    fig.suptitle(
        f"Clip {stem}. Red marks the squares that lost contrast.\n"
        "The bottom row is the page, shown larger and without red.",
        fontsize=12,
    )
    fig.tight_layout()
    dest = saved / f"{stem}_marks.png"
    fig.savefig(dest, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return dest


def draw_letters(saved, stem, frames, drop):
    page = load_gray(frames / f"{stem}_page.raw")
    harsh = load_gray(frames / f"{stem}_spaced_page.raw")
    red = red_mask(drop)
    y, x, height, width = text_window(page)
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.2))
    show_frame(axes[0], page[y : y + height, x : x + width], None, "Page, before")
    show_frame(
        axes[1],
        harsh[y : y + height, x : x + width],
        red[y : y + height, x : x + width],
        "Same spot, harsher file",
    )
    fig.suptitle(f"Clip {stem} page. Red marks contrast lost on the harsher file.", fontsize=12)
    fig.tight_layout()
    dest = saved / f"{stem}_letters.png"
    fig.savefig(dest, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return dest


def ensure_clip_frames(stem, page, harsher_crf, lighter_crf):
    """Gray frames for one clip. Existing frames are kept. The sheets are not written."""
    frames = OUT / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    reference = CLIPS / f"{stem}.mkv"
    if not reference.exists():
        raise SystemExit(f"no clip {stem}")
    gray_frame(reference, 0, frames / f"{stem}_opening.raw")
    gray_frame(reference, page, frames / f"{stem}_page.raw")
    encodes = CLIPS / "work" / stem / "encodes"
    for label, crf, place in (
        ("harsher", harsher_crf, "opening"),
        ("harsher", harsher_crf, "page"),
        ("lighter", lighter_crf, "opening"),
        ("lighter", lighter_crf, "page"),
    ):
        video = encodes / f"crf{crf}.mp4"
        if not video.exists():
            raise SystemExit(f"clip {stem} has no CRF {crf} file")
        frame = 0 if place == "opening" else page
        kind = "spaced" if label == "harsher" else "pagefile"
        gray_frame(video, frame, frames / f"{stem}_{kind}_{place}.raw")
    return frames


def run_selftest(stem):
    """Check one clip and write the results text plus the red-mark pictures.

    Files go under clips/damage/selftest. contrast.csv is not written.
    """
    stem = stem.zfill(2)
    if not stem.isdigit() or not 1 <= int(stem) <= 36:
        raise SystemExit("usage: damage_map.py --selftest --clip 01")
    compile_damage()
    row = clip_row(stem)
    if not row["spread_crf"].strip():
        raise SystemExit(f"clip {stem} has no harsher file")
    if not row["settled_crf"].strip():
        raise SystemExit(f"clip {stem} has no lighter file")
    harsher_crf = int(row["spread_crf"])
    lighter_crf = int(row["settled_crf"])
    page = int(row["settled_frames"].split()[0])
    frames = ensure_clip_frames(stem, page, harsher_crf, lighter_crf)
    saved = OUT / "selftest"
    saved.mkdir(parents=True, exist_ok=True)
    jobs = (
        ("harsher", "opening", harsher_crf, frames / f"{stem}_opening.raw", frames / f"{stem}_spaced_opening.raw"),
        ("harsher", "page", harsher_crf, frames / f"{stem}_page.raw", frames / f"{stem}_spaced_page.raw"),
        ("lighter", "opening", lighter_crf, frames / f"{stem}_opening.raw", frames / f"{stem}_pagefile_opening.raw"),
        ("lighter", "page", lighter_crf, frames / f"{stem}_page.raw", frames / f"{stem}_pagefile_page.raw"),
    )
    names = {
        "harsher": "Harsher file",
        "lighter": "Lighter file",
        "opening": "opening",
        "page": "page",
    }
    results = []
    drops = {}
    print(
        f"Clip {stem}. Harsher file and lighter file, opening frame and page frame. "
        "contrast.csv is not rewritten.",
        flush=True,
    )
    for file_name, place, crf, orig, comp in jobs:
        prefix = saved / f"{stem}_{file_name}_{place}"
        change, drop = compare_grids(orig, comp, prefix)
        key = f"{file_name} {place}"
        drops[key] = drop
        results.append((file_name, place, crf, float(change.mean()), float(drop.mean())))
        print(f"{names[file_name]}, CRF {crf}, {names[place]}.", flush=True)
        print(f"Mean pixel change {change.mean():.2f}. Mean contrast drop {drop.mean():.2f}.", flush=True)
        print("mismatches 0", flush=True)
    print("Ordinary C, optimized C, and AVX2 agree on all four frames.", flush=True)
    _stem, pairs = ready_pairs(stem)
    for method, label in (
        ("ordinary", "Ordinary C"),
        ("compiler", "Optimized C"),
        ("avx2", "AVX2"),
    ):
        print(label, flush=True)
        for name, orig, comp in pairs:
            values = score_pair(method, orig, comp)
            print(f"  {name}: {values['squares']} squares, mean drop {values['mean_drop']}", flush=True)
    lines = [
        f"Clip {stem}.",
        "Ordinary C, optimized C, and AVX2 agree.",
        "contrast.csv was not written.",
        "",
    ]
    for file_name, place, crf, change_mean, drop_mean in results:
        lines.append(
            f"{names[file_name]}, CRF {crf}, {names[place]}: "
            f"mean pixel change {change_mean:.2f}, mean contrast drop {drop_mean:.2f}"
        )
    means = {f"{file_name} {place}": drop_mean for file_name, place, _crf, _change, drop_mean in results}
    panels = [
        (f"Harsher file, opening, CRF {harsher_crf}", drops["harsher opening"]),
        (f"Harsher file, page, CRF {harsher_crf}", drops["harsher page"]),
        (f"Lighter file, opening, CRF {lighter_crf}", drops["lighter opening"]),
        (f"Lighter file, page, CRF {lighter_crf}", drops["lighter page"]),
    ]
    heatmap = draw_heatmap(saved, stem, panels)
    marks = draw_marks(saved, stem, frames, drops, means)
    letters = draw_letters(saved, stem, frames, drops["harsher page"])
    note = saved / f"{stem}_results.txt"
    lines.extend(
        [
            f"Red square map: {heatmap.name}",
            f"Red marks on the frames: {marks.name}",
            f"Red marks on the page letters: {letters.name}",
        ]
    )
    note.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Results saved to {note.resolve()}", flush=True)
    print(f"Red square map saved to {heatmap.resolve()}", flush=True)
    print(f"Red marks on the frames saved to {marks.resolve()}", flush=True)
    print(f"Red marks on the page letters saved to {letters.resolve()}", flush=True)
    print("selftest ok", flush=True)


def main():
    args = sys.argv[1:]
    methods = {"--ordinary": "ordinary", "--compiler": "compiler", "--avx2": "avx2"}
    if len(args) == 3 and args[0] == "--selftest" and args[1] == "--clip":
        run_selftest(args[2])
        return
    if len(args) == 2 and args[0] == "--clip":
        run_clip(args[1])
        return
    if len(args) == 3 and args[0] == "--clip" and args[2] in methods:
        run_one(args[1], methods[args[2]])
        return
    if args:
        raise SystemExit(
            "usage: damage_map.py --selftest --clip 01\n"
            "       damage_map.py --clip 01 [--ordinary|--compiler|--avx2]"
        )
    compile_damage()
    selftest = subprocess.run(
        [str(BUILD / "damage_run.exe"), "--selftest"],
        check=True,
        capture_output=True,
        text=True,
        cwd=BUILD,
    )
    if "selftest ok" not in selftest.stdout or "mismatches 0" not in selftest.stdout:
        raise SystemExit(selftest.stdout + selftest.stderr)
    print(selftest.stdout, end="")

    OUT.mkdir(parents=True, exist_ok=True)
    frames = OUT / "frames"
    grids = OUT / "grids"
    frames.mkdir(parents=True, exist_ok=True)
    grids.mkdir(parents=True, exist_ok=True)
    summary_path = OUT / "summary.csv"
    records = []

    comparison_ids = {row["clip"] for row in decisions()}
    for row in load_decisions():
        clip = row["clip"]
        page = int(row["settled_frames"].split()[0])
        pairs = (
            ("opening", 0),
            ("page", page),
        )
        files = []
        if row["spread_crf"].strip():
            files.append(("spaced", int(row["spread_crf"])))
        if row["settled_crf"].strip():
            files.append(("pagefile", int(row["settled_crf"])))
        if not files:
            print(f"clip {clip} has no chosen file", flush=True)
            continue
        print(f"clip {clip} page frame {page}", flush=True)
        for place, frame in pairs:
            gray_frame(CLIPS / f"{clip}.mkv", frame, frames / f"{clip}_{place}.raw")
        for file_name, crf in files:
            compressed = CLIPS / "work" / clip / "encodes" / f"crf{crf}.mp4"
            for place, frame in pairs:
                gray_frame(compressed, frame, frames / f"{clip}_{file_name}_{place}.raw")
                prefix = grids / f"{clip}_{file_name}_{place}"
                change, drop = run_pair(
                    frames / f"{clip}_{place}.raw",
                    frames / f"{clip}_{file_name}_{place}.raw",
                    prefix,
                )
                records.append(
                    {
                        "clip": clip,
                        "file": file_name,
                        "crf": crf,
                        "place": place,
                        "frame": frame,
                        "pixel_change_mean": f"{change.mean():.2f}",
                        "contrast_drop_mean": f"{drop.mean():.2f}",
                    }
                )
                print(
                    f"  {file_name} crf {crf} {place} "
                    f"change {change.mean():.1f} drop {drop.mean():.1f}",
                    flush=True,
                )

    with summary_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)
    print(summary_path)

    draw_clip01(records)
    write_reading([row for row in records if row["clip"] in comparison_ids])


def grid(clip, file_name, place, kind):
    path = OUT / "grids" / f"{clip}_{file_name}_{place}_{kind}.bin"
    dtype = "<u4" if kind == "change" else "<i4"
    return np.fromfile(path, dtype=dtype).reshape(BLOCKS_Y, BLOCKS_X)


def draw_clip01(records):
    clip_rows = [row for row in records if row["clip"] == "01"]
    fig, axes = plt.subplots(2, 2, figsize=(8.2, 5.4))
    order = (("spaced", "opening"), ("spaced", "page"), ("pagefile", "opening"), ("pagefile", "page"))
    titles = {
        ("spaced", "opening"): "Spaced-frame file, opening",
        ("spaced", "page"): "Spaced-frame file, page",
        ("pagefile", "opening"): "Page-frame file, opening",
        ("pagefile", "page"): "Page-frame file, page",
    }
    drops = [grid("01", file_name, place, "drop") for file_name, place in order]
    limit = max(abs(int(item.min())) for item in drops + [drops[0]])
    limit = max(limit, max(int(item.max()) for item in drops))
    for axis, (file_name, place), values in zip(axes.ravel(), order, drops):
        crf = next(row["crf"] for row in clip_rows if row["file"] == file_name and row["place"] == place)
        image = axis.imshow(values, cmap="coolwarm", vmin=-limit, vmax=limit, interpolation="nearest")
        axis.set_title(f"{titles[(file_name, place)]}, CRF {crf}", fontsize=9)
        axis.set_xticks([])
        axis.set_yticks([])
    fig.colorbar(image, ax=axes.ravel().tolist(), fraction=0.03, pad=0.02, label="Contrast drop")
    fig.suptitle("Clip 01. Red means the square lost stroke contrast.", fontsize=11)
    fig.savefig(OUT / "clip01_contrast.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(OUT / "clip01_contrast.png")


def mean_of(records, file_name, place, key):
    values = [float(row[key]) for row in records if row["file"] == file_name and row["place"] == place]
    return sum(values) / len(values)


def write_reading(records):
    lines = [
        f"{len({row['clip'] for row in records})} comparison clips, scene-cut off. Means of the 16x16 squares.",
        "pixel_change is the sum of absolute differences in a square.",
        "contrast_drop is original stroke contrast minus compressed stroke contrast.",
        "",
    ]
    for file_name, label in (("spaced", "Spaced-frame file"), ("pagefile", "Page-frame file")):
        counted = {row["clip"] for row in records if row["file"] == file_name}
        lines.append(f"{label}, {len(counted)} clips")
        for place in ("opening", "page"):
            lines.append(
                f"  {place}: pixel change {mean_of(records, file_name, place, 'pixel_change_mean'):.1f}, "
                f"contrast drop {mean_of(records, file_name, place, 'contrast_drop_mean'):.1f}"
            )
        lines.append("")
    text = "\n".join(lines)
    (OUT / "reading.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    sys.exit(main())
