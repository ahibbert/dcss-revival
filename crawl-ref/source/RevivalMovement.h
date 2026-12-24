#pragma once
// Only the iOS port includes this bridge. No engine-owned fields are read by UIKit.
#include <atomic>
#include <cstdint>
namespace revival_movement {
using token = uintptr_t;
static_assert(sizeof(token) >= 8, "Native movement requires the iOS 64-bit ABI");
constexpr int event_code = 0x52564d56; // RVMV, distinct from SDL tooltip timer code 0.
// Tagged timer repeats share the same event as deliberate input. The low
// bits of data1 are the keypad direction. Zero in the rest means no timer.
constexpr token direction_mask = 0xffff;
constexpr token repeat_step = direction_mask + 1;
struct bridge {
    // One atomic word: low bit is readiness, upper bits are interruption generation.
    std::atomic<token> state{2};
    std::atomic<token> repeat_owner{repeat_step};
    // UIKit alone advances the owner. Releasing a Pad button must not
    // invalidate a quick press still waiting for its first physical read.
    void stop_repeats() {
        const token next = repeat_owner.load(std::memory_order_relaxed) + repeat_step;
        repeat_owner.store(next ? next : repeat_step, std::memory_order_release);
    }
    token repeat_tag() const { return repeat_owner.load(std::memory_order_acquire); }
    // Game thread only; scoped to one physical read, never a buffered macro key.
    bool slot = false;
    bool accepted = false;
    token snapshot() const { return state.load(std::memory_order_acquire); }
    void ready(bool value) {
        token old = snapshot();
        while (!state.compare_exchange_weak(old, (old & ~token(1)) | token(value),
                    std::memory_order_acq_rel, std::memory_order_acquire)) {}
    }
    void interrupt(bool preserve_ready = false) {
        token old = snapshot();
        // UIKit cannot wake a blocked engine read just to republish readiness.
        // Preserve its current permission without ever turning false into true.
        while (!state.compare_exchange_weak(old, ((old + 2) & ~token(1))
                    | (preserve_ready ? old & 1 : 0),
                    std::memory_order_acq_rel, std::memory_order_acquire)) {}
    }
    bool same(token t) const { return t && (snapshot() >> 1) == (t >> 1); }
    bool can_emit(token t) const { const token now = snapshot(); return t && (now & 1) && (now >> 1) == (t >> 1); }
    bool consume(token t, bool eligible, token repeat = 0) {
        if (!slot || !eligible || !can_emit(t)) return false;
        if (repeat && repeat != repeat_tag()) return false;
        accepted = true;
        return true;
    }
};
inline bridge &context() { static bridge value; return value; }
struct physical_read {
    bool prior_slot, prior_accepted;
    explicit physical_read(bool allow) : prior_slot(context().slot), prior_accepted(context().accepted) {
        context().slot = allow; context().accepted = false;
    }
    ~physical_read() {
        context().ready(false);
        context().slot = prior_slot; context().accepted = prior_accepted;
    }
    bool accepted() const { return context().accepted; }
};
struct ready_scope { ~ready_scope() { context().ready(false); } };
struct interruption_scope {
    interruption_scope() { context().interrupt(); }
    ~interruption_scope() { context().interrupt(); }
};
}
