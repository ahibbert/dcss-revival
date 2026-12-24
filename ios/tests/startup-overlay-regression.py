#!/usr/bin/env python3
"""Exercise startup event intake and custom timer dispatch without launching a game."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
game = root / "crawl-ref/source"
ui = (game / "ui.cc").read_text()
sdl = (game / "windowmanager-sdl.cc").read_text()


def section(source, anchor, start, stop):
    first = source.index(start, source.index(anchor))
    return source[first:source.index(stop, first)]


receive = section(ui, "void pump_events(int wait_event_timeout)",
                  "wm_event event = {0};", "switch (event.type)")
custom = section(ui, "bool UIRoot::on_event(wm_event& event)",
                 "case WME_CUSTOMEVENT:", "case WME_NOEVENT:")
convert = section(sdl, "case SDL_USEREVENT:", "case SDL_USEREVENT:", "default:")
timer = section(sdl, "static unsigned int _timer_callback(",
                "static unsigned int _timer_callback(", "unsigned int SDLWrapper::set_timer")
program = r'''
#include "RevivalMore.h"
#include "RevivalMovement.h"
#include "RevivalAim.h"
void RevivalRefreshMoreControl() {}
#include <climits>
#include <cstdio>
#include <cstring>
#include <deque>
#define REVIVAL_IOS 1
#define USE_TILE_LOCAL 1
#define UNUSED(x) (void)(x)

enum { WME_CUSTOMEVENT = 1, WME_MOUSEMOTION, WME_KEYDOWN, CK_NO_KEY, SDL_USEREVENT };
struct Payload { int code; void *data1, *data2; };
struct SDL_Event { int type; Payload user; };
struct wm_event {
    int type;
    Payload custom;
    struct { struct { int sym; } keysym; } key;
};
using wm_timer_callback = unsigned int (*)(unsigned int, void*);
static int timerCalls, remaps, dispatches;
static std::deque<SDL_Event> pending;
static int SDL_PushEvent(SDL_Event *event) {
    pending.push_back(*event);
    return 1;
}
''' + timer + r'''
struct Inbox {
    bool next_event_is(int) { return false; }
    bool wait_event(wm_event *event, int) {
        if (pending.empty()) return false;
        SDL_Event sdlevent = pending.front();
        pending.pop_front();
        switch (sdlevent.type) {
''' + convert + r'''
        default: return false;
        }
        return true;
    }
};
static void remap_key(wm_event&) { ++remaps; }
static unsigned int tick(unsigned int, void *) { ++timerCalls; return 0; }
static void direct(wm_event event) {
    switch (event.type) {
''' + custom + r'''
    default: throw "Unexpected event type";
    }
}
static void pump(Inbox *wm, int wait_event_timeout = 0, int macro_key = -1) {
''' + receive + r'''
    ++dispatches;
    direct(event);
}

int main() {
    Inbox inbox;
    void *callback = reinterpret_cast<void *>(tick);
    const int movement = revival_movement::event_code;
    const int more = revival_more::event_code;
    // Prove the tags are dropped before trying the actual non-timer payloads.
    const int aim = revival_aim::event_code;
    for (int code : {movement, more, aim}) {
        direct({WME_CUSTOMEVENT, {code, callback, nullptr}, {}});
        pending.push_back({SDL_USEREVENT, {code, callback, nullptr}});
    }
    pump(&inbox);
    if (timerCalls || dispatches || remaps || !pending.empty()) {
        puts("FAIL overlay reached callback, remap or dispatch");
        return 1;
    }
    Payload step{movement, reinterpret_cast<void *>(uintptr_t{5}), nullptr};
    Payload ack{more, nullptr, nullptr};
    Payload stale{aim, nullptr, reinterpret_cast<void *>(uintptr_t{13})};
    for (Payload data : {step, ack, stale}) {
        direct({WME_CUSTOMEVENT, data, {}});
        pending.push_back({SDL_USEREVENT, data});
    }
    _timer_callback(0, callback);
    pump(&inbox);
    if (timerCalls != 1 || dispatches != 1 || remaps || !pending.empty()) {
        puts("FAIL expected one ordinary timer after overlays");
        return 1;
    }
    auto &channel = revival_aim::context();
    channel.publish_room(true);
    channel.begin();
    auto ticket = channel.reserve(channel.snapshot(), revival_aim::action::cancel);
    pending.push_back({SDL_USEREVENT, {aim, nullptr, reinterpret_cast<void *>(ticket)}});
    _timer_callback(0, callback);
    pump(&inbox);
    if (channel.take() != revival_aim::action::cancel || pending.size()!=1
        || timerCalls!=1 || dispatches!=1 || remaps) return 1;
    pump(&inbox);
    if (timerCalls!=2 || dispatches!=2 || !pending.empty()) return 1;
    puts("PASS queued and direct overlay guards, SDL translation, normal timers and chooser wake");
}
'''
with tempfile.TemporaryDirectory(prefix="startup-events-") as tmp:
    source = Path(tmp) / "events.cpp"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-I", str(game), str(source),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
