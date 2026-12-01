# CSC612M Integrating Project

Juan Miguel Miranda, Jean Khladyn Stefanie Abarquez, and Kimberly Klaire Gamboa.

Advanced Computer Architecture, Integrating Project. 1st Term, 2026-2027.

This is the progress of the project, newest first. A screen recording is often an easy picture with one short dense page. A few frames spread through the clip can miss that page, and one harsh compression strength is then kept for the whole file. The course work is the comparison that finds the page, written three ways and timed. The file work is what those cuts are used for. By the end, a second comparison measured the contrast on each square, and a zoned file spent the gentler strength only on the page.

The encoding is x264. The timed work is the image comparison, not the encoder.

---

# Final

1 December 2026.

At the midpoint the brightness clock was done on eighteen clips, and the file result was still open. The final stretch grew the set to thirty-six clips, built the contrast grid, and kept the zoned file as the result.

## The clips

Each clip is built from still pictures.

| | |
|---|---|
| Resolution | 1920 by 1080 |
| Frame rate | 30 frames per second |
| Length | 30 seconds, 900 frames |
| Dense page | 20 frames |

The clip opens on one picture, cuts to a dense page, and cuts back. There is no fade. The program is not told when the page starts. The start was drawn from a fixed seed and written down before the eight even frames were computed.

Clips 01-12 and 19-30 open on a simple picture. Clips 13-18 and 31-36 open on a busier picture. The second group checks whether the result still holds when the opening is already harder.

## Finding the page

The page finder compares each frame with the next. For every pixel it takes the absolute difference in brightness and adds those differences up. A quiet pair stays small. A cut jumps. One frame is 2,073,600 pixels, and one clip is 899 pairs.

The same sum is three builds.

1. Ordinary C, one pixel at a time, with the vectorizer off.
2. Optimized C, the same source, with AVX2 and the vectorizer on.
3. AVX2, 32 pixels at a time with `vpsadbw`, and a short ordinary tail for the pixels left over.

On all 36 clips the three builds agree. `clips/cuts.txt` records 899 pairs, 0 mismatches, and the same cut frames from each build.

The clock starts after the frames are in memory. Each build is warmed up once and then run five times. The table keeps the middle run. Decoding, encoding, and VMAF stay outside the clock. The time below is the mean of the per-clip medians. The speedup is the mean of the per-clip ratios, and the range of those ratios is in parentheses.

| Build | Mean time | Against ordinary C | Against optimized C |
|---|---:|---:|---:|
| Ordinary C | 1.263 s | 1.00x | - |
| Optimized C | 0.528 s | 2.39x (2.34-2.41) | 1.00x |
| AVX2 | 0.107 s | 11.92x (9.40-13.46) | 4.98x (3.95-5.59) |

The midpoint clock, on the first eighteen clips, was 1.265 s, 0.528 s, and 0.104 s, at 2.40x, 12.35x, and 5.15x. The larger set moves the figures slightly. The order is the same. The compiler still removes a large part of the time, and the AVX2 loop is faster than that.

## The contrast grid

The second comparison looks at one frame before and after compression. The frame is split into non-overlapping 16 by 16 squares. The rows that do not fill a square are left out. Each square has an average, and a spread: the sum of absolute deviations from that average, across 256 pixels. The drop is the original spread minus the compressed spread. A drop near zero means the square kept its contrast. The drop is a change in that spread. It is not a score of whether a person can read the page.

The same three builds compute the grids. The AVX2 loop is 16 pixels wide, because one row of a square is 16 pixels. A time is kept only after the three grids agree. The clock times two frames per clip, the opening and the page. That is a different workload from the brightness sum over 899 pairs, so the two clocks sit side by side.

| Build | Mean time | Against ordinary C | Against optimized C |
|---|---:|---:|---:|
| Ordinary C | 8.66 ms | 1.00x | - |
| Optimized C | 2.42 ms | 3.59x (2.94-3.85) | 1.00x |
| AVX2 | 1.49 ms | 5.84x (4.65-6.58) | 1.63x (1.33-1.93) |

The grid's speedup is smaller because each square also builds the average and the spread, and the AVX2 loop is 16 pixels wide rather than 32.

On the harsher file, the mean drop is:

| Picture | Clips | Mean drop |
|---|---:|---:|
| Simple openings | 22 | 15.06 |
| Medium openings | 12 | 51.71 |
| Dense pages | 34 | 113.68 |

The page loses more of its contrast than the opening does. A busier opening loses more than a simple one.

## Choosing the strength

The strength is a CRF in x264. A higher CRF makes a smaller, rougher file. A lower CRF makes a larger file that stays closer to the original. The search starts at 28, 32, 36, 40, and 44, and fills the integers between a pass and a miss. A strength is kept only while the worst of its own eight frames is still at least 90 on VMAF. The highest such strength is the one that is kept. VMAF compares each encoded frame with the original. The score of 90 is the rule's target. It is not a claim that the page can be read.

Two sets of eight frames each make a choice.

- Spread frames sit evenly through the 900 frames. A 20-frame page fits in the gaps, so those frames can sit on the opening and accept a harsh strength.
- Page frames sit on the page the brightness sum found, and they accept a lighter strength.

Three files are built from those two choices.

| File | What it keeps |
|---|---|
| Strong | The spread-frame strength, for all 900 frames |
| Lighter | The page-frame strength, for all 900 frames |
| Zoned | The lighter strength on the page, and the harsh strength before it and after it |

The search is not run again inside the zone. Where the two strengths are already the same, the zoned file is that one file. Clips 22 and 28 have no spread strength, so they stay out of the simple-opening means.

The zoned encode turns the encoder's automatic scene change off, so the cut does not become a fresh keyframe in the middle of the file. The earlier single-strength pass, with that scene change left on, stays in `reports/single_choice`.

## How the finished file is scored

The eight frames chose the strength. The finished file is scored on all 900 frames. Those scores are sorted from worst to best, and the ninth-worst is the file's score. A 20-frame page can hide inside an average of 900 frames. The ninth-worst can still land on it. The shortfall is how far that score sits below 90, and it is zero when the score is 90 or higher. A ninth-worst of 84 is a shortfall of 6. File size is read beside the shortfall.

For the zoned file, the scores are the three sections put back in order: before the page, the page, and after it. The ninth-worst is then taken from that sequence.

## The files

Simple openings, 22 clips.

| File | Ninth-worst | Shortfall below 90 | Size |
|---|---:|---:|---:|
| Strong | 83.42 | 6.75 | 164 KB |
| Lighter | 90.62 | 0 | 200 KB |
| Zoned | 90.73 | 0 | 190 KB |

The strong file is the smallest, and its score sits below 90. The lighter file clears 90 by staying light for every frame. The zoned file also clears 90, and it is 4.8 percent smaller than the lighter file. That percentage is the mean of the per-clip size ratios.

Medium openings, 12 clips.

| File | Ninth-worst | Shortfall below 90 | Size |
|---|---:|---:|---:|
| Strong | 86.88 | 3.15 | 229 KB |
| Lighter | 90.55 | 0 | 257 KB |
| Zoned | 90.66 | 0 | 248 KB |

The zoned file still clears 90. It is 8.2 percent larger than the strong file and 3.6 percent smaller than the lighter file. The saving is smaller because the opening itself is already harder.

Clip 01 shows the miss on one file. The page is frames 538 to 557. The eight spread frames miss it and accept CRF 36. That strength is kept for all 900 frames. The ninth-worst of that file is 81.89, inside the page. The eight frames that chose the strength had cleared 90.

## The machine

| | |
|---|---|
| Processor | AMD Ryzen 9 5900HS, with AVX2 |
| Memory | 16 GB |
| Operating system | 64-bit Windows 10 |
| Compiler | GCC |
| Assembly | NASM |
| Video | FFmpeg, with x264 for compression and VMAF for the frame scores |
| GPU | None required |

---

# Mid-milestone

9 November 2026.

By the midpoint the course piece was running, and the file result was still ahead.

Eighteen clips were built. Each one is 1920 by 1080, thirty seconds, and 900 frames, with a hard cut onto a dense page held for twenty frames. Clips 01-12 open on a simple picture. Clips 13-18 open on a busier picture and were kept as a boundary set.

The brightness sum existed in the three forms the proposal asked for. Ordinary C had the vectorizer off. Optimized C was the same source with AVX2 and the vectorizer on. AVX2 handled 32 pixels with one `vpsadbw`. That loop was the whole of the AVX2 work at the midpoint.

The three builds received the same gray frames. On all eighteen clips the check was 899 pairs and 2,073,600 pixels, with 0 mismatches, and the same cut frames. The clock loaded the frames first, warmed up once, ran five times, and kept the middle run.

| Build | Mean time | Range | Against ordinary C | Against optimized C |
|---|---:|---:|---:|---:|
| Ordinary C | 1.265 s | 1.255-1.304 s | 1.00x | - |
| Optimized C | 0.528 s | 0.522-0.558 s | 2.40x | 1.00x |
| AVX2 | 0.104 s | 0.093-0.135 s | 12.35x | 5.15x |

Each time is the mean of eighteen medians. Decoding, encoding, and scoring stayed outside the clock.

A first round of compressed files had already been made, once with the encoder's automatic scene change turned off and once with it left on. For each clip that round noted how the frames were chosen, a quality score, the distance from the target, and the file size. It was an early record.

Still open at the midpoint:

1. Which frames choose the strength, and the tradeoff of file size against VMAF.
2. More than one strength along the clip, as the picture changes. That choice was allowed to go unused.
3. A second comparison where AVX2 might apply. Finding a candidate was the plan. Building it was not a commitment yet.
4. The size-and-score comparison with the encoder's automatic scene change left on.

The aim written down then was a smaller file that still meets the quality target. Frames spread through the clip can miss the page and accept a smaller, rougher file. Frames taken on the new picture can hold the target, and that file is larger.

---

# Proposal

13 October 2026.

The project started from a screen recording that is easy to compress, except for a short flash of dense text: a slide, a menu, or a paragraph. That moment can last less than a second. A check that looks at only a few frames spread through the clip can miss it. The encoder may then compress the whole file more harshly, and the text is the part most likely to lose quality first.

The course work was the comparison that finds the change. The same brightness sum would be written three times: ordinary C, the same C after the compiler speeds it up, and AVX2. The three versions had to return the same cuts. The compiler already removes a large part of the time, and the assembly had to be faster than that. The clock would cover the comparison only. The runs would be repeated, and the reported time would be the middle one. Decoding, encoding, and scoring would stay outside the clock.

The clip would be thirty seconds, 1920 by 1080, 30 frames per second, 900 frames. An easy picture, a cut to dense text for twenty frames, and a cut back. No fade. The program would not be told when the text appears.

After a change, the check would wait until the new picture had settled, and those frames would choose the strongest compression that still meets a quality target. That one strength would cover the whole file. Frames spread through the clip would be the comparison, because that spread can miss the page. The finished file would be judged by a score that can still see the short page, and by the size of the file. The encoder would stay x264. The cut finder would stay the ordinary brightness check.

The runs were planned for the group laptop: an AMD Ryzen 9 5900HS with 16 GB of memory, 64-bit Windows 10, GCC, and FFmpeg. The processor supports AVX2. No GPU is required.

By the Week 10 demo, one clip had to show the path.

1. The clip shows an easy picture, cuts briefly to a page of dense text, and cuts back.
2. Ordinary C, optimized C, and AVX2 mark the same cuts.
3. A timing table exists. The clock covers the comparison only, the runs are repeated, and the reported time is the middle one.
4. The cut is used to pick the frames that choose the strength.

The midpoint met that bar on eighteen clips. The final section is what was built after it.

---

# Links

- Source: https://github.com/JeyyM/CSC612M-Paper
 