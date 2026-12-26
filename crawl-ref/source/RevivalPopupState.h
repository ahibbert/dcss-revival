#pragma once
#include <atomic>

namespace revival_popup_state {
struct bridge {
    std::atomic<bool> active{false};
    void publish(bool value) { active.store(value, std::memory_order_release); }
    bool is_active() const { return active.load(std::memory_order_acquire); }
};
inline bridge &context() { static bridge value; return value; }
}
