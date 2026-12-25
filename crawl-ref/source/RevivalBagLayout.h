// Small, platform-independent geometry rules for the iOS bag pull-up.
#ifndef REVIVAL_BAG_LAYOUT_H
#define REVIVAL_BAG_LAYOUT_H

#include <algorithm>
#include <cmath>

namespace revival_bag_layout
{
struct usable_area
{
    bool matched = false;
    double safe_top = 0;
    int safe_left = 0;
    int safe_right = 0;
    bool keyboard_visible = false;
    int bottom = 0;
};

enum class bag_mode
{
    ordinary,
    scrolling,
    recovery,
    unmatched
};

struct bag_layout
{
    bag_mode mode = bag_mode::ordinary;
    int sheet_x = 0;
    int sheet_y = 0;
    int sheet_width = 0;
    int toolbar_y = 0;
    bool toolbar_visible = false;
    int clip_y = 0;
    int visible_rows = 0;
    int logical_rows = 6;
    int row_offset = 0;
};

// An open sheet uses a fixed toolbar and a whole number of content rows.
// The content region keeps its full grid and is scissored only at draw time.
enum class control { none, up, down, close, keyboard };

struct button
{
    control action;
    int x, width;
};

// Drawing and activation share half-open hit bounds in logical window units.
inline button toolbar_button(const bag_layout &sheet, bool keyboard, int index)
{
    const int x = sheet.sheet_x, w = sheet.sheet_width;
    if (sheet.toolbar_visible && sheet.mode == bag_mode::scrolling)
    {
        const int step = std::min(60, w / 3);
        if (index == 0)
            return {control::up, x, step};
        if (index == 1)
            return {control::down, x + step, step};
        if (index == 2)
            return {control::close, x + w - step, step};
    }
    if (sheet.toolbar_visible && sheet.mode == bag_mode::recovery)
    {
        const int mid = keyboard && w >= 88 ? w / 2 : 0;
        if (index == 0 && mid)
            return {control::keyboard, x, mid};
        if (index == 2)
            return {control::close, x + mid, w - mid};
    }
    return {control::none, 0, 0};
}

inline control toolbar_hit(const bag_layout &sheet, bool keyboard, int x, int y)
{
    if (y >= sheet.toolbar_y && y < sheet.toolbar_y + 44)
        for (int i = 0; i < 3; ++i)
        {
            const button hit = toolbar_button(sheet, keyboard, i);
            if (x >= hit.x && x < hit.x + hit.width)
                return hit.action;
        }
    return control::none;
}

inline bool contains_content(const bag_layout &sheet, int x, int y)
{
    return sheet.mode == bag_mode::scrolling && x >= sheet.sheet_x
        && x < sheet.sheet_x + sheet.sheet_width && y >= sheet.clip_y
        && y < sheet.clip_y + sheet.visible_rows * 44;
}

inline bag_layout plan_bag_layout(const usable_area &area, int top, int bottom,
                                  int columns, bool ordinary_fits,
                                  int requested_offset)
{
    bag_layout result;
    if (!area.matched)
    {
        result.mode = bag_mode::unmatched;
        result.row_offset = std::max(0, requested_offset);
        return result;
    }
    if (ordinary_fits)
        return result;

    const int width = std::max(0, area.safe_right - area.safe_left);
    const int available = std::max(0, std::min(area.bottom, bottom) - top);
    result.sheet_x = area.safe_left;
    result.sheet_y = result.toolbar_y = top;
    result.sheet_width = width;
    result.toolbar_visible = width >= 44 && available >= 44;
    result.clip_y = top + 44;
    // Preserve at least a pack's worth of logical cells. Several other
    // categories have no child paging of their own.
    const int cols = std::max(1, columns);
    result.logical_rows = std::max(6, (52 + cols - 1) / cols);
    result.mode = available >= 88 && width >= 3 * 44 && columns >= 3
        ? bag_mode::scrolling : bag_mode::recovery;
    if (result.mode == bag_mode::scrolling)
        result.visible_rows = std::min(result.logical_rows, (available - 44) / 44);
    result.row_offset = std::max(0, std::min(requested_offset,
        result.logical_rows - std::max(1, result.visible_rows)));
    return result;
}

// Coordinates are normalized from the top of the host view. Geometry from
// UIKit is accepted only for the matching game-window aspect ratio.
inline usable_area capture(int width, int height, int normal_bottom,
                           double aspect, double safe_top, double safe_bottom,
                           double cluster_top, double safe_left_inset,
                           double safe_right_inset, double keyboard_x,
                           double keyboard_y, double keyboard_width,
                           double keyboard_height, bool keyboard_visible,
                           bool valid)
{
    usable_area result{false, 0, 0, width, false, normal_bottom};
    if (!valid || width <= 0 || height <= 0
        || std::fabs(aspect - static_cast<double>(width) / height) > 0.02)
        return result;
    result.matched = true;
    result.safe_top = std::max(0.0, std::min(1.0, safe_top));
    const auto pixel = [](double fraction, int extent) {
        return static_cast<int>(std::floor(
            std::max(0.0, std::min(1.0, fraction)) * extent));
    };
    const auto inward_inset = [](double fraction, int extent) {
        return static_cast<int>(std::ceil(
            std::max(0.0, std::min(1.0, fraction)) * extent));
    };
    result.safe_left = inward_inset(safe_left_inset, width);
    result.safe_right = width - inward_inset(safe_right_inset, width);
    const double obstruction_top = std::min(safe_bottom, cluster_top);
    result.bottom = std::min(normal_bottom, pixel(obstruction_top, height));
    if (keyboard_visible && keyboard_width > 0 && keyboard_height > 0)
    {
        const double kx = std::max(0.0, std::min(1.0, keyboard_x)) * width;
        const double ky = std::max(0.0, std::min(1.0, keyboard_y)) * height;
        const double kw = std::max(0.0, std::min(1.0 - keyboard_x,
                                                   keyboard_width)) * width;
        const double kh = std::max(0.0, std::min(1.0 - keyboard_y,
                                                   keyboard_height)) * height;
        result.keyboard_visible = kx < result.safe_right
            && kx + kw > result.safe_left && ky < height && ky + kh > 0;
        if (result.keyboard_visible && ky < result.bottom)
        {
            result.bottom = std::min(result.bottom, static_cast<int>(std::floor(ky)));
        }
    }
    return result;
}

inline bool fits_rows(int top, int bottom, int row_height, int rows)
{
    return row_height > 0 && rows >= 0
        && bottom - top >= row_height * rows;
}
}

#endif
