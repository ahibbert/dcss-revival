#pragma once
// Only the iOS port includes this bridge. No engine-owned fields are read by UIKit.
#include <atomic>
#include <cstdint>
namespace revival_movement {
using token = uintptr_t;
static_assert(sizeof(token) >= 8, "Native movement requires the iOS 64-bit ABI");
constexpr int event_code = 0x52564d56; // RVMV, distinct from SDL tooltip timer code 0.
struct bridge {
    // One atomic word: low bit is readiness, upper bits are interruption generation.
    std::atomic<token> state{2};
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
    bool consume(token t, bool eligible) {
        if (!slot || !eligible || !can_emit(t)) return false;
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
