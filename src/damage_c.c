/* Per-square damage between an original gray frame and a compressed one.

   Squares are 16x16. A frame whose height is not a multiple of 16 leaves the
   bottom rows out, so 1080p uses 67 rows of squares and drops the last 8.

   pixel_change is the sum of absolute pixel differences in the square.
   Stroke contrast is the sum of absolute deviations from the square's mean.
   The mean is the sum divided by 256, truncated. contrast_drop is the
   original contrast minus the compressed contrast. */

#include <stddef.h>
#include <stdint.h>

#ifndef DAMAGE_FUNCTION
#define DAMAGE_FUNCTION damage_ordinary_c
#endif

void DAMAGE_FUNCTION(const uint8_t *orig, const uint8_t *comp,
                     int width, int height,
                     uint32_t *pixel_change, int32_t *contrast_drop) {
    int blocks_x = width >> 4;
    int blocks_y = height >> 4;
    int by, bx, row, col;

    for (by = 0; by < blocks_y; by++) {
        for (bx = 0; bx < blocks_x; bx++) {
            const uint8_t *op = orig + (by * 16) * width + bx * 16;
            const uint8_t *cp = comp + (by * 16) * width + bx * 16;
            uint32_t sad = 0;
            uint32_t sum_o = 0;
            uint32_t sum_c = 0;

            for (row = 0; row < 16; row++) {
                for (col = 0; col < 16; col++) {
                    int diff = (int)op[col] - (int)cp[col];
                    sad += (uint32_t)(diff < 0 ? -diff : diff);
                    sum_o += op[col];
                    sum_c += cp[col];
                }
                op += width;
                cp += width;
            }

            {
                uint32_t mean_o = sum_o >> 8;
                uint32_t mean_c = sum_c >> 8;
                uint32_t mad_o = 0;
                uint32_t mad_c = 0;
                op = orig + (by * 16) * width + bx * 16;
                cp = comp + (by * 16) * width + bx * 16;
                for (row = 0; row < 16; row++) {
                    for (col = 0; col < 16; col++) {
                        int dev_o = (int)op[col] - (int)mean_o;
                        int dev_c = (int)cp[col] - (int)mean_c;
                        mad_o += (uint32_t)(dev_o < 0 ? -dev_o : dev_o);
                        mad_c += (uint32_t)(dev_c < 0 ? -dev_c : dev_c);
                    }
                    op += width;
                    cp += width;
                }
                pixel_change[by * blocks_x + bx] = sad;
                contrast_drop[by * blocks_x + bx] = (int32_t)mad_o - (int32_t)mad_c;
            }
        }
    }
}
