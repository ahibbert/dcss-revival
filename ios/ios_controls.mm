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
//           tap inside the swipe layer is forwarded to the game as a
//           synthetic mouse click, so tap-to-move and menu taps still
//           work in SWIPE mode.
//
// All schemes drive the game exactly the way a keyboard/mouse does: by
// pushing SDL events (SDL_PushEvent). The game's SDL window manager
// translates SDLK_KP_1..9 to CK_NUMPAD_*, i.e. the standard numpad
// movement commands; zoom uses the game's own Ctrl+'=' / Ctrl+'-'
// bindings (CMD_ZOOM_IN / CMD_ZOOM_OUT in cmd-keys.h).
//
// A small always-visible cluster at the bottom-right zooms (+/-),
// toggles the on-screen keyboard (KB), pulls up the bag (🎒), and
// opens settings (⚙). The keyboard toggle exists because upstream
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

#include <SDL.h>

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <thread>

#import "ios_controls.h"

static const double kPi = 3.14159265358979323846;

// REVIVAL panel bridge — implemented in tilesdl.cc in the game (same
// binary; declared here rather than via tilesdl.h, the same way
// ios_main.mm declares crawl_main). Presentation state for the
// sidebar panels; the game applies changes on its own thread.
extern void revival_panels_configure(bool phone_ui, bool bag_ui);
extern void revival_panels_set(bool bag_open, bool stats_open);
extern bool revival_panels_bag_open();
extern bool revival_panels_stats_open();

// Set by RevivalDetectSimFlags when a revival-phonesim flag file is
// present: pretend this device is a phone (956x440 window, compact
// stat strip) so phone-only code paths can be exercised on the iPad.
static bool gPhoneSim = false;
// Set only on phones when revival-portraitsim is consumed. The one-shot
// flag forces portrait for this launch without changing normal rotation.
static bool gPortraitSim = false;
static bool gLandscapeSim = false;
static bool gMoreForce = false;

void RevivalConfigurePanels()
{
    // REVIVAL (iOS portrait): the compact stat strip is phone-only;
    // the bag pull-up applies to both (one consistent behaviour, and
    // the iPad's sidebar grid is still small for fingers).
    CGRect bounds = [UIScreen mainScreen].bounds;
    CGFloat shortSide = MIN(bounds.size.width, bounds.size.height);
    bool phone = shortSide <= 500.0 || gPhoneSim;
    revival_panels_configure(phone, true);
    revival_panels_set(false, false);
    printf("REVIVAL panels: phone_ui=%s bag_ui=yes, both folded\n",
           phone ? "yes" : "no");
    fflush(stdout);
}

// The phone zoom default: upstream renders dungeon tiles at
// tile_cell_pixels * tile_viewport_scale, but on a 440pt-tall phone
// window its layout code shrinks tiles to ~26pt to keep the whole LOS
// on screen. 1.3 gives ~41pt tiles (see the tilesdl.cc REVIVAL patch,
// which stops the layout from shrinking below an explicitly set scale).
static const char *kZoomDefault = "1.3";

// ---------------------------------------------------------------- init --

void RevivalWriteDeviceInit(NSString *crawlDir)
{
    CGRect bounds = [UIScreen mainScreen].bounds;
    // REVIVAL (iOS portrait): use the connected scene's launch
    // orientation when available, with the legacy status-bar value as
    // fallback. iPad stays landscape regardless of its orientation.
    int w = (int)lrint(MAX(bounds.size.width, bounds.size.height));
    int h = (int)lrint(MIN(bounds.size.width, bounds.size.height));
    bool phone = MIN(bounds.size.width, bounds.size.height) <= 500.0;
    UIInterfaceOrientation orientation = UIInterfaceOrientationUnknown;
    if (@available(iOS 13.0, *))
    {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes)
        {
            if ([scene isKindOfClass:[UIWindowScene class]])
            {
                orientation = ((UIWindowScene *)scene).interfaceOrientation;
                break;
            }
        }
    }
    if (orientation == UIInterfaceOrientationUnknown)
        orientation = UIApplication.sharedApplication.statusBarOrientation;
    if (phone && UIInterfaceOrientationIsPortrait(orientation))
    {
        w = (int)lrint(MIN(bounds.size.width, bounds.size.height));
        h = (int)lrint(MAX(bounds.size.width, bounds.size.height));
    }
    if (gPhoneSim)
    {
        w = 956;
        h = 440;
    }
    if (gPortraitSim)
    {
        w = 440;
        h = 956;
    }
    if (gLandscapeSim)
    {
        w = 956;
        h = 440;
    }
    NSString *body = [NSString stringWithFormat:
        @"# Stone Soup Revival — init file, regenerated by the iOS shim\n"
         "# on every launch with this device's launch-orientation point size.\n"
         "# Per-device window sizing lives here so one build fits every\n"
         "# phone and iPad. tile_viewport_scale is the phone zoom\n"
         "# default; adjust in-game with the + / - buttons.\n"
         "tile_window_width = %d\n"
         "tile_window_height = %d\n"
         "tile_cell_pixels = 32\n"
         "tile_viewport_scale = %s\n",
        w, h, kZoomDefault];
    if (gMoreForce)
        body = [body stringByAppendingString:@"force_more_message += .\n"];
    NSString *path = [crawlDir stringByAppendingPathComponent:@"init.txt"];
    [body writeToFile:path atomically:YES encoding:NSUTF8StringEncoding
                error:nil];
    printf("REVIVAL init: window %dx%d tile_viewport_scale %s\n",
           w, h, kZoomDefault);
    fflush(stdout);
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

// One key press: KEYDOWN now, KEYUP shortly after (a real keyboard
// produces both; the game commands on KEYDOWN). The delayed KEYUP runs
// on a helper thread, the pattern the spike shim already used for its
// wake events, so nothing depends on runloop behaviour.
static void RevivalPushKey(SDL_Keycode sym, SDL_Keymod mod = KMOD_NONE)
{
    RevivalPushKeyEvent(sym, mod, SDL_KEYDOWN);
    std::thread([sym, mod] {
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
        RevivalPushKeyEvent(sym, mod, SDL_KEYUP);
    }).detach();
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

// Defined with the controls below: called when the swipe layer is
// about to forward a tap as a click. Returns YES if a sidebar panel
// was pulled up and has just been folded away — the tap is then
// swallowed rather than forwarded (first tap dismisses).
static BOOL RevivalDungeonTap();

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

// The SWIPE layer: owns touches over the dungeon side of the screen.
// Sits at the window origin, so its local coordinates are window
// coordinates, which is what forwarded taps need.
@interface RevivalSwipeView : UIView
@end
@implementation RevivalSwipeView
{
    CGPoint _anchor;
    NSTimeInterval _start;
    BOOL _tracking;
    BOOL _moved;
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (_tracking)
        return;
    UITouch *t = [touches anyObject];
    _anchor = [t locationInView:self];
    _start = [event timestamp];
    _tracking = YES;
    _moved = NO;
    if (RevivalBagOpenOverlay())
        RevivalLogControls([NSString stringWithFormat:
            @"overlay hit: swipe at %.0f,%.0f while bag open",
            _anchor.x, _anchor.y]);
}
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (!_tracking)
        return;
    UITouch *t = [touches anyObject];
    CGPoint p = [t locationInView:self];
    double dx = p.x - _anchor.x;
    double dy = p.y - _anchor.y;
    if (hypot(dx, dy) >= 30.0)
    {
        RevivalPushKey(RevivalKeyForVector(dx, dy));
        _anchor = p;
        _moved = YES;
    }
}
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    if (!_tracking)
        return;
    _tracking = NO;
    if (!_moved && [event timestamp] - _start < 0.35)
    {
        // If a sidebar panel is pulled up, the tap just folds it
        // away instead of reaching the dungeon.
        if (RevivalDungeonTap())
            return;
        UITouch *t = [touches anyObject];
        CGPoint p = [t locationInView:self];
        RevivalPushTap((int)lrint(p.x), (int)lrint(p.y));
    }
}
- (void)touchesCancelled:(NSSet<UITouch *> *)touches
               withEvent:(UIEvent *)event
{
    _tracking = NO;
}
@end

@interface RevivalControls : NSObject
@property (nonatomic, strong) RevivalPassthroughView *pad;
@property (nonatomic, strong) RevivalSwipeView *swipe;
@property (nonatomic, strong) UIButton *kbButton;
@property (nonatomic, strong) UIButton *bagButton;
@property (nonatomic, strong) UIButton *gearButton;
@property (nonatomic, strong) UIButton *stripButton;   // phone only
@property (nonatomic, strong) UIButton *dismissButton; // panel catcher
@property (nonatomic, strong) UIView *settingsDim;
@property (nonatomic, strong) UIView *settingsCard;
@property (nonatomic, strong) NSMutableArray<UIButton *> *schemeButtons;
@property (nonatomic, assign) NSInteger mode; // 0 TAP, 1 PAD, 2 SWIPE
@property (nonatomic, assign) BOOL kbOn;
@property (nonatomic, assign) BOOL bagOpen;    // overlay mirror of game truth
@property (nonatomic, assign) BOOL statsOpen;  // overlay mirror of game truth
@property (nonatomic, assign) BOOL phoneUI;
// REVIVAL (iOS portrait): bounds last observed by the sync timer.
@property (nonatomic, assign) CGSize lastWindowSize;
@property (nonatomic, strong) NSArray<UIView *> *clusterViews;
@property (nonatomic, assign) CGFloat clusterBaseBottom;
@property (nonatomic, assign) CGFloat clusterShift;
@property (nonatomic, assign) UIWindow *hostWindow;
- (instancetype)initWithWindow:(UIWindow *)window;
- (void)relayoutForWindowBounds;
- (void)toggleBag;
- (void)toggleStats;
- (BOOL)dungeonTapped; // folds any open panel; YES if one was open
@end

static std::atomic<bool> gPadActive{false};
static SDL_Keycode gPadKey = SDLK_UNKNOWN;

@implementation RevivalControls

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

    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    // One-time migration (Aydin's ruling, 23 Dec 2026): SWIPE becomes
    // the default scheme. Existing installs may hold his earlier
    // TAP/PAD experiments, so the first launch of this build sets
    // SWIPE outright; after that, whatever the settings panel last
    // chose persists as before.
    if ([defaults objectForKey:@"RevivalSwipeDefaultV1"] == nil)
    {
        _mode = 2;
        [defaults setInteger:2 forKey:kModeKey];
        [defaults setBool:YES forKey:@"RevivalSwipeDefaultV1"];
        [defaults synchronize];
        RevivalLogControls(@"mode default migrated to SWIPE (ruling 23 Dec)");
    }
    else
    {
        _mode = [defaults integerForKey:kModeKey];
        if (_mode < 0 || _mode > 2)
            _mode = 2;
    }

    _phoneUI = (MIN(W, H) <= 500.0);
    _lastWindowSize = bounds.size;

    // Bottom-right cluster, right to left: [⚙] [🎒] [KB] [-] [+].
    // The MOVE: cycling button is gone — scheme lives in settings.
    CGFloat y = H - 34 - 10;
    CGFloat x = W - 10;

    x -= 44;
    _gearButton = [RevivalControls clusterButton:@"⚙"];
    _gearButton.frame = CGRectMake(x, y, 44, 34);
    _gearButton.titleLabel.font = [UIFont systemFontOfSize:17];
    _gearButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                 | UIViewAutoresizingFlexibleTopMargin;
    [_gearButton addTarget:self action:@selector(toggleSettings)
          forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_gearButton];

    x -= 6 + 44;
    _bagButton = [RevivalControls clusterButton:@"🎒"];
    _bagButton.frame = CGRectMake(x, y, 44, 34);
    _bagButton.titleLabel.font = [UIFont systemFontOfSize:17];
    _bagButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                                | UIViewAutoresizingFlexibleTopMargin;
    [_bagButton addTarget:self action:@selector(toggleBag)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_bagButton];

    x -= 6 + 40;
    _kbButton = [RevivalControls clusterButton:@"KB"];
    _kbButton.frame = CGRectMake(x, y, 40, 34);
    _kbButton.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                               | UIViewAutoresizingFlexibleTopMargin;
    [_kbButton addTarget:self action:@selector(toggleKeyboard)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:_kbButton];

    x -= 6 + 34;
    UIButton *zoomOut = [RevivalControls clusterButton:@"-"];
    zoomOut.frame = CGRectMake(x, y, 34, 34);
    zoomOut.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                             | UIViewAutoresizingFlexibleTopMargin;
    [zoomOut addTarget:self action:@selector(zoomOut)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:zoomOut];

    x -= 6 + 34;
    UIButton *zoomIn = [RevivalControls clusterButton:@"+"];
    zoomIn.frame = CGRectMake(x, y, 34, 34);
    zoomIn.autoresizingMask = UIViewAutoresizingFlexibleLeftMargin
                            | UIViewAutoresizingFlexibleTopMargin;
    [zoomIn addTarget:self action:@selector(zoomIn)
        forControlEvents:UIControlEventTouchUpInside];
    [window addSubview:zoomIn];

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
                     _bagButton, _kbButton, zoomOut, zoomIn, nil];
    _clusterBaseBottom = CGRectGetMaxY(zoomIn.frame);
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

    // Panel catcher: while the bag or the full stat panel is up, the
    // first tap on the dungeon side folds them away (and is
    // swallowed). Sits below the pad, so pad steps in PAD mode keep
    // working with a panel open; hidden whenever no panel is open.
    // (In SWIPE mode the swipe layer above it handles taps itself —
    // see RevivalDungeonTap.)
    _dismissButton = [UIButton buttonWithType:UIButtonTypeCustom];
    _dismissButton.frame = CGRectMake(0, 0, W * 0.64, H);
    _dismissButton.backgroundColor = [UIColor clearColor];
    _dismissButton.hidden = YES;
    [_dismissButton addTarget:self action:@selector(dismissPressed)
        forControlEvents:UIControlEventTouchDown];
    [window addSubview:_dismissButton];

    // D-pad: 3x3 grid, bottom-left, gaps pass touches through.
    const CGFloat cell = 56, gap = 5, padSize = 3 * cell + 2 * gap;
    _pad = [[RevivalPassthroughView alloc]
        initWithFrame:CGRectMake(12, H - padSize - 12, padSize, padSize)];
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
                             | UIControlEventTouchCancel];
        [_pad addSubview:b];
    }
    [window addSubview:_pad];

    // Swipe layer over the dungeon side of the screen (the stats /
    // inventory sidebar on the right keeps receiving real touches).
    _swipe = [[RevivalSwipeView alloc]
        initWithFrame:CGRectMake(0, 0, W * 0.64, H)];
    _swipe.backgroundColor = [UIColor clearColor];
    _swipe.autoresizingMask = UIViewAutoresizingFlexibleHeight;
    [window addSubview:_swipe];

    // Stat strip tap target (phone only): a transparent button over
    // the top-right sidebar. It toggles the compact strip <-> full
    // panel; its height follows the state (strip vs full panel) in
    // syncPanelUI. Sits above the game's own sidebar touches.
    if (_phoneUI)
    {
        _stripButton = [UIButton buttonWithType:UIButtonTypeCustom];
        _stripButton.frame = CGRectMake(W * 0.64, 0, W * 0.36, H * 0.30);
        _stripButton.backgroundColor = [UIColor clearColor];
        [_stripButton addTarget:self action:@selector(toggleStats)
            forControlEvents:UIControlEventTouchUpInside];
        [window addSubview:_stripButton];
    }

    [self buildSettingsPanelInWindow:window];

    // The game is the source of truth for panel state (it folds the
    // bag itself when an item is used); mirror it back into the
    // overlay a few times a second.
    [NSTimer scheduledTimerWithTimeInterval:0.4
                                     target:self
                                   selector:@selector(syncFromGame)
                                   userInfo:nil
                                    repeats:YES];

    [self applyMode];
    [self syncPanelUI];
    return self;
}

// ------------------------------------------------------- settings panel --

- (void)buildSettingsPanelInWindow:(UIWindow *)window
{
    CGRect bounds = window.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;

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

    const CGFloat cardW = 340, cardH = 224;
    _settingsCard = [[UIView alloc]
        initWithFrame:CGRectMake((W - cardW) / 2, (H - cardH) / 2,
                                 cardW, cardH)];
    _settingsCard.backgroundColor = [UIColor colorWithWhite:0.10 alpha:0.97];
    _settingsCard.layer.cornerRadius = 14;
    _settingsCard.layer.borderWidth = 1;
    _settingsCard.layer.borderColor = [[UIColor whiteColor]
                                       colorWithAlphaComponent:0.25].CGColor;
    _settingsCard.hidden = YES;
    [window addSubview:_settingsCard];

    UILabel *title = [[UILabel alloc]
        initWithFrame:CGRectMake(0, 14, cardW, 22)];
    title.text = @"Movement controls";
    title.textColor = [UIColor whiteColor];
    title.font = [UIFont systemFontOfSize:16 weight:UIFontWeightSemibold];
    title.textAlignment = NSTextAlignmentCenter;
    [_settingsCard addSubview:title];

    UILabel *note = [[UILabel alloc]
        initWithFrame:CGRectMake(16, 38, cardW - 32, 30)];
    note.text = @"How Spike takes his steps. Swipe is the default — "
                @"change it here any time.";
    note.textColor = [[UIColor whiteColor] colorWithAlphaComponent:0.65];
    note.font = [UIFont systemFontOfSize:11];
    note.textAlignment = NSTextAlignmentCenter;
    note.numberOfLines = 2;
    [_settingsCard addSubview:note];

    static NSString *const kNames[3] = { @"Tap", @"Pad", @"Swipe" };
    // REVIVAL: direct ivar assignment bypasses the strong property's setter
    // under MRC, so retain the collection for the controller's lifetime.
    _schemeButtons = [[NSMutableArray alloc] init];
    const CGFloat bw = 96, bh = 52, gap = 10;
    CGFloat startX = (cardW - (3 * bw + 2 * gap)) / 2;
    for (int i = 0; i < 3; i++)
    {
        UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
        b.frame = CGRectMake(startX + i * (bw + gap), 78, bw, bh);
        [b setTitle:kNames[i] forState:UIControlStateNormal];
        [b setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
        b.titleLabel.font = [UIFont systemFontOfSize:15
                                             weight:UIFontWeightSemibold];
        b.layer.cornerRadius = 10;
        b.layer.borderWidth = 1;
        b.tag = i;
        [b addTarget:self action:@selector(schemeChosen:)
            forControlEvents:UIControlEventTouchUpInside];
        [_settingsCard addSubview:b];
        [_schemeButtons addObject:b];
    }

    UIButton *done = [UIButton buttonWithType:UIButtonTypeCustom];
    done.frame = CGRectMake(16, cardH - 56, cardW - 32, 42);
    done.backgroundColor = [[UIColor whiteColor] colorWithAlphaComponent:0.12];
    [done setTitle:@"Done" forState:UIControlStateNormal];
    [done setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    done.titleLabel.font = [UIFont systemFontOfSize:15
                                            weight:UIFontWeightSemibold];
    done.layer.cornerRadius = 10;
    [done addTarget:self action:@selector(closeSettings)
        forControlEvents:UIControlEventTouchUpInside];
    [_settingsCard addSubview:done];

    [self refreshSchemeHighlight];
}

- (void)refreshSchemeHighlight
{
    for (UIButton *b in _schemeButtons)
    {
        BOOL selected = (b.tag == _mode);
        b.backgroundColor = [[UIColor whiteColor]
            colorWithAlphaComponent:selected ? 0.22 : 0.07];
        b.layer.borderColor = [[UIColor whiteColor]
            colorWithAlphaComponent:selected ? 0.95 : 0.30].CGColor;
    }
}

- (void)toggleSettings
{
    BOOL show = _settingsCard.hidden;
    _settingsDim.hidden = !show;
    _settingsCard.hidden = !show;
    if (show)
        [self refreshSchemeHighlight];
    RevivalLogControls(show ? @"settings open" : @"settings closed");
}

- (void)closeSettings
{
    _settingsDim.hidden = YES;
    _settingsCard.hidden = YES;
}

- (void)schemeChosen:(UIButton *)sender
{
    [self setMode:sender.tag];
    [self closeSettings];
}

- (void)setMode:(NSInteger)mode
{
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
    _bagButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:_bagOpen ? 0.95 : 0.35].CGColor;
    _bagButton.backgroundColor = [[UIColor blackColor]
        colorWithAlphaComponent:_bagOpen ? 0.70 : 0.45];
    // REVIVAL: let inventory cells receive UIKit touches while the bag is
    // open. tilesdl handles dungeon-side dismissal using rendered geometry.
    _dismissButton.hidden = _bagOpen || !_statsOpen;
    _swipe.hidden = _bagOpen;
    CGRect bounds = _hostWindow.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;
    if (_stripButton)
    {
        CGRect f = _stripButton.frame;
        if (H > W)
        {
            f = CGRectMake(0, 0, W, _statsOpen ? 228 : 88);
        }
        else
        {
            f = CGRectMake(W * 0.64, 0, W * 0.36,
                           H * (_statsOpen ? 0.52 : 0.30));
        }
        _stripButton.frame = f;
        _stripButton.hidden = _bagOpen;
    }
    RevivalLogControls([NSString stringWithFormat:
        @"panel hit geometry bag=%d window=%.0fx%.0f swipe=%@ dismiss=%@ strip=%@",
        _bagOpen ? 1 : 0, W, H, NSStringFromCGRect(_swipe.frame),
        NSStringFromCGRect(_dismissButton.frame),
        _stripButton ? NSStringFromCGRect(_stripButton.frame) : @"none"]);
}

- (void)relayoutForWindowBounds
{
    CGRect bounds = _hostWindow.bounds;
    CGFloat W = bounds.size.width;
    CGFloat H = bounds.size.height;
    BOOL portrait = H > W;
    _phoneUI = (MIN(W, H) <= 500.0);
    _lastWindowSize = bounds.size;

    // REVIVAL (iOS portrait): the game owns the full-width portrait
    // dungeon band; the strip button is above this layer in z-order.
    _swipe.frame = CGRectMake(0, 0, portrait ? W : W * 0.64, H);
    _dismissButton.frame = CGRectMake(0, 0, portrait ? W : W * 0.64, H);
    [self syncPanelUI];

    _settingsDim.frame = bounds;
    for (UIView *subview in _settingsDim.subviews)
        subview.frame = bounds;
    CGSize cardSize = _settingsCard.frame.size;
    _settingsCard.frame = CGRectMake((W - cardSize.width) / 2,
                                     (H - cardSize.height) / 2,
                                     cardSize.width, cardSize.height);

    // REVIVAL (iOS portrait): reset keyboard avoidance before using
    // the resized cluster's current zoom-in button as its new baseline.
    if (fabs(_clusterShift) >= 0.5)
        for (UIView *view in _clusterViews)
        {
            CGRect frame = view.frame;
            frame.origin.y -= _clusterShift;
            view.frame = frame;
        }
    _clusterShift = 0;
    UIView *zoomIn = _clusterViews.lastObject;
    _clusterBaseBottom = CGRectGetMaxY(zoomIn.frame);

    RevivalLogControls([NSString stringWithFormat:
        @"relayout window %.0fx%.0f phone_ui=%s",
        W, H, _phoneUI ? "yes" : "no"]);
}

- (void)syncFromGame
{
    CGSize size = _hostWindow.bounds.size;
    if (!CGSizeEqualToSize(size, _lastWindowSize))
        [self relayoutForWindowBounds];
    BOOL bag = revival_panels_bag_open();
    BOOL stats = revival_panels_stats_open();
    if (bag != _bagOpen || stats != _statsOpen)
    {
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
    _bagOpen = !_bagOpen;
    [self pushPanelState];
    [self syncPanelUI];
    RevivalLogControls(_bagOpen ? @"bag pulled up" : @"bag folded away");
}

- (void)toggleStats
{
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

- (void)applyMode
{
    static NSString *const kNames[3] = { @"TAP", @"PAD", @"SWIPE" };
    _pad.hidden = (_mode != 1);
    _swipe.hidden = (_mode != 2);
    RevivalLogControls([NSString stringWithFormat:@"mode=%@", kNames[_mode]]);
}

- (void)zoomIn
{
    // The game's own bindings: Ctrl+'=' / Ctrl+'+' = CMD_ZOOM_IN.
    RevivalPushKey(SDLK_EQUALS, KMOD_CTRL);
    RevivalLogControls(@"zoom in");
}

- (void)zoomOut
{
    RevivalPushKey(SDLK_MINUS, KMOD_CTRL);
    RevivalLogControls(@"zoom out");
}

// Move the whole cluster so its bottom edge rests 8pt above
// kbTop (window coordinates), or back to its base position when
// kbTop is 0. Only the delta from the last applied shift moves, so
// repeated notifications stay exact.
- (void)shiftClusterForKeyboardTop:(CGFloat)kbTop
{
    CGFloat want = 0;
    if (kbTop > 0 && kbTop - 8 < _clusterBaseBottom)
        want = (kbTop - 8) - _clusterBaseBottom;
    CGFloat dy = want - _clusterShift;
    if (fabs(dy) < 0.5)
        return;
    for (UIView *v in _clusterViews)
    {
        CGRect f = v.frame;
        f.origin.y += dy;
        v.frame = f;
    }
    _clusterShift = want;
}

- (void)keyboardWillShow:(NSNotification *)note
{
    _kbOn = YES;
    _kbButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:0.9].CGColor;
    CGRect kb = [note.userInfo[UIKeyboardFrameEndUserInfoKey]
                    CGRectValue];
    CGRect inWindow = [_hostWindow convertRect:kb fromWindow:nil];
    // A floating keyboard that does not cover the cluster needs
    // no avoidance.
    if (_clusterViews.firstObject
        && !CGRectIntersectsRect(inWindow,
                                 _clusterViews.firstObject.frame))
        return;
    [self shiftClusterForKeyboardTop:CGRectGetMinY(inWindow)];
}

- (void)keyboardWillHide:(NSNotification *)note
{
    _kbOn = NO;
    _kbButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:0.35].CGColor;
    [self shiftClusterForKeyboardTop:0];
}

- (void)toggleKeyboard
{
    // _kbOn is synced with the real keyboard by the WillShow /
    // WillHide observers, so this decision is right even when the
    // keyboard was raised by someone else. The optimistic flip
    // below keeps the toggle live if a notification is ever missed;
    // the notification then re-syncs to the same state.
    if (_kbOn)
        SDL_StopTextInput();
    else
        SDL_StartTextInput();
    _kbOn = !_kbOn;
    _kbButton.layer.borderColor = [[UIColor whiteColor]
        colorWithAlphaComponent:_kbOn ? 0.9 : 0.35].CGColor;
    RevivalLogControls(_kbOn ? @"keyboard shown" : @"keyboard hidden");
}

- (void)padDown:(UIButton *)sender
{
    SDL_Keycode key = (SDL_Keycode)sender.tag;
    gPadKey = key;
    gPadActive = true;
    RevivalPushKey(key);
    // Hold-to-repeat, like holding a movement key on a desktop:
    // first repeat after 380ms, then every 130ms while held.
    std::thread([key] {
        std::this_thread::sleep_for(std::chrono::milliseconds(380));
        while (gPadActive && gPadKey == key)
        {
            RevivalPushKey(key);
            std::this_thread::sleep_for(std::chrono::milliseconds(130));
        }
    }).detach();
}

- (void)padUp:(UIButton *)sender
{
    if (gPadKey == (SDL_Keycode)sender.tag)
        gPadActive = false;
}

@end

static RevivalControls *gControls = nil;

// Swipe-layer tap hook (declared near the top of this file).
static BOOL RevivalDungeonTap()
{
    return gControls ? [gControls dungeonTapped] : NO;
}

static BOOL RevivalBagOpenOverlay()
{
    return gControls ? gControls.bagOpen : NO;
}

void RevivalInstallControlsAsync(NSString *crawlDir)
{
    gControlsLogPath = [crawlDir stringByAppendingPathComponent:
                        @"revival-controls.log"];
    std::thread([] {
        for (int i = 0; i < 120 && !gControls; i++)
        {
            std::this_thread::sleep_for(std::chrono::milliseconds(500));
            dispatch_sync(dispatch_get_main_queue(), ^{
                if (gControls)
                    return;
                UIWindow *win = nil;
                for (UIScene *scene in [UIApplication sharedApplication]
                                        .connectedScenes)
                {
                    if (![scene isKindOfClass:[UIWindowScene class]])
                        continue;
                    for (UIWindow *w in [(UIWindowScene *)scene windows])
                    {
                        if (w.bounds.size.width > 100)
                        {
                            win = w;
                            break;
                        }
                    }
                    if (win)
                        break;
                }
                if (!win)
                {
                    for (UIWindow *w in [UIApplication sharedApplication]
                                        .windows)
                    {
                        if (w.bounds.size.width > 100)
                        {
                            win = w;
                            break;
                        }
                    }
                }
                if (!win)
                    return;
                gControls = [[RevivalControls alloc] initWithWindow:win];
                printf("REVIVAL controls installed\n");
                fflush(stdout);
            });
        }
    }).detach();
}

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
        printf("REVIVAL phonesim: simulating phone geometry (956x440, "
               "compact stat strip) on this device\n");
        fflush(stdout);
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
            printf("REVIVAL portraitsim: forcing portrait phone launch "
                   "(440x956)\n");
            fflush(stdout);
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
            printf("REVIVAL landscapesim: forcing landscape phone launch "
                   "(956x440)\n");
            fflush(stdout);
        }
    }

    NSString *moreFlag = [crawlDir stringByAppendingPathComponent:
                          @"revival-moreforce"];
    if ([fm fileExistsAtPath:moreFlag])
    {
        [fm removeItemAtPath:moreFlag error:nil]; // one-shot
        gMoreForce = true;
        printf("REVIVAL moreforce: adding force_more_message += . to init\n");
        fflush(stdout);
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
