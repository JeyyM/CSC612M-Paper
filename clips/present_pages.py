"""One sheet per clip: the plain screen and the dense page, before and after.

The red tint is stroke-contrast lost in a 16x16 square. The number under each
compressed picture is the mean of those squares. The same red means the same
loss on every clip.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import damage_map as dm

PRESENT = dm.OUT / "present"
FULL_RED = 250


def all_rows():
    with (dm.CLIPS / "decisions.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_gray(path):
    data = np.fromfile(path, dtype=np.uint8)
    if data.size != dm.WIDTH * dm.HEIGHT:
        raise SystemExit(f"{path} has {data.size} bytes")
    return data.reshape(dm.HEIGHT, dm.WIDTH)


def grid_path(clip, file_name, place):
    return dm.OUT / "grids" / f"{clip}_{file_name}_{place}_drop.bin"


def drop_image(clip, file_name, place):
    grid = np.fromfile(grid_path(clip, file_name, place), dtype="<i4")
    grid = grid.reshape(dm.BLOCKS_Y, dm.BLOCKS_X)
    painted = np.repeat(np.repeat(grid, 16, axis=0), 16, axis=1)
    full = np.zeros((dm.HEIGHT, dm.WIDTH), dtype=np.float32)
    full[: painted.shape[0], : painted.shape[1]] = painted
    return float(grid.mean()), np.clip(full / FULL_RED, 0, 1)


def ensure(clip, place, frame, spread, settled):
    frames = dm.OUT / "frames"
    grids = dm.OUT / "grids"
    original = frames / f"{clip}_{place}.raw"
    dm.gray_frame(dm.CLIPS / f"{clip}.mkv", frame, original)
    for file_name, crf in (("spaced", spread), ("pagefile", settled)):
        raw = frames / f"{clip}_{file_name}_{place}.raw"
        grid = grid_path(clip, file_name, place)
        ready = (
            raw.exists()
            and raw.stat().st_size == dm.WIDTH * dm.HEIGHT
            and grid.exists()
            and grid.stat().st_size == dm.BLOCKS_X * dm.BLOCKS_Y * 4
        )
        if ready:
            continue
        compressed = dm.CLIPS / "work" / clip / "encodes" / f"crf{crf}.mp4"
        dm.gray_frame(compressed, frame, raw)
        dm.run_pair(original, raw, grids / f"{clip}_{file_name}_{place}")


def show(axis, gray, red, title):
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


def grid_mean(clip, file_name, place):
    grid = np.fromfile(grid_path(clip, file_name, place), dtype="<i4")
    return float(grid.mean())


def sheet_ready(clip):
    dest = PRESENT / f"{clip}.png"
    if not dest.exists():
        return False
    for file_name in ("spaced", "pagefile"):
        for place in ("opening", "page"):
            path = grid_path(clip, file_name, place)
            if not path.exists() or path.stat().st_size != dm.BLOCKS_X * dm.BLOCKS_Y * 4:
                return False
    return True


def one_clip(row):
    clip = row["clip"]
    kind = "plain opening" if row["group"] == "comparison" else "busier opening"
    if not row["spread_crf"].strip() or not row["settled_crf"].strip():
        print(f"skip {clip}", flush=True)
        return None
    page = int(row["settled_frames"].split()[0])
    spread = int(row["spread_crf"])
    settled = int(row["settled_crf"])
    if sheet_ready(clip):
        print(f"keep {clip}", flush=True)
        return {
            "clip": clip,
            "group": row["group"],
            "kind": kind,
            "open_small": grid_mean(clip, "spaced", "opening"),
            "page_small": grid_mean(clip, "spaced", "page"),
            "open_large": grid_mean(clip, "pagefile", "opening"),
            "page_large": grid_mean(clip, "pagefile", "page"),
        }
    frames = dm.OUT / "frames"
    ensure(clip, "opening", 0, spread, settled)
    ensure(clip, "page", page, spread, settled)

    opening = load_gray(frames / f"{clip}_opening.raw")
    page_gray = load_gray(frames / f"{clip}_page.raw")
    spaced_open = load_gray(frames / f"{clip}_spaced_opening.raw")
    gentle_open = load_gray(frames / f"{clip}_pagefile_opening.raw")
    spaced_page = load_gray(frames / f"{clip}_spaced_page.raw")
    gentle_page = load_gray(frames / f"{clip}_pagefile_page.raw")
    open_small, open_small_red = drop_image(clip, "spaced", "opening")
    open_large, open_large_red = drop_image(clip, "pagefile", "opening")
    page_small, page_small_red = drop_image(clip, "spaced", "page")
    page_large, page_large_red = drop_image(clip, "pagefile", "page")

    screen = "Plain screen" if row["group"] == "comparison" else "Busier screen"
    y, x, height, width = text_window(page_gray)
    fig, axes = plt.subplots(3, 3, figsize=(12.6, 11.2))
    show(axes[0, 0], opening, None, f"{screen}, before")
    show(axes[0, 1], spaced_open, open_small_red, f"Smaller file. Lost {open_small:.1f}")
    show(axes[0, 2], gentle_open, open_large_red, f"Larger file. Lost {open_large:.1f}")
    show(axes[1, 0], page_gray, None, "Dense page, before")
    show(axes[1, 1], spaced_page, page_small_red, f"Smaller file. Lost {page_small:.1f}")
    show(axes[1, 2], gentle_page, page_large_red, f"Larger file. Lost {page_large:.1f}")
    show(axes[2, 0], page_gray[y : y + height, x : x + width], None, "The page, larger")
    show(axes[2, 1], spaced_page[y : y + height, x : x + width], None, "Same spot, smaller file")
    show(axes[2, 2], gentle_page[y : y + height, x : x + width], None, "Same spot, larger file")
    fig.suptitle(
        f"Clip {clip}. On the smaller file the {screen.lower()} lost {open_small:.1f} "
        f"and the page lost {page_small:.1f}.\n"
        "The number is the average contrast lost in each square. "
        "Red uses the same scale on every clip. The bottom row has no red.",
        fontsize=12,
    )
    fig.tight_layout()
    dest = PRESENT / f"{clip}.png"
    fig.savefig(dest, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(
        f"{clip} smaller opening {open_small:.1f} page {page_small:.1f} "
        f"larger opening {open_large:.1f} page {page_large:.1f}",
        flush=True,
    )
    return {
        "clip": clip,
        "group": row["group"],
        "kind": kind,
        "open_small": open_small,
        "page_small": page_small,
        "open_large": open_large,
        "page_large": page_large,
    }


def draw_overview(items):
    comparison = [item for item in items if item["group"] == "comparison"]
    labels = [item["clip"] for item in comparison]
    x = np.arange(len(labels))
    width = 0.38
    fig, axis = plt.subplots(figsize=(11.2, 3.6))
    axis.bar(x - width / 2, [item["open_small"] for item in comparison], width, color="#b7bcc3", label="Plain screen")
    axis.bar(x + width / 2, [item["page_small"] for item in comparison], width, color="#8c2f2f", label="Dense page")
    axis.set_xticks(x)
    axis.set_xticklabels(labels)
    axis.set_ylabel("Contrast lost")
    axis.set_xlabel("Clip")
    axis.legend(frameon=False)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    fig.tight_layout()
    dest = PRESENT / "overview.png"
    fig.savefig(dest, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(dest)


def mean_of(items, key):
    return sum(item[key] for item in items) / len(items)


def write_numbers(items):
    path = dm.OUT / "contrast.csv"
    fields = ["clip", "group", "open_small", "page_small", "open_large", "page_large"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "clip": item["clip"],
                    "group": item["group"],
                    **{key: f"{item[key]:.2f}" for key in fields[2:]},
                }
            )
    print(path)


def write_index(items):
    comparison = [item for item in items if item["group"] == "comparison"]
    page_higher = [
        item for item in comparison if item["page_small"] > item["open_small"]
    ]
    exceptions = [
        item for item in comparison if item["page_small"] <= item["open_small"]
    ]
    open_mean = mean_of(comparison, "open_small")
    page_mean = mean_of(comparison, "page_small")
    gentle_page = mean_of(comparison, "page_large")
    exception_text = ""
    if exceptions:
        bits = [
            f"clip {item['clip']} ({item['open_small']:.1f} on the screen, {item['page_small']:.1f} on the page)"
            for item in exceptions
        ]
        exception_text = " The page is not higher on " + " and ".join(bits) + "."
    parts = [
        "<!DOCTYPE html>",
        "<html><head><meta charset='utf-8'>",
        "<title>Plain screens and dense pages</title>",
        "<style>body{font-family:Georgia,serif;max-width:1100px;margin:32px auto;color:#222;}",
        "img{width:100%;height:auto;} h1{font-size:22px;} p{font-size:16px;line-height:1.45;}</style>",
        "</head><body>",
        "<h1>Plain screens lose little. Dense pages lose more.</h1>",
        "<p>Each clip holds a screen, then a page of text for about two-thirds of a second. "
        "The smaller file was chosen without looking at the page. "
        "The larger file was chosen from the page itself. "
        f"On the {len(comparison)} clips with a plain opening, that smaller file loses {open_mean:.1f} "
        f"on the screen and {page_mean:.1f} on the page. "
        f"The page is higher on {len(page_higher)} of the {len(comparison)}.{exception_text} "
        f"The larger file brings the page's loss down to {gentle_page:.1f}. "
        "The boundary clips start on a busier screen and are kept out of that average.</p>",
        "<p>The number is the average contrast lost inside each 16 by 16 square. "
        "Red marks the squares that lost contrast. The same red means the same loss on every clip. "
        "The bottom row of each sheet is the page, shown larger and without red, so the letters can be read.</p>",
        "<img src='overview.png' alt='Contrast lost on the plain screen and on the page, twelve clips'>",
    ]
    for item in items:
        parts.append(f"<h2>Clip {item['clip']}</h2>")
        parts.append(
            f"<p>{item['kind'].capitalize()}. "
            f"Smaller file: the screen lost {item['open_small']:.1f}, the page lost {item['page_small']:.1f}. "
            f"Larger file: the screen lost {item['open_large']:.1f}, the page lost {item['page_large']:.1f}.</p>"
        )
        parts.append(f"<img src='{item['clip']}.png' alt='Clip {item['clip']}, plain screen and dense page'>")
    parts.append("</body></html>")
    (PRESENT / "index.html").write_text("\n".join(parts), encoding="utf-8")
    print(PRESENT / "index.html")


def main():
    dm.compile_damage()
    PRESENT.mkdir(parents=True, exist_ok=True)
    (dm.OUT / "frames").mkdir(parents=True, exist_ok=True)
    (dm.OUT / "grids").mkdir(parents=True, exist_ok=True)
    rows = sorted(all_rows(), key=lambda row: int(row["clip"]))
    items = [item for row in rows if (item := one_clip(row))]
    write_numbers(items)
    draw_overview(items)
    write_index(items)


if __name__ == "__main__":
    main()
