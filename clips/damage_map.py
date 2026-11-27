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


def main():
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
