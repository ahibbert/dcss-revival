#!/usr/bin/env python3
"""Run Swipe callbacks with synthetic touch samples and a recorded SDL queue."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
src = (root / "ios/ios_controls.mm").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
macro = (root / "crawl-ref/source/macro.cc").read_text()
build_script = (root / "ios/build-game-ios.sh").read_text()

# Keep this regression tied to the production eligibility gates and the real
# command-read scope instead of replacing them with a looser source contract.
eligible_start = tiles.index("const bool native_eligible =")
eligible = tiles[eligible_start:tiles.index("#ifdef REVIVAL_STAGE1_TRACE", eligible_start)]
for gate in ("context().slot", "MOUSE_MODE_COMMAND", "!ui::has_layout()",
             "m_active_layer == LAYER_NORMAL", "!m_map_mode_enabled",
             "crawl_state.game_started", "crawl_state.need_save",
             "!crawl_state.saving_game", "!crawl_state.seen_hups",
             ):
    assert gate in eligible, f"production swipe eligibility lost gate: {gate}"
assert "crawl_state.title_screen" not in eligible
consume_start = tiles.index("const bool eligible_now =")
consume_end = tiles.index("const bool can_emit", consume_start)
consume_eligible = tiles[consume_start:consume_end]
for gate in ("context().slot", "MOUSE_MODE_COMMAND", "!ui::has_layout()",
             "m_active_layer == LAYER_NORMAL", "!m_map_mode_enabled",
             "crawl_state.game_started", "crawl_state.need_save",
             "!crawl_state.saving_game", "!crawl_state.seen_hups"):
    assert gate in consume_eligible, f"movement consume lost gate: {gate}"
assert "crawl_state.title_screen" not in consume_eligible
assert "physical_read native_read(native_command && first_physical)" in macro
assert "_getch_mul(true)" in macro
assert "$DEFINES $INCLUDES -c \"$IOSDIR/ios_controls.mm\"" in build_script
assert "RevivalPushKey(SDLK_PERIOD);" in src
assert "static bool RevivalPushMovement(" in src
assert "return SDL_PushEvent(&event) > 0;" in src
assert "if (RevivalPushMovement(RevivalKeyForVector(dx, dy), token))" in src
assert "if ([event timestamp] - _start < 0.35)" in src
assert "else\n            RevivalPushTap((int)lrint(p.x), (int)lrint(p.y));" in src
assert "return self.controlMode == 2 && revival_game_in_progress()" in src
assert "self.panelGuardPassed && self.panelRevision == panel.revision" in src
assert "self.overlayEligible && CGRectContainsPoint(self.frame, point)" in src
assert "!revival_popup_state::context().is_active()" in src
assert "(revival_more::context().snapshot() & 3) == 0" in src
assert "!revival_aim::context().active()" in src
ui = (root / "crawl-ref/source/ui.cc").read_text()
assert "revival_popup_state::context().publish(true);" in ui
assert "revival_popup_state::context().publish(has_layout());" in ui
assert "RevivalPushRightTap((int)lrint(_lastPoint.x), (int)lrint(_lastPoint.y));" in src
assert "SDL_BUTTON_RIGHT" in src
assert "scheduledTimerWithTimeInterval:0.5" in src
assert "? @\"revision\" : @\"frame-sync\"]" in src
assert "swipe consume token=%llu snapshot=%llu slot=%d eligible=%d can_emit=%d accepted=%d" in tiles


def part(start, end):
    pos = src.index(start)
    return src[pos:src.index(end, pos)]


program = r'''
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cmath>
#include <algorithm>
#include <cstdio>
#include <vector>
#include "RevivalMovement.h"
#include "RevivalPanelGeometry.h"
#include "RevivalMore.h"
#include "RevivalAim.h"
#include "RevivalPopupState.h"
#define RevivalLogControls(...) ((void)0)
@interface UIView : NSObject
@property (nonatomic) CGRect frame;
@end
@implementation UIView
@end
@interface UITouch : NSObject
@property (nonatomic) CGPoint point;
- (CGPoint)locationInView:(UIView *)view;
@end
@implementation UITouch
- (CGPoint)locationInView:(UIView *)view { return self.point; }
@end
@interface UIEvent : NSObject
@property (nonatomic) NSTimeInterval timestamp;
@end
@implementation UIEvent
@end
using SDL_Keycode = int;
enum { SDL_USEREVENT = 100, SDLK_KP_1=31, SDLK_KP_2, SDLK_KP_3, SDLK_KP_4,
    SDLK_KP_5, SDLK_KP_6, SDLK_KP_7, SDLK_KP_8, SDLK_KP_9, SDLK_PERIOD };
struct SDL_Event { int type; struct { int code; void *data1, *data2; } user; };
static std::vector<int> directions;
static int taps, waits, describes, dxTap, dyTap, dismissals, errors, cases;
static BOOL panel;
static bool gameInProgress;
static bool revival_game_in_progress() { return gameInProgress; }
void RevivalRefreshMoreControl() {}
static BOOL RevivalBagOpenOverlay() { return NO; }
static BOOL RevivalDungeonTap() { ++dismissals; return panel; }
static void RevivalPushTap(int x, int y) { ++taps; dxTap=x; dyTap=y; }
static void RevivalPushRightTap(int x, int y) { ++describes; dxTap=x; dyTap=y; }
static void RevivalPushKey(SDL_Keycode key) { if (key == SDLK_PERIOD) ++waits; }
static int SDL_PushEvent(SDL_Event *e) {
    if (e->type != SDL_USEREVENT || e->user.code != revival_movement::event_code
        || reinterpret_cast<uintptr_t>(e->user.data2) != revival_movement::context().snapshot())
        ++errors;
    directions.push_back((int)reinterpret_cast<uintptr_t>(e->user.data1));
    return 1;
}
''' + part("static const double kPi =", ";") + ";\n" + part(
    "static bool RevivalPushMovement(", "// A tap,") + part(
    "static const SDL_Keycode kDirKeys", "// -----") + part(
    "@interface RevivalSwipeView", "// Explicit acknowledgement") + r'''
int main() {
    @autoreleasepool {
        auto &context = revival_movement::context();
        RevivalSwipeView *view = [RevivalSwipeView new];
        UITouch *touch = [UITouch new];
        NSSet *set = [NSSet setWithObject:touch];
        UIEvent *event = [UIEvent new];
        auto begin = [&](bool ready = true) {
            directions.clear();
            taps = waits = describes = dismissals = 0;
            panel = NO;
            gameInProgress = false;
            context.interrupt();
            context.ready(ready);
            touch.point = CGPointMake(100,100);
            event.timestamp = 0;
            [view touchesBegan:set withEvent:event];
        };
        CGPoint point = CGPointMake(100,100);
        auto beginAt = [&](CGPoint p, bool ready) {
            directions.clear(); taps = waits = describes = dismissals = 0;
            panel = NO; gameInProgress = true; context.interrupt();
            context.ready(ready); point = p; touch.point = p; event.timestamp = 0;
            [view touchesBegan:set withEvent:event];
        };
        auto move = [&](int dx, int dy) {
            touch.point = CGPointMake(100+dx,100+dy);
            event.timestamp += 0.02;
            [view touchesMoved:set withEvent:event];
        };
        auto moveTo = [&](CGPoint p) {
            point = p; touch.point = p; event.timestamp += 0.02;
            [view touchesMoved:set withEvent:event];
        };
        auto end = [&](int dx, int dy, double time = 0.15) {
            touch.point = CGPointMake(100+dx,100+dy);
            event.timestamp = time;
            [view touchesEnded:set withEvent:event];
        };
        auto endAt = [&](CGPoint p) {
            point = p; touch.point = p; event.timestamp += 0.02;
            [view touchesEnded:set withEvent:event];
        };
        auto expect = [&](const char *label, std::vector<int> want, int waitCount=0,
                          int descCount=0, int folds=0, int clicks=0,
                          int descX=100, int descY=100) {
            ++cases;
            if (directions != want || waits != waitCount || describes != descCount
                || taps != clicks || dismissals != waitCount + clicks + folds
                || (descCount && (dxTap != descX || dyTap != descY))) {
                fprintf(stderr,"FAIL %s (steps=%zu waits=%d describe=%d panel checks=%d)\n",
                        label, directions.size(), waits, describes, dismissals);
                ++errors;
            }
        };
        for (int dir : {1,2,3,4,6,7,8,9}) {
            const int x = ((dir-1)%3 - 1)*30, y = (1-(dir-1)/3)*30;
            begin(); end(x,y); expect("release-only direction", {dir});
            begin(); move(x,y); end(x,y); expect("sampled direction", {dir});
        }
        begin(); move(20,0); end(35,0); expect("last sample crosses threshold",{6});
        begin(); end(18,24); expect("diagonal at threshold",{3});
        begin(); end(29,0); expect("startup quick lift forwards click",{},0,0,0,1);
        begin(); move(20,0); end(31,0,0.8); expect("slow threshold crossing",{6});
        begin(); end(0,0,0.6); expect("startup hold has no action",{});
        begin(); move(31,0); end(31,0,0.6); expect("swipe cancels hold",{6});
        begin(); move(33,0); move(0,0); end(0,0); expect("quick reversal",{6,4});
        begin(); move(32,0); end(32,0); expect("lift after step adds nothing",{6});
        begin(); panel = YES; end(1,0); expect("panel dismissal",{},0,0,1);
        begin(false); panel = YES; end(2,2); expect("menu tap remains a panel action",{},0,0,1);
        // Model the real command-read cadence: a touch can begin between
        // physical reads (ready=false), then cross the threshold after the
        // next command wait republishes readiness in the same generation.
        begin(false); context.ready(true); end(80,0); expect("readiness reacquired at threshold",{6});
        begin(); context.ready(false); end(80,0); expect("unready at release",{});
        begin(); context.interrupt(true); end(50,0); expect("context change",{});
        begin(); [view touchesCancelled:set withEvent:event]; end(45,0); expect("cancel",{});
        begin(); [view resetTracking]; end(50,0); expect("relayout reset",{});
        begin(); [view resetTrackingWithReason:@"pinch"]; end(2,2);
        expect("two-finger pinch cancels in-flight tap",{});
        begin(); end(50,0); end(60,0); expect("duplicate end",{6});
        view.panelGuardPassed = YES; view.overlayEligible = YES;
        view.controlMode = 2; view.frame = CGRectMake(0,0,440,956);
        auto eligibleBegin = [&]() { begin(); gameInProgress=true; context.ready(true); };
        eligibleBegin(); end(2,2); expect("in-game SWIPE tap waits",{},1);
        eligibleBegin(); end(0,0,0.6); expect("in-game SWIPE hold describes",{},0,1);
        eligibleBegin(); move(31,0); end(31,0,0.6); expect("in-game swipe cancels hold",{6});
        eligibleBegin(); move(31,0); context.ready(false); context.ready(true);
        move(62,0); end(62,0); expect("accepted step then chained step",{6,6});
        eligibleBegin(); context.ready(false); move(31,0); context.ready(true);
        move(32,0); end(32,0); expect("rejected threshold retries without losing travel",{6});
        eligibleBegin(); view.controlMode=0; end(2,2); expect("TAP mode forwards click",{},0,0,0,1);
        eligibleBegin(); view.controlMode=2; revival_popup_state::context().publish(true);
        end(2,2); expect("popup tap forwards click",{},0,0,0,1);
        eligibleBegin(); end(0,0,0.6); expect("popup hold does not describe",{});
        revival_popup_state::context().publish(false);
        eligibleBegin(); view.overlayEligible=NO; end(2,2);
        expect("bag or settings overlay forwards click",{},0,0,0,1);
        view.overlayEligible=YES;
        eligibleBegin(); view.panelGuardPassed=NO; end(2,2);
        expect("unverified panel forwards click",{},0,0,0,1);
        view.panelGuardPassed=YES;
        eligibleBegin(); view.frame=CGRectMake(0,0,50,50); end(2,2);
        expect("tap outside published dungeon forwards click",{},0,0,0,1);
        view.frame=CGRectMake(0,0,440,956);
        eligibleBegin(); end(1,1,0.4); expect("middle-duration press has no action",{});
        // Replay Aydin's build-19 swipe verbatim. The engine state recorded
        // by the trace is live game + title_screen=true, with every other
        // eligibility signal passing. After the production veto is removed,
        // readiness is true and the recorded northward samples emit KP_8.
        const CGPoint trace[] = {
            {283.3,723.3}, {287.0,716.0}, {287.0,708.3}, {287.0,697.7},
            {287.0,682.7}, {287.0,666.0}, {287.0,650.7}, {288.7,638.0},
            {290.0,628.0}, {292.7,619.3}, {297.7,606.0}, {311.3,583.3},
            {313.0,581.3}
        };
        const bool titleScreen = true, slot = true, commandMode = true;
        const bool hasLayout = false, normalLayer = true, mapMode = false;
        const bool gameStarted = true, needSave = true, saving = false, hups = false;
        const bool recordedEligibility = slot && commandMode && !hasLayout
            && normalLayer && !mapMode && gameStarted && needSave && !saving && !hups;
        beginAt(trace[0], recordedEligibility);
        for (size_t i = 1; i < sizeof(trace)/sizeof(trace[0]) - 1; ++i)
            moveTo(trace[i]);
        endAt(trace[sizeof(trace)/sizeof(trace[0]) - 1]);
        ++cases;
        if (directions.empty() || waits || describes || taps
            || !std::all_of(directions.begin(), directions.end(), [](int d) { return d == 8 || d == 9; })) {
            fprintf(stderr,"FAIL trace replay emits northward movement (steps=%zu)\n",directions.size());
            ++errors;
        }
        // The same gates still reject the title/menu when there is no game.
        beginAt(CGPointMake(140,240), false);
        moveTo(CGPointMake(140,200)); endAt(CGPointMake(140,200));
        expect("trace eligibility keeps startup menu gated",{});
        if (errors) { fprintf(stderr, "%d failures across %d cases\n", errors, cases); return 1; }
        printf("PASS %d Swipe cases including eight directions, flicks, taps and interruptions\n", cases);
    }
}
'''
with tempfile.TemporaryDirectory(prefix="swipe-") as tmp:
    source = Path(tmp) / "swipe.mm"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-framework", "Foundation",
                    "-framework", "CoreGraphics", "-I", str(root / "crawl-ref/source"),
                    str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
