#pragma once

namespace revival_pinch_zoom {
struct accumulator {
    double remainder = 0;

    // Return positive steps for zoom-in and negative steps for zoom-out.
    int add(double scale_delta, double threshold = 0.30) {
        remainder += scale_delta;
        int steps = 0;
        while (remainder >= threshold) {
            remainder -= threshold;
            ++steps;
        }
        while (remainder <= -threshold) {
            remainder += threshold;
            --steps;
        }
        return steps;
    }
    void reset() { remainder = 0; }
};
}
