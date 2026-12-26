#pragma once

namespace revival_swipe {
struct hit_frame {
    double width;
    double height;
};

// A temporary panel publication mismatch must not remove the native hit
// target. Keep the last coherent geometry, using a caller's safe estimate
// only before the first coherent publication.
inline hit_frame keep_hit_frame(bool guard_passed, hit_frame candidate,
                                bool has_last_good, hit_frame last_good,
                                hit_frame fallback)
{
    if (guard_passed && candidate.width > 0 && candidate.height > 0)
        return candidate;
    if (has_last_good && last_good.width > 0 && last_good.height > 0)
        return last_good;
    return fallback;
}

// In portrait the playfield occupies both sides below the full-width status
// strip. Landscape keeps the engine's split boundary beside the stat panel.
inline double hit_width(bool portrait, double window_width,
                        double dungeon_right)
{
    return portrait ? window_width : dungeon_right;
}
}
