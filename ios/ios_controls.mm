// Stone Soup Revival — touch control schemes + per-device init.
//
// v1 remainder work, directed by Aydin's hands-on play of the spike build
// (23 Dec 2026): the dungeon view needs a larger default zoom, and
// tap-to-move alone is "kinda annoying / clunky", so three movement
// schemes ship side by side in one build, switchable in-game with no
// rebuild:
//
//   TAP   — upstream tap-to-move / pathfinding, untouched (baseline).
//   PAD   — a semi-transparent 8-way d-pad overlay (native UIKit buttons,
//           bottom-left). Buttons inject the numpad keys a desktop
//           keyboard would produce; holding a button repeats the step,
//           like holding a movement key.
//   SWIPE — Aydin's own suggestion: swipe in a direction to step that
//           way (8-way). Implemented as a transparent touch layer over
//           the dungeon side of the screen: each ~30pt of finger travel
//           in a direction injects one step in that direction, so a long
//           swipe chains steps. DESIGN CALL (Aydin left it to us):
//           swipe-and-hold does NOT repeat — a stationary finger never
//           moves the character. In a game where one wrong step can be
//           fatal, steps should cost deliberate finger travel. A quick
//           a quick tap waits only on the live map; elsewhere it remains a
//           normal click. A hold describes only an eligible live-map tile.
//
// All schemes drive the game exactly the way a keyboard/mouse does: by
// pushing SDL events (SDL_PushEvent). The game's SDL window manager
// translates SDLK_KP_1..9 to CK_NUMPAD_*, i.e. the standard numpad
// movement commands; zoom uses the game's own Ctrl+'=' / Ctrl+'-'
// bindings (CMD_ZOOM_IN / CMD_ZOOM_OUT in cmd-keys.h).
//
// A small always-visible cluster at the bottom-right has gear, bag,
// keyboard, Character, and Auto-explore controls. Pinching the dungeon
// zooms with the game's Ctrl bindings. The keyboard toggle exists because upstream
// only calls SDL_StartTextInput() on Android (windowmanager-sdl.cc),
// so on iOS the system keyboard could never appear at text prompts
// (name entry, search fields); with text input started, the game's
// own SDL_TEXTINPUT path delivers typed characters to those prompts.
//
// Scheme switching moved into the settings panel (⚙) on Aydin's
// ruling (23 Dec 2026): SWIPE — his favourite, and the scheme his
// hands proved — is the default, and changing scheme is a deliberate
// settings action, not an on-screen button during play. The choice
// still persists in NSUserDefaults.
//
// The bag button and the stat strip are the overlay half of the
// sidebar panel work in tilesdl.cc (REVIVAL bridge, below): the bag
// (tab/inventory region) is folded away until pulled up, and on
// phone-sized screens the stat panel collapses to an HP/MP/status
// strip that a tap expands. This file asks the game to relayout via
// revival_panels_set() plus a wake event; the game is the source of
// truth for panel state (it also folds the bag itself when an item
// is used), and a sync timer mirrors the truth back into the
// overlay's buttons.
//
// Every scheme switch is recorded in the device console log and in
// revival-controls.log inside the crawl dir.

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#include "RevivalControlsLayout.h"
#include "../crawl-ref/source/RevivalPinchZoom.h"

#include <SDL.h>
#include "../crawl-ref/source/RevivalMore.h"
#include <SDL_syswm.h>

#include <atomic>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <thread>
#include <vector>

#import "ios_controls.h"
#include "ios_stage1_trace.h"
#include "../crawl-ref/source/RevivalMovement.h"
#include "../crawl-ref/source/RevivalPanelGeometry.h"
#include "../crawl-ref/source/RevivalSwipeGeometry.h"
#include "../crawl-ref/source/RevivalAim.h"
#include "../crawl-ref/source/RevivalPopupState.h"

#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
#define REVIVAL_DIAGNOSTIC(...) printf(__VA_ARGS__)
#else
#define REVIVAL_DIAGNOSTIC(...) ((void)0)
#endif

static const double kPi = 3.14159265358979323846;

// REVIVAL panel bridge — implemented in tilesdl.cc in the game (same
// binary; declared here rather than via tilesdl.h, the same way
// ios_main.mm declares crawl_main). Presentation state for the
// sidebar panels; the game applies changes on its own thread.
extern void revival_panels_configure(bool phone_ui, bool bag_ui);
extern void revival_panels_set(bool bag_open, bool stats_open);
extern bool revival_panels_bag_open();
extern bool revival_panels_stats_open();
extern bool revival_game_in_progress();
extern bool revival_publish_control_geometry(double aspect, double safe_top,
                                             double safe_bottom,
                                             double cluster_top,
                                             double safe_left = 0,
                                             double safe_right = 0,
                                             double keyboard_x = 0,
                                             double keyboard_y = 0,
                                             double keyboard_width = 0,
                                             double keyboard_height = 0,
                                             bool keyboard_visible = false);

void RevivalConfigurePanels()
{
    // REVIVAL (iOS portrait): the compact stat strip is phone-only;
    // the bag pull-up applies to both (one consistent behaviour, and
    // the iPad's sidebar grid is still small for fingers).
    bool phone = UIDevice.currentDevice.userInterfaceIdiom == UIUserInterfaceIdiomPhone;
    revival_panels_configure(phone, true);
    revival_panels_set(false, false);
    REVIVAL_DIAGNOSTIC("REVIVAL panels: phone_ui=%s bag_ui=yes, both folded\n",
                       phone ? "yes" : "no");
}

// Keep window dimensions in memory. Defaults live in the signed init.txt.
void RevivalDeviceWindowSize(int &w, int &h)
{
    // Initial estimate only, after SDL video initialization. SDL's real window
    // size events remain authoritative; never borrow another scene's orientation.
    SDL_Rect bounds{};
    if (SDL_GetDisplayBounds(0, &bounds) == 0)
    {
        w = bounds.w;
        h = bounds.h;
    }
    else
        w = h = 0; // Existing engine default-display sizing, no guessed resize.
}

// ------------------------------------------------------- event injection --

static void RevivalPushKeyEvent(SDL_Keycode sym, SDL_Keymod mod, Uint32 type)
{
    SDL_Event e{};
    e.type = type;
    e.key.state = (type == SDL_KEYDOWN) ? SDL_PRESSED : SDL_RELEASED;
    e.key.repeat = 0;
    e.key.keysym.sym = sym;
    e.key.keysym.mod = mod;
    e.key.keysym.scancode = SDL_GetScancodeFromKey(sym);
    SDL_PushEvent(&e);
}

static const char *RevivalPrintableText(SDL_Keycode sym, SDL_Keymod mod)
{
    const bool shift = (mod & KMOD_SHIFT) != 0;
    if (sym >= SDLK_a && sym <= SDLK_z)
    {
        static char letter[2];
        letter[0] = static_cast<char>(shift ? sym - SDLK_a + 'A'
                                           : sym - SDLK_a + 'a');
        letter[1] = '\0';
        return letter;
    }
    if (sym >= SDLK_0 && sym <= SDLK_9)
    {
        static const char shifted[] = ")!@#$%^&*(";
        static char digit[2];
        const int index = static_cast<int>(sym - SDLK_0);
        digit[0] = shift ? shifted[index] : static_cast<char>('0' + index);
        digit[1] = '\0';
        return digit;
    }
    switch (sym)
    {
    case SDLK_SPACE: return " ";
    case SDLK_BACKQUOTE: return shift ? "~" : "`";
    case SDLK_MINUS: return shift ? "_" : "-";
    case SDLK_EQUALS: return shift ? "+" : "=";
    case SDLK_LEFTBRACKET: return shift ? "{" : "[";
    case SDLK_RIGHTBRACKET: return shift ? "}" : "]";
    case SDLK_BACKSLASH: return shift ? "|" : "\\";
    case SDLK_SEMICOLON: return shift ? ":" : ";";
    case SDLK_QUOTE: return shift ? "\"" : "'";
    case SDLK_COMMA: return shift ? "<" : ",";
    case SDLK_PERIOD: return shift ? ">" : ".";
    case SDLK_SLASH: return shift ? "?" : "/";
    default: return nullptr;
    }
}

// iOS overlays inject keyboard-like input. SDL intentionally discards plain
// printable KEYDOWNs in _translate_keysym and expects the paired TEXTINPUT.
// Keep the real-keyboard ordering: KEYDOWN, printable TEXTINPUT, then KEYUP.
static void RevivalPushKey(SDL_Keycode sym, SDL_Keymod mod = KMOD_NONE)
{
    RevivalPushKeyEvent(sym, mod, SDL_KEYDOWN);
    if (!(mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)))
    {
        if (const char *text = RevivalPrintableText(sym, mod))
        {
            SDL_Event event{};
            event.type = SDL_TEXTINPUT;
            strncpy(event.text.text, text, SDL_TEXTINPUTEVENT_TEXT_SIZE - 1);
            SDL_PushEvent(&event);
        }
    }
    std::thread([sym, mod] {
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
        RevivalPushKeyEvent(sym, mod, SDL_KEYUP);
    }).detach();
}

// Reuse the stock Game Menu's Save and Exit command. Its S item runs
// CMD_SAVE_GAME_NOW, which calls save_game(true) and returns to the title.
static void RevivalReturnToMainMenuCommand()
{
    if (!revival_game_in_progress())
        return;
    RevivalPushKey(SDLK_BACKQUOTE, KMOD_SHIFT); // ~ opens Game Menu
    RevivalPushKey(SDLK_s, KMOD_SHIFT);         // S saves and exits
}

// Tagged native input retains its gesture generation until the engine read.
static bool RevivalPushMovement(SDL_Keycode sym, revival_movement::token token,
                                revival_movement::token repeat = 0)
{
    const bool canEmit = revival_movement::context().can_emit(token);
#ifdef REVIVAL_STAGE1_TRACE
    static unsigned int tracedPushes = 0;
    if (tracedPushes < 100)
    {
        ++tracedPushes;
        char line[160];
        snprintf(line, sizeof(line), "swipe push attempt token=%llu snapshot=%llu can_emit=%d",
            (unsigned long long)token,
            (unsigned long long)revival_movement::context().snapshot(), canEmit ? 1 : 0);
        REVIVAL_STAGE1_MARK(line);
    }
#endif
    if (!canEmit)
        return false;
    int direction = 0;
    switch (sym) {
    case SDLK_KP_1: direction = 1; break;
    case SDLK_KP_2: direction = 2; break;
    case SDLK_KP_3: direction = 3; break;
    case SDLK_KP_4: direction = 4; break;
    case SDLK_KP_5: direction = 5; break;
    case SDLK_KP_6: direction = 6; break;
    case SDLK_KP_7: direction = 7; break;
    case SDLK_KP_8: direction = 8; break;
    case SDLK_KP_9: direction = 9; break;
    default: return false;
    }
    SDL_Event event{};
    event.type = SDL_USEREVENT;
    event.user.code = revival_movement::event_code;
    event.user.data1 = reinterpret_cast<void *>(static_cast<uintptr_t>(direction) | repeat);
    event.user.data2 = reinterpret_cast<void *>(token);
    return SDL_PushEvent(&event) > 0;
}

// A tap, as SDL touch-to-mouse would deliver it: motion, button down,
// button up. Window coordinates == UIKit points in the overlay's space.
static void RevivalPushTap(int x, int y)
{
    SDL_Event m{};
    m.type = SDL_MOUSEMOTION;
    m.motion.x = x;
    m.motion.y = y;
    SDL_PushEvent(&m);

    SDL_Event d{};
    d.type = SDL_MOUSEBUTTONDOWN;
    d.button.button = SDL_BUTTON_LEFT;
    d.button.state = SDL_PRESSED;
    d.button.clicks = 1;
    d.button.x = x;
    d.button.y = y;
    SDL_PushEvent(&d);

    std::thread([x, y] {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        SDL_Event u{};
        u.type = SDL_MOUSEBUTTONUP;
        u.button.button = SDL_BUTTON_LEFT;
        u.button.state = SDL_RELEASED;
        u.button.clicks = 1;
        u.button.x = x;
        u.button.y = y;
        SDL_PushEvent(&u);
    }).detach();
}

static void RevivalPushRightTap(int x, int y)
{
    SDL_Event m{};
    m.type = SDL_MOUSEMOTION;
    m.motion.x = x;
    m.motion.y = y;
    SDL_PushEvent(&m);

    SDL_Event d{};
    d.type = SDL_MOUSEBUTTONDOWN;
    d.button.button = SDL_BUTTON_RIGHT;
    d.button.state = SDL_PRESSED;
    d.button.clicks = 1;
    d.button.x = x;
    d.button.y = y;
    SDL_PushEvent(&d);

    std::thread([x, y] {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        SDL_Event u{};
        u.type = SDL_MOUSEBUTTONUP;
        u.button.button = SDL_BUTTON_RIGHT;
        u.button.state = SDL_RELEASED;
        u.button.clicks = 1;
        u.button.x = x;
        u.button.y = y;
        SDL_PushEvent(&u);
    }).detach();
}

// Defined with the controls below: called when the swipe layer is
// about to forward a tap as a click. Returns YES if a sidebar panel
// was pulled up and has just been folded away — the tap is then
// swallowed rather than forwarded (first tap dismisses).
static BOOL RevivalDungeonTap();
static void RevivalWakePanelGeometry(UIWindow *host);

// A bare motion event, to wake the game loop so it applies a pending
// panel change promptly (getch_ck applies it at its loop head).
static void RevivalWakeGame()
{
    SDL_Event m{};
    m.type = SDL_MOUSEMOTION;
    m.motion.x = 120;
    m.motion.y = 120;
    SDL_PushEvent(&m);
}

// Direction sectors, clockwise from East in screen coordinates (y down):
// E, SE, S, SW, W, NW, N, NE — as numpad keys.
static const SDL_Keycode kDirKeys[8] = {
    SDLK_KP_6, SDLK_KP_3, SDLK_KP_2, SDLK_KP_1,
    SDLK_KP_4, SDLK_KP_7, SDLK_KP_8, SDLK_KP_9,
};

static SDL_Keycode RevivalKeyForVector(double dx, double dy)
{
    double ang = atan2(dy, dx); // y is down, so this runs clockwise
    if (ang < 0)
        ang += 2 * kPi;
    int sector = (int)floor((ang + kPi / 8) / (kPi / 4)) % 8;
    return kDirKeys[sector];
}

// ------------------------------------------------------------ controls --

static NSString *const kModeKey = @"RevivalControlMode";
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
static NSString *gControlsLogPath = nil;

static void RevivalLogControls(NSString *line)
{
    printf("REVIVAL controls: %s\n", [line UTF8String]);
    fflush(stdout);
    if (gControlsLogPath)
    {
        NSString *stamped = [NSString stringWithFormat:@"%@ %@\n",
                             [NSDate date], line];
        NSFileHandle *fh = [NSFileHandle fileHandleForWritingAtPath:
                            gControlsLogPath];
        if (fh)
        {
            [fh seekToEndOfFile];
            [fh writeData:[stamped dataUsingEncoding:NSUTF8StringEncoding]];
            [fh closeFile];
        }
        else
        {
            [stamped writeToFile:gControlsLogPath atomically:YES
                        encoding:NSUTF8StringEncoding error:nil];
        }
    }
}
#else
#define RevivalLogControls(...) ((void)0)
#endif

// Container that only intercepts touches landing on its subviews, so
// the gaps in the d-pad grid pass through to the game.
@interface RevivalPassthroughView : UIView
@end
@implementation RevivalPassthroughView
- (UIView *)hitTest:(CGPoint)point withEvent:(UIEvent *)event
{
    UIView *hit = [super hitTest:point withEvent:event];
    return (hit == self) ? nil : hit;
}
@end

static BOOL RevivalBagOpenOverlay();

// Pure policy shared by construction, panel synchronization, and rotation.
// Stats expansion leaves the dungeon-side controls available as before.
static inline void RevivalMovementOverlayVisibility(
    int mode, bool bagOpen, bool settingsOpen,
    bool &padVisible, bool &swipeVisible)
{
    const bool gameplayOverlayEligible = !bagOpen && !settingsOpen;
    padVisible = (mode == 1) && gameplayOverlayEligible;
    swipeVisible = (mode == 2) && gameplayOverlayEligible;
}

// The SWIPE layer: owns touches over the dungeon side of the screen.
// Sits at the window origin, so its local coordinates are window
// coordinates, which is what forwarded taps need.
@interface RevivalSwipeView : UIView
@property (nonatomic, assign) uint64_t panelRevision;
@property (nonatomic, assign) BOOL panelGuardPassed;
@property (nonatomic, assign) BOOL overlayEligible;
@property (nonatomic, assign) NSInteger controlMode;
- (void)resetTracking;
- (void)resetTrackingWithReason:(NSString *)reason;
- (void)holdTimerFired:(NSTimer *)timer;
- (BOOL)mapGestureEligibleAtPoint:(CGPoint)point;
@end
@implementation RevivalSwipeView
{

    CGPoint _anchor;
    CGPoint _lastPoint;
    NSTimeInterval _start;
    BOOL _tracking;
    BOOL _moved;
    BOOL _described;
    NSTimer *_holdTimer;
    revival_movement::token _movementToken;
    revival_movement::token _gestureToken;
    uint64_t _gestureRevision;
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (_tracking)
        return;
    _gestureRevision = self.panelRevision;
    UITouch *t = [touches anyObject];
    _anchor = [t locationInView:self];
    _lastPoint = _anchor;
    _start = [event timestamp];
    const auto snapshot = revival_movement::context().snapshot();
    // Check after obtaining the movement token. A new layout can arrive
    // during the initial sample, before UIKit has updated the hit region.
    if (_gestureRevision != revival_panel::context().snapshot().revision)
        return;
    _movementToken = (snapshot & 1) ? snapshot : 0;
    _gestureToken = snapshot;
#ifdef REVIVAL_STAGE1_TRACE
    {
        char line[160];
        snprintf(line, sizeof(line), "swipe began snapshot=%llu token=%llu ready=%d",
            (unsigned long long)snapshot, (unsigned long long)_movementToken,
            (snapshot & 1) ? 1 : 0);
        REVIVAL_STAGE1_MARK(line);
    }
#endif
    // Keep short taps working in menus; travel requires an eligible begin.
    _tracking = YES;
    _moved = NO;
    _described = NO;
    [_holdTimer invalidate];
    _holdTimer = [NSTimer scheduledTimerWithTimeInterval:0.5 target:self
        selector:@selector(holdTimerFired:) userInfo:nil repeats:NO];
    if (RevivalBagOpenOverlay())
        RevivalLogControls([NSString stringWithFormat:
            @"overlay hit: swipe at %.0f,%.0f while bag open",
            _anchor.x, _anchor.y]);
}
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (!_tracking)
        return;
#ifdef REVIVAL_STAGE1_TRACE
    static unsigned int tracedMoves = 0;
    if (tracedMoves < 100)
    {
        ++tracedMoves;
        char line[96];
        snprintf(line, sizeof(line), "swipe touchesMoved receipt count=%u", tracedMoves);
        REVIVAL_STAGE1_MARK(line);
    }
#endif
    UITouch *t = [touches anyObject];
    CGPoint p = [t locationInView:self];
    _lastPoint = p;
    if (_gestureRevision != revival_panel::context().snapshot().revision
        || !revival_movement::context().same(_gestureToken))
    {
        [self resetTrackingWithReason:_gestureRevision != revival_panel::context().snapshot().revision
            ? @"revision" : @"generation"];
        return;
    }
    [self trackSwipePoint:p];
}
- (void)trackSwipePoint:(CGPoint)p
{
    double dx = p.x - _anchor.x;
    double dy = p.y - _anchor.y;
    if (hypot(dx, dy) >= 30.0)
    {
        // Readiness is scoped to one physical getch read and briefly clears
        // between reads. Reacquire it at threshold crossing, but only while
        // the uninterrupted gesture generation still matches its begin.
        const auto current = revival_movement::context().snapshot();
        const auto token = revival_movement::context().same(_gestureToken)
            && (current & 1) ? current : 0;
        [_holdTimer invalidate];
        _holdTimer = nil;
        _moved = YES;
        [_holdTimer invalidate];
        _holdTimer = nil;
        // A not-ready/filtered event is not a step. Keep the previous anchor
        // so a later moved/lift sample can retry the same threshold with a
        // fresh token; never let a failed push consume finger travel.
        if (RevivalPushMovement(RevivalKeyForVector(dx, dy), token))
            _anchor = p;
    }
}
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (!_tracking)
        return;
    UITouch *t = [touches anyObject];
    CGPoint p = [t locationInView:self];
    _lastPoint = p;
    if (_gestureRevision != revival_panel::context().snapshot().revision
        || !revival_movement::context().same(_gestureToken))
    {
        [self resetTrackingWithReason:_gestureRevision != revival_panel::context().snapshot().revision
            ? @"revision" : @"generation"];
        return;
    }
    // A threshold first observed in the lift sample is a swipe, even if the
    // finger was down long enough to reach the hold deadline.
    [self trackSwipePoint:p];
    if (_moved)
    {
        _tracking = NO;
        [_holdTimer invalidate];
        _holdTimer = nil;
        return;
    }
    if (!_moved && !_described && [event timestamp] - _start >= 0.5)
        [self holdTimerFired:_holdTimer];
    [_holdTimer invalidate];
    _holdTimer = nil;
    _tracking = NO;
    if (_moved || _described)
        return;
    if ([event timestamp] - _start < 0.35)
    {
        // If a sidebar panel is pulled up, the tap just folds it
        // away instead of reaching the dungeon.
        if (RevivalDungeonTap())
            return;
        if ([self mapGestureEligibleAtPoint:p])
            RevivalPushKey(SDLK_PERIOD);
        else
            RevivalPushTap((int)lrint(p.x), (int)lrint(p.y));
    }
}
- (void)holdTimerFired:(NSTimer *)timer
{
    if (!_tracking || _moved || _described || (timer && timer != _holdTimer))
        return;
    if (_gestureRevision != revival_panel::context().snapshot().revision
        || !revival_movement::context().same(_gestureToken))
    {
        [self resetTrackingWithReason:_gestureRevision != revival_panel::context().snapshot().revision
            ? @"revision" : @"generation"];
        return;
    }
    if (!self.panelGuardPassed || self.panelRevision != revival_panel::context().snapshot().revision
        || !self.overlayEligible
        || self.controlMode != 2 || !revival_game_in_progress()
        || !CGRectContainsPoint(self.frame, _lastPoint)
        || revival_popup_state::context().is_active()
        || (revival_more::context().snapshot() & 3) != 0
        || revival_aim::context().active())
        return;
    _described = YES;
    [_holdTimer invalidate];
    _holdTimer = nil;
    RevivalPushRightTap((int)lrint(_lastPoint.x), (int)lrint(_lastPoint.y));
}
- (BOOL)mapGestureEligibleAtPoint:(CGPoint)point
{
    const auto panel = revival_panel::context().snapshot();
    return self.controlMode == 2 && revival_game_in_progress()
        && self.panelGuardPassed && self.panelRevision == panel.revision
        && self.overlayEligible && CGRectContainsPoint(self.frame, point)
        && !revival_popup_state::context().is_active()
        && (revival_more::context().snapshot() & 3) == 0
        && !revival_aim::context().active();
}
- (void)touchesCancelled:(NSSet<UITouch *> *)touches
               withEvent:(UIEvent *)event
{
    revival_movement::context().interrupt(true);
    [self resetTrackingWithReason:@"cancel"];
}
- (void)resetTracking
{
    [self resetTrackingWithReason:@"explicit"];
}
- (void)resetTrackingWithReason:(NSString *)reason
{
#ifdef REVIVAL_STAGE1_TRACE
    static unsigned int tracedResets = 0;
    if (tracedResets < 100)
    {
        ++tracedResets;
        const char *why = reason.UTF8String ?: "unknown";
        char line[128];
        snprintf(line, sizeof(line), "swipe resetTracking reason=%s count=%u", why, tracedResets);
        REVIVAL_STAGE1_MARK(line);
    }
#endif
    [_holdTimer invalidate];
    _holdTimer = nil;
    _tracking = NO;
    _moved = NO;
    _described = NO;
    _movementToken = 0;
    _gestureToken = 0;
}
@end

// Explicit acknowledgement. Ordinary taps and keyboard actions keep their policy.
@interface RevivalMoreButton : UIButton
@property (nonatomic, assign) uintptr_t shownToken;
@property (nonatomic, assign) uintptr_t downToken;
@property (nonatomic, assign) CGRect aimDownFrame;
@end
@implementation RevivalMoreButton
- (BOOL)accessibilityActivate
{
    if (self.hidden || !self.enabled || !self.window)
        return NO;
    // VoiceOver is a deliberate activation with the same generation checks.
    [self sendActionsForControlEvents:UIControlEventTouchDown];
    [self sendActionsForControlEvents:UIControlEventTouchUpInside];
    return YES;
}
@end

@interface RevivalControls : NSObject
@property (nonatomic, strong) RevivalPassthroughView *pad;
@property (nonatomic, strong) RevivalSwipeView *swipe;
@property (nonatomic, strong) RevivalMoreButton *moreButton;
@property (nonatomic, strong) UIButton *yesNoNoButton;
@property (nonatomic, strong) UILabel *morePromptLabel;
@property (nonatomic, assign) BOOL yesNoPromptActive;
@property (nonatomic, assign) uintptr_t yesNoGeneration;
@property (nonatomic, assign) CGRect lastGoodSwipeFrame;
@property (nonatomic, assign) BOOL hasLastGoodSwipeFrame;
@property (nonatomic, assign) uint64_t lastGoodSwipePanelRevision;
@property (nonatomic, assign) NSInteger lastSwipeGuardMask;
@property (nonatomic, assign) CGRect lastTracedSwipeFrame;
@property (nonatomic, assign) BOOL lastTracedSwipeHidden;
@property (nonatomic, assign) NSInteger lastTracedSwipeMode;
@property (nonatomic, assign) BOOL hasSwipeTraceState;
@property (nonatomic, assign) uintptr_t yesNoDownGeneration;
@property (nonatomic, strong) NSArray<RevivalMoreButton *> *aimButtons;
@property (nonatomic, assign) BOOL moreNeedsKeyboardDismiss;
@property (nonatomic, strong) UIButton *kbButton;
@property (nonatomic, strong) UIButton *bagButton;
@property (nonatomic, strong) UIButton *gearButton;
@property (nonatomic, strong) UIButton *characterButton;
@property (nonatomic, strong) UIButton *exploreButton;
@property (nonatomic, strong) UIPinchGestureRecognizer *pinchRecognizer;
@property (nonatomic, assign) double pinchLastScale;
@property (nonatomic, assign) double pinchRemainder;
@property (nonatomic, assign) BOOL pinchEligible;
@property (nonatomic, strong) UIButton *stripButton;   // phone only
@property (nonatomic, strong) UIButton *dismissButton; // panel catcher
@property (nonatomic, strong) UIView *settingsDim;
@property (nonatomic, strong) UIView *settingsCard;
@property (nonatomic, strong) UIScrollView *settingsBody;
@property (nonatomic, strong) UILabel *settingsTitle;
@property (nonatomic, strong) UILabel *settingsHelp;
@property (nonatomic, strong) UIButton *settingsDone;
@property (nonatomic, strong) UIButton *settingsReturnToMenu;
@property (nonatomic, strong) UIButton *settingsShareDiagnostics;
@property (nonatomic, assign) CGRect settingsSafeBounds;
@property (nonatomic, assign) CGSize settingsLineHeights;
@property (nonatomic, strong) NSMutableArray<UIButton *> *schemeButtons;
@property (nonatomic, assign) NSInteger mode; // 0 TAP, 1 PAD, 2 SWIPE
@property (nonatomic, assign) BOOL kbOn;
@property (nonatomic, assign) BOOL bagOpen;    // overlay mirror of game truth
@property (nonatomic, assign) BOOL statsOpen;  // overlay mirror of game truth
@property (nonatomic, assign) BOOL phoneUI;
// REVIVAL (iOS portrait): bounds last observed by the sync timer.
@property (nonatomic, assign) CGSize lastWindowSize;
@property (nonatomic, strong) NSArray<UIView *> *clusterViews;
@property (nonatomic, assign) UIWindow *hostWindow;
@property (nonatomic, retain) NSArray<UIView *> *ownedViews;
@property (nonatomic, retain) NSTimer *syncTimer;
@property (nonatomic, assign) CGRect keyboardScreenFrame;
@property (nonatomic, retain) NSTimer *padRepeatTimer;
@property (nonatomic, assign) NSInteger padOwnerKey;
@property (nonatomic, assign) uintptr_t padMovementToken;
- (instancetype)initWithWindow:(UIWindow *)window;
- (void)refreshMoreControl;
- (void)setYesNoPromptText:(NSString *)text;
- (void)answerYesNo:(UIButton *)sender;
- (void)yesNoDown:(UIButton *)sender;
- (void)setMorePromptText:(NSString *)text;
- (void)invalidateMoreGesture;
- (CGRect)visibleKeyboardRectForScreenFrame:(CGRect)screenFrame;
- (void)updateKeyboardFrame:(CGRect)screenFrame;
- (void)publishControlGeometry;
- (void)relayoutForWindowBounds;
- (void)layoutSettingsPanel;
- (void)returnToMainMenu;
- (void)shareDiagnostics;
- (void)cancelMovementInput;
- (void)attachToWindow:(UIWindow *)window;
- (void)detachFromWindow;
- (void)toggleBag;
- (void)toggleStats;
- (void)showCharacterInfo;
- (void)startAutoExplore;
- (void)handlePinch:(UIPinchGestureRecognizer *)recognizer;
- (BOOL)dungeonTapped; // folds any open panel; YES if one was open
- (void)aimDown:(RevivalMoreButton *)button;
- (void)aimUp:(RevivalMoreButton *)button;
- (void)aimCancel:(RevivalMoreButton *)button;
@end

// Keep the one-time Swipe migration. After that, only an actual saved
// movement choice may override Swipe. integerForKey: conflates nil and Tap.
static NSInteger RevivalReadMovementMode(NSUserDefaults *defaults)
{
    if ([defaults objectForKey:@"RevivalSwipeDefaultV1"] == nil)
    {
        [defaults setInteger:2 forKey:kModeKey];
        [defaults setBool:YES forKey:@"RevivalSwipeDefaultV1"];
        [defaults synchronize];
        return 2;
    }

    id stored = [defaults objectForKey:kModeKey];
    if (![stored isKindOfClass:[NSNumber class]]
        || CFGetTypeID((__bridge CFTypeRef)stored) == CFBooleanGetTypeID())
        return 2;
    for (NSInteger i = 0; i <= 2; ++i)
        if ([stored isEqualToNumber:@(i)])
            return i;
    return 2;
}

@implementation RevivalControls

- (void)layoutPanelTargets
{
    const auto panel = revival_panel::context().snapshot();
    const CGSize size = _hostWindow.bounds.size;
    const bool gameInProgress = revival_game_in_progress();
    if (!gameInProgress)
    {
        self.hasLastGoodSwipeFrame = NO;
        self.lastGoodSwipeFrame = CGRectZero;
        self.lastGoodSwipePanelRevision = 0;
    }
    int failed = 0;
    if (!(panel.width > 0 && panel.height > 0)) failed |= 1;
    if (!(size.width > 0 && size.height > 0)) failed |= 2;
    if (!gameInProgress) failed |= 512;
    if (!(panel.dungeon_right > 0 && panel.dungeon_right <= panel.width)) failed |= 4;
    if (!(panel.stats_left >= 0 && panel.stats_left < panel.width)) failed |= 8;
    if (!(panel.stats_bottom > 0 && panel.stats_bottom <= panel.height)) failed |= 16;
    if (panel.expanded != bool(_statsOpen)) failed |= 32;
    if (panel.bag != bool(_bagOpen)) failed |= 64;
    if (_bagOpen) failed |= 128;
    if (!(panel.width > 0 && panel.height > 0 && size.width > 0 && size.height > 0
          && std::abs(size.width * panel.height / (size.height * panel.width) - 1) <= 0.01))
        failed |= 256;
    CGRect dungeon = self.hasLastGoodSwipeFrame ? self.lastGoodSwipeFrame : CGRectZero;
    CGRect stats = CGRectZero;
    if (failed == 0)
    {
        const CGFloat sx = size.width / panel.width;
        const CGFloat sy = size.height / panel.height;
        // Keep Swipe at the window origin for direct SDL tap coordinates.
        // The portrait playfield spans the full width below the status strip;
        // otherwise the right half falls through to SDL and becomes a target
        // click instead of part of the SWIPE movement gesture.
        const CGFloat swipeWidth = revival_swipe::hit_width(size.height > size.width,
            size.width, panel.dungeon_right * sx);
        dungeon = CGRectMake(0, 0, swipeWidth, size.height);
        self.lastGoodSwipeFrame = dungeon;
        self.hasLastGoodSwipeFrame = YES;
        self.lastGoodSwipePanelRevision = panel.revision;
        const CGFloat left = panel.stats_left * sx;
        stats = CGRectMake(left, 0, size.width - left, panel.stats_bottom * sy);
    }
    // Keep build-15 behavior until this game session has one passing
    // publication. After that, keep_hit_frame retains the last good frame.
    const revival_swipe::hit_frame fallback{0, 0};
    const auto selected = revival_swipe::keep_hit_frame(failed == 0,
        {(double)dungeon.size.width, (double)dungeon.size.height},
        self.hasLastGoodSwipeFrame,
        {(double)self.lastGoodSwipeFrame.size.width,
         (double)self.lastGoodSwipeFrame.size.height}, fallback);
    dungeon = CGRectMake(0, 0, selected.width, selected.height);
    if (!self.hasLastGoodSwipeFrame && failed == 0 && size.width > 0 && size.height > 0)
    {
        // A passing first publication establishes this session's hit area.
        self.lastGoodSwipeFrame = dungeon;
        self.hasLastGoodSwipeFrame = YES;
    }
    const BOOL modeVisible = self.mode == 2 && !_bagOpen && _settingsCard.hidden;
#ifdef REVIVAL_STAGE1_TRACE
    static unsigned int tracedLayouts = 0;
    const BOOL traceChanged = !self.hasSwipeTraceState
        || self.lastSwipeGuardMask != failed
        || !CGRectEqualToRect(self.lastTracedSwipeFrame, dungeon)
        || self.lastTracedSwipeHidden != _swipe.hidden
        || self.lastTracedSwipeMode != self.mode;
    if (traceChanged && tracedLayouts < 100)
    {
        ++tracedLayouts;
        char line[360];
        snprintf(line, sizeof(line),
            "swipe frame guard=%s failed=0x%x panel=%dx%d right=%d stats=%d,%d expanded=%d/%d bag=%d/%d win=%.0fx%.0f frame=%.0f,%.0f,%.0f,%.0f hidden=%d mode=%ld visible=%d",
            failed ? "fail" : "pass", failed, panel.width, panel.height,
            panel.dungeon_right, panel.stats_left, panel.stats_bottom,
            panel.expanded ? 1 : 0, _statsOpen ? 1 : 0,
            panel.bag ? 1 : 0, _bagOpen ? 1 : 0,
            size.width, size.height, dungeon.origin.x, dungeon.origin.y,
            dungeon.size.width, dungeon.size.height, _swipe.hidden ? 1 : 0,
            (long)self.mode, modeVisible ? 1 : 0);
        REVIVAL_STAGE1_MARK(line);
        self.lastSwipeGuardMask = failed;
        self.lastTracedSwipeFrame = dungeon;
        self.lastTracedSwipeHidden = _swipe.hidden;
        self.lastTracedSwipeMode = self.mode;
        self.hasSwipeTraceState = YES;
    }
#endif
    if (!CGRectEqualToRect(_swipe.frame, dungeon)
        || _swipe.panelRevision != (failed == 0 ? panel.revision
                                                  : self.lastGoodSwipePanelRevision))
        [_swipe resetTrackingWithReason:_swipe.panelRevision != (failed == 0
            ? panel.revision : self.lastGoodSwipePanelRevision)
            ? @"revision" : @"frame-sync"];
    _swipe.frame = dungeon;
    _swipe.panelGuardPassed = failed == 0;
    _swipe.overlayEligible = !_bagOpen && _settingsCard.hidden;
    _swipe.controlMode = self.mode;
    // Keep gesture-start coherence with the last geometry that actually
    // passed the panel guard. A retained frame is hittable but cannot start
    // a gesture against a newer, unverified panel revision.
    _swipe.panelRevision = failed == 0 ? panel.revision
                                        : self.lastGoodSwipePanelRevision;
    _dismissButton.frame = dungeon;
    _stripButton.frame = stats;
}

- (void)refreshMoreControl
{
    [self layoutPanelTargets];
    const CGRect oldFrame = _moreButton.frame;
    const BOOL oldHidden = _moreButton.hidden;
    const auto current = revival_more::context().snapshot();
    const CGRect bounds = _hostWindow.bounds;
    const UIEdgeInsets safe = _hostWindow.safeAreaInsets;
    const BOOL ready = _hostWindow && _moreButton.window == _hostWindow
        && !_hostWindow.hidden && _hostWindow.alpha > 0
        && _hostWindow.windowScene != nil
        && _hostWindow.bounds.size.width > 0 && _hostWindow.bounds.size.height > 0
        && _hostWindow.windowScene.activationState == UISceneActivationStateForegroundActive
        && UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
    CGFloat clusterTop = CGRectGetMaxY(bounds) - safe.bottom;
    for (UIView *view in _clusterViews)
        if (!view.hidden && view.alpha > 0)
            clusterTop = MIN(clusterTop, CGRectGetMinY(view.frame));
    const CGFloat boxWidth = MAX(220, MIN(360, bounds.size.width - safe.left - safe.right - 24));
    const CGFloat boxHeight = 112;
    const CGFloat boxX = CGRectGetMinX(bounds) + safe.left
        + (bounds.size.width - safe.left - safe.right - boxWidth) / 2;
    CGFloat boxBottom = MIN(CGRectGetMaxY(bounds) - safe.bottom - 8, clusterTop - 10);
    CGFloat boxY = boxBottom - boxHeight;
    const BOOL fits = boxY >= CGRectGetMinY(bounds) + safe.top + 8;
    const BOOL visible = ready && fits && _settingsCard.hidden
        && (_yesNoPromptActive || revival_more::context().can_emit(current));
    _moreNeedsKeyboardDismiss = NO;
    [_kbButton setTitle:_moreNeedsKeyboardDismiss ? @"Hide KB" : @"KB" forState:UIControlStateNormal];
    _kbButton.titleLabel.adjustsFontSizeToFitWidth = YES;
    _kbButton.accessibilityLabel = _moreNeedsKeyboardDismiss
        ? @"Hide keyboard to continue" : @"Toggle keyboard";
    _kbButton.accessibilityHint = _moreNeedsKeyboardDismiss
        ? @"Then activate Continue to acknowledge the required message." : nil;
    if (!visible || _moreButton.shownToken != current)
        _moreButton.downToken = 0;
    _moreButton.shownToken = visible && !_yesNoPromptActive ? current : 0;
    _moreButton.hidden = !visible;
    _moreButton.enabled = visible;
    _morePromptLabel.hidden = !visible;
    _morePromptLabel.frame = CGRectMake(boxX + 12, boxY + 8, boxWidth - 24, 52);
    const CGRect next = CGRectMake(CGRectGetMidX(bounds)
        - (_yesNoPromptActive ? 124 : 90), boxY + 60,
        _yesNoPromptActive ? 116 : 180, 44);
    if (!CGRectEqualToRect(_moreButton.frame, next)) _moreButton.frame = next;
    [_moreButton setTitle:_yesNoPromptActive ? @"Yes" : @"Continue"
                 forState:UIControlStateNormal];
    _moreButton.accessibilityLabel = _yesNoPromptActive ? @"Yes" : @"Continue";
    _yesNoNoButton.frame = CGRectMake(CGRectGetMidX(bounds) + 8,
                                       boxY + 60, 116, 44);
    _yesNoNoButton.hidden = !visible || !_yesNoPromptActive;
    _yesNoNoButton.enabled = visible && _yesNoPromptActive;
    _yesNoNoButton.userInteractionEnabled = YES;
    _moreButton.userInteractionEnabled = YES;
    _morePromptLabel.userInteractionEnabled = NO;
    if (!CGRectEqualToRect(oldFrame, _moreButton.frame)
        || oldHidden != _moreButton.hidden)
        _moreButton.downToken = 0;
    if (visible)
    {
        [_hostWindow bringSubviewToFront:_morePromptLabel];
        [_hostWindow bringSubviewToFront:_moreButton];
        [_hostWindow bringSubviewToFront:_yesNoNoButton];
    }
    [self publishControlGeometry];
}

- (void)setYesNoPromptText:(NSString *)text
{
    ++_yesNoGeneration;
    _yesNoDownGeneration = 0;
    _yesNoPromptActive = YES;
    _morePromptLabel.text = text.length ? text : @"Answer yes or no";
    [self refreshMoreControl];
}

- (void)yesNoDown:(UIButton *)sender
{
    _yesNoDownGeneration = _yesNoPromptActive && sender.window == _hostWindow
        && !sender.hidden && sender.enabled ? _yesNoGeneration : 0;
}

- (void)answerYesNo:(UIButton *)sender
{
    if (!_yesNoPromptActive || sender.window != _hostWindow || sender.hidden
        || !sender.enabled || !_yesNoDownGeneration
        || _yesNoDownGeneration != _yesNoGeneration)
        return;
    _yesNoDownGeneration = 0;
    RevivalPushKey(sender == _yesNoNoButton ? SDLK_n : SDLK_y);
}

- (void)setMorePromptText:(NSString *)text
{
    _morePromptLabel.text = text.length ? text : @"Continue";
    [self refreshMoreControl];
}

- (void)invalidateMoreGesture
{
    _moreButton.downToken = 0;
    revival_more::context().interrupt();
    [self refreshMoreControl];
}

- (void)moreDown:(RevivalMoreButton *)button
{
    button.downToken = 0; // Interrupted/repeated downs cannot inherit an old token.
    const auto shown = button.shownToken;
    const CGRect frame = button.frame;
    const BOOL hidden = button.hidden;
    [self refreshMoreControl];
    if (hidden == button.hidden && CGRectEqualToRect(frame, button.frame)
        && !button.hidden && button.enabled && button.window == _hostWindow
        && shown == button.shownToken
        && revival_more::context().can_emit(button.shownToken))
        button.downToken = button.shownToken;
}

- (void)moreCancel:(RevivalMoreButton *)button
{
    button.downToken = 0;
}

- (void)moreUp:(RevivalMoreButton *)button
{
    [self refreshMoreControl];
    const auto down = button.downToken;
    button.downToken = 0; // At most one event per deliberate activation.
    const auto shown = button.shownToken;
    if (!down || down != shown || button.hidden || !button.enabled
        || !revival_more::context().can_emit(down))
        return;
    SDL_Event event{};
    event.type = SDL_USEREVENT;
    event.user.code = revival_more::event_code;
    event.user.data1 = nullptr;
    event.user.data2 = reinterpret_cast<void *>(down);
    if (SDL_PushEvent(&event) <= 0)
        fprintf(stderr, "REVIVAL Continue event rejected: %s\n", SDL_GetError());
}

- (void)aimDown:(RevivalMoreButton *)button
{
    if (button.downToken)
    {
        button.downToken = 0;
        button.aimDownFrame = CGRectZero;
        return;
    }
    const uintptr_t shown = button.shownToken;
    const CGRect frame = button.frame;
    [self publishControlGeometry];
    const BOOL foreground = _hostWindow && !_hostWindow.hidden && _hostWindow.alpha > 0
        && _hostWindow.windowScene
        && _hostWindow.windowScene.activationState == UISceneActivationStateForegroundActive
        && UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
    const BOOL moreOverlaps = !_moreButton.hidden && _moreButton.enabled
        && CGRectIntersectsRect(frame, _moreButton.frame);
    if (foreground && _settingsCard.hidden && !moreOverlaps
        && button.window == _hostWindow && !button.hidden && button.enabled
        && CGRectEqualToRect(frame, button.frame) && shown == button.shownToken
        && revival_aim::context().active()
        && revival_aim::context().can_emit(shown))
    {
        button.aimDownFrame = frame;
        button.downToken = shown;
    }
}

- (void)aimCancel:(RevivalMoreButton *)button
{
    button.downToken = 0;
    button.aimDownFrame = CGRectZero;
}

- (void)aimUp:(RevivalMoreButton *)button
{
    const uintptr_t down = button.downToken;
    const CGRect downFrame = button.aimDownFrame;
    button.downToken = 0;
    button.aimDownFrame = CGRectZero;
    [self publishControlGeometry];
    const BOOL foreground = _hostWindow && !_hostWindow.hidden && _hostWindow.alpha > 0
        && _hostWindow.windowScene
        && _hostWindow.windowScene.activationState == UISceneActivationStateForegroundActive
        && UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
    const BOOL moreOverlaps = !_moreButton.hidden && _moreButton.enabled
        && CGRectIntersectsRect(button.frame, _moreButton.frame);
    if (!down || down != button.shownToken || button.hidden || !button.enabled
        || button.window != _hostWindow || !foreground || !_settingsCard.hidden
        || moreOverlaps || !CGRectEqualToRect(downFrame, button.frame)
        || !revival_aim::context().active() || !revival_aim::context().can_emit(down))
        return;

    static const revival_aim::action actions[5] = {
        revival_aim::action::select, revival_aim::action::cancel,
        revival_aim::action::more, revival_aim::action::next,
        revival_aim::action::previous};
    if (button.tag < 0 || button.tag >= 5)
        return;
    const uintptr_t ticket = revival_aim::context().reserve(down, actions[button.tag]);
    if (!ticket)
        return;
    SDL_Event event{};
    event.type = SDL_USEREVENT;
    event.user.code = revival_aim::event_code;
    event.user.data1 = nullptr;
    event.user.data2 = reinterpret_cast<void *>(ticket);
    if (SDL_PushEvent(&event) <= 0)
    {
        revival_aim::context().reject(ticket);
        [self publishControlGeometry];
        fprintf(stderr, "REVIVAL targeting event rejected: %s\n", SDL_GetError());
    }
}


- (void)configureAimButton:(RevivalMoreButton *)button index:(int)i map:(BOOL)map
{
    static NSString *const aimLabels[5] = {@"Select", @"Cancel", @"More", @"Next", @"Prev"};
    static NSString *const aimAccessibility[5] = {
        @"Select target", @"Cancel targeting", @"More targeting actions",
        @"Next target", @"Previous target"};
    static NSString *const mapLabels[5] = {@"Select", @"Exit", @"More", @"Find", @"Look"};
    static NSString *const mapAccessibility[5] = {
        @"Select map destination", @"Exit map", @"More map actions",
        @"Find on map", @"Examine map square"};
    NSString *title = map ? mapLabels[i] : aimLabels[i];
    [button setTitle:title forState:UIControlStateNormal];
    button.accessibilityLabel = map ? mapAccessibility[i] : aimAccessibility[i];
    NSString *prefix = map ? @"revival.map." : @"revival.aim.";
    button.accessibilityIdentifier = [prefix stringByAppendingString:title.lowercaseString];
}

+ (UIButton *)clusterButton:(NSString *)title
{
    UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
    b.backgroundColor = [[UIColor blackColor] colorWithAlphaComponent:0.45];
    [b setTitle:title forState:UIControlStateNormal];
    [b setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    b.titleLabel.font = [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
    b.layer.cornerRadius = 8;
    b.layer.borderWidth = 1;
    b.layer.borderColor = [[UIColor whiteColor]
                           colorWithAlphaComponent:0.35].CGColor;
    return b;
}

- (instancetype)initWithWindow:(UIWindow *)window
{
    self = [super init];
    if (!self)
        return nil;

    CGRect bounds = window.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;

    _mode = RevivalReadMovementMode([NSUserDefaults standardUserDefaults]);

    _phoneUI = (MIN(W, H) <= 500.0);
    _lastWindowSize = bounds.size;
    _padOwnerKey = SDLK_UNKNOWN;

    // Bottom-right cluster, right to left: [⚙] [🎒] [KB] [Char] [Auto].
    // The MOVE: cycling button is gone — scheme lives in settings.
    _gearButton = [RevivalControls clusterButton:@"⚙"];
    _gearButton.frame = CGRectZero;
    _gearButton.accessibilityLabel = @"Movement and help";
    _gearButton.accessibilityHint = @"Choose Swipe, Tap or Pad and read playing tips.";
    _gearButton.titleLabel.font = [UIFont systemFontOfSize:17];
    _gearButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                 | UIViewAutoresizingFlexibleTopMargin;
    [_gearButton addTarget:self action:@selector(toggleSettings)
          forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_gearButton];

    _bagButton = [RevivalControls clusterButton:@"🎒"];
    _bagButton.frame = CGRectZero;
    _bagButton.titleLabel.font = [UIFont systemFontOfSize:17];
    _bagButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                | UIViewAutoresizingFlexibleTopMargin;
    [_bagButton addTarget:self action:@selector(toggleBag)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_bagButton];

    _kbButton = [RevivalControls clusterButton:@"KB"];
    _kbButton.frame = CGRectZero;
    _kbButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                               | UIViewAutoresizingFlexibleTopMargin;
    [_kbButton addTarget:self action:@selector(toggleKeyboard)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_kbButton];

    _characterButton = [RevivalControls clusterButton:@"Char"];
    _characterButton.frame = CGRectZero;
    _characterButton.accessibilityLabel = @"Character information and aptitudes";
    _characterButton.titleLabel.font = [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
    _characterButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                      | UIViewAutoresizingFlexibleTopMargin;
    [_characterButton addTarget:self action:@selector(showCharacterInfo)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_characterButton];

    _exploreButton = [RevivalControls clusterButton:@"Auto"];
    _exploreButton.frame = CGRectZero;
    _exploreButton.accessibilityLabel = @"Auto-explore";
    _exploreButton.titleLabel.font = [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
    _exploreButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                    | UIViewAutoresizingFlexibleTopMargin;
    [_exploreButton addTarget:self action:@selector(startAutoExplore)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_exploreButton];

    // Keyboard avoidance (Aydin, 23 Dec): the system keyboard lives
    // in its own window ABOVE this one and covers the bottom of the
    // screen -- exactly where the cluster sits. Once the keyboard was
    // up, the KB toggle (and the whole cluster) was physically
    // unreachable, so the keyboard could never be dismissed. Track
    // the keyboard frame, float the cluster above it, and treat the
    // notifications as the ground truth for _kbOn, whoever raised
    // the keyboard.
    // REVIVAL: this file is compiled without ARC; own the array explicitly.
    _clusterViews = [[NSArray alloc] initWithObjects:_gearButton,
                     _bagButton, _kbButton, _characterButton, _exploreButton, nil];
    _hostWindow = window;
    [[NSNotificationCenter defaultCenter]
        addObserver:self
           selector:@selector(keyboardWillShow:)
               name:UIKeyboardWillShowNotification
             object:nil];
    [[NSNotificationCenter defaultCenter]
        addObserver:self
           selector:@selector(keyboardWillHide:)
               name:UIKeyboardWillHideNotification
             object:nil];
    [[NSNotificationCenter defaultCenter]
        addObserver:self
           selector:@selector(keyboardWillChangeFrame:)
               name:UIKeyboardWillChangeFrameNotification
             object:nil];
    [[NSNotificationCenter defaultCenter]
        addObserver:self
           selector:@selector(applicationWillResignActive:)
               name:UIApplicationWillResignActiveNotification
             object:nil];

    // Panel catcher: while the bag or the full stat panel is up, the
    // first tap on the dungeon side folds them away (and is
    // swallowed). Sits below the pad, so pad steps in PAD mode keep
    // working with a panel open; hidden whenever no panel is open.
    // (In SWIPE mode the swipe layer above it handles taps itself —
    // see RevivalDungeonTap.)
    _dismissButton = [UIButton buttonWithType:UIButtonTypeCustom];
    _dismissButton.frame = CGRectZero;
    _dismissButton.backgroundColor = [UIColor clearColor];
    _dismissButton.hidden = YES;
    [_dismissButton addTarget:self action:@selector(dismissPressed)
        forControlEvents:UIControlEventTouchDown];
    [window addSubview:_dismissButton];

    // D-pad: 3x3 grid, bottom-left, gaps pass touches through.
    const CGFloat cell = 56, gap = 5, padSize = 3 * cell + 2 * gap;
    _pad = [[RevivalPassthroughView alloc]
        initWithFrame:CGRectMake(12, 0, padSize, padSize)];
    _pad.autoresizingMask = UIViewAutoresizingFlexibleRightMargin
                          | UIViewAutoresizingFlexibleTopMargin;
    // Grid order: NW N NE / W wait E / SW S SE, as numpad keys.
    static const SDL_Keycode kPadKeys[9] = {
        SDLK_KP_7, SDLK_KP_8, SDLK_KP_9,
        SDLK_KP_4, SDLK_KP_5, SDLK_KP_6,
        SDLK_KP_1, SDLK_KP_2, SDLK_KP_3,
    };
    static NSString *const kPadGlyphs[9] = {
        @"↖", @"↑", @"↗",
        @"←", @"·", @"→",
        @"↙", @"↓", @"↘",
    };
    for (int i = 0; i < 9; i++)
    {
        UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
        b.frame = CGRectMake((i % 3) * (cell + gap), (i / 3) * (cell + gap),
                             cell, cell);
        b.backgroundColor = [[UIColor blackColor]
                             colorWithAlphaComponent:0.35];
        [b setTitle:kPadGlyphs[i] forState:UIControlStateNormal];
        [b setTitleColor:[[UIColor whiteColor] colorWithAlphaComponent:0.9]
                forState:UIControlStateNormal];
        b.titleLabel.font = [UIFont systemFontOfSize:22];
        b.layer.cornerRadius = 10;
        b.layer.borderWidth = 1;
        b.layer.borderColor = [[UIColor whiteColor]
                               colorWithAlphaComponent:0.25].CGColor;
        b.tag = (NSInteger)kPadKeys[i];
        [b addTarget:self action:@selector(padDown:)
            forControlEvents:UIControlEventTouchDown];
        [b addTarget:self action:@selector(padUp:)
            forControlEvents:UIControlEventTouchUpInside
                             | UIControlEventTouchUpOutside
                             ];
        [b addTarget:self action:@selector(padCancelled:)
            forControlEvents:UIControlEventTouchCancel | UIControlEventTouchDragExit];
        [_pad addSubview:b];
    }
    [window addSubview:_pad];

    // Swipe layer over the dungeon side of the screen (the stats /
    // inventory sidebar on the right keeps receiving real touches).
    _swipe = [[RevivalSwipeView alloc]
        initWithFrame:CGRectZero];
    _swipe.backgroundColor = [UIColor clearColor];
    _swipe.autoresizingMask = UIViewAutoresizingFlexibleHeight;
    [window addSubview:_swipe];
    _pinchRecognizer = [[UIPinchGestureRecognizer alloc]
        initWithTarget:self action:@selector(handlePinch:)];
    _pinchRecognizer.cancelsTouchesInView = YES;
    [_swipe addGestureRecognizer:_pinchRecognizer];

    // The transparent phone stats button sits above Swipe. Its bounds
    // follow the SDL strip or expanded panel, including portrait.
    if (_phoneUI)
    {
        _stripButton = [UIButton buttonWithType:UIButtonTypeCustom];
        _stripButton.frame = CGRectZero;
        _stripButton.backgroundColor = [UIColor clearColor];
        [_stripButton addTarget:self action:@selector(toggleStats)
            forControlEvents:UIControlEventTouchUpInside];
        [window addSubview:_stripButton];
    }

    [self buildSettingsPanelInWindow:window];

    // The game is the source of truth for panel state (it folds the
    // bag itself when an item is used); mirror it back into the
    // overlay a few times a second.
    _moreButton = [RevivalMoreButton buttonWithType:UIButtonTypeSystem];
    [_moreButton setTitle:@"Continue" forState:UIControlStateNormal];
    [_moreButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    _moreButton.backgroundColor = [UIColor colorWithRed:0.12 green:0.26 blue:0.42 alpha:1];
    _moreButton.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _moreButton.titleLabel.adjustsFontForContentSizeCategory = YES;
    _moreButton.layer.cornerRadius = 10;
    _moreButton.isAccessibilityElement = YES;
    _moreButton.accessibilityLabel = @"Continue";
    _moreButton.accessibilityHint = @"Acknowledges the current required message.";
    _moreButton.accessibilityIdentifier = @"revival.forced-more.continue";
    _moreButton.hidden = YES;
    _moreButton.enabled = NO;
    [_moreButton addTarget:self action:@selector(moreDown:) forControlEvents:UIControlEventTouchDown];
    [_moreButton addTarget:self action:@selector(moreUp:) forControlEvents:UIControlEventTouchUpInside];
    [_moreButton addTarget:self action:@selector(moreCancel:)
        forControlEvents:UIControlEventTouchCancel | UIControlEventTouchUpOutside | UIControlEventTouchDragExit];
    [_moreButton addTarget:self action:@selector(answerYesNo:)
        forControlEvents:UIControlEventTouchUpInside];
    [_moreButton addTarget:self action:@selector(yesNoDown:)
        forControlEvents:UIControlEventTouchDown];
    _morePromptLabel = [[UILabel alloc] initWithFrame:CGRectZero];
    _morePromptLabel.backgroundColor = [UIColor colorWithRed:0.08 green:0.12 blue:0.18 alpha:0.96];
    _morePromptLabel.textColor = UIColor.whiteColor;
    _morePromptLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleSubheadline];
    _morePromptLabel.numberOfLines = 2;
    _morePromptLabel.textAlignment = NSTextAlignmentCenter;
    _morePromptLabel.layer.cornerRadius = 10;
    _morePromptLabel.clipsToBounds = YES;
    _morePromptLabel.hidden = YES;
    [window addSubview:_morePromptLabel];
    _yesNoNoButton = [UIButton buttonWithType:UIButtonTypeSystem];
    [_yesNoNoButton setTitle:@"No" forState:UIControlStateNormal];
    [_yesNoNoButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    _yesNoNoButton.backgroundColor = [UIColor colorWithRed:0.45 green:0.16 blue:0.16 alpha:1];
    _yesNoNoButton.layer.cornerRadius = 10;
    _yesNoNoButton.hidden = YES;
    [_yesNoNoButton addTarget:self action:@selector(answerYesNo:)
        forControlEvents:UIControlEventTouchUpInside];
    [_yesNoNoButton addTarget:self action:@selector(yesNoDown:)
        forControlEvents:UIControlEventTouchDown];
    [window addSubview:_yesNoNoButton];
    NSMutableArray<UIView *> *owned = [NSMutableArray arrayWithArray:_clusterViews];
    [owned addObjectsFromArray:@[_moreButton, _morePromptLabel, _dismissButton, _pad, _swipe,
                                _settingsDim, _settingsCard]];
    NSMutableArray<RevivalMoreButton *> *aim = [NSMutableArray arrayWithCapacity:5];
    for (int i = 0; i < 5; ++i)
    {
        RevivalMoreButton *button = [RevivalMoreButton buttonWithType:UIButtonTypeCustom];
        button.frame = CGRectZero;
        button.backgroundColor = i == 0 ? [UIColor colorWithRed:0.10 green:0.48 blue:0.25 alpha:1]
            : i == 1 ? [UIColor colorWithRed:0.62 green:0.12 blue:0.14 alpha:1]
            : i == 2 ? [UIColor colorWithRed:0.12 green:0.32 blue:0.62 alpha:1]
                     : [UIColor colorWithRed:0.42 green:0.20 blue:0.62 alpha:1];
        [self configureAimButton:button index:i map:NO];
        button.titleLabel.font = [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
        button.titleLabel.adjustsFontSizeToFitWidth = YES;
        button.layer.cornerRadius = 8;
        button.isAccessibilityElement = YES;
        button.hidden = YES;
        button.enabled = NO;
        button.tag = i;
        [button addTarget:self action:@selector(aimDown:) forControlEvents:UIControlEventTouchDown];
        [button addTarget:self action:@selector(aimUp:) forControlEvents:UIControlEventTouchUpInside];
        [button addTarget:self action:@selector(aimCancel:)
            forControlEvents:UIControlEventTouchCancel | UIControlEventTouchUpOutside
                           | UIControlEventTouchDragExit];
        [window addSubview:button];
        [aim addObject:button];
        [owned addObject:button];
    }
    self.aimButtons = aim;
    if (_stripButton)
        [owned addObject:_stripButton];
    self.ownedViews = owned; // Own autoreleased buttons across window replacement (MRC).
    [self attachToWindow:window];
    return self;
}

// ------------------------------------------------------- settings panel --

- (void)buildSettingsPanelInWindow:(UIWindow *)window
{
    CGRect bounds = window.bounds;
    _settingsDim = [[UIView alloc] initWithFrame:bounds];
    _settingsDim.backgroundColor = [[UIColor blackColor]
                                    colorWithAlphaComponent:0.55];
    _settingsDim.hidden = YES;
    [window addSubview:_settingsDim];
    UIButton *dimTap = [UIButton buttonWithType:UIButtonTypeCustom];
    dimTap.frame = bounds;
    [dimTap addTarget:self action:@selector(closeSettings)
        forControlEvents:UIControlEventTouchUpInside];
    [_settingsDim addSubview:dimTap];

    _settingsCard = [[UIView alloc] initWithFrame:CGRectZero];
    _settingsCard.backgroundColor = [UIColor colorWithWhite:0.10 alpha:0.99];
    _settingsCard.layer.cornerRadius = 14;
    _settingsCard.accessibilityViewIsModal = YES;
    _settingsCard.hidden = YES;
    [window addSubview:_settingsCard];

    _settingsBody = [[UIScrollView alloc] initWithFrame:CGRectZero];
    _settingsBody.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    _settingsBody.indicatorStyle = UIScrollViewIndicatorStyleWhite;
    [_settingsCard addSubview:_settingsBody];
    _settingsTitle = [[UILabel alloc] initWithFrame:CGRectZero];
    _settingsTitle.text = @"Movement and help";
    _settingsTitle.textColor = [UIColor whiteColor];
    _settingsTitle.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _settingsTitle.adjustsFontForContentSizeCategory = YES;
    _settingsTitle.numberOfLines = 0;
    _settingsTitle.accessibilityTraits |= UIAccessibilityTraitHeader;
    [_settingsBody addSubview:_settingsTitle];

    _schemeButtons = [[NSMutableArray alloc] init];
    static NSString *const names[] = {@"Tap", @"Pad", @"Swipe"};
    static NSString *const tips[] = {
        @"Tap a square to move or an adjacent enemy to attack.",
        @"Use the arrows to move. Hold to repeat. The centre waits one turn.",
        @"Swipe to step. A longer swipe can move several squares. Taps still work."};
    // Show the default first, retaining the original persisted identifiers.
    for (int i : {2, 0, 1})
    {
        UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
        b.tag = i;
        NSString *name = i == 2 ? @"Swipe (default)" : names[i];
        UILabel *caption = [[UILabel alloc] initWithFrame:CGRectZero];
        caption.tag = 100;
        caption.text = [NSString stringWithFormat:@"%@\n%@", name, tips[i]];
        caption.numberOfLines = 0;
        caption.font = [UIFont preferredFontForTextStyle:UIFontTextStyleSubheadline];
        caption.adjustsFontForContentSizeCategory = YES;
        caption.textColor = [UIColor whiteColor];
        caption.isAccessibilityElement = NO;
        caption.userInteractionEnabled = NO;
        [b addSubview:caption];
#if !__has_feature(objc_arc)
        [caption release];
#endif
        b.layer.cornerRadius = 10;
        b.accessibilityLabel = name;
        b.accessibilityHint = tips[i];
        [b addTarget:self action:@selector(schemeChosen:)
            forControlEvents:UIControlEventTouchUpInside];
        [_settingsBody addSubview:b];
        [_schemeButtons addObject:b];
    }

    _settingsHelp = [[UILabel alloc] initWithFrame:CGRectZero];
    _settingsHelp.text = @"Tap your character to pick up items or use stairs. On an empty floor tile, this waits one turn.\n\n"
                          @"Open the bag to browse tabs: Items (gear and supplies), Spells (cast), Memorise (learn), Abilities (powers), Monsters (nearby foes), and Skills (training).\n\n"
                          @"Commands has actions such as rest, drop, look, autofight and autofire. System Commands has status, messages and save options. Navigation opens the map and travel tools.\n\n"
                          @"Under System Commands, replay messages or choose Save and Exit. Select your character at startup to resume.";
    _settingsHelp.numberOfLines = 0;
    _settingsHelp.textColor = [UIColor colorWithWhite:0.9 alpha:1];
    _settingsHelp.font = [UIFont preferredFontForTextStyle:UIFontTextStyleSubheadline];
    _settingsHelp.adjustsFontForContentSizeCategory = YES;
    [_settingsBody addSubview:_settingsHelp];

    self.settingsReturnToMenu = [UIButton buttonWithType:UIButtonTypeCustom];
    _settingsReturnToMenu.backgroundColor = [UIColor colorWithWhite:0.25 alpha:1];
    [_settingsReturnToMenu setTitle:@"Return to main menu" forState:UIControlStateNormal];
    [_settingsReturnToMenu setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    _settingsReturnToMenu.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _settingsReturnToMenu.titleLabel.adjustsFontForContentSizeCategory = YES;
    _settingsReturnToMenu.titleLabel.adjustsFontSizeToFitWidth = YES;
    _settingsReturnToMenu.layer.cornerRadius = 10;
    _settingsReturnToMenu.accessibilityIdentifier = @"revival.settings.return-to-menu";
    [_settingsReturnToMenu addTarget:self action:@selector(returnToMainMenu)
        forControlEvents:UIControlEventTouchUpInside];
    [_settingsBody addSubview:_settingsReturnToMenu];

    self.settingsShareDiagnostics = [UIButton buttonWithType:UIButtonTypeCustom];
    _settingsShareDiagnostics.backgroundColor = [UIColor colorWithWhite:0.25 alpha:1];
    [_settingsShareDiagnostics setTitle:@"Share diagnostics" forState:UIControlStateNormal];
    [_settingsShareDiagnostics setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    _settingsShareDiagnostics.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _settingsShareDiagnostics.titleLabel.adjustsFontForContentSizeCategory = YES;
    _settingsShareDiagnostics.titleLabel.adjustsFontSizeToFitWidth = YES;
    _settingsShareDiagnostics.layer.cornerRadius = 10;
    _settingsShareDiagnostics.accessibilityIdentifier = @"revival.settings.share-diagnostics";
    [_settingsShareDiagnostics addTarget:self action:@selector(shareDiagnostics)
        forControlEvents:UIControlEventTouchUpInside];
    [_settingsBody addSubview:_settingsShareDiagnostics];

    self.settingsDone = [UIButton buttonWithType:UIButtonTypeCustom];
    _settingsDone.backgroundColor = [UIColor colorWithWhite:0.25 alpha:1];
    [_settingsDone setTitle:@"Done" forState:UIControlStateNormal];
    [_settingsDone setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    _settingsDone.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    _settingsDone.titleLabel.adjustsFontForContentSizeCategory = YES;
    _settingsDone.titleLabel.adjustsFontSizeToFitWidth = YES;
    _settingsDone.layer.cornerRadius = 10;
    [_settingsDone addTarget:self action:@selector(closeSettings)
           forControlEvents:UIControlEventTouchUpInside];
    [_settingsCard addSubview:_settingsDone];
    [self refreshSchemeHighlight];
    [self layoutSettingsPanel];
}

- (void)layoutSettingsPanel
{
    if (!_hostWindow || !_settingsCard)
        return;
    const CGRect safe = UIEdgeInsetsInsetRect(_hostWindow.bounds, _hostWindow.safeAreaInsets);
    if (CGRectGetWidth(safe) < 120 || CGRectGetHeight(safe) < 180)
        return;
    // Safe insets and text size may change without a rotation. Leave scroll
    // position and accessibility focus alone on ordinary timer ticks.
    const CGSize lines = CGSizeMake(_settingsTitle.font.lineHeight,
        _settingsHelp.font.lineHeight + _settingsReturnToMenu.titleLabel.font.lineHeight
        + _settingsShareDiagnostics.titleLabel.font.lineHeight);
    if (CGRectEqualToRect(safe, _settingsSafeBounds) && CGSizeEqualToSize(lines, _settingsLineHeights))
        return;
    _settingsSafeBounds = safe;
    _settingsLineHeights = lines;
    const CGFloat width = MIN(420, CGRectGetWidth(safe) - 16);
    const CGFloat inner = width - 24;
    const CGFloat doneH = MAX(48, MIN(84, ceil(_settingsDone.titleLabel.font.lineHeight) + 16));
    const CGFloat maxHeight = CGRectGetHeight(safe) - 16;
    const CGSize limit = CGSizeMake(inner, CGFLOAT_MAX);
    CGFloat y = 4;
    CGFloat h = ceil([_settingsTitle sizeThatFits:limit].height);
    _settingsTitle.frame = CGRectMake(12, y, inner, h);
    y += h + 12;
    for (UIButton *button in _schemeButtons)
    {
        // Measure wrapped text at its actual width, excluding the insets.
        UILabel *caption = (UILabel *)[button viewWithTag:100];
        h = MAX(48, ceil([caption sizeThatFits:CGSizeMake(inner - 24, CGFLOAT_MAX)].height) + 16);
        button.frame = CGRectMake(12, y, inner, h);
        caption.frame = CGRectMake(12, 8, inner - 24, h - 16);
        y += h + 8;
    }
    h = ceil([_settingsHelp sizeThatFits:limit].height);
    _settingsHelp.frame = CGRectMake(12, y + 4, inner, h);
    y += h + 12;
    h = MAX(48, ceil(_settingsReturnToMenu.titleLabel.font.lineHeight) + 16);
    _settingsReturnToMenu.frame = CGRectMake(12, y, inner, h);
    y += h + 8;
    h = MAX(48, ceil(_settingsShareDiagnostics.titleLabel.font.lineHeight) + 16);
    _settingsShareDiagnostics.frame = CGRectMake(12, y, inner, h);
    const CGFloat content = y + h + 12;
    const CGFloat height = MIN(maxHeight, content + doneH + 32);
    _settingsCard.frame = CGRectMake(CGRectGetMidX(safe) - width / 2,
                                     CGRectGetMidY(safe) - height / 2, width, height);
    _settingsBody.frame = CGRectMake(0, 12, width, height - doneH - 32);
    _settingsBody.contentSize = CGSizeMake(width, content);
    _settingsDone.frame = CGRectMake(12, height - doneH - 12, inner, doneH);
}

- (void)refreshSchemeHighlight
{
    for (UIButton *b in _schemeButtons)
    {
        const BOOL active = b.tag == _mode;
        b.selected = active;
        b.accessibilityTraits = UIAccessibilityTraitButton | (active ? UIAccessibilityTraitSelected : 0);
        b.backgroundColor = active ? [UIColor colorWithRed:0.11 green:0.32 blue:0.26 alpha:1]
                                   : [UIColor colorWithWhite:0.17 alpha:1];
        b.layer.borderWidth = active ? 2 : 1;
        b.layer.borderColor = [UIColor colorWithWhite:1 alpha:active ? 0.95 : 0.3].CGColor;
        if (active)
            _gearButton.accessibilityValue = b.accessibilityLabel;
    }
}

- (void)toggleSettings
{
    [self invalidateMoreGesture];
    [self cancelMovementInput];
    BOOL show = _settingsCard.hidden;
    if (show)
    {
        if (_kbOn)
            [self toggleKeyboard];
        [self layoutSettingsPanel];
        _settingsBody.contentOffset = CGPointZero;
    }
    _settingsDim.hidden = !show;
    _settingsCard.hidden = !show;
    [self syncMovementVisibility];
    if (show)
        [self refreshSchemeHighlight];
    RevivalLogControls(show ? @"settings open" : @"settings closed");
}

- (void)closeSettings
{
    [self invalidateMoreGesture];
    [self cancelMovementInput];
    _settingsDim.hidden = YES;
    _settingsCard.hidden = YES;
    [self syncMovementVisibility];
}

- (void)returnToMainMenu
{
    [self closeSettings];
    RevivalReturnToMainMenuCommand();
}

- (void)shareDiagnostics
{
    if (![NSThread isMainThread])
    {
        dispatch_async(dispatch_get_main_queue(), ^{ [self shareDiagnostics]; });
        return;
    }
    NSURL *documents = [[[NSFileManager defaultManager]
        URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask] firstObject];
    NSArray<NSURL *> *entries = [[NSFileManager defaultManager]
        contentsOfDirectoryAtURL:documents includingPropertiesForKeys:@[
            NSURLIsRegularFileKey] options:NSDirectoryEnumerationSkipsHiddenFiles error:nil];
    NSMutableArray<NSURL *> *logs = [NSMutableArray array];
    for (NSURL *url in entries)
    {
        NSString *name = url.lastPathComponent.lowercaseString;
        NSNumber *regular = nil;
        [url getResourceValue:&regular forKey:NSURLIsRegularFileKey error:nil];
        if (regular.boolValue && ([name hasSuffix:@".log"]
            || [name containsString:@"trace"]))
            [logs addObject:url];
    }
    if (logs.count == 0)
        return;

    UIActivityViewController *share = [[UIActivityViewController alloc]
        initWithActivityItems:logs applicationActivities:nil];
    UIPopoverPresentationController *popover = share.popoverPresentationController;
    if (popover)
    {
        popover.sourceView = _settingsShareDiagnostics;
        popover.sourceRect = _settingsShareDiagnostics.bounds;
        popover.permittedArrowDirections = UIPopoverArrowDirectionAny;
    }
    UIViewController *presenter = _hostWindow.rootViewController;
    while (presenter.presentedViewController && !presenter.presentedViewController.isBeingDismissed)
        presenter = presenter.presentedViewController;
    [presenter presentViewController:share animated:YES completion:nil];
#if !__has_feature(objc_arc)
    [share release];
#endif
}

- (void)schemeChosen:(UIButton *)sender
{
    [self setMode:sender.tag];
    [self closeSettings];
}

- (void)setMode:(NSInteger)mode
{
    [self cancelMovementInput];
    if (mode < 0 || mode > 2)
        mode = 2;
    _mode = mode;
    [[NSUserDefaults standardUserDefaults] setInteger:_mode forKey:kModeKey];
    [self applyMode];
    [self refreshSchemeHighlight];
}

// ------------------------------------------------------------ panels --

- (void)pushPanelState
{
    revival_panels_set(_bagOpen, _statsOpen);
    RevivalWakeGame();
}

- (void)syncPanelUI
{
    [_bagButton setTitle:_bagOpen ? @"Close" : @"🎒" forState:UIControlStateNormal];
    _bagButton.titleLabel.font = _bagOpen
        ? [UIFont systemFontOfSize:13 weight:UIFontWeightSemibold]
        : [UIFont systemFontOfSize:17];
    _bagButton.titleLabel.adjustsFontSizeToFitWidth = _bagOpen;
    _bagButton.accessibilityLabel = _bagOpen ? @"Close bag" : @"Open bag";
    _bagButton.accessibilityHint = _bagOpen
        ? @"Closes the bag. Hide the keyboard or rotate the device if space is tight."
        : @"Opens the bag.";
    _bagButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:_bagOpen ? 0.95 : 0.35].CGColor;
    _bagButton.backgroundColor = [[UIColor blackColor]
        colorWithAlphaComponent:_bagOpen ? 0.70 : 0.45];
    // REVIVAL: let inventory cells receive UIKit touches while the bag is
    // open. tilesdl handles dungeon-side dismissal using rendered geometry.
    _dismissButton.hidden = (revival_aim::context().active()
        || revival_aim::context().presented()) || _bagOpen || !_statsOpen;
    [self syncMovementVisibility];
    CGRect bounds = _hostWindow.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;
    if (_stripButton)
    {
        _stripButton.hidden = revival_aim::context().active()
            || revival_aim::context().presented() || _bagOpen;
    }
    [self applyOverlayZOrder];
    RevivalLogControls([NSString stringWithFormat:
        @"panel hit geometry bag=%d window=%.0fx%.0f swipe=%@ dismiss=%@ strip=%@",
        _bagOpen ? 1 : 0, W, H, NSStringFromCGRect(_swipe.frame),
        NSStringFromCGRect(_dismissButton.frame),
        _stripButton ? NSStringFromCGRect(_stripButton.frame) : @"none"]);
}

- (void)relayoutForWindowBounds
{
    revival_aim::context().interrupt();
    for (RevivalMoreButton *button in _aimButtons)
    {
        button.downToken = 0;
        button.shownToken = 0;
    }
    [self invalidateMoreGesture];
    [self cancelMovementInput];
    CGRect bounds = _hostWindow.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;
    _phoneUI = (MIN(W, H) <= 500.0);
    _lastWindowSize = bounds.size;

    [self syncPanelUI];

    _settingsDim.frame = bounds;
    for (UIView *subview in _settingsDim.subviews)
        subview.frame = bounds;
    [self layoutSettingsPanel];

    [self refreshMoreControl];

    RevivalLogControls([NSString stringWithFormat:
        @"relayout window %.0fx%.0f phone_ui=%s",
        W, H, _phoneUI ? "yes" : "no"]);
}

- (void)syncFromGame
{
    [self refreshMoreControl];
    CGSize size = _hostWindow.bounds.size;
    if (!CGSizeEqualToSize(size, _lastWindowSize))
        [self relayoutForWindowBounds];
    else if (!_settingsCard.hidden)
        [self layoutSettingsPanel];
    BOOL bag = revival_panels_bag_open();
    BOOL stats = revival_panels_stats_open();
    if (bag != _bagOpen || stats != _statsOpen)
    {
        _moreButton.downToken = 0;
        [self cancelMovementInput];
        _bagOpen = bag;
        _statsOpen = stats;
        [self syncPanelUI];
        RevivalLogControls([NSString stringWithFormat:
            @"panels synced from game: bag=%s stats=%s",
            bag ? "open" : "shut", stats ? "full" : "strip"]);
    }
}

- (void)toggleBag
{
    _moreButton.downToken = 0;
    [self cancelMovementInput];
    _bagOpen = !_bagOpen;
    [self pushPanelState];
    [self syncPanelUI];
    RevivalLogControls(_bagOpen ? @"bag pulled up" : @"bag folded away");
}

- (void)toggleStats
{
    _moreButton.downToken = 0;
    [self cancelMovementInput];
    _statsOpen = !_statsOpen;
    [self pushPanelState];
    [self syncPanelUI];
    RevivalLogControls(_statsOpen ? @"stats expanded" : @"stats strip");
}

- (BOOL)dungeonTapped
{
    // A quick tap on the dungeon side means the player is playing,
    // not typing. Text input outlives the prompt that raised it (the
    // game never stops it on iOS), which left the keyboard stuck
    // over the dungeon with no way down (Aydin, 23 Dec). Dismiss it
    // here; the tap itself is NOT swallowed for this -- it still
    // reaches the dungeon below whenever no panel was folded.
    if (SDL_IsTextInputActive())
    {
        SDL_StopTextInput();
        _kbOn = NO;
        _kbButton.layer.borderColor = [[UIColor whiteColor]
            colorWithAlphaComponent:0.35].CGColor;
        RevivalLogControls(@"keyboard dismissed by dungeon tap");
    }
    if (!_bagOpen && !_statsOpen)
        return NO;
    _moreButton.downToken = 0;
    [self cancelMovementInput];
    _bagOpen = NO;
    _statsOpen = NO;
    [self pushPanelState];
    [self syncPanelUI];
    RevivalLogControls(@"panels folded by dungeon tap");
    return YES;
}

- (void)dismissPressed
{
    [self dungeonTapped];
}

- (void)syncMovementVisibility
{
    [self refreshMoreControl];
}

- (void)applyMode
{
    static NSString *const kNames[3] = { @"TAP", @"PAD", @"SWIPE" };
    [self syncMovementVisibility];
    RevivalLogControls([NSString stringWithFormat:@"mode=%@", kNames[_mode]]);
}

- (void)applyOverlayZOrder
{
    // Explicit order: movement and catcher, action cluster, stat catcher,
    // settings dim and card. The card remains above the dim and all controls.
    [_hostWindow bringSubviewToFront:_dismissButton];
    [_hostWindow bringSubviewToFront:_pad];
    [_hostWindow bringSubviewToFront:_swipe];
    if (_stripButton)
        [_hostWindow bringSubviewToFront:_stripButton];
    for (UIView *view in _clusterViews)
        [_hostWindow bringSubviewToFront:view];
    [_hostWindow bringSubviewToFront:_settingsDim];
    [_hostWindow bringSubviewToFront:_settingsCard];
    [self refreshMoreControl];
}

- (void)cancelMovementInput
{
    revival_movement::context().interrupt(true);
    [self stopMovementInput];
}

// Finger release stops future repeats without invalidating its queued deliberate step.
- (void)stopMovementInput
{
    revival_movement::context().stop_repeats();
    [_swipe resetTracking];
    [_padRepeatTimer invalidate];
    self.padRepeatTimer = nil;
    _padOwnerKey = SDLK_UNKNOWN;
}

- (void)applicationWillResignActive:(NSNotification *)note
{
    revival_aim::context().interrupt();
    for (RevivalMoreButton *button in _aimButtons)
    {
        button.downToken = 0;
        button.shownToken = 0;
    }
    [self invalidateMoreGesture];
    [self cancelMovementInput];
}

- (void)detachFromWindow
{
    UIWindow *host = _hostWindow;
    revival_aim::context().interrupt();
    for (RevivalMoreButton *button in _aimButtons)
    {
        button.downToken = 0;
        button.shownToken = 0;
        button.hidden = YES;
        button.enabled = NO;
    }
    [self invalidateMoreGesture];
    _moreButton.hidden = YES;
    _moreButton.enabled = NO;
    _moreButton.shownToken = 0;
    [self cancelMovementInput];
    [_syncTimer invalidate]; // Break NSTimer's retain of its target before retirement.
    self.syncTimer = nil;
    for (UIView *view in _ownedViews)
        [view removeFromSuperview];
    _hostWindow = nil;
    if (revival_publish_control_geometry(0, 0, 0, 0))
        RevivalWakePanelGeometry(host);
}

- (void)attachToWindow:(UIWindow *)window
{
    if (_hostWindow != window)
    {
        [self detachFromWindow];
    }
    _hostWindow = window;
    for (UIView *view in _ownedViews)
        if (view.superview != window)
            [window addSubview:view];
    // Preserve panel/settings/mode state across host replacement. The game owns
    // panel truth; do not fold panels, stop text input, or run init again.
    _bagOpen = revival_panels_bag_open();
    _statsOpen = revival_panels_stats_open();
    [self relayoutForWindowBounds];
    [self applyMode];
    [self applyOverlayZOrder];
    if (!_syncTimer)
        self.syncTimer = [NSTimer scheduledTimerWithTimeInterval:0.4
            target:self selector:@selector(syncFromGame) userInfo:nil repeats:YES];
}

- (void)dealloc
{
    [self detachFromWindow];
    [[NSNotificationCenter defaultCenter] removeObserver:self];
#if !__has_feature(objc_arc)
    [_settingsDone release];
    [_settingsReturnToMenu release];
    [_settingsShareDiagnostics release];
    [_settingsHelp release];
    [_settingsTitle release];
    [_settingsBody release];
    [_settingsCard release];
    [_settingsDim release];
    [_pinchRecognizer release];
    [_schemeButtons release];
    [_aimButtons release];
    [_ownedViews release];
    [super dealloc];
#endif
}

- (void)showCharacterInfo
{
    // cmd-keys.h maps '@' to CMD_DISPLAY_CHARACTER_STATUS. '%' is the
    // resistance screen (CMD_RESISTS_SCREEN), so do not send Shift+5.
    RevivalPushKey(SDLK_2, KMOD_SHIFT);
}

- (void)startAutoExplore
{
    // cmd-keys.h maps 'o' to CMD_EXPLORE.
    RevivalPushKey(SDLK_o);
}

- (void)handlePinch:(UIPinchGestureRecognizer *)recognizer
{
    if (recognizer.state == UIGestureRecognizerStateBegan)
    {
        _pinchLastScale = recognizer.scale;
        _pinchRemainder = 0;
        const auto state = revival_movement::context().snapshot();
        _pinchEligible = self.mode == 2 && !_bagOpen && _settingsCard.hidden
            && !_swipe.hidden && (state & 1);
        [_swipe resetTrackingWithReason:@"pinch"];
        return;
    }
    if (recognizer.state == UIGestureRecognizerStateChanged)
    {
        const double delta = recognizer.scale - _pinchLastScale;
        _pinchLastScale = recognizer.scale;
        if (!_pinchEligible || !(revival_movement::context().snapshot() & 1))
            return;
        revival_pinch_zoom::accumulator steps;
        steps.remainder = _pinchRemainder;
        const int count = steps.add(delta);
        _pinchRemainder = steps.remainder;
        for (int i = 0; i < count; ++i)
            RevivalPushKey(SDLK_EQUALS, KMOD_CTRL);
        for (int i = 0; i > count; --i)
            RevivalPushKey(SDLK_MINUS, KMOD_CTRL);
        return;
    }
    if (recognizer.state == UIGestureRecognizerStateEnded
        || recognizer.state == UIGestureRecognizerStateCancelled
        || recognizer.state == UIGestureRecognizerStateFailed)
    {
        _pinchEligible = NO;
        _pinchRemainder = 0;
        _pinchLastScale = 1;
    }
}

- (void)publishControlGeometry
{
    CGRect bounds = _hostWindow.bounds;
    if (!_hostWindow || bounds.size.width <= 0 || bounds.size.height <= 0
        || !_clusterViews.count)
    {
        for (RevivalMoreButton *button in _aimButtons)
        {
            button.downToken = 0;
            button.shownToken = 0;
            button.hidden = YES;
            button.enabled = NO;
        }
        if (revival_publish_control_geometry(0, 0, 0, 0))
            RevivalWakePanelGeometry(_hostWindow);
        return;
    }
    const UIEdgeInsets safe = _hostWindow.safeAreaInsets;
    const CGRect keyboard = [self visibleKeyboardRectForScreenFrame:_keyboardScreenFrame];
    revival_controls::layout_input input{};
    input.bounds = {bounds.origin.x, bounds.origin.y,
        bounds.size.width, bounds.size.height};
    input.safe = {safe.top, safe.left, safe.bottom, safe.right};
    input.keyboard = {keyboard.origin.x, keyboard.origin.y,
        keyboard.size.width, keyboard.size.height};
    input.more = {_moreButton.frame.origin.x, _moreButton.frame.origin.y,
        _moreButton.frame.size.width, _moreButton.frame.size.height};
    input.more_visible = !_moreButton.hidden && _moreButton.enabled;
    const bool aimActive = revival_aim::context().active();
    const bool aimPresented = revival_aim::context().presented();
    const bool aimSuppress = aimActive || aimPresented;
    bool padRequested = false, swipeRequested = false;
    RevivalMovementOverlayVisibility((int)_mode, _bagOpen || aimSuppress,
        !_settingsCard.hidden, padRequested, swipeRequested);
    _swipe.hidden = !swipeRequested;
    input.pad_requested = padRequested;
    const revival_controls::layout_result result = revival_controls::layout(input);
    bool allClusterSlotsFit = true;
    for (int i = 0; i < 5; ++i)
        allClusterSlotsFit = allClusterSlotsFit && result.cluster_visible[i];
    const uintptr_t aimShown = revival_aim::context().snapshot();
    const BOOL aimForeground = _hostWindow && !_hostWindow.hidden && _hostWindow.alpha > 0
        && _hostWindow.windowScene
        && _hostWindow.windowScene.activationState == UISceneActivationStateForegroundActive
        && UIApplication.sharedApplication.applicationState == UIApplicationStateActive
        && _settingsCard.hidden;
    // Pending buttons still intercept touches. The ticket check prevents
    // a second action, and no tap can pass through to the map.
    const bool aimVisible = aimActive && allClusterSlotsFit && aimForeground
        && _moreButton.hidden && revival_aim::context().has_room();
    const bool showAimMore = aimVisible && !_kbOn;
    const bool keepKeyboard = _kbOn || !allClusterSlotsFit || (aimActive && !aimVisible);
    const int aimSlots[5] = {0, 1, 2, 3, 4};
    _dismissButton.hidden = aimSuppress || _bagOpen || !_statsOpen;
    if (_stripButton)
        _stripButton.hidden = aimSuppress || _bagOpen;
    for (int i = 0; i < 5; ++i)
    {
        UIView *view = _clusterViews[i];
        if (result.cluster_visible[i])
        {
            const auto &frame = result.cluster[i];
            const CGRect next = CGRectMake(frame.x, frame.y, frame.width, frame.height);
            if (!CGRectEqualToRect(view.frame, next))
                view.frame = next;
        }
        view.hidden = !result.cluster_visible[i]
            || (aimSuppress && (i != 2 || !keepKeyboard || showAimMore));
    }
    for (int i = 0; i < 5; ++i)
    {
        RevivalMoreButton *button = _aimButtons[i];
        const CGRect frame = _clusterViews[aimSlots[i]].frame;
        const bool visible = aimVisible && (i != 2 || showAimMore);
        if (!visible || button.shownToken != aimShown
            || !CGRectEqualToRect(button.frame, frame))
            button.downToken = 0;
        if (visible && button.shownToken != aimShown)
            [self configureAimButton:button index:i map:revival_aim::context().for_map()];
        button.shownToken = visible ? aimShown : 0;
        button.hidden = !visible;
        button.enabled = visible;
        if (!CGRectEqualToRect(button.frame, frame))
            button.frame = frame;
        if (visible && button.window == _hostWindow)
            [_hostWindow bringSubviewToFront:button];
    }
    const auto &padFrame = result.pad;
    const CGRect nextPad = CGRectMake(padFrame.x, padFrame.y,
                                      padFrame.width, padFrame.height);
    const BOOL padChanged = (result.pad_visible
        && !CGRectEqualToRect(_pad.frame, nextPad))
        || _pad.hidden == result.pad_visible;
    if (padChanged && _padOwnerKey != SDLK_UNKNOWN)
        [self cancelMovementInput];
    if (result.pad_visible && !CGRectEqualToRect(_pad.frame, nextPad))
        _pad.frame = nextPad;
    _pad.hidden = !result.pad_visible;

    const double safeBottom = (CGRectGetMaxY(bounds) - safe.bottom
        - CGRectGetMinY(bounds)) / bounds.size.height;
    const double safeTop = safe.top / bounds.size.height;
    // A zero UIKit side inset still leaves the tab column flush with the
    // rounded display edge. Keep category controls one touch-safe margin in.
    const double edgePadding = std::min(12.0, bounds.size.width * 0.04);
    const double clusterTop = (result.obstruction_top - CGRectGetMinY(bounds))
        / bounds.size.height;
    const bool keyboardVisible = !CGRectIsEmpty(keyboard);
    if (revival_publish_control_geometry(bounds.size.width / bounds.size.height,
            safeTop, safeBottom, clusterTop,
            (safe.left + edgePadding) / bounds.size.width,
            (safe.right + edgePadding) / bounds.size.width,
            keyboardVisible ? (keyboard.origin.x - bounds.origin.x) / bounds.size.width : 0,
            keyboardVisible ? (keyboard.origin.y - bounds.origin.y) / bounds.size.height : 0,
            keyboardVisible ? keyboard.size.width / bounds.size.width : 0,
            keyboardVisible ? keyboard.size.height / bounds.size.height : 0,
            keyboardVisible))
        RevivalWakePanelGeometry(_hostWindow);
}

- (CGRect)visibleKeyboardRectForScreenFrame:(CGRect)screenFrame
{
    if (!_hostWindow || CGRectIsEmpty(screenFrame))
        return CGRectZero;
    const CGRect bounds = _hostWindow.bounds;
    const UIEdgeInsets safe = _hostWindow.safeAreaInsets;
    const CGRect inWindow = [_hostWindow convertRect:screenFrame fromWindow:nil];
    const revival_more::rectangle keyboard{inWindow.origin.x,inWindow.origin.y,
        inWindow.size.width,inWindow.size.height};
    const revival_more::rectangle safeArea{CGRectGetMinX(bounds)+safe.left,
        CGRectGetMinY(bounds)+safe.top,
        bounds.size.width-safe.left-safe.right,
        bounds.size.height-safe.top-safe.bottom};
    revival_more::rectangle visible{};
    if (!revival_more::clip_keyboard_to_safe_area(keyboard,safeArea,visible))
        return CGRectZero;
    return CGRectMake(visible.x,visible.y,visible.width,visible.height);
}

- (void)updateKeyboardFrame:(CGRect)screenFrame
{
    const CGRect oldVisible = [self visibleKeyboardRectForScreenFrame:_keyboardScreenFrame];
    const CGRect newVisible = [self visibleKeyboardRectForScreenFrame:screenFrame];
    const BOOL changed = !CGRectEqualToRect(oldVisible,newVisible);
    _keyboardScreenFrame = CGRectIsEmpty(newVisible) ? CGRectZero : screenFrame;
    _kbOn = !CGRectIsEmpty(newVisible);
    if (changed)
    {
        [self cancelMovementInput];
        [self invalidateMoreGesture];
    }
    _kbButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:_kbOn ? 0.9 : 0.35].CGColor;
    [self refreshMoreControl];
}

- (void)keyboardWillShow:(NSNotification *)note
{
    CGRect kb = [note.userInfo[UIKeyboardFrameEndUserInfoKey]
                    CGRectValue];
    [self updateKeyboardFrame:kb];
}

- (void)keyboardWillChangeFrame:(NSNotification *)note
{
    CGRect kb = [note.userInfo[UIKeyboardFrameEndUserInfoKey]
                    CGRectValue];
    [self updateKeyboardFrame:kb];
}

- (void)keyboardWillHide:(NSNotification *)note
{
    [self updateKeyboardFrame:CGRectZero];
}

- (void)toggleKeyboard
{
    [self invalidateMoreGesture];
    [self cancelMovementInput];
    // _kbOn is synced with the real keyboard by the WillShow /
    // WillHide observers, so this decision is right even when the
    // keyboard was raised by someone else. The optimistic flip
    // below keeps the toggle live if a notification is ever missed;
    // the notification then re-syncs to the same state.
    if (_kbOn || _moreNeedsKeyboardDismiss)
        SDL_StopTextInput();
    else
        SDL_StartTextInput();
    _kbOn = _moreNeedsKeyboardDismiss ? NO : !_kbOn;
    _kbButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:_kbOn ? 0.9 : 0.35].CGColor;
    RevivalLogControls(_kbOn ? @"keyboard shown" : @"keyboard hidden");
}

- (void)padRepeatTimerFired:(NSTimer *)timer
{
    if (timer != _padRepeatTimer || _padOwnerKey == SDLK_UNKNOWN)
        return;
    bool padVisible = false, swipeVisible = false;
    RevivalMovementOverlayVisibility((int)_mode, _bagOpen,
        !_settingsCard.hidden, padVisible, swipeVisible);
    if (!padVisible || UIApplication.sharedApplication.applicationState
                           != UIApplicationStateActive)
    {
        [self cancelMovementInput];
        return;
    }
    if (!revival_movement::context().same(_padMovementToken))
    {
        [self stopMovementInput];
        return;
    }
    SDL_Keycode key = (SDL_Keycode)_padOwnerKey;
    // A normal turn may temporarily be unready. Keep the owner and timer.
    RevivalPushMovement(key, _padMovementToken, revival_movement::context().repeat_tag());
    // The first timer is one-shot at 380ms. Replace it with the repeating
    // 130ms timer only after identity and owner have been confirmed.
    if (!timer.userInfo)
    {
        NSTimer *repeat = [NSTimer scheduledTimerWithTimeInterval:0.13
            target:self selector:@selector(padRepeatTimerFired:)
            userInfo:@YES repeats:YES];
        self.padRepeatTimer = repeat;
    }
}

- (void)padDown:(UIButton *)sender
{
    [self stopMovementInput];
    SDL_Keycode key = (SDL_Keycode)sender.tag;
    bool padVisible = false, swipeVisible = false;
    RevivalMovementOverlayVisibility((int)_mode, _bagOpen,
        !_settingsCard.hidden, padVisible, swipeVisible);
    if (!padVisible)
        return;
    const auto snapshot = revival_movement::context().snapshot();
    if (!(snapshot & 1)
        || UIApplication.sharedApplication.applicationState != UIApplicationStateActive)
        return;
    _padMovementToken = snapshot;
    _padOwnerKey = (NSInteger)key;
    RevivalPushMovement(key, _padMovementToken);
    NSTimer *first = [NSTimer scheduledTimerWithTimeInterval:0.38
        target:self selector:@selector(padRepeatTimerFired:)
        userInfo:nil repeats:NO];
    self.padRepeatTimer = first;
}

- (void)padCancelled:(UIButton *)sender
{
    if (_padOwnerKey == sender.tag)
        [self cancelMovementInput];
}

- (void)padUp:(UIButton *)sender
{
    if (_padOwnerKey == sender.tag)
        [self stopMovementInput];
}

@end

static RevivalControls *gControls = nil;

void RevivalSetInteractionPrompt(const char *text)
{
    NSString *value = text ? [NSString stringWithUTF8String:text] : @"";
    dispatch_async(dispatch_get_main_queue(), ^{
        [gControls setMorePromptText:value ?: @"Continue"];
    });
}

// Genuine game text prompts own the system keyboard for their lifetime.
// This path is independent of the KB troubleshooting button and keeps that
// button's explicit toggle semantics intact.
void RevivalSetPromptTextInput(bool active)
{
    if (SDL_IsTextInputActive() == active)
        return;
    if (active)
        SDL_StartTextInput();
    else
        SDL_StopTextInput();
}

void RevivalClearInteractionPrompt()
{
    dispatch_async(dispatch_get_main_queue(), ^{
        gControls.morePromptLabel.hidden = YES;
        [gControls refreshMoreControl];
    });
}

void RevivalSetYesNoInteractionPrompt(const char *text)
{
    NSString *value = text ? [NSString stringWithUTF8String:text] : @"";
    dispatch_async(dispatch_get_main_queue(), ^{
        [gControls setYesNoPromptText:value ?: @"Answer yes or no"];
    });
}

void RevivalClearYesNoInteractionPrompt()
{
    dispatch_async(dispatch_get_main_queue(), ^{
        ++gControls.yesNoGeneration;
        gControls.yesNoDownGeneration = 0;
        gControls.yesNoPromptActive = NO;
        gControls.morePromptLabel.hidden = YES;
        gControls.yesNoNoButton.hidden = YES;
        [gControls refreshMoreControl];
    });
}

void RevivalDismissBagKeyboard()
{
    dispatch_async(dispatch_get_main_queue(), ^{
        if (gControls.hostWindow && gControls.kbOn && gControls.settingsDim.hidden
            && revival_panels_bag_open() && SDL_IsTextInputActive())
            SDL_StopTextInput();
    });
}

void RevivalRefreshMoreControl()
{
    dispatch_async(dispatch_get_main_queue(), ^{ [gControls refreshMoreControl]; });
}

// Swipe-layer tap hook (declared near the top of this file).
static BOOL RevivalDungeonTap()
{
    return gControls ? [gControls dungeonTapped] : NO;
}

static BOOL RevivalBagOpenOverlay()
{
    return gControls ? gControls.bagOpen : NO;
}

// Exact SDL identity only. All UIKit reconciliation runs synchronously on main;
// callers keep the SDL/native window alive until bind/unbind returns.
@interface RevivalWindowBridge : UIView
@property (nonatomic, assign) UIWindow *gameWindow;
@property (nonatomic, retain) UIWindowScene *gameScene;
@property (nonatomic, retain) UIView *gameSurface;
@property (nonatomic, assign) Uint32 sdlWindowID;
@property (nonatomic, assign) BOOL suspended;
@property (nonatomic, assign) BOOL ready;
@property (nonatomic, assign) BOOL exposePending;
@property (nonatomic, assign) BOOL reconciling;
@property (nonatomic, assign) CGSize surfaceSize;
- (void)reconcile;
- (void)retire;
@end

@implementation RevivalWindowBridge
- (void)safeAreaInsetsDidChange
{
    [super safeAreaInsetsDidChange];
    UIWindow *host = _gameWindow;
    if (!host || self.window != host || !_sdlWindowID || !gControls
        || gControls.hostWindow != host)
        return;
    [gControls refreshMoreControl];
}

- (instancetype)initWithFrame:(CGRect)frame
{
    self = [super initWithFrame:frame];
    if (!self)
        return nil;
    self.userInteractionEnabled = NO;
    self.backgroundColor = UIColor.clearColor;
    self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    for (NSNotificationName name in @[UIWindowDidBecomeVisibleNotification,
            UIWindowDidBecomeHiddenNotification, UISceneDidActivateNotification,
            UISceneWillDeactivateNotification, UISceneDidEnterBackgroundNotification,
            UISceneDidDisconnectNotification, UIApplicationDidBecomeActiveNotification,
            UIApplicationWillResignActiveNotification])
        [center addObserver:self selector:@selector(lifecycle:) name:name object:nil];
    return self;
}

- (void)lifecycle:(NSNotification *)note
{
    UIWindow *host = _gameWindow;
    if (!host)
        return;
    BOOL application = [note.name isEqualToString:UIApplicationDidBecomeActiveNotification]
        || [note.name isEqualToString:UIApplicationWillResignActiveNotification];
    if (!application && note.object != host && note.object != _gameScene)
        return; // Auxiliary windows and other scenes cannot attach or repaint us.
    [gControls invalidateMoreGesture];
    if ([note.name isEqualToString:UISceneDidDisconnectNotification])
    {
        [self retire]; // New SDL identity must be explicitly bound by its owner.
        return;
    }
    if ([note.name isEqualToString:UISceneWillDeactivateNotification]
        || [note.name isEqualToString:UISceneDidEnterBackgroundNotification]
        || [note.name isEqualToString:UIApplicationWillResignActiveNotification])
        _suspended = YES; // Will-deactivate may precede activationState's change.
    if ([note.name isEqualToString:UISceneDidActivateNotification]
        || [note.name isEqualToString:UIApplicationDidBecomeActiveNotification])
        _suspended = NO;
    [self reconcile];
}

- (void)layoutSubviews
{
    [super layoutSubviews];
    [self reconcile]; // Actual owned-window geometry, no guessed orientation resize.
}

- (void)didMoveToWindow
{
    [super didMoveToWindow];
    [self reconcile];
}

- (void)reconcile
{
    if (_reconciling)
        return;
    _reconciling = YES;
    UIWindow *host = _gameWindow;
    if (!_gameScene && host.windowScene)
        self.gameScene = host.windowScene;
    UIView *surface = host.rootViewController.viewIfLoaded;
    BOOL ready = host && self.window == host && !_suspended
        && _sdlWindowID != 0 && _gameScene != nil && host.windowScene == _gameScene
        && host.windowScene.activationState == UISceneActivationStateForegroundActive
        && UIApplication.sharedApplication.applicationState == UIApplicationStateActive
        && !host.hidden && host.alpha > 0 && host.windowLevel == UIWindowLevelNormal
        && surface.window == host && !surface.hidden && surface.alpha > 0
        && host.bounds.size.width > 0 && host.bounds.size.height > 0
        && surface.bounds.size.width > 0 && surface.bounds.size.height > 0;
    CGSize size = host.bounds.size;
    BOOL changed = !CGSizeEqualToSize(size, _surfaceSize) || surface != _gameSurface;
    if (!ready)
    {
        if (_ready)
            [gControls detachFromWindow];
        _exposePending = NO;
    }
    else
    {
        if (!_ready || changed)
        {
            if (!gControls)
                gControls = [[RevivalControls alloc] initWithWindow:host];
            else if (!_ready)
                [gControls attachToWindow:host];
            else
                [gControls relayoutForWindowBounds];
            _exposePending = YES;
        }
        if (_exposePending)
        {
            // Existing WME_EXPOSE path dirties the UI. Never dispatch GL here
            // or use a key/mouse/movement event to signal surface readiness.
            SDL_Event event{};
            event.type = SDL_WINDOWEVENT;
            event.window.windowID = _sdlWindowID;
            event.window.event = SDL_WINDOWEVENT_EXPOSED;
            event.window.timestamp = SDL_GetTicks();
            if (SDL_PushEvent(&event) > 0)
            {
                _exposePending = NO;
                REVIVAL_DIAGNOSTIC("REVIVAL owned surface ready/expose t=%u id=%u %.0fx%.0f\n",
                    SDL_GetTicks(), _sdlWindowID, size.width, size.height);
            }
            else
                fprintf(stderr, "REVIVAL expose rejected for SDL window %u: %s\n",
                    _sdlWindowID, SDL_GetError());
        }
    }
    _ready = ready;
    _surfaceSize = size;
    self.gameSurface = surface; // Retain identity across root-view replacement under MRC.
    _reconciling = NO;
}

- (void)retire
{
    [gControls detachFromWindow];
    _ready = NO;
    _exposePending = NO;
    _gameWindow = nil;
    self.gameScene = nil;
    self.gameSurface = nil;
    _sdlWindowID = 0;
    _surfaceSize = CGSizeZero;
    [self removeFromSuperview];
}

- (void)dealloc
{
    [NSNotificationCenter.defaultCenter removeObserver:self];
#if !__has_feature(objc_arc)
    [_gameScene release];
    [_gameSurface release];
    [super dealloc];
#endif
}
@end

static RevivalWindowBridge *gWindowBridge = nil;

static void RevivalOnMain(dispatch_block_t work)
{
    if (NSThread.isMainThread)
        work();
    else
        dispatch_sync(dispatch_get_main_queue(), work);
}

static void RevivalWakePanelGeometry(UIWindow *host)
{
    RevivalOnMain(^{
        if (!host || !gWindowBridge || gWindowBridge.gameWindow != host
            || gControls.hostWindow != host || !gWindowBridge.sdlWindowID)
            return;
        SDL_Event event{};
        event.type = SDL_WINDOWEVENT;
        event.window.windowID = gWindowBridge.sdlWindowID;
        event.window.event = SDL_WINDOWEVENT_EXPOSED;
        event.window.timestamp = SDL_GetTicks();
        SDL_PushEvent(&event);
    });
}

void RevivalBindSDLWindow(SDL_Window *window)
{
    SDL_SysWMinfo info{};
    SDL_VERSION(&info.version);
    if (!window || !SDL_GetWindowWMInfo(window, &info)
        || info.subsystem != SDL_SYSWM_UIKIT || !info.info.uikit.window)
    {
        fprintf(stderr, "REVIVAL cannot bind SDL UIKit window: %s\n", SDL_GetError());
        return; // No fallback to a key window or scene enumeration.
    }
    UIWindow *host = (__bridge UIWindow *)info.info.uikit.window;
    Uint32 windowID = SDL_GetWindowID(window);
    RevivalOnMain(^{
        if (!gWindowBridge)
            gWindowBridge = [[RevivalWindowBridge alloc] initWithFrame:CGRectZero];
        if (gWindowBridge.gameWindow != host || gWindowBridge.sdlWindowID != windowID)
        {
            [gWindowBridge retire];
            gWindowBridge.gameWindow = host;
            gWindowBridge.sdlWindowID = windowID;
            gWindowBridge.suspended = NO;
            gWindowBridge.frame = host.bounds;
            [host addSubview:gWindowBridge];
        }
        [gWindowBridge reconcile];
    });
}

void RevivalUnbindSDLWindow(SDL_Window *window)
{
    Uint32 windowID = SDL_GetWindowID(window);
    RevivalOnMain(^{
        if (gWindowBridge.sdlWindowID == windowID)
            [gWindowBridge retire];
    });
}

void RevivalInstallControlsAsync(NSString *crawlDir)
{
    // Kept as the existing entry point for logging; attachment comes from SDL.
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    gControlsLogPath = [crawlDir stringByAppendingPathComponent:@"revival-controls.log"];
#endif
}


// Historical internal drives are retained here during the defect review.
// They must never run in the player app. UI tests use an isolated app ID
// and the normal touch path. Do not re-enable these coordinate scripts.
#if 0
// ---------------------------------------------------------- autoverify --

static int gAutovMode = 0;   // 0 none, 2 full presets, 3 name prompt
// v3 tap points (window points, measured from a screenshot of the
// actual device): the startup menu's name field and "New Game" item,
// then optionally a name-prompt button. -1 = not supplied.
static int gAutovPts[12] = {-1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1};
extern "C" bool revival_autoverify_item_cell(int *x, int *y);
extern "C" bool revival_autoverify_item_cell_at(int n, int *x, int *y,
                                                  char *desc, int desc_sz);

static void RevivalSaveAutoverifyScreenshot(NSString *name)
{
    dispatch_async(dispatch_get_main_queue(), ^{
        UIWindow *window = gControls ? gControls.hostWindow : nil;
        if (!window)
            return;
        UIGraphicsBeginImageContextWithOptions(window.bounds.size, NO, 0);
        [window drawViewHierarchyInRect:window.bounds afterScreenUpdates:YES];
        UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
        UIGraphicsEndImageContext();
        NSData *png = UIImagePNGRepresentation(image);
        NSString *path = [[gControlsLogPath stringByDeletingLastPathComponent]
            stringByAppendingPathComponent:
                [NSString stringWithFormat:@"revival-v11-%@.png", name]];
        [png writeToFile:path atomically:YES];
        RevivalLogControls([NSString stringWithFormat:
            @"autoverify-v11 screenshot %@", path]);
    });
}

void RevivalDetectSimFlags(NSString *crawlDir)
{
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *flag = [crawlDir stringByAppendingPathComponent:
                      @"revival-phonesim"];
    if ([fm fileExistsAtPath:flag])
    {
        [fm removeItemAtPath:flag error:nil]; // one-shot
        gPhoneSim = true;
        REVIVAL_DIAGNOSTIC("REVIVAL phonesim: simulating phone geometry (956x440, "
                           "compact stat strip) on this device\n");
    }

    NSString *portraitFlag = [crawlDir stringByAppendingPathComponent:
                              @"revival-portraitsim"];
    if ([fm fileExistsAtPath:portraitFlag])
    {
        [fm removeItemAtPath:portraitFlag error:nil]; // one-shot
        CGRect bounds = [UIScreen mainScreen].bounds;
        if (MIN(bounds.size.width, bounds.size.height) <= 500.0)
        {
            gPortraitSim = true;
            REVIVAL_DIAGNOSTIC("REVIVAL portraitsim: forcing portrait phone launch "
                               "(440x956)\n");
        }
    }

    NSString *landscapeFlag = [crawlDir stringByAppendingPathComponent:
                               @"revival-landscapesim"];
    if ([fm fileExistsAtPath:landscapeFlag])
    {
        [fm removeItemAtPath:landscapeFlag error:nil]; // one-shot
        CGRect bounds = [UIScreen mainScreen].bounds;
        if (MIN(bounds.size.width, bounds.size.height) <= 500.0)
        {
            gLandscapeSim = true;
            REVIVAL_DIAGNOSTIC("REVIVAL landscapesim: forcing landscape phone launch "
                               "(956x440)\n");
        }
    }

    NSString *moreFlag = [crawlDir stringByAppendingPathComponent:
                          @"revival-moreforce"];
    if ([fm fileExistsAtPath:moreFlag])
    {
        [fm removeItemAtPath:moreFlag error:nil]; // one-shot
        gMoreForce = true;
        REVIVAL_DIAGNOSTIC("REVIVAL moreforce: adding force_more_message += . to init\n");
    }
}

bool RevivalPortraitSimForced()
{
    return gPortraitSim;
}

bool RevivalLandscapeSimForced()
{
    return gLandscapeSim;
}

int RevivalConsumeAutoverify(NSString *crawlDir)
{
    NSString *flag = [crawlDir stringByAppendingPathComponent:
                      @"revival-autoverify"];
    NSFileManager *fm = [NSFileManager defaultManager];
    if (![fm fileExistsAtPath:flag])
        return 0;
    NSString *contents = [NSString stringWithContentsOfFile:flag
                                                   encoding:NSUTF8StringEncoding
                                                      error:nil];
    [fm removeItemAtPath:flag error:nil]; // one-shot, whatever it said
    int mode = 0;
    if (contents && [contents containsString:@"armed-v11"])
    {
        mode = 11;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 2; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v12"])
    {
        // Portrait acceptance drive: title dismiss, menu screenshot,
        // select + activate a save row, movement keys, bag, Ctrl+S.
        mode = 12;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 2; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v15"])
    {
        mode = 15;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 2; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v14"])
    {
        mode = 14;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 2; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v13"])
    {
        // Landscape regression drive (phonesim geometry): title
        // dismiss, select + activate a save row, Ctrl+S back out.
        mode = 13;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 2; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v10"])
    {
        // Resize before tap-load, then prove movement and both panels
        // in the resized orientation before the orientation round-trip.
        mode = 10;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 4; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v9"])
    {
        // Portrait acceptance drive: tap-load, movement, UIKit bag/stats,
        // then the fixed portrait/landscape resize round-trip.
        mode = 9;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        if (nums.count >= 2)
        {
            gAutovPts[0] = nums[0].intValue;
            gAutovPts[1] = nums[1].intValue;
        }
    }
    else if (contents && [contents containsString:@"armed-v8"])
    {
        // Portrait resize round-trip followed by the tap-load double tap.
        mode = 8;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 4; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v7"])
    {
        // Generic tap-list drive: field tap + Ctrl+U + New Game tap,
        // then up to four more taps (species, background, weapon,
        // name-prompt button), each after a settle.
        mode = 7;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 12; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v6"])
    {
        // Full creation drive: field tap, Ctrl+U, New Game tap,
        // weapon-row tap, then (if given) a name-prompt button tap.
        // Eight numbers: field X Y, New Game X Y, weapon X Y,
        // button X Y.
        mode = 6;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 8; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v5"])
    {
        // Double-tap probe: like v4, but taps twice, ~6s apart, so a
        // tap that straddles a layout transition (whose MouseUp the
        // UI drops) is followed by one on the settled screen.
        mode = 5;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        if (nums.count >= 2)
        {
            gAutovPts[0] = nums[0].intValue;
            gAutovPts[1] = nums[1].intValue;
        }
    }
    else if (contents && [contents containsString:@"armed-v4"])
    {
        // Single-tap probe: "armed-v4 X Y" parks at the startup menu,
        // then issues exactly one RevivalPushTap(X, Y). Used to pin
        // down the coordinate space taps are delivered in.
        mode = 4;
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        if (nums.count >= 2)
        {
            gAutovPts[0] = nums[0].intValue;
            gAutovPts[1] = nums[1].intValue;
        }
    }
    else if (contents && [contents containsString:@"armed-v3"])
    {
        mode = 3;
        // Optional "X Y" after the token: the measured centre of a
        // name-prompt button, tapped by the v3 script.
        NSArray<NSString *> *parts = [contents
            componentsSeparatedByCharactersInSet:
                [NSCharacterSet whitespaceAndNewlineCharacterSet]];
        NSMutableArray<NSNumber *> *nums = [NSMutableArray array];
        for (NSString *p in parts)
        {
            if (p.length == 0)
                continue;
            NSScanner *sc = [NSScanner scannerWithString:p];
            int v;
            if ([sc scanInt:&v] && sc.isAtEnd)
                [nums addObject:@(v)];
        }
        for (NSUInteger i = 0; i < nums.count && i < 6; i++)
            gAutovPts[i] = nums[i].intValue;
    }
    else if (contents && [contents containsString:@"armed-v2"])
        mode = 2;
    gAutovMode = mode;
    printf("REVIVAL autoverify: flag consumed, mode=%d pts=(%d,%d "
           "%d,%d %d,%d %d,%d)\n",
           mode, gAutovPts[0], gAutovPts[1], gAutovPts[2], gAutovPts[3],
           gAutovPts[4], gAutovPts[5], gAutovPts[6], gAutovPts[7]);
    (void)sizeof(gAutovPts);
    fflush(stdout);
    return mode;
}

void RevivalRunAutoverify(void)
{
    if (gAutovMode == 15)
    {
        // Bag-persistence drive (24 Dec): open the bag once, tap
        // several items WITHOUT reopening, and assert the bag stays
        // open after each item action; then close it deliberately via
        // the bag toggle and assert it folds. Guards Aydin's ruling
        // that the inventory stays open until he closes it.
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        std::thread([tapX, tapY] {
            auto step = [](const char *what, void (^fn)(void)) {
                NSString *line = [NSString stringWithFormat:
                    @"autoverify-v15 %s", what];
                printf("REVIVAL %s\n", [line UTF8String]);
                fflush(stdout);
                RevivalLogControls(line);
                fn();
            };
            auto wait = [](int ms) {
                std::this_thread::sleep_for(std::chrono::milliseconds(ms));
            };
            auto shot = [](NSString *name) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    UIWindow *window = gControls ? gControls.hostWindow : nil;
                    if (!window)
                        return;
                    UIGraphicsBeginImageContextWithOptions(window.bounds.size,
                                                           NO, 0);
                    [window drawViewHierarchyInRect:window.bounds
                                  afterScreenUpdates:YES];
                    UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
                    UIGraphicsEndImageContext();
                    NSData *png = UIImagePNGRepresentation(image);
                    NSString *path = [[gControlsLogPath
                        stringByDeletingLastPathComponent]
                        stringByAppendingPathComponent:
                            [NSString stringWithFormat:
                                @"revival-v15-%@.png", name]];
                    [png writeToFile:path atomically:YES];
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v15 screenshot %@", path]);
                });
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (gControls)
                        [gControls toggleBag];
                });
            };
            auto bagState = [](const char *when) {
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v15 bag state after %s: %s",
                    when, revival_panels_bag_open() ? "open" : "shut"]);
            };
            auto tapItem = [](int n) {
                int x = 0, y = 0;
                char desc[256] = {};
                if (!revival_autoverify_item_cell_at(
                        n, &x, &y, desc, sizeof(desc)))
                {
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v15 no item %d", n]);
                    return false;
                }
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v15 tapping item %d: %s at %d,%d",
                    n, desc, x, y]);
                RevivalPushTap(x, y);
                return true;
            };

            step("title screen", ^{ shot(@"title"); });
            wait(10000);
            step("dismiss title", ^{
                RevivalPushTap(gPortraitSim ? 220 : 478,
                               gPortraitSim ? 480 : 220);
            });
            wait(3000);
            step("startup menu", ^{ shot(@"menu"); });
            step("select save row", ^{ RevivalPushTap(tapX, tapY); });
            wait(2000);
            step("activate save row", ^{ RevivalPushTap(tapX, tapY); });
            wait(8000);
            step("entered game", ^{});
            for (int i = 0; i < 6; ++i)
            {
                step("dismiss entry more prompt", ^{
                    RevivalPushKey(SDLK_SPACE);
                });
                wait(500);
            }
            step("open bag", ^{ toggleBag(); });
            wait(1500);
            bagState("open");
            step("tap item 0", ^{ tapItem(0); });
            wait(3000);
            step("dismiss any more prompt", ^{
                RevivalPushKey(SDLK_SPACE);
            });
            wait(1000);
            bagState("item 0");
            step("item 0 screenshot", ^{ shot(@"item0"); });
            step("tap item 1 (no reopen)", ^{ tapItem(1); });
            wait(3000);
            step("dismiss any more prompt", ^{
                RevivalPushKey(SDLK_SPACE);
            });
            wait(1000);
            bagState("item 1");
            step("item 1 screenshot", ^{ shot(@"item1"); });
            step("tap item 2 (no reopen)", ^{ tapItem(2); });
            wait(3000);
            step("dismiss any more prompt", ^{
                RevivalPushKey(SDLK_SPACE);
            });
            wait(1000);
            bagState("item 2");
            step("deliberate close (bag toggle)", ^{ toggleBag(); });
            wait(1500);
            bagState("deliberate close");
            step("close screenshot", ^{ shot(@"closed"); });
            step("save and exit (Ctrl+S)", ^{
                RevivalPushKey(SDLK_s, KMOD_CTRL);
            });
            wait(5000);
            step("done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 14)
    {
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        const bool moreRun = gMoreForce;
        std::thread([tapX, tapY, moreRun] {
            std::atomic<bool> heartbeatRunning{true};
            std::thread heartbeat([&heartbeatRunning] {
                int count = 0;
                while (heartbeatRunning.load())
                {
                    std::this_thread::sleep_for(std::chrono::seconds(5));
                    if (!heartbeatRunning.load())
                        break;
                    NSString *line = [NSString stringWithFormat:
                        @"autoverify-v14 heartbeat %d", ++count];
                    RevivalLogControls(line);
                }
            });
            auto step = [](const char *what, void (^fn)(void)) {
                NSString *line = [NSString stringWithFormat:
                    @"autoverify-v14 %s", what];
                printf("REVIVAL %s\n", [line UTF8String]);
                fflush(stdout);
                RevivalLogControls(line);
                fn();
            };
            auto wait = [](int ms) {
                std::this_thread::sleep_for(std::chrono::milliseconds(ms));
            };
            auto shot = [](NSString *name) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    UIWindow *window = gControls ? gControls.hostWindow : nil;
                    if (!window)
                        return;
                    UIGraphicsBeginImageContextWithOptions(window.bounds.size,
                                                           NO, 0);
                    [window drawViewHierarchyInRect:window.bounds
                                  afterScreenUpdates:YES];
                    UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
                    UIGraphicsEndImageContext();
                    NSData *png = UIImagePNGRepresentation(image);
                    NSString *path = [[gControlsLogPath
                        stringByDeletingLastPathComponent]
                        stringByAppendingPathComponent:
                            [NSString stringWithFormat:
                                @"revival-v14-%@.png", name]];
                    [png writeToFile:path atomically:YES];
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v14 screenshot %@", path]);
                });
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (gControls)
                        [gControls toggleBag];
                });
            };
            auto tapItem = [](int n) {
                int x = 0, y = 0;
                char desc[256] = {};
                if (!revival_autoverify_item_cell_at(
                        n, &x, &y, desc, sizeof(desc)))
                {
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v14 no item %d", n]);
                    return false;
                }
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v14 tapping item %d: %s at %d,%d",
                    n, desc, x, y]);
                RevivalPushTap(x, y);
                return true;
            };
            auto messageProbe = [] {
                const int h = gPortraitSim ? 956 : 440;
                RevivalPushTap(60, h - 30);
            };

            step("title screen", ^{ shot(@"title"); });
            wait(10000);
            step("dismiss title", ^{ RevivalPushTap(gPortraitSim ? 220 : 478, gPortraitSim ? 480 : 220); });
            wait(3000);
            step("startup menu", ^{ shot(@"menu"); });
            step("select save row", ^{ RevivalPushTap(tapX, tapY); });
            wait(2000);
            step("activate save row", ^{ RevivalPushTap(tapX, tapY); });
            wait(8000);
            step("entered game", ^{});

            if (moreRun)
            {
                for (int i = 0; i < 6; ++i)
                {
                    step("dismiss entry more prompt", ^{
                        RevivalPushKey(SDLK_SPACE);
                    });
                    wait(500);
                }
                step("in-game", ^{ shot(@"in-game"); });
                wait(1000);
                step("move east to generate message", ^{
                    RevivalPushKey(SDLK_KP_6);
                });
                wait(1500);
                step("more pending (assumed)", ^{});
                step("open bag", ^{ toggleBag(); });
                wait(1500);
                step("tap item 0", ^{ tapItem(0); });
                wait(3000);
                step("more item 0 screenshot", ^{ shot(@"more-item0"); });
                step("probe tap", ^{ messageProbe(); });
                wait(1500);
                step("probe tap screenshot", ^{ shot(@"more-probe-tap"); });
                step("probe space", ^{ RevivalPushKey(SDLK_SPACE); });
                wait(1500);
                step("probe space screenshot", ^{ shot(@"more-probe-space"); });
                step("more section done", ^{});
            }
            else
            {
                step("open bag", ^{ toggleBag(); });
                wait(1500);
                for (int n = 0; n < 6; ++n)
                {
                    if (n > 0)
                    {
                        step("reopen bag", ^{ toggleBag(); });
                        wait(1500);
                    }
                    int x = 0, y = 0;
                    char desc[256] = {};
                    if (!revival_autoverify_item_cell_at(
                            n, &x, &y, desc, sizeof(desc)))
                    {
                        step("no item", ^{
                            RevivalLogControls([NSString stringWithFormat:
                                @"autoverify-v14 no item %d", n]);
                        });
                        break;
                    }
                    NSString *itemDescription =
                        [NSString stringWithUTF8String:desc];
                    step("tap inventory item", ^{
                        RevivalLogControls([NSString stringWithFormat:
                            @"autoverify-v14 tapping item %d: %s at %d,%d",
                            n, itemDescription.UTF8String, x, y]);
                        RevivalPushTap(x, y);
                    });
                    wait(2500);
                    step("item screenshot", ^{
                        shot([NSString stringWithFormat:@"item%d", n]);
                    });
                    step("liveness probe tap", ^{ messageProbe(); });
                    wait(800);
                    step("liveness probe screenshot", ^{
                        shot([NSString stringWithFormat:@"probe%d", n]);
                    });
                    step("probe complete", ^{
                        RevivalLogControls([NSString stringWithFormat:
                            @"autoverify-v14 probe %d done", n]);
                    });
                    wait(500);
                }
                step("close bag if open", ^{
                    if (gControls && gControls.bagOpen)
                        toggleBag();
                });
                wait(1000);
                step("save and exit (Ctrl+S)", ^{
                    RevivalPushKey(SDLK_s, KMOD_CTRL);
                });
                wait(5000);
                step("done", ^{});
            }
            heartbeatRunning.store(false);
            heartbeat.join();
        }).detach();
        return;
    }
    if (gAutovMode == 13)
    {
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        std::thread([tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v13: %s\n", what);
                fflush(stdout);
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v13 %s", what]);
                fn();
            };
            auto shot = [](NSString *name) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    UIWindow *window = gControls ? gControls.hostWindow : nil;
                    if (!window)
                        return;
                    UIGraphicsBeginImageContextWithOptions(window.bounds.size, NO, 0);
                    [window drawViewHierarchyInRect:window.bounds afterScreenUpdates:YES];
                    UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
                    UIGraphicsEndImageContext();
                    NSData *png = UIImagePNGRepresentation(image);
                    NSString *path = [[gControlsLogPath stringByDeletingLastPathComponent]
                        stringByAppendingPathComponent:
                            [NSString stringWithFormat:@"revival-v13-%@.png", name]];
                    [png writeToFile:path atomically:YES];
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v13 screenshot %@", path]);
                });
            };

            step(9, "title screen", ^{ shot(@"title"); });
            step(0, "dismiss title", ^{ RevivalPushTap(478, 220); });
            step(3, "startup menu", ^{ shot(@"menu"); });
            step(0, "select save row", ^{ RevivalPushTap(tapX, tapY); });
            step(2, "activate save row", ^{ RevivalPushTap(tapX, tapY); });
            step(8, "entered game", ^{ shot(@"entry"); });
            step(0, "save and exit (Ctrl+S)", ^{
                RevivalPushKey(SDLK_s, KMOD_CTRL);
            });
            step(5, "after save-exit", ^{ shot(@"menu-after"); });
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 12)
    {
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        std::thread([tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v12: %s\n", what);
                fflush(stdout);
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v12 %s", what]);
                fn();
            };
            auto shot = [](NSString *name) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    UIWindow *window = gControls ? gControls.hostWindow : nil;
                    if (!window)
                        return;
                    UIGraphicsBeginImageContextWithOptions(window.bounds.size, NO, 0);
                    [window drawViewHierarchyInRect:window.bounds afterScreenUpdates:YES];
                    UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
                    UIGraphicsEndImageContext();
                    NSData *png = UIImagePNGRepresentation(image);
                    NSString *path = [[gControlsLogPath stringByDeletingLastPathComponent]
                        stringByAppendingPathComponent:
                            [NSString stringWithFormat:@"revival-v12-%@.png", name]];
                    [png writeToFile:path atomically:YES];
                    RevivalLogControls([NSString stringWithFormat:
                        @"autoverify-v12 screenshot %@", path]);
                });
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (gControls)
                        [gControls toggleBag];
                });
            };

            step(10, "title screen", ^{ shot(@"title"); });
            step(0, "dismiss title", ^{ RevivalPushTap(220, 480); });
            step(3, "startup menu", ^{ shot(@"menu"); });
            step(0, "select save row", ^{ RevivalPushTap(tapX, tapY); });
            step(2, "activate save row", ^{ RevivalPushTap(tapX, tapY); });
            step(8, "entered game", ^{ shot(@"entry"); });
            step(0, "move E E S W", ^{
                RevivalPushKey(SDLK_RIGHT, KMOD_NONE);
                std::this_thread::sleep_for(std::chrono::milliseconds(400));
                RevivalPushKey(SDLK_RIGHT, KMOD_NONE);
                std::this_thread::sleep_for(std::chrono::milliseconds(400));
                RevivalPushKey(SDLK_DOWN, KMOD_NONE);
                std::this_thread::sleep_for(std::chrono::milliseconds(400));
                RevivalPushKey(SDLK_LEFT, KMOD_NONE);
            });
            step(4, "after moves", ^{ shot(@"moved"); });
            step(0, "open bag", ^{ toggleBag(); });
            step(3, "bag open", ^{ shot(@"bag"); });
            step(0, "close bag", ^{ toggleBag(); });
            step(1, "save and exit (Ctrl+S)", ^{
                RevivalPushKey(SDLK_s, KMOD_CTRL);
            });
            step(5, "after save-exit", ^{ shot(@"menu-after"); });
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 11)
    {
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        std::thread([tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v11: %s\n", what);
                fflush(stdout);
                fn();
            };
            auto resize = [](int w, int h) {
                SDL_Event e{};
                e.type = SDL_WINDOWEVENT;
                e.window.event = SDL_WINDOWEVENT_SIZE_CHANGED;
                e.window.data1 = w;
                e.window.data2 = h;
                SDL_PushEvent(&e);
            };
            auto toggleSettings = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (gControls)
                        [gControls toggleSettings];
                    else
                        RevivalLogControls(@"autoverify-v11 controls missing");
                });
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (gControls)
                        [gControls toggleBag];
                    else
                        RevivalLogControls(@"autoverify-v11 controls missing");
                });
            };
            auto tapItem = [] {
                int x = 0, y = 0;
                if (!revival_autoverify_item_cell(&x, &y))
                {
                    printf("REVIVAL autoverify-v11: no occupied bag cell\n");
                    fflush(stdout);
                    return;
                }
                printf("REVIVAL autoverify-v11: first item centre=%d,%d\n", x, y);
                SDL_Event down{};
                down.type = SDL_MOUSEBUTTONDOWN;
                down.button.button = SDL_BUTTON_LEFT;
                down.button.state = SDL_PRESSED;
                down.button.x = x;
                down.button.y = y;
                SDL_PushEvent(&down);
                SDL_Event up = down;
                up.type = SDL_MOUSEBUTTONUP;
                up.button.state = SDL_RELEASED;
                SDL_PushEvent(&up);
            };

            step(10, "portrait startup menu", ^{
                RevivalSaveAutoverifyScreenshot(@"startup");
            });
            step(0, "tap Spike row (first load tap)", ^{
                RevivalPushTap(tapX, tapY);
            });
            step(2, "tap Spike row (second load tap)", ^{
                RevivalPushTap(tapX, tapY);
            });
            step(6, "dungeon loaded", ^{});
            step(0, "open settings via gear action", ^{ toggleSettings(); });
            step(2, "settings open", ^{
                RevivalLogControls(@"autoverify-v11 settings survival check");
                RevivalSaveAutoverifyScreenshot(@"settings");
            });
            step(0, "close settings", ^{ toggleSettings(); });
            step(1, "open bag", ^{ toggleBag(); });
            step(3, "bag layout settled", ^{
                RevivalLogControls(@"autoverify-v11 bag open timing checkpoint");
                RevivalSaveAutoverifyScreenshot(@"bag");
            });
            step(0, "tap first occupied item through SDL mouse path", ^{
                tapItem();
            });
            step(3, "item action result", ^{
                RevivalSaveAutoverifyScreenshot(@"item-tap");
                RevivalLogControls([NSString stringWithFormat:
                    @"autoverify-v11 bag state after item tap=%s",
                    gControls.bagOpen ? "open" : "folded"]);
            });
            step(0, "resize landscape", ^{ resize(956, 440); });
            step(3, "landscape settled", ^{});
            step(0, "resize portrait", ^{ resize(440, 956); });
            step(4, "portrait round-trip settled", ^{});
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 10)
    {
        const int width = gAutovPts[0];
        const int height = gAutovPts[1];
        const int tapX = gAutovPts[2];
        const int tapY = gAutovPts[3];
        std::thread([width, height, tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v10: %s\n", what);
                fflush(stdout);
                fn();
            };
            auto resize = [](int w, int h) {
                SDL_Event e{};
                e.type = SDL_WINDOWEVENT;
                e.window.event = SDL_WINDOWEVENT_SIZE_CHANGED;
                e.window.windowID = 0;
                e.window.data1 = w;
                e.window.data2 = h;
                SDL_PushEvent(&e);
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!gControls)
                    {
                        printf("REVIVAL autoverify-v10: controls missing\n");
                        fflush(stdout);
                        return;
                    }
                    [gControls toggleBag];
                });
            };
            auto toggleStats = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!gControls)
                    {
                        printf("REVIVAL autoverify-v10: controls missing\n");
                        fflush(stdout);
                        return;
                    }
                    [gControls toggleStats];
                });
            };

            step(10, "settle at startup menu", ^{});
            step(0, "resize to requested orientation",
                 ^{ resize(width, height); });
            step(5, "settle after requested resize", ^{});
            step(0, "tap Spike row (tap-load first tap)",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(2, "tap Spike row (tap-load second tap)",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(6, "settle in dungeon", ^{});

            step(0, "move east (KP_6)",
                 ^{ RevivalPushKey(SDLK_KP_6); });
            step(1, "settle after first east move", ^{});
            step(0, "move east again (KP_6)",
                 ^{ RevivalPushKey(SDLK_KP_6); });
            step(1, "settle after second east move", ^{});
            step(0, "move north (KP_8)",
                 ^{ RevivalPushKey(SDLK_KP_8); });
            step(3, "settle after movement proof", ^{});

            step(0, "open bag", ^{ toggleBag(); });
            step(4, "settle with bag open", ^{});
            step(0, "close bag", ^{ toggleBag(); });
            step(2, "settle with bag closed", ^{});

            step(0, "open stats", ^{ toggleStats(); });
            step(4, "settle with stats open", ^{});
            step(0, "close stats", ^{ toggleStats(); });
            step(2, "settle with stats closed", ^{});

            step(0, "resize to swapped orientation",
                 ^{ resize(height, width); });
            step(5, "settle after swapped resize", ^{});
            step(0, "resize back to requested orientation",
                 ^{ resize(width, height); });
            step(5, "settle after requested orientation return", ^{});
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 9)
    {
        const int tapX = gAutovPts[0];
        const int tapY = gAutovPts[1];
        std::thread([tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v9: %s\n", what);
                fflush(stdout);
                fn();
            };
            auto resize = [](int width, int height) {
                SDL_Event e{};
                e.type = SDL_WINDOWEVENT;
                e.window.event = SDL_WINDOWEVENT_SIZE_CHANGED;
                e.window.windowID = 0;
                e.window.data1 = width;
                e.window.data2 = height;
                SDL_PushEvent(&e);
            };
            auto toggleBag = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!gControls)
                    {
                        printf("REVIVAL autoverify-v9: controls missing\n");
                        fflush(stdout);
                        return;
                    }
                    [gControls toggleBag];
                });
            };
            auto toggleStats = [] {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!gControls)
                    {
                        printf("REVIVAL autoverify-v9: controls missing\n");
                        fflush(stdout);
                        return;
                    }
                    [gControls toggleStats];
                });
            };

            step(10, "settle at startup menu", ^{});
            step(0, "tap Spike row (tap-load first tap)",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(2, "tap Spike row (tap-load second tap)",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(6, "settle in dungeon", ^{});

            step(0, "move east (KP_6)",
                 ^{ RevivalPushKey(SDLK_KP_6); });
            step(1, "settle after first east move", ^{});
            step(0, "move east again (KP_6)",
                 ^{ RevivalPushKey(SDLK_KP_6); });
            step(1, "settle after second east move", ^{});
            step(0, "move north (KP_8)",
                 ^{ RevivalPushKey(SDLK_KP_8); });
            step(3, "settle after movement proof", ^{});

            step(0, "open bag", ^{ toggleBag(); });
            step(4, "settle with bag open", ^{});
            step(0, "close bag", ^{ toggleBag(); });
            step(2, "settle with bag closed", ^{});

            step(0, "open stats", ^{ toggleStats(); });
            step(4, "settle with stats open", ^{});
            step(0, "close stats", ^{ toggleStats(); });
            step(2, "settle with stats closed", ^{});

            step(0, "resize to portrait", ^{ resize(956, 440); });
            step(5, "settle after portrait resize", ^{});
            step(0, "resize to landscape", ^{ resize(440, 956); });
            step(5, "settle after landscape resize", ^{});
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 8)
    {
        const int width = gAutovPts[0];
        const int height = gAutovPts[1];
        const int tapX = gAutovPts[2];
        const int tapY = gAutovPts[3];
        std::thread([width, height, tapX, tapY] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v8: %s\n", what);
                fflush(stdout);
                fn();
            };
            auto resize = [](int w, int h) {
                SDL_Event e{};
                e.type = SDL_WINDOWEVENT;
                e.window.event = SDL_WINDOWEVENT_SIZE_CHANGED;
                e.window.windowID = 0;
                e.window.data1 = w;
                e.window.data2 = h;
                SDL_PushEvent(&e);
            };
            step(10, "settle at startup menu", ^{});
            step(0, "resize to portrait", ^{ resize(width, height); });
            step(5, "settle after portrait resize", ^{});
            step(0, "tap-load first tap",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(2, "tap-load second tap",
                 ^{ RevivalPushTap(tapX, tapY); });
            step(6, "settle in dungeon", ^{});
            step(0, "resize to swapped landscape",
                 ^{ resize(height, width); });
            step(5, "settle after landscape resize", ^{});
            step(0, "resize back to portrait",
                 ^{ resize(width, height); });
            step(5, "settle after portrait return", ^{});
            step(0, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 4 || gAutovMode == 5)
    {
        const bool twice = (gAutovMode == 5);
        std::thread([twice] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v4: %s\n", what);
                fflush(stdout);
                fn();
            };
            step(10, "settle at startup menu", ^{});
            if (gAutovPts[0] >= 0)
            {
                step(1, "probe tap",
                     ^{ RevivalPushTap(gAutovPts[0], gAutovPts[1]); });
                step(4, "settle after tap", ^{});
                if (twice)
                {
                    step(2, "second probe tap",
                         ^{ RevivalPushTap(gAutovPts[0], gAutovPts[1]); });
                    step(4, "settle after second tap", ^{});
                }
            }
            step(1, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 7)
    {
        std::thread([] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v7: %s\n", what);
                fflush(stdout);
                fn();
            };
            step(8, "settle at startup menu", ^{});
            step(1, "tap name field",
                 ^{ RevivalPushTap(gAutovPts[0], gAutovPts[1]); });
            step(2, "clear name field (Ctrl+U)",
                 ^{ RevivalPushKey(SDLK_u, KMOD_CTRL); });
            step(2, "tap New Game",
                 ^{ RevivalPushTap(gAutovPts[2], gAutovPts[3]); });
            for (int pair = 2; pair < 6; pair++)
            {
                const int x = gAutovPts[pair * 2];
                const int y = gAutovPts[pair * 2 + 1];
                if (x < 0)
                    break;
                step(5, "settle before tap", ^{});
                step(1, "tap next menu item",
                     ^{ RevivalPushTap(x, y); });
            }
            step(5, "final settle", ^{});
            step(1, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 6)
    {
        std::thread([] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v6: %s\n", what);
                fflush(stdout);
                fn();
            };
            step(8, "settle at startup menu", ^{});
            step(1, "tap name field",
                 ^{ RevivalPushTap(gAutovPts[0], gAutovPts[1]); });
            step(2, "clear name field (Ctrl+U)",
                 ^{ RevivalPushKey(SDLK_u, KMOD_CTRL); });
            step(2, "tap New Game",
                 ^{ RevivalPushTap(gAutovPts[2], gAutovPts[3]); });
            step(5, "settle at weapon choice", ^{});
            step(1, "tap weapon row",
                 ^{ RevivalPushTap(gAutovPts[4], gAutovPts[5]); });
            step(5, "settle at name prompt", ^{});
            if (gAutovPts[6] >= 0)
            {
                step(1, "tap name-prompt button",
                     ^{ RevivalPushTap(gAutovPts[6], gAutovPts[7]); });
                step(5, "settle after button", ^{});
            }
            step(1, "done", ^{});
        }).detach();
        return;
    }
    if (gAutovMode == 3)
    {
        // Name-prompt tap test. Species/background are preset but the
        // name is not. The real path (measured on device) is: startup
        // menu -> clear the prefilled name field -> tap "New Game" ->
        // "What is your name today?" prompt. The script drives exactly
        // that with the tap points supplied in the flag file, every
        // tap through RevivalPushTap — the identical synthetic click a
        // SWIPE-mode player's tap produces. With no button point it
        // parks at the prompt so the caller can screenshot and
        // measure; with one, it taps the button, then confirms any
        // follow-on menu (weapon choice) so the end state is
        // unambiguous on screen.
        std::thread([] {
            auto step = [](int delaySec, const char *what, void (^fn)(void)) {
                std::this_thread::sleep_for(std::chrono::seconds(delaySec));
                printf("REVIVAL autoverify-v3: %s\n", what);
                fflush(stdout);
                fn();
            };
            step(8, "settle at startup menu", ^{});
            if (gAutovPts[0] >= 0)
            {
                step(1, "tap name field",
                     ^{ RevivalPushTap(gAutovPts[0], gAutovPts[1]); });
                step(2, "clear name field (Ctrl+U)",
                     ^{ RevivalPushKey(SDLK_u, KMOD_CTRL); });
                step(2, "tap New Game",
                     ^{ RevivalPushTap(gAutovPts[2], gAutovPts[3]); });
                step(7, "settle at name prompt", ^{});
            }
            if (gAutovPts[4] >= 0)
            {
                step(1, "tap name-prompt button",
                     ^{ RevivalPushTap(gAutovPts[4], gAutovPts[5]); });
                step(5, "confirm follow-on menu (RETURN)",
                     ^{ RevivalPushKey(SDLK_RETURN); });
            }
            step(2, "done", ^{});
        }).detach();
        return;
    }
    // Drive the same path a player would: title keypress, menu
    // confirmation, then movement keys through the same injection the
    // d-pad uses. Generous spacing; the sequence is logged so the
    // console capture shows what was sent, and the resulting screen is
    // screenshotted by the caller.
    std::thread([] {
        auto step = [](int delaySec, const char *what, void (^fn)(void)) {
            std::this_thread::sleep_for(std::chrono::seconds(delaySec));
            printf("REVIVAL autoverify: %s\n", what);
            fflush(stdout);
            fn();
        };
        step(7, "title keypress (RETURN)",
             ^{ RevivalPushKey(SDLK_RETURN); });
        step(4, "menu confirmation (tap centre)",
             ^{ RevivalPushTap(430, 220); });
        step(3, "confirm (RETURN)", ^{ RevivalPushKey(SDLK_RETURN); });
        step(3, "tap centre", ^{ RevivalPushTap(430, 220); });
        step(3, "move east x2 (KP_6)",
             ^{ RevivalPushKey(SDLK_KP_6); RevivalPushKey(SDLK_KP_6); });
        step(2, "move north (KP_8)", ^{ RevivalPushKey(SDLK_KP_8); });
        step(2, "done", ^{});
    }).detach();
}
#endif // retired in-app drives
