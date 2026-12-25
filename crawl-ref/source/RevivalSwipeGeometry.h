#pragma once

namespace revival_swipe {
// In portrait the playfield occupies both sides below the full-width status
// strip. Landscape keeps the engine's split boundary beside the stat panel.
inline double hit_width(bool portrait, double window_width,
                        double dungeon_right)
{
    return portrait ? window_width : dungeon_right;
}
}
