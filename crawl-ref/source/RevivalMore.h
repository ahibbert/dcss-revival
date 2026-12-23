#pragma once
// iOS-only channel: never a key binding, timer or movement event.
#include <atomic>
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mutex>
void RevivalRefreshMoreControl();
namespace revival_more {
using token = uintptr_t;
static_assert(sizeof(token) >= 8, "Continue requires the iOS 64-bit ABI");
constexpr int event_code = 0x52564143; // RVAC; timer=0, movement=RVMV.
constexpr int sentinel = -0x525641; // Private to readkey_more, never injected as a key.
struct rectangle { double x, y, width, height; };
struct layout_area { double left=0, top=0, right=0, bottom=0, aspect=0; bool valid=false; };
inline bool clip_keyboard_to_safe_area(const rectangle &keyboard,
                                       const rectangle &safe,
                                       rectangle &visible) {
    const double left=std::max(keyboard.x,safe.x);
    const double top=std::max(keyboard.y,safe.y);
    const double right=std::min(keyboard.x+keyboard.width,safe.x+safe.width);
    const double bottom=std::min(keyboard.y+keyboard.height,safe.y+safe.height);
    if (keyboard.width<=0 || keyboard.height<=0 || right<=left || bottom<=top) {
        visible={0,0,0,0};
        return false;
    }
    visible={left,top,right-left,bottom-top};
    return true;
}
inline bool keyboard_occludes_cluster(const rectangle &keyboard,
                                      const rectangle &safe,
                                      const rectangle *buttons, size_t count,
                                      rectangle &visible) {
    if (!clip_keyboard_to_safe_area(keyboard,safe,visible)) return false;
    for (size_t i=0;i<count;++i)
        if (buttons[i].width>0 && buttons[i].height>0
            && visible.x<buttons[i].x+buttons[i].width
            && visible.x+visible.width>buttons[i].x
            && visible.y<buttons[i].y+buttons[i].height
            && visible.y+visible.height>buttons[i].y)
            return true;
    return false;
}
struct bridge {
    // Low two bits: inactive=0, waiting=1, accepted at dequeue=2.
    std::atomic<token> state{4};
    token pending = 0; // Engine thread only, for sentinel completion validation.
    mutable std::mutex area_mutex;
    layout_area area; // Engine publishes normalized actual dungeon/message geometry.
    bool publish_area(int left, int top, int right, int bottom, int width, int height) {
        layout_area value;
        if (width > 0 && height > 0 && right > left && bottom > top) {
            value.left=double(left)/width; value.top=double(top)/height;
            value.right=double(right)/width; value.bottom=double(bottom)/height;
            value.aspect=double(width)/height; value.valid=true;
        }
        {
            std::lock_guard<std::mutex> lock(area_mutex);
            if (area.left==value.left && area.top==value.top && area.right==value.right
                && area.bottom==value.bottom && area.aspect==value.aspect && area.valid==value.valid)
                return false;
            area=value;
        }
        interrupt(); // A queued intent cannot survive a different visible target.
        return true;
    }
    bool button_rect(double width, double height, double safe_left, double safe_top,
                     double safe_right, double safe_bottom, rectangle &result,
                     const rectangle *keyboard=nullptr) const {
        layout_area value;
        { std::lock_guard<std::mutex> lock(area_mutex); value=area; }
        if (!value.valid || width<=0 || height<=0
            || std::abs(width/height/value.aspect - 1)>0.01)
            return false; // Old orientation geometry is not a placement authority.
        const double left=std::max(value.left*width,safe_left)+12;
        const double top=std::max(value.top*height,safe_top)+12;
        const double right=std::min(value.right*width,width-safe_right)-12;
        const double bottom=std::min(value.bottom*height,height-safe_bottom)-12;
        // Every candidate remains inside the engine's message/stats exclusion
        // and the window safe area. A floating/partly offscreen keyboard can
        // leave usable space beside it as well as above or below it.
        auto place = [&](double l, double t, double r, double b) {
            if (r-l<180 || b-t<48) return false;
            result={l+(r-l-180)/2,t,180,48};
            return true;
        };
        if (!keyboard || keyboard->width<=0 || keyboard->height<=0
            || keyboard->x>=right || keyboard->x+keyboard->width<=left
            || keyboard->y>=bottom || keyboard->y+keyboard->height<=top)
            return place(left,top,right,bottom);
        // Keep an 8pt separation from the occluding keyboard window.
        return place(left,top,right,std::min(bottom,keyboard->y-8))
            || place(left,top,std::min(right,keyboard->x-8),bottom)
            || place(std::max(left,keyboard->x+keyboard->width+8),top,right,bottom)
            || place(left,std::max(top,keyboard->y+keyboard->height+8),right,bottom);
    }
    token snapshot() const { return state.load(std::memory_order_acquire); }
    bool can_emit(token t) const { return t && (t & 3) == 1 && snapshot() == t; }
    void begin() { advance(true); pending = 0; }
    void end() { advance(false); pending = 0; }
    void interrupt() {
        token old = snapshot();
        while (!state.compare_exchange_weak(old, ((old + 4) & ~token(3))
                    | ((old & 3) != 0 ? 1 : 0),
                    std::memory_order_acq_rel, std::memory_order_acquire)) {}
    }
    void advance(bool waiting) {
        token old = snapshot();
        while (!state.compare_exchange_weak(old, ((old + 4) & ~token(3)) | token(waiting),
                    std::memory_order_acq_rel, std::memory_order_acquire)) {}
    }
    bool dequeue(token t, bool eligible) {
        if (!eligible || !t || (t & 3) != 1) return false;
        token expected = t;
        const token accepted = (t & ~token(3)) | 2;
        if (!state.compare_exchange_strong(expected, accepted,
                    std::memory_order_acq_rel, std::memory_order_acquire)) return false;
        pending = accepted;
        return true;
    }
    bool finish() {
        token expected = pending;
        pending = 0;
        return expected && state.compare_exchange_strong(expected, expected & ~token(3),
                    std::memory_order_acq_rel, std::memory_order_acquire);
    }
};
inline bridge &context() { static bridge value; return value; }
struct wait_scope {
    bool forced;
    explicit wait_scope(bool value) : forced(value) {
        if (forced) { context().begin(); RevivalRefreshMoreControl(); }
    }
    ~wait_scope() {
        if (forced) { context().end(); RevivalRefreshMoreControl(); }
    }
};
}
