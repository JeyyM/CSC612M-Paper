/* Times the three damage grids. Frames are read before the clock starts.

   stdin: int32 pair_count, width, height, then pair_count pairs of gray frames
   (original, compressed, original, compressed, ...).
   argv[1] is how many times one pass walks that set. Warmup once, then five
   passes. The median is runs[2].
*/

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <io.h>
#include <fcntl.h>
#include <windows.h>

void damage_ordinary_c(const uint8_t *orig, const uint8_t *comp,
                       int width, int height,
                       uint32_t *pixel_change, int32_t *contrast_drop);
void damage_compiler_c(const uint8_t *orig, const uint8_t *comp,
                       int width, int height,
                       uint32_t *pixel_change, int32_t *contrast_drop);
void damage_block_avx2(const uint8_t *orig, const uint8_t *comp, int stride,
                       uint32_t *pixel_change, int32_t *contrast_drop);

static void damage_avx2(const uint8_t *orig, const uint8_t *comp,
                        int width, int height,
                        uint32_t *pixel_change, int32_t *contrast_drop) {
    int blocks_x = width >> 4;
    int blocks_y = height >> 4;
    int by, bx;
    for (by = 0; by < blocks_y; by++) {
        for (bx = 0; bx < blocks_x; bx++) {
            const uint8_t *op = orig + (by * 16) * width + bx * 16;
            const uint8_t *cp = comp + (by * 16) * width + bx * 16;
            int index = by * blocks_x + bx;
            damage_block_avx2(op, cp, width, &pixel_change[index], &contrast_drop[index]);
        }
    }
}

typedef void (*damage_function)(const uint8_t *orig, const uint8_t *comp,
                                int width, int height,
                                uint32_t *pixel_change, int32_t *contrast_drop);

static double seconds_between(LARGE_INTEGER start, LARGE_INTEGER end, LARGE_INTEGER ticks) {
    return (double)(end.QuadPart - start.QuadPart) / (double)ticks.QuadPart;
}

static int compare_times(const void *first, const void *second) {
    double a = *(const double *)first;
    double b = *(const double *)second;
    return (a > b) - (a < b);
}

static uint64_t walk(damage_function function, const uint8_t *frames, int pair_count,
                     int reps, int width, int height, size_t pixels,
                     uint32_t *change, int32_t *drop) {
    uint64_t sink = 0;
    int rep, pair;
    for (rep = 0; rep < reps; rep++) {
        for (pair = 0; pair < pair_count; pair++) {
            const uint8_t *orig = frames + (size_t)(pair * 2) * pixels;
            const uint8_t *comp = orig + pixels;
            function(orig, comp, width, height, change, drop);
            sink += change[0];
        }
    }
    return sink;
}

static double run_once(damage_function function, const uint8_t *frames, int pair_count,
                       int reps, int width, int height, size_t pixels,
                       uint32_t *change, int32_t *drop, LARGE_INTEGER ticks) {
    LARGE_INTEGER start, end;
    volatile uint64_t sink;
    QueryPerformanceCounter(&start);
    sink = walk(function, frames, pair_count, reps, width, height, pixels, change, drop);
    QueryPerformanceCounter(&end);
    (void)sink;
    return seconds_between(start, end, ticks);
}

int main(int argc, char **argv) {
    int pair_count, width, height, reps, blocks, mismatches, pair, i;
    size_t pixels;
    uint8_t *frames;
    uint32_t *change_o, *change_c, *change_a;
    int32_t *drop_o, *drop_c, *drop_a;
    LARGE_INTEGER ticks;
    const char *names[3] = {"damage_ordinary_c", "damage_compiler_c", "damage_avx2"};
    const char *labels[3] = {"Ordinary C", "Optimized C", "Handwritten AVX2"};
    damage_function functions[3];
    uint32_t *changes[3];
    int32_t *drops[3];

    if (argc != 2) {
        fprintf(stderr, "usage: time_damage reps < pairs.bin\n");
        return 2;
    }
    reps = atoi(argv[1]);
    if (reps < 1) {
        fprintf(stderr, "bad reps\n");
        return 2;
    }

    _setmode(_fileno(stdin), _O_BINARY);
    if (fread(&pair_count, 4, 1, stdin) != 1 || fread(&width, 4, 1, stdin) != 1 ||
        fread(&height, 4, 1, stdin) != 1) {
        fprintf(stderr, "short header\n");
        return 2;
    }
    if (pair_count < 1 || width <= 0 || height <= 0 || (width & 15) || (height < 16)) {
        fprintf(stderr, "bad size\n");
        return 2;
    }
    pixels = (size_t)width * (size_t)height;
    frames = (uint8_t *)malloc(pixels * (size_t)pair_count * 2);
    if (!frames || fread(frames, pixels, (size_t)pair_count * 2, stdin) != (size_t)pair_count * 2) {
        fprintf(stderr, "short read\n");
        return 2;
    }
    fprintf(stderr, "frames are in memory\n");

    blocks = (width >> 4) * (height >> 4);
    change_o = calloc((size_t)blocks, 4);
    change_c = calloc((size_t)blocks, 4);
    change_a = calloc((size_t)blocks, 4);
    drop_o = calloc((size_t)blocks, 4);
    drop_c = calloc((size_t)blocks, 4);
    drop_a = calloc((size_t)blocks, 4);
    if (!change_o || !change_c || !change_a || !drop_o || !drop_c || !drop_a) {
        fprintf(stderr, "out of memory\n");
        return 2;
    }

    mismatches = 0;
    for (pair = 0; pair < pair_count; pair++) {
        const uint8_t *orig = frames + (size_t)(pair * 2) * pixels;
        const uint8_t *comp = orig + pixels;
        damage_ordinary_c(orig, comp, width, height, change_o, drop_o);
        damage_compiler_c(orig, comp, width, height, change_c, drop_c);
        damage_avx2(orig, comp, width, height, change_a, drop_a);
        if (memcmp(change_o, change_c, (size_t)blocks * 4) != 0 ||
            memcmp(change_o, change_a, (size_t)blocks * 4) != 0 ||
            memcmp(drop_o, drop_c, (size_t)blocks * 4) != 0 ||
            memcmp(drop_o, drop_a, (size_t)blocks * 4) != 0) {
            mismatches++;
        }
    }
    printf("pairs %d reps %d mismatches %d squares %d\n", pair_count, reps, mismatches, blocks);
    fflush(stdout);
    if (mismatches != 0) {
        return 1;
    }

    functions[0] = damage_ordinary_c;
    functions[1] = damage_compiler_c;
    functions[2] = damage_avx2;
    changes[0] = change_o;
    changes[1] = change_c;
    changes[2] = change_a;
    drops[0] = drop_o;
    drops[1] = drop_c;
    drops[2] = drop_a;
    QueryPerformanceFrequency(&ticks);

    for (i = 0; i < 3; i++) {
        double runs[5];
        int run;
        fprintf(stderr, "%s, warmup\n", labels[i]);
        run_once(functions[i], frames, pair_count, reps, width, height, pixels, changes[i], drops[i], ticks);
        for (run = 0; run < 5; run++) {
            fprintf(stderr, "%s, pass %d of 5\n", labels[i], run + 1);
            runs[run] = run_once(functions[i], frames, pair_count, reps, width, height, pixels,
                                 changes[i], drops[i], ticks);
        }
        qsort(runs, 5, sizeof(double), compare_times);
        fprintf(stderr, "%s, median %.3f s\n", labels[i], runs[2]);
        printf("%s median %.6f runs %.6f %.6f %.6f %.6f %.6f\n",
               names[i], runs[2], runs[0], runs[1], runs[2], runs[3], runs[4]);
        fflush(stdout);
    }
    return 0;
}
