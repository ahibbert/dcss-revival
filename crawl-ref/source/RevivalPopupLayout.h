// Safe-area bounds for modal popups on portrait iOS screens.
#ifndef REVIVAL_POPUP_LAYOUT_H
#define REVIVAL_POPUP_LAYOUT_H

#include <algorithm>
#include <cmath>

namespace revival_popup_layout
{
struct bounds
{
    int left = 0;
    int top = 0;
    int right = 0;
    int bottom = 0;
    bool valid = false;
};

inline bounds safe_bounds(int width, int height, double safe_top,
                          double safe_bottom, double safe_left,
                          double safe_right, double cluster_top, bool matched)
{
    bounds result{0, 0, width, height, false};
    if (!matched || width <= 0 || height <= 0)
        return result;

    const auto fraction = [](double value) {
        return std::max(0.0, std::min(1.0, value));
    };
    const auto inward = [&](double value, int extent) {
        return static_cast<int>(std::ceil(fraction(value) * extent));
    };
    const auto outward = [&](double value, int extent) {
        return static_cast<int>(std::floor(fraction(value) * extent));
    };

    result.left = inward(safe_left, width);
    result.top = inward(safe_top, height);
    result.right = width - inward(safe_right, width);
    result.bottom = outward(std::min(safe_bottom, cluster_top), height);
    result.valid = result.left < result.right && result.top < result.bottom;
    return result;
}
}

#endif
