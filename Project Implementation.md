# Project implementation

Juan Miguel Miranda, Jean Khladyn Stefanie Abarquez, and Kimberly Klaire Gamboa.

Advanced Computer Architecture, Integrating Project. 1st Term, 2026-2027.

1 December 2026.

## Introduction

We started from a course question: where does AVX2 actually apply? We wanted a job made of the same small step, repeated, where one step does not have to wait on the next. A video frame is that job. Each frame is 1920 by 1080, so a brightness sum walks more than two million pixels, and one pixel's difference does not depend on any other pixel.

We were not trying to build a new encoder. The goal was a set of baselines, the kind of foundational comparison this course can actually stand on. This note is why we built it this way, how we decided a result was real, and what changed our minds. The tables are in the final report.

## Design methodology

### A sum that suited the instruction set

The page finder adds the absolute difference in brightness for every pixel of one frame and the next. A quiet pair stays small. A cut jumps. The work is repetitive, and each pixel is independent, so it was a natural place for AVX2.

The same sum is three builds. Ordinary C is compiled with the vectorizer off, so the loop stays one pixel at a time and we can read it. Optimized C is that same source with AVX2 and the vectorizer on. AVX2 is the kernel we wrote. We kept the compiler build on purpose. A comparison that skips it can make the written kernel look better than it is. The useful question was whether AVX2 could beat both baselines and still return the same answer.

### One strength felt like enough, and then the size did not

Each clip is 30 seconds, 900 frames. It opens on a still picture, cuts to a dense page for 20 frames, and cuts back. The openings are simple on some clips and busier on others. The cuts are hard, with no fade and no scrolling, so the page finder is working on a change we already know is there. The set is 36 clips built that way. There is no cursor and no ordinary screencast, and there is no viewer study. The clips are repeatable. They are not a stand-in for an ordinary screen recording.

At the midpoint, one compression strength for the whole file was as far as that side went. The three brightness builds agreed, the clock was done, and it felt as if the class requirement had been met. We were satisfied with that.

The second half was a size question. If the gentler strength is only needed on the page, the easy picture can go back to the harsher one, and the file might save real kilobytes. The zoned file is that try. It is harsh before the page, gentler on the page, and harsh again after it. The two strengths are chosen once and then reused. The search is not run again inside the zone. We did not know in advance whether the saving would be large enough to matter.

### Eight frames, and a line of 90

Eight frames was a starting sample that seemed fair on a 30-second clip. Few enough that we were not scoring the whole file just to choose a strength, and enough that the sample was more than a single glance. A strength is kept when the worst of its own eight frames is still at least 90 on VMAF. The search tries 28, 32, 36, 40, and 44 first, and if one of those passes and the next fails, it tries the integers in between.

We chose 90 so that simple openings, busier openings, and dense pages would be judged on the same line. The aim was to show the difference between those pictures, and that one setting does not fit all three. It was a shared target for the experiment. It was the bar a setting had to clear.

One set of eight frames is spread through the 900. The other set sits on the page the brightness sum found. The spread sample can land entirely on the easy picture. The page sample is how we get a second, gentler strength. From those two choices we build three files: the strong file uses the harsh strength the whole way, the lighter file uses the gentler strength the whole way, and the zoned file spends the gentler strength only on the page.

### A second place for the same three builds

The contrast grid came later. It was another place to run ordinary C, optimized C, and AVX2, and it was a way to see the simple, medium, and dense difference on the picture itself. We already had a sense that a dense page is hurt more by a harsh setting than a simple opening is. A single file score does not show where. The grid splits the frame into 16 by 16 squares, measures how much the spread inside each square fell, and draws that drop. VMAF stays the score of the finished file. The grid is how we look at one frame. On the pictures we opened, dense pages lose more contrast than the openings, and a busier opening loses more than a simple one. Seeing that on the frame was easier to take in than a file-level number alone. A red square is a drop in that square's spread. Nobody was asked to read the page, so the red marks and the line of 90 stay measures of the file, not of a person.

### What the kernels do not speed up

FFmpeg builds the lossless clip and later pulls gray frames out of it. x264 writes the compressed files. VMAF scores those files. Our kernels run after the frames are already in memory. A faster brightness sum does not make the encoder faster. Keeping that split in view was how we read the clock.

```mermaid
flowchart TD
    stills["Stills: simple, medium, and dense"]
    clip["Lossless clip, 900 frames"]
    bright["Brightness sum: ordinary C, optimized C, AVX2"]
    spread["Eight spread frames pick the harsh strength"]
    page["Eight frames on the page pick the gentler strength"]
    files["Strong file, lighter file, and zoned file"]
    score["Ninth-worst of the 900 scores, and the file size"]
    contrast["Contrast grid, the same three builds"]

    stills --> clip
    clip --> bright
    clip --> spread
    bright --> page
    spread --> files
    page --> files
    files --> score
    clip --> contrast
    files --> contrast
```

## Testing methodology

The first job was to get a result at all. Once we had one, ordinary C was the source of truth. We could follow that loop. We were less familiar with the assembly, so an AVX2 number was something we kept only when it matched the C number. It was easy to treat that kernel as the main event, because it is the part that looks like the course. The loop we could read is what the result stands on. A faster number with a different answer would not have been a result. The parallel work is the same sum, done with more pixels at once.

On the brightness sum the match is the cut list. Across all 36 clips the three builds give the same cut frames, with no mismatches. On the contrast grid the match is the squares, and the clock returns before it records a time if the three grids disagree. We then looked at the red marks by eye on a subset, and checked that the overlay was implementing that part correctly: the marks on the damaged region, and a quiet square left quiet.

Each build is warmed up once and then run five times, and the table keeps the middle run. Five runs and the median felt like the fairer reading, because the same machine can be finicky from one pass to the next. A speedup is the mean of the per-clip ratios. Decoding, encoding, and VMAF stay outside both clocks.

## AHA moments

**AVX2 did what C did, and it was much quicker.** This was the first real application of AVX2 we did on our own, and it was enjoyable to watch. The kernel returned the same answer as ordinary C and finished much sooner. Optimized C was already well ahead of the slow loop, so the written kernel had a real baseline to beat, and a comparison against only the slowest loop would have made the gain look larger than it was. On the full set, AVX2 is 11.92 times ordinary C on the brightness sum and 5.84 times ordinary C on the contrast grid. Those times are the image comparisons. The encoder's own time is a separate matter.

**The mixed file scored a little higher than the gentle one.** This one felt like an anomaly. The zoned file uses only the two strengths we already had, the harsher one on the easy picture and the gentler one on the page. Somehow that mix sat a little above the file that stays gentle for every frame. A harsher stretch on the simple picture was scoring higher, which we had not expected. We grew the set from 18 clips to 36 to see if the first half had flattered it. The edge was still there, and it was still small. It is an interesting finding. It may not be a significant difference once we look at it more carefully.

## Closing

We began with a sum that AVX2 could do, built it three ways, and treated a match with ordinary C as the condition for keeping a time. The file work gave that sum a use. Spread frames can miss a short page and leave one harsh strength on the whole clip. The zoned file spends the gentler strength on the page only, and the kilobytes it saves depend on how hard the opening already is.
