#ifndef REVIVAL_CONTROLS_LAYOUT_H
#define REVIVAL_CONTROLS_LAYOUT_H

#include <algorithm>
#include <array>

namespace revival_controls
{
struct rectangle
{
    double x, y, width, height;
};

struct insets
{
    double top, left, bottom, right;
};

struct layout_input
{
    rectangle bounds;
    insets safe;
    rectangle keyboard;
    rectangle more;
    bool pad_requested = false;
    bool more_visible = false;
};

struct layout_result
{
    std::array<rectangle, 5> cluster{};
    std::array<bool, 5> cluster_visible{};
    rectangle pad{};
    bool pad_visible = false;
    double obstruction_top = 0;
};

namespace detail
{
inline bool present(const rectangle &r)
{
    return r.width > 0 && r.height > 0;
}

inline double right(const rectangle &r) { return r.x + r.width; }
inline double bottom(const rectangle &r) { return r.y + r.height; }

inline bool inside(const rectangle &r, const rectangle &bounds)
{
    return r.x >= bounds.x && r.y >= bounds.y
        && right(r) <= right(bounds) && bottom(r) <= bottom(bounds);
}

inline bool intersects(const rectangle &a, const rectangle &b)
{
    return present(a) && present(b) && a.x < right(b) && b.x < right(a)
        && a.y < bottom(b) && b.y < bottom(a);
}

inline void add(double value, std::array<double, 8> &values, int &count)
{
    for (int i = 0; i < count; ++i)
        if (values[i] == value)
            return;
    if (count < static_cast<int>(values.size()))
        values[count++] = value;
}

inline bool clear_of_obstacles(const rectangle &r,
                               const std::array<rectangle, 2> &obstacles,
                               int count)
{
    for (int i = 0; i < count; ++i)
        if (intersects(r, obstacles[i]))
            return false;
    return true;
}
}

inline layout_result layout(const layout_input &input)
{
    constexpr double control_size = 44;
    constexpr double control_gap = 6;
    constexpr double row_width = 5 * control_size + 4 * control_gap;
    layout_result result;
    const rectangle safe{
        input.bounds.x + input.safe.left,
        input.bounds.y + input.safe.top,
        std::max(0.0, input.bounds.width - input.safe.left - input.safe.right),
        std::max(0.0, input.bounds.height - input.safe.top - input.safe.bottom)
    };
    const rectangle keyboard = detail::present(input.keyboard)
        ? input.keyboard : rectangle{0, 0, 0, 0};
    const rectangle more = input.more_visible && detail::present(input.more)
        ? input.more : rectangle{0, 0, 0, 0};
    std::array<rectangle, 2> obstacles{{keyboard, more}};
    const int obstacle_count = (detail::present(keyboard) ? 1 : 0)
        + (detail::present(more) ? 1 : 0);
    if (obstacle_count == 1 && !detail::present(keyboard))
        obstacles[0] = more;

    const rectangle preferred{
        detail::right(safe) - 10 - row_width,
        detail::bottom(safe) - 10 - control_size,
        row_width, control_size
    };
    bool row_found = false;
    rectangle row = preferred;
    if (detail::inside(preferred, safe)
        && detail::clear_of_obstacles(preferred, obstacles, obstacle_count))
        row_found = true;

    if (!row_found)
    {
        for (int gap_pass = 0; gap_pass < 2 && !row_found; ++gap_pass)
        {
            const double gap = gap_pass == 0 ? 8 : 0;
            std::array<double, 8> xs{}, ys{};
            int nx = 0, ny = 0;
            detail::add(preferred.x, xs, nx);
            detail::add(safe.x, xs, nx);
            detail::add(detail::right(safe) - row_width, xs, nx);
            for (int i = 0; i < obstacle_count; ++i)
                detail::add(obstacles[i].y - gap - control_size, ys, ny);
            detail::add(preferred.y, ys, ny);
            detail::add(safe.y, ys, ny);
            detail::add(detail::bottom(safe) - control_size, ys, ny);
            for (int i = 0; i < obstacle_count; ++i)
            {
                detail::add(obstacles[i].x - gap - row_width, xs, nx);
                detail::add(detail::right(obstacles[i]) + gap, xs, nx);
                detail::add(detail::bottom(obstacles[i]) + gap, ys, ny);
            }
            for (int yi = 0; yi < ny && !row_found; ++yi)
                for (int xi = 0; xi < nx && !row_found; ++xi)
                {
                    const rectangle candidate{xs[xi], ys[yi], row_width, control_size};
                    if (detail::inside(candidate, safe)
                        && detail::clear_of_obstacles(candidate, obstacles, obstacle_count))
                    {
                        row = candidate;
                        row_found = true;
                    }
                }
            }
    }

    if (row_found)
    {
        // Indexes are gear, bag, keyboard, minus and plus.
        for (int i = 0; i < 5; ++i)
        {
            result.cluster[i] = {detail::right(row) - control_size
                - i * (control_size + control_gap), row.y, control_size, control_size};
            result.cluster_visible[i] = true;
        }
    }
    else
    {
        std::array<double, 8> xs{}, ys{};
        int nx = 0, ny = 0;
        detail::add(detail::right(safe) - control_size, xs, nx);
        detail::add(safe.x, xs, nx);
        detail::add(detail::bottom(safe) - control_size, ys, ny);
        detail::add(safe.y, ys, ny);
        for (int i = 0; i < obstacle_count; ++i)
        {
            detail::add(obstacles[i].x - control_size, xs, nx);
            detail::add(detail::right(obstacles[i]), xs, nx);
            detail::add(obstacles[i].y - control_size, ys, ny);
            detail::add(detail::bottom(obstacles[i]), ys, ny);
        }
        for (int yi = 0; yi < ny && !result.cluster_visible[2]; ++yi)
            for (int xi = 0; xi < nx && !result.cluster_visible[2]; ++xi)
            {
                const rectangle candidate{xs[xi], ys[yi], control_size, control_size};
                if (detail::inside(candidate, safe)
                    && detail::clear_of_obstacles(candidate, obstacles, obstacle_count))
                {
                    result.cluster[2] = candidate;
                    result.cluster_visible[2] = true;
                }
            }
    }

    result.obstruction_top = detail::bottom(safe);
    for (int i = 0; i < 5; ++i)
        if (result.cluster_visible[i])
            result.obstruction_top = std::min(result.obstruction_top,
                                               result.cluster[i].y);

    if (input.pad_requested)
    {
        double pad_bottom = safe.width >= 452
            ? detail::bottom(safe) - 12
            : result.obstruction_top - 8;
        rectangle pad{safe.x + 12, pad_bottom - 178, 178, 178};
        if (detail::intersects(pad, keyboard))
        {
            pad_bottom = keyboard.y - 8;
            pad.y = pad_bottom - pad.height;
        }
        bool clear = detail::inside(pad, safe)
            && detail::clear_of_obstacles(pad, obstacles, obstacle_count);
        if (clear)
            for (int i = 0; i < 5; ++i)
                if (result.cluster_visible[i]
                    && detail::intersects(pad, result.cluster[i]))
                    clear = false;
        if (clear)
        {
            result.pad = pad;
            result.pad_visible = true;
        }
    }
    return result;
}
}

#endif
