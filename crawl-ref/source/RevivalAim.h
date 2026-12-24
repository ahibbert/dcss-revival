#pragma once
#include <atomic>
#include <cstdint>

void RevivalRefreshMoreControl();

namespace revival_aim
{
using token = uintptr_t;
static_assert(sizeof(token) >= 8, "Aiming requires the iOS 64-bit ABI");
constexpr int event_code = 0x52564149; // RVAI. Never a timer, key or mouse event.
enum class action : token { none = 0, previous = 2, next, cancel, select, more };

// The low bits identify a closed chooser (0), an open one (1), or its
// single pending action (2..6). Never pass a widget pointer across threads.
struct bridge
{
    static constexpr token mask = 7;
    std::atomic<token> state{0};
    std::atomic<bool> room{false};
    std::atomic<bool> presentation{false};
    bool has_room() const { return room.load(std::memory_order_acquire); }
    bool presented() const { return presentation.load(std::memory_order_acquire); }
    void set_presented(bool value)
    {
        if (presentation.exchange(value, std::memory_order_acq_rel) != value)
        {
            interrupt();
            RevivalRefreshMoreControl();
        }
    }
    void publish_room(bool fits)
    {
        if (room.exchange(fits) != fits)
        {
            interrupt();
            RevivalRefreshMoreControl();
        }
    }
    token received = 0; // game thread only
    token snapshot() const { return state.load(std::memory_order_acquire); }
    bool active() const { return (snapshot() & mask) != 0; }
    bool can_emit(token shown) const
    {
        return has_room() && (shown & mask) == 1 && snapshot() == shown;
    }
    static token fresh(token old, bool open)
    {
        return ((old + mask + 1) & ~mask) | token(open);
    }
    // Only the game thread changes roles. Invalidate the previous ticket
    // before publishing a fresh set of button meanings to UIKit.
    std::atomic<bool> map_controls{false};
    bool for_map() const { return map_controls.load(); }
    void begin(bool map = false)
    {
        if (map != for_map())
        {
            end();
            map_controls.store(map);
        }
        received = 0;
        token old = snapshot();
        while (!(old & mask))
            if (state.compare_exchange_weak(old, fresh(old, true)))
            {
                RevivalRefreshMoreControl();
                break;
            }
    }
    void end()
    {
        received = 0;
        token old = snapshot();
        while (old & mask)
            if (state.compare_exchange_weak(old, fresh(old, false)))
            {
                RevivalRefreshMoreControl();
                break;
            }
    }
    void interrupt()
    {
        token old = snapshot();
        while ((old & mask) && !state.compare_exchange_weak(old, fresh(old, true))) {}
    }
    token reserve(token shown, action which)
    {
        if (!has_room() || (shown & mask) != 1 || which < action::previous || which > action::more)
            return 0;
        const token ticket = (shown & ~mask) | token(which);
        return state.compare_exchange_strong(shown, ticket) ? ticket : 0;
    }
    void reject(token ticket)
    {
        if ((ticket & mask) >= 2)
            state.compare_exchange_strong(ticket, fresh(ticket, true));
    }
    bool receive(token ticket)
    {
        if ((ticket & mask) < 2 || (ticket & mask) > token(action::more)
            || snapshot() != ticket)
            return false;
        received = ticket;
        return true;
    }
    action take()
    {
        token ticket = received;
        received = 0;
        if (!ticket || !has_room() || !state.compare_exchange_strong(ticket, fresh(ticket, false)))
            return action::none;
        RevivalRefreshMoreControl();
        return action(ticket & mask);
    }
};
inline bridge &context() { static bridge value; return value; }
}
