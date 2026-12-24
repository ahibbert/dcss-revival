#!/usr/bin/env python3
"""Host regression for released or replaced native pad movement owners."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
ios = (root / "ios/ios_controls.mm").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()

def method(name):
    start = ios.index(f"- (void){name}", ios.index("@implementation RevivalControls"))
    brace = ios.index("{", start)
    depth = 0
    for i in range(brace, len(ios)):
        depth += ios[i] == "{"
        depth -= ios[i] == "}"
        if depth == 0:
            return ios[start:i + 1]
    raise AssertionError(name)

visibility_start = ios.index("static inline void RevivalMovementOverlayVisibility(")
visibility_end = ios.index("\n}", visibility_start) + 2
visibility = ios[visibility_start:visibility_end]
push_start = ios.index("static void RevivalPushMovement(")
push_end = ios.index("\n}", push_start) + 2
push = ios[push_start:push_end]
branch_start = tiles.index("if (event.type == WME_CUSTOMEVENT\n                && event.custom.code == revival_movement::event_code)")
branch_end = tiles.index("\n            }", branch_start) + len("\n            }")
branch = tiles[branch_start:branch_end]

program = r'''
#import <Foundation/Foundation.h>
#include <cstdio>
#include <deque>
#include <memory>
#include <vector>
using namespace std;
using SDL_Keycode=int;
enum { SDL_USEREVENT=0x8000, WME_CUSTOMEVENT=SDL_USEREVENT, SDLK_UNKNOWN=-1, SDLK_KP_1=1001, SDLK_KP_2, SDLK_KP_3, SDLK_KP_4, SDLK_KP_5,
       SDLK_KP_6, SDLK_KP_7, SDLK_KP_8, SDLK_KP_9 };
enum { UIApplicationStateActive = 0 };
enum { MOUSE_MODE_COMMAND = 1, LAYER_NORMAL = 0 };
static int m_active_layer=LAYER_NORMAL; static bool m_map_mode_enabled=false;
struct CrawlState { bool game_started=true,need_save=true,saving_game=false,seen_hups=false,title_screen=false; } crawl_state;
struct mouse_control { static int current_mode(){ return MOUSE_MODE_COMMAND; } };
namespace ui { static bool has_layout(){ return false; } }
enum { CK_NO_KEY=0, CK_NUMPAD_1=101,CK_NUMPAD_2,CK_NUMPAD_3,CK_NUMPAD_4,CK_NUMPAD_5,CK_NUMPAD_6,CK_NUMPAD_7,CK_NUMPAD_8,CK_NUMPAD_9 };
@interface UIApplication : NSObject
@property(nonatomic) int applicationState;
+ (instancetype)sharedApplication;
@end
@implementation UIApplication
+ (instancetype)sharedApplication { static UIApplication *a; if (!a) { a=[UIApplication new]; a.applicationState=UIApplicationStateActive; } return a; }
@end
@interface UIButton : NSObject @property(nonatomic) NSInteger tag; @end
@implementation UIButton @end
@interface FakeTimer : NSObject
@property(nonatomic, retain) id userInfo; @property(nonatomic) BOOL repeats; @property(nonatomic) BOOL invalidated;
@property(nonatomic, assign) id target; @property(nonatomic) SEL selector;
- (void)invalidate;
+ (instancetype)scheduledTimerWithTimeInterval:(NSTimeInterval)i target:(id)t selector:(SEL)s userInfo:(id)u repeats:(BOOL)r;
@end
@implementation FakeTimer
- (void)invalidate { self.invalidated=YES; }
+ (instancetype)scheduledTimerWithTimeInterval:(NSTimeInterval)i target:(id)t selector:(SEL)s userInfo:(id)u repeats:(BOOL)r { FakeTimer *x=[FakeTimer new]; x.target=t;x.selector=s;x.userInfo=u;x.repeats=r;return x; }
@end
struct Payload { int code; void *data1,*data2; };
struct SDL_Event { int type; Payload user; };
struct wm_event { int type; Payload custom; };
static deque<SDL_Event> queue;
static int SDL_PushEvent(SDL_Event *e) { queue.push_back(*e); return 1; }

#include "RevivalMovement.h"
''' + "\n" + push + "\n" + visibility + r'''
@interface SettingsCard : NSObject @property(nonatomic) BOOL hidden; @end
@implementation SettingsCard @end
@interface SwipeStub : NSObject - (void)resetTracking; @end
@implementation SwipeStub - (void)resetTracking {} @end
@interface RevivalControls : NSObject {
@public revival_movement::token _padMovementToken; NSInteger _padOwnerKey;
int _mode; bool _bagOpen; SettingsCard *_settingsCard; FakeTimer *_padRepeatTimer;
SwipeStub *_swipe;
}
@property(nonatomic,retain) FakeTimer *padRepeatTimer;
- (void)stopMovementInput; - (void)cancelMovementInput;
- (void)padRepeatTimerFired:(FakeTimer *)timer; - (void)padDown:(UIButton *)sender;
- (void)padUp:(UIButton *)sender; - (void)padCancelled:(UIButton *)sender;
@end
@implementation RevivalControls
@synthesize padRepeatTimer=_padRepeatTimer;
''' + "\n".join(method(n).replace("NSTimer", "FakeTimer") for n in ["stopMovementInput", "cancelMovementInput", "padRepeatTimerFired:", "padDown:", "padCancelled:", "padUp:"]) + r'''
@end
static int failures;
static void check(bool ok, const char *s) { if(!ok){++failures;fprintf(stderr,"FAIL %s\n",s);} }
static int consume_one(bool eligible=true) {
    if(queue.empty()) { check(false, "missing queued event"); return -99; }
    SDL_Event event=queue.front();queue.pop_front();
    revival_movement::physical_read read(true);
    revival_movement::context().ready(true);
    check(event.type==SDL_USEREVENT, "expected an SDL user event");
    return processMovement({WME_CUSTOMEVENT, event.user}, eligible);
}
static UIButton *button(int key){ UIButton *b=[UIButton new];b.tag=key;return b; }
static void fire(RevivalControls *c){ FakeTimer *t=c->_padRepeatTimer; if(t&&!t.invalidated)[c padRepeatTimerFired:t]; }
static void reset(RevivalControls *c){ [c cancelMovementInput];queue.clear();revival_movement::context().ready(true); }
int main(){ @autoreleasepool {
    RevivalControls *c=[RevivalControls new];c->_mode=1;c->_settingsCard=[SettingsCard new];c->_settingsCard.hidden=YES;
    // Release before dequeue: retain the deliberate press, discard later repeat.
    reset(c);[c padDown:button(SDLK_KP_8)];fire(c);[c padUp:button(SDLK_KP_8)];
    check(consume_one()==CK_NUMPAD_8,"released gesture keeps initial movement");
    check(consume_one()==-1,"release rejects queued timer repeat");
    // Initial consumed, then a timer repeat queued before release.
    reset(c);[c padDown:button(SDLK_KP_2)];check(consume_one()==CK_NUMPAD_2,"held gesture initial step");
    revival_movement::context().ready(true);
    fire(c);
    check(queue.size()==1,"timer queued after first physical read");[c padUp:button(SDLK_KP_2)];
    check(consume_one()==-1,"release rejects repeat queued after initial consume");
    reset(c);
    [c padDown:button(SDLK_KP_8)];
    check(consume_one(false)==-1, "command no longer eligible at dequeue");
    // Held repeats remain eligible.
    reset(c);[c padDown:button(SDLK_KP_4)];consume_one();revival_movement::context().ready(true);fire(c);
    check(consume_one()==CK_NUMPAD_4,"normal held repeat accepted");[c padUp:button(SDLK_KP_4)];
    reset(c);
    [c padDown:button(SDLK_KP_3)];
    check(consume_one()==CK_NUMPAD_3,"held pad begins with one step");
    fire(c);
    check(queue.empty(),"timer while unready must not enqueue");
    revival_movement::context().ready(true);
    fire(c);
    check(consume_one()==CK_NUMPAD_3,"ready repeating timer resumes");
    reset(c);
    [c padDown:button(SDLK_KP_5)];
    fire(c);
    fire(c);
    FakeTimer *oldTimer=c->_padRepeatTimer;
    [c padUp:button(SDLK_KP_5)];
    [c padRepeatTimerFired:oldTimer];
    check(queue.size()==3,"late callback cannot repeat");
    check(consume_one()==CK_NUMPAD_5,"deliberate wait accepted");
    check(consume_one()==-1 && consume_one()==-1,"release discards both queued waits");
    reset(c);
    [c padDown:button(SDLK_KP_4)];
    fire(c);
    [c padCancelled:button(SDLK_KP_4)];
    check(consume_one()==-1 && consume_one()==-1,"cancel discards both press and repeat");
    // Replacing direction and re-pressing the same direction invalidate old queued repeats.
    reset(c);[c padDown:button(SDLK_KP_6)];consume_one();revival_movement::context().ready(true);fire(c);[c padDown:button(SDLK_KP_9)];
    check(consume_one()==-1,"direction replacement rejects old repeat");
    check(consume_one()==CK_NUMPAD_9,"replacement owner movement accepted");
    reset(c);[c padDown:button(SDLK_KP_1)];consume_one();revival_movement::context().ready(true);fire(c);[c padDown:button(SDLK_KP_1)];
    check(consume_one()==-1,"same-direction repress rejects old repeat");
    check(consume_one()==CK_NUMPAD_1,"same-direction new press accepted");
    reset(c);[c padDown:button(SDLK_KP_5)];[c cancelMovementInput];
    check(consume_one()==-1,"cancel discards queued movement");
    reset(c);UIButton *cancelled=button(SDLK_KP_7);[c padDown:cancelled];[c padCancelled:cancelled];
    check(consume_one()==-1,"UIKit cancellation discards queued movement");
    reset(c);c->_mode=2;[c padDown:button(SDLK_KP_8)];check(queue.empty(),"noneligible overlay emits nothing");c->_mode=1;
    for(int d=1;d<=9;++d){ reset(c); [c padDown:button(SDLK_KP_1+d-1)];
        int got=consume_one(); check(got==CK_NUMPAD_1+d-1,"all keypad directions translate"); [c padUp:button(SDLK_KP_1+d-1)]; }
    if(!failures) puts("PASS pad release, timer ownership, cancellation, eligibility and keypad translation");
  } return failures?1:0; }
'''

# Insert the actual tilesdl custom movement branch as the event consumer.
program = program.replace("static int failures;", "static int processMovement(wm_event event, bool allow) { crawl_state.need_save=allow;\n do {\n" + branch + "\n } while(false); return -1;\n}\nstatic int failures;")
with tempfile.TemporaryDirectory(prefix="revival-pad-release-") as td:
    src = Path(td) / "pad.mm"
    exe = Path(td) / "pad"
    src.write_text(program)
    build = subprocess.run(["clang++", "-std=c++14", "-fobjc-arc", "-I", str(root / "crawl-ref/source"),
                            "-framework", "Foundation", str(src), "-o", str(exe)],
                           text=True, capture_output=True)
    if build.returncode:
        raise SystemExit("host harness compile failed:\n" + build.stderr)
    run = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10)
    print(run.stdout, end="")
    print(run.stderr, end="")
    raise SystemExit(run.returncode)
