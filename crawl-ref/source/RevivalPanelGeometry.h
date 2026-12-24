#pragma once

// SDL owns the layout. UIKit only sees a coherent copy, in SDL coordinates.
#include <cstdint>
#include <mutex>

namespace revival_panel {
struct geometry
{
    int width = 0, height = 0, dungeon_right = 0, stats_left = 0, stats_bottom = 0;
    bool bag = false, expanded = false;
    uint64_t revision = 0;
};

class bridge
{
public:
    bool publish(geometry next)
    {
        std::lock_guard<std::mutex> guard(lock);
        if (current.width == next.width && current.height == next.height
            && current.dungeon_right == next.dungeon_right
            && current.stats_left == next.stats_left
            && current.stats_bottom == next.stats_bottom
            && current.bag == next.bag && current.expanded == next.expanded)
            return false;
        next.revision = current.revision + 1;
        current = next;
        return true;
    }

    geometry snapshot()
    {
        std::lock_guard<std::mutex> guard(lock);
        return current;
    }

private:
    std::mutex lock;
    geometry current;
};

inline bridge &context()
{
    static bridge panels;
    return panels;
}
} // namespace revival_panel
