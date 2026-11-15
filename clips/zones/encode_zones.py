"""Encode each clip as three strengths, and score those files on their own.

The opening and the picture after the page use the CRF the spread-out frames
already accepted. The 20-frame page uses the CRF the settled frames accepted.
Nothing in clips/decisions.csv, clips/work, or clips/log.csv is written.

A clip whose two CRFs are already the same is not encoded again. Its row
copies the one-file numbers, because a zone would not change the strength.
"""

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

CLIPS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIPS))
import run_system as rs  # noqa: E402

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
RESULTS = HERE / "span_results.csv"
TARGET = rs.TARGET

FIELDS = [
    "clip",
    "group",
    "page_start",
    "page_end",
    "easy_crf",
    "page_crf",
    "encoded",
    "zone_bytes",
    "zone_ninth",
    "zone_ninth_frame",
    "zone_shortfall",
    "zone_below",
    "page_below",
    "outside_below",
    "page_min",
    "outside_min",
    "spread_bytes",
    "spread_ninth",
    "spread_shortfall",
    "settled_bytes",
    "settled_ninth",
    "settled_shortfall",
]


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def count_packets(path):
    proc = subprocess.run(
        [str(rs.FFMPEG), "-hide_banner", "-loglevel", "info", "-i", str(path), "-c", "copy", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    found = re.findall(r"frame=\s*(\d+)", proc.stderr)
    if proc.returncode != 0 or not found:
        raise SystemExit(f"could not count frames in {path}")
    return int(found[-1])


def encode_span(reference, dest, crf, start, end):
    expected = end - start
    if dest.exists() and dest.stat().st_size > 0 and count_packets(dest) == expected:
        return
    if dest.exists():
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    rs.run(
        [
            "-i", str(reference),
            "-vf", f"trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS",
            "-an",
            "-frames:v", str(expected),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-g", "999",
            "-keyint_min", "999",
            "-sc_threshold", "0",
            str(dest),
        ]
    )
    got = count_packets(dest)
    if got != expected:
        raise SystemExit(f"{dest.name} has {got} frames, expected {expected}")


def join(parts, counts, dest):
    """Copy the three bitstreams into one file.

    Each piece keeps the timestamps from its own encode. The duration lines
    place the next piece after the previous one, at exactly frame_count/30.
    Without that, the joins share one timestamp and VMAF scores those frames as 0.
    """
    lines = ["ffconcat version 1.0\n"]
    for index, (part, count) in enumerate(zip(parts, counts)):
        lines.append(f"file '{part.name}'\n")
        if index != len(parts) - 1:
            lines.append(f"duration {count / 30:.10f}\n")
    listing = dest.with_suffix(".txt")
    listing.write_text("".join(lines), encoding="utf-8")
    if dest.exists():
        dest.unlink()
    rs.run(["-f", "concat", "-safe", "0", "-i", listing.name, "-c", "copy", dest.name], cwd=dest.parent)
    got = count_packets(dest)
    if got != rs.TOTAL:
        raise SystemExit(f"{dest.name} has {got} frames, expected {rs.TOTAL}")


def score_span(reference, distorted, start, end, log_path):
    """VMAF for one piece against the same frames of the lossless clip.

    Scoring the joined file instead lets one shared timestamp at a join
    come back as 0, even when that frame's picture is intact.
    """
    expected = end - start
    if log_path.exists():
        data = json.loads(log_path.read_text(encoding="utf-8"))
        scores = [float(row["metrics"]["vmaf"]) for row in data["frames"]]
        if len(scores) == expected:
            return scores
        log_path.unlink()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    rs.run(
        [
            "-i", str(distorted),
            "-i", str(reference),
            "-lavfi",
            "[0:v]format=yuv420p,setpts=PTS-STARTPTS[dist];"
            f"[1:v]trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS,format=yuv420p[ref];"
            f"[dist][ref]libvmaf=log_fmt=json:log_path={log_path.name}:n_subsample=1:n_threads=8",
            "-f", "null", "-",
        ],
        cwd=log_path.parent,
    )
    data = json.loads(log_path.read_text(encoding="utf-8"))
    scores = [float(row["metrics"]["vmaf"]) for row in data["frames"]]
    if len(scores) != expected:
        raise SystemExit(f"{log_path.name} has {len(scores)} scores, expected {expected}")
    return scores


def blank(value):
    return "" if value is None else value


def result_row(meta, decision, scores, zone_path, encoded):
    page_start = int(decision["cuts"].split()[0])
    page_end = int(decision["cuts"].split()[1])
    easy = int(decision["spread_crf"])
    page = int(decision["settled_crf"])
    row = {
        "clip": meta["clip"],
        "group": meta["group"],
        "page_start": page_start,
        "page_end": page_end,
        "easy_crf": easy,
        "page_crf": page,
        "encoded": encoded,
        "spread_bytes": decision["spread_bytes"],
        "spread_ninth": decision["spread_ninth"],
        "spread_shortfall": decision["spread_shortfall"],
        "settled_bytes": decision["settled_bytes"],
        "settled_ninth": decision["settled_ninth"],
        "settled_shortfall": decision["settled_shortfall"],
    }
    if scores is None:
        for key in (
            "zone_bytes",
            "zone_ninth",
            "zone_ninth_frame",
            "zone_shortfall",
            "zone_below",
            "page_below",
            "outside_below",
            "page_min",
            "outside_min",
        ):
            row[key] = ""
        return row

    ninth_frame, ninth = rs.nth_worst(scores, 9)
    inside = scores[page_start:page_end]
    outside = scores[:page_start] + scores[page_end:]
    row.update(
        {
            "zone_bytes": zone_path.stat().st_size,
            "zone_ninth": f"{ninth:.4f}",
            "zone_ninth_frame": ninth_frame,
            "zone_shortfall": f"{max(0.0, TARGET - ninth):.4f}",
            "zone_below": sum(score < TARGET for score in scores),
            "page_below": sum(score < TARGET for score in inside),
            "outside_below": sum(score < TARGET for score in outside),
            "page_min": f"{min(inside):.4f}",
            "outside_min": f"{min(outside):.4f}",
        }
    )
    return row


def write_results(rows):
    with RESULTS.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    log = {row["clip"]: row for row in read_rows(CLIPS / "log.csv")}
    decisions = {row["clip"]: row for row in read_rows(CLIPS / "decisions.csv")}
    order = [row["clip"] for row in read_rows(CLIPS / "log.csv") if row["status"] == "built"]
    done = {}
    if RESULTS.exists():
        for row in read_rows(RESULTS):
            if row.get("zone_ninth") or row.get("encoded") in ("same", "no-spread"):
                done[row["clip"]] = row

    rows = []
    for name in order:
        if name in done:
            print("keep", name, flush=True)
            rows.append(done[name])
            continue

        meta = log[name]
        decision = decisions[name]
        cuts = [int(part) for part in decision["cuts"].split()]
        if len(cuts) < 2 or cuts[1] - cuts[0] != int(meta["hold"]):
            raise SystemExit(f"{name} page length does not match the log")
        easy = decision["spread_crf"].strip()
        page = decision["settled_crf"].strip()
        if not easy or not page:
            print(f"clip {name}: no spread CRF, zone not encoded", flush=True)
            record = {
                "clip": name,
                "group": meta["group"],
                "page_start": cuts[0],
                "page_end": cuts[1],
                "easy_crf": easy,
                "page_crf": page,
                "encoded": "no-spread",
                "spread_bytes": decision["spread_bytes"],
                "spread_ninth": decision["spread_ninth"],
                "spread_shortfall": decision["spread_shortfall"],
                "settled_bytes": decision["settled_bytes"],
                "settled_ninth": decision["settled_ninth"],
                "settled_shortfall": decision["settled_shortfall"],
            }
            for key in (
                "zone_bytes",
                "zone_ninth",
                "zone_ninth_frame",
                "zone_shortfall",
                "zone_below",
                "page_below",
                "outside_below",
                "page_min",
                "outside_min",
            ):
                record[key] = ""
            rows.append(record)
            write_results(rows)
            continue

        reference = CLIPS / f"{name}.mkv"
        if not reference.exists():
            raise SystemExit(f"missing {reference}")

        if int(easy) == int(page):
            print(f"clip {name}: both rules chose CRF {easy}, no zone encode", flush=True)
            record = result_row(meta, decision, None, None, "same")
            record["zone_bytes"] = decision["settled_bytes"]
            record["zone_ninth"] = decision["settled_ninth"]
            record["zone_ninth_frame"] = decision["settled_ninth_frame"]
            record["zone_shortfall"] = decision["settled_shortfall"]
            rows.append(record)
            write_results(rows)
            continue

        page_start, page_end = cuts[0], cuts[1]
        folder = WORK / name
        print(
            f"clip {name}: easy CRF {easy}, page CRF {page}, frames {page_start}-{page_end - 1}",
            flush=True,
        )
        before = folder / "before.mp4"
        middle = folder / "page.mp4"
        after = folder / "after.mp4"
        encode_span(reference, before, int(easy), 0, page_start)
        encode_span(reference, middle, int(page), page_start, page_end)
        encode_span(reference, after, int(easy), page_end, rs.TOTAL)
        zone = folder / "zoned.mp4"
        join(
            (before, middle, after),
            (page_start, page_end - page_start, rs.TOTAL - page_end),
            zone,
        )
        scores = (
            score_span(reference, before, 0, page_start, folder / "before.json")
            + score_span(reference, middle, page_start, page_end, folder / "page.json")
            + score_span(reference, after, page_end, rs.TOTAL, folder / "after.json")
        )
        if len(scores) != rs.TOTAL:
            raise SystemExit(f"{name} scores {len(scores)} frames, expected {rs.TOTAL}")
        record = result_row(meta, decision, scores, zone, "yes")
        print(
            f"  zoned ninth {record['zone_ninth']} shortfall {record['zone_shortfall']} "
            f"bytes {record['zone_bytes']} page-below {record['page_below']} "
            f"outside-below {record['outside_below']}",
            flush=True,
        )
        rows.append(record)
        write_results(rows)

    write_results(rows)
    print("wrote", RESULTS, flush=True)


if __name__ == "__main__":
    main()
