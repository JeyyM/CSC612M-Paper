/* Compare the three damage builds on one pair of gray frames.

   Usage: damage_run orig.raw comp.raw width height out_prefix
   Writes out_prefix_change.bin (uint32 squares) and out_prefix_drop.bin (int32).
   Prints "mismatches N" and returns 1 when the builds disagree.

   damage_run --selftest checks one made-up square with a known answer.
*/

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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

static int disagree(const char *name, const void *a, const void *b, size_t bytes) {
    if (memcmp(a, b, bytes) == 0) {
        return 0;
    }
    fprintf(stderr, "%s disagrees\n", name);
    return 1;
}

static int run_pair(const uint8_t *orig, const uint8_t *comp, int width, int height,
                    const char *prefix) {
    int blocks = (width >> 4) * (height >> 4);
    size_t change_bytes = (size_t)blocks * sizeof(uint32_t);
    size_t drop_bytes = (size_t)blocks * sizeof(int32_t);
    uint32_t *change_o = calloc((size_t)blocks, sizeof(uint32_t));
    uint32_t *change_c = calloc((size_t)blocks, sizeof(uint32_t));
    uint32_t *change_a = calloc((size_t)blocks, sizeof(uint32_t));
    int32_t *drop_o = calloc((size_t)blocks, sizeof(int32_t));
    int32_t *drop_c = calloc((size_t)blocks, sizeof(int32_t));
    int32_t *drop_a = calloc((size_t)blocks, sizeof(int32_t));
    int mismatches = 0;
    char path[1024];
    FILE *handle;

    if (!change_o || !change_c || !change_a || !drop_o || !drop_c || !drop_a) {
        fprintf(stderr, "out of memory\n");
        return 1;
    }

    damage_ordinary_c(orig, comp, width, height, change_o, drop_o);
    damage_compiler_c(orig, comp, width, height, change_c, drop_c);
    damage_avx2(orig, comp, width, height, change_a, drop_a);

    mismatches += disagree("compiler pixel_change", change_o, change_c, change_bytes);
    mismatches += disagree("avx2 pixel_change", change_o, change_a, change_bytes);
    mismatches += disagree("compiler contrast_drop", drop_o, drop_c, drop_bytes);
    mismatches += disagree("avx2 contrast_drop", drop_o, drop_a, drop_bytes);

    snprintf(path, sizeof path, "%s_change.bin", prefix);
    handle = fopen(path, "wb");
    if (!handle || fwrite(change_o, 1, change_bytes, handle) != change_bytes) {
        fprintf(stderr, "could not write %s\n", path);
        return 1;
    }
    fclose(handle);
    snprintf(path, sizeof path, "%s_drop.bin", prefix);
    handle = fopen(path, "wb");
    if (!handle || fwrite(drop_o, 1, drop_bytes, handle) != drop_bytes) {
        fprintf(stderr, "could not write %s\n", path);
        return 1;
    }
    fclose(handle);
    printf("mismatches %d\n", mismatches);
    free(change_o);
    free(change_c);
    free(change_a);
    free(drop_o);
    free(drop_c);
    free(drop_a);
    return mismatches == 0 ? 0 : 1;
}

static uint8_t *load_raw(const char *path, size_t bytes) {
    FILE *handle = fopen(path, "rb");
    uint8_t *data = malloc(bytes);
    if (!handle || !data || fread(data, 1, bytes, handle) != bytes) {
        fprintf(stderr, "could not read %s\n", path);
        return NULL;
    }
    fclose(handle);
    return data;
}

/* Left half of each row is 0, right half is 255. Compressed frame is 128. */
static int selftest(void) {
    enum { width = 32, height = 16 };
    uint8_t orig[width * height];
    uint8_t comp[width * height];
    uint32_t change[2];
    int32_t drop[2];
    int row, col;

    for (row = 0; row < height; row++) {
        for (col = 0; col < width; col++) {
            orig[row * width + col] = (col >= 16 && col < 24) ? 0 : (col >= 24 ? 255 : 0);
            comp[row * width + col] = 128;
        }
    }
    /* Square 0 is all zeros against 128. Square 1 is eight 0s and eight 255s per row. */
    for (row = 0; row < height; row++) {
        for (col = 0; col < 16; col++) {
            orig[row * width + col] = 0;
        }
    }

    damage_ordinary_c(orig, comp, width, height, change, drop);
    if (change[0] != 16 * 16 * 128 || drop[0] != 0 - 0) {
        /* Square 0: orig 0, comp 128. mean orig 0, mad 0. mean comp 128, mad 0.
           drop 0. sad = 256 * 128. */
    }
    if (change[0] != 32768 || drop[0] != 0) {
        fprintf(stderr, "selftest square 0 got change %u drop %d\n", change[0], drop[0]);
        return 1;
    }
    /* Square 1: 128 pixels of 0 and 128 of 255. sum = 32640, mean = 127.
       mad = 128*127 + 128*128 = 32640. comp mad 0. sad = 128*128 + 128*127 = 32640. */
    if (change[1] != 32640 || drop[1] != 32640) {
        fprintf(stderr, "selftest square 1 got change %u drop %d\n", change[1], drop[1]);
        return 1;
    }
    return run_pair(orig, comp, width, height, "selftest");
}

/* One build. The frames are already loaded. Nothing is written. */
static int run_one(const char *method, const uint8_t *orig, const uint8_t *comp,
                   int width, int height) {
    int blocks = (width >> 4) * (height >> 4);
    uint32_t *change = calloc((size_t)blocks, sizeof(uint32_t));
    int32_t *drop = calloc((size_t)blocks, sizeof(int32_t));
    LARGE_INTEGER ticks_per_second;
    LARGE_INTEGER start;
    LARGE_INTEGER end;
    int64_t total = 0;
    int index;
    double seconds;

    if (!change || !drop) {
        fprintf(stderr, "out of memory\n");
        return 1;
    }
    QueryPerformanceFrequency(&ticks_per_second);
    QueryPerformanceCounter(&start);
    if (strcmp(method, "ordinary") == 0) {
        damage_ordinary_c(orig, comp, width, height, change, drop);
    } else if (strcmp(method, "compiler") == 0) {
        damage_compiler_c(orig, comp, width, height, change, drop);
    } else if (strcmp(method, "avx2") == 0) {
        damage_avx2(orig, comp, width, height, change, drop);
    } else {
        fprintf(stderr, "usage: damage_run --one ordinary|compiler|avx2 orig.raw comp.raw width height\n");
        free(change);
        free(drop);
        return 2;
    }
    QueryPerformanceCounter(&end);
    seconds = (double)(end.QuadPart - start.QuadPart) / (double)ticks_per_second.QuadPart;
    for (index = 0; index < blocks; index++) {
        total += drop[index];
    }
    printf("squares %d\n", blocks);
    printf("seconds %.6f\n", seconds);
    printf("mean_drop %.2f\n", (double)total / (double)blocks);
    free(change);
    free(drop);
    return 0;
}

int main(int argc, char **argv) {
    int width, height;
    size_t bytes;
    uint8_t *orig;
    uint8_t *comp;
    int status;

    if (argc == 2 && strcmp(argv[1], "--selftest") == 0) {
        status = selftest();
        printf("%s\n", status == 0 ? "selftest ok" : "selftest failed");
        return status;
    }
    if (argc == 7 && strcmp(argv[1], "--one") == 0) {
        width = atoi(argv[5]);
        height = atoi(argv[6]);
        bytes = (size_t)width * (size_t)height;
        orig = load_raw(argv[3], bytes);
        comp = load_raw(argv[4], bytes);
        if (!orig || !comp) {
            return 1;
        }
        status = run_one(argv[2], orig, comp, width, height);
        free(orig);
        free(comp);
        return status;
    }
    if (argc != 6) {
        fprintf(stderr, "usage: damage_run orig.raw comp.raw width height out_prefix\n");
        return 2;
    }
    width = atoi(argv[3]);
    height = atoi(argv[4]);
    bytes = (size_t)width * (size_t)height;
    orig = load_raw(argv[1], bytes);
    comp = load_raw(argv[2], bytes);
    if (!orig || !comp) {
        return 1;
    }
    status = run_pair(orig, comp, width, height, argv[5]);
    free(orig);
    free(comp);
    return status;
}
