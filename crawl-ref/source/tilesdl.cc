#include "AppHdr.h"
#ifdef REVIVAL_IOS
#include "RevivalMore.h"
#endif
#ifdef REVIVAL_IOS
#include "RevivalMovement.h"
#include "RevivalPanelGeometry.h"
#include "RevivalPopupLayout.h"
#include "RevivalAim.h"
#endif

#include <atomic> // REVIVAL: panel presentation state (below)
#include <chrono>
#include <mutex>

#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
#define REVIVAL_DIAGNOSTIC(...) printf(__VA_ARGS__)
#else
#define REVIVAL_DIAGNOSTIC(...) ((void)0)
#endif

#ifdef USE_TILE_LOCAL

#include "tilesdl.h"
#include "../../ios/ios_stage1_trace.h"
#include "RevivalBagLayout.h"

#include "ability.h"
#include "artefact.h"
#include "cio.h"
#include "command.h"
#include "coord.h"
#include "env.h"
#include "files.h"
#include "glwrapper.h"
#include "initfile.h" // REVIVAL: SysEnv for the portrait layout log
#include "libutil.h"
#include "map-knowledge.h"
#include "menu.h"
#include "message.h"
#include "mon-util.h"
#include "options.h"
#include "output.h"
#include "player.h"
#include "state.h"
#include "rltiles/tiledef-dngn.h"
#include "rltiles/tiledef-gui.h"
#include "rltiles/tiledef-main.h"
#include "tilefont.h"
#ifdef REVIVAL_IOS
#include "tilebuf.h"
#include "stringutil.h"
extern void RevivalDismissBagKeyboard();
#endif
#include "tilereg-abl.h"
#include "tilereg-cmd.h"
#include "tilereg-crt.h"
#include "tilereg-dgn.h"
#include "tilereg-doll.h"
#include "tilereg.h"
#include "tilereg-inv.h"
#include "tilereg-map.h"
#include "tilereg-mem.h"
#include "tilereg-mon.h"
#include "tilereg-msg.h"
#include "tilereg-skl.h"
#include "tilereg-spl.h"
#include "tilereg-stat.h"
#include "tilereg-tab.h"
#include "tilereg-text.h"
#include "tileview.h"
#include "travel.h"
#include "ui.h"
#include "unwind.h"
#include "version.h"
#include "viewgeom.h"
#include "view.h"
#include "windowmanager.h"

#ifdef __ANDROID__
# include "syscalls.h"
#endif

#ifdef TARGET_OS_WINDOWS
# include <windows.h>
#endif

// Default Screen Settings
// width, height, map, crt, stat, msg, tip, lbl
#ifndef __ANDROID__
static int _screen_sizes[4][8] =
{
    // Default
    {1024, 700, 3, 15, 16, 14, 15, 14},
    // Eee PC 900+
    {1024, 600, 2, 14, 14, 12, 13, 12},
    // Small screen
    {800, 600, 2, 14, 11, 12, 13, 12},
    // Eee PC
    {800, 480, 2, 13, 12, 10, 13, 11}
};
#else
// Extra values for viewport and map scale
// width, height, map, crt, stat, msg, tip, lbl, view scale, map scale
static int _screen_sizes[5][10] =
{
    {800, 800, 1, 15, 17, 17, 15, 15, 148, 74},
    {720, 720, 1, 13, 15, 15, 13, 13, 132, 66},
    {640, 640, 1, 12, 14, 14, 12, 12, 120, 60},
    {540, 540, 1, 10, 12, 12, 10, 10, 100, 50},
    {480, 480, 1, 9, 11, 11, 9, 9, 90, 45}
};
#endif

HiDPIState display_density(1,1,1);

TilesFramework tiles;


/**
 * Update the DPI, e.g. after a window move.
 *
 * @return whether the ratio changed.
 */
bool HiDPIState::update(int ndevice, int nlogical, int ngame_scale)
{
    HiDPIState old = *this;
    game_scale = ngame_scale;
    nlogical = apply_game_scale(nlogical);
    // sanity check: should be impossible for this to happen without changing
    // code.
    ASSERT(nlogical != 0);
    if (nlogical == ndevice)
        logical = device = 1;
    else
    {
        device = ndevice;
        logical = nlogical;
    }

    // check if the ratios remain the same.
    // yes, this is kind of a dumb way to do it.
    return (old.device * 100 / old.logical) != (device * 100 / logical);
}

TilesFramework::TilesFramework() :
    m_windowsz(1024, 768),
    m_fullscreen(false),
    m_need_redraw(false),
    m_active_layer(LAYER_CRT),
    m_mouse(-1, -1),
    m_last_tick_redraw(0)
{
}

TilesFramework::~TilesFramework()
{
}

bool TilesFramework::fonts_initialized()
{
    // TODO should in principle check the m_fonts vector as well
    return m_crt_font && m_msg_font && m_stat_font && m_tip_font && m_lbl_font
        && m_glyph_font;
}

static void _init_consoles()
{
#ifdef TARGET_OS_WINDOWS
    // Windows has an annoying habit of disconnecting GUI apps from
    // consoles at startup, and insisting that console apps start with
    // consoles.
    //
    // We build tiles as a GUI app, so we work around this by
    // reconnecting ourselves to the parent process's console (if
    // any), on capable systems.

    // The AttachConsole() function is XP/2003 Server and up, so we
    // need to do the GetModuleHandle()/GetProcAddress() dance.
    typedef BOOL (WINAPI *ac_func)(DWORD);
    ac_func attach_console = (ac_func)(void *)GetProcAddress(
        GetModuleHandle(TEXT("kernel32.dll")), "AttachConsole");

    if (attach_console)
    {
        // Direct output to the console if it isn't already directed
        // somewhere.

        // Grab our parent's console (if any), unless we somehow
        // already have a console.
        attach_console((DWORD)-1); // ATTACH_PARENT_PROCESS

        // FIXME: this overrides redirection.
        //
        // We can get the current stdout/stderr handles with
        // GetStdHandle, but we can't check their validity by
        // comparing against either INVALID_HANDLE_VALUE or 0 ...
        freopen("CONOUT$", "wb", stdout);
        freopen("CONOUT$", "wb", stderr);
    }
#endif
}

static void _shutdown_console()
{
#ifdef TARGET_OS_WINDOWS
    typedef BOOL (WINAPI *fc_func)();
    fc_func free_console = (fc_func)(void *)GetProcAddress(
        GetModuleHandle(TEXT("kernel32.dll")), "FreeConsole");
    if (free_console)
        free_console();
#endif
}
void TilesFramework::shutdown()
{
    delete m_region_tile;
    delete m_region_stat;
    delete m_region_msg;
    delete m_region_map;
    delete m_region_tab;
    delete m_region_inv;
    delete m_region_abl;
    delete m_region_spl;
    delete m_region_mem;
    delete m_region_mon;
    delete m_region_cmd;
    delete m_region_cmd_meta;
    delete m_region_cmd_map;
    delete m_region_crt;

    m_region_tile  = nullptr;
    m_region_stat  = nullptr;
    m_region_msg   = nullptr;
    m_region_map   = nullptr;
    m_region_tab   = nullptr;
    m_region_inv   = nullptr;
    m_region_abl   = nullptr;
    m_region_spl   = nullptr;
    m_region_mem   = nullptr;
    m_region_mon   = nullptr;
    m_region_cmd   = nullptr;
    m_region_cmd_meta = nullptr;
    m_region_cmd_map  = nullptr;
    m_region_crt   = nullptr;

    for (tab_iterator it = m_tabs.begin(); it != m_tabs.end(); ++it)
        delete it->second;

    m_tabs.clear();

    for (Layer &layer : m_layers)
        layer.m_regions.clear();

    for (font_info &font : m_fonts)
    {
        delete font.font;
        font.font = nullptr;
    }

    delete m_image;

    GLStateManager::shutdown();
    WindowManager::shutdown();

    _shutdown_console();
}

void TilesFramework::draw_doll_edit()
{
    DollEditRegion reg(m_image, m_msg_font);
    reg.run();
}

void TilesFramework::set_map_display(const bool display)
{
#ifdef REVIVAL_IOS
    revival_movement::context().interrupt();
    const bool leaving = m_map_mode_enabled && !display;
    if (leaving)
    {
        m_revival_bag_layout.row_offset = m_revival_map_row;
        revival_aim::context().set_presented(m_revival_before_map_presented);
    }
#else
    if (!display && !tiles.is_using_small_layout() && m_region_tab)
        m_region_tab->activate_tab(TAB_ITEM);
#endif
    m_map_mode_enabled = display;
    do_layout(); // recalculate the viewport setup for zoom levels
#ifdef REVIVAL_IOS
    // Switching in and out of the small layout can reset the tab to 0.
    if (leaving && m_revival_layout_bag_open && m_region_tab
        && m_revival_map_tab >= 0 && m_revival_map_tab < m_region_tab->num_tabs()
        && m_revival_map_tab != m_region_tab->active_tab())
        m_region_tab->activate_tab(m_revival_map_tab);
#endif
    redraw_screen(false);
    update_screen();
}

bool TilesFramework::get_map_display()
{
    return m_map_mode_enabled;
}

void TilesFramework::do_map_display()
{
#ifdef REVIVAL_IOS
    revival_movement::context().interrupt();
    m_revival_map_row = m_revival_bag_layout.row_offset;
    m_revival_map_tab = m_region_tab ? m_region_tab->active_tab() : -1;
    m_revival_before_map_presented = revival_aim::context().presented();
    revival_aim::context().set_presented(true);
#endif
    m_map_mode_enabled = true;
    do_layout(); // recalculate the viewport setup for zoom levels
    redraw_screen(false);
    update_screen();
#ifndef REVIVAL_IOS
    if (!tiles.is_using_small_layout() && m_region_tab)
        m_region_tab->activate_tab(TAB_NAVIGATION);
#endif
}

void TilesFramework::calculate_default_options()
{
    // Find which set of _screen_sizes to use.
    // TODO: this whole thing needs refactoring for code clarity
    int auto_size = 0;
    int num_screen_sizes = ARRAYSZ(_screen_sizes);
    do
    {
#ifndef __ANDROID__
        if (m_windowsz.x >= _screen_sizes[auto_size][0]
            && m_windowsz.y >= _screen_sizes[auto_size][1])
#else
        // In android we define screen sizes from 480 to 800. Bigger screens
        // are adjusted with the game scale. E.g. A 1920x1080 device would use:
        //     * game scale  => 2
        //     * screen size => 540x540 (usually it can be rotated)
        int adjust_scale = 1;
        int ref_display_size = jni_ref_display_size();
        if (Options.game_scale == ref_display_size/960+1)
            adjust_scale = Options.game_scale;
        if (ref_display_size >= (_screen_sizes[auto_size][0]*adjust_scale))
#endif
        {
            break;
        }
    }
    while (++auto_size < num_screen_sizes - 1);

    m_map_pixels = Options.tile_map_pixels;
    // Auto pick map and font sizes if option is zero.
    // XX this macro is silly
#define AUTO(x,y) (x = (x) ? (x) : _screen_sizes[auto_size][(y)])
    AUTO(m_map_pixels, 2);
    AUTO(Options.tile_font_crt_size, 3);
    AUTO(Options.tile_font_stat_size, 4);
    AUTO(Options.tile_font_msg_size, 5);
    AUTO(Options.tile_font_tip_size, 6);
    AUTO(Options.tile_font_lbl_size, 7);
# ifdef __ANDROID__
    if (Options.tile_viewport_scale == 0)
        Options.tile_viewport_scale = fixedp<int,100>::from_scaled(_screen_sizes[auto_size][8]);
    if (Options.tile_map_scale == 0)
        Options.tile_map_scale = fixedp<int,100>::from_scaled(_screen_sizes[auto_size][9]);
# endif
#undef AUTO

    m_tab_margin = Options.tile_font_lbl_size + 4;
}

bool TilesFramework::initialise()
{
    if (crawl_state.tiles_disabled)
        return true;
    _init_consoles();

    const char *icon_name =
#ifdef DATA_DIR_PATH
    DATA_DIR_PATH
#endif
    "dat/tiles/stone_soup_icon-512x512.png";

    string title = string(CRAWL " ") + Version::Long;

    // Do our initialization here.

    // Create an instance of UIWrapper for the library we were compiled for
    WindowManager::create();
    if (!wm)
        return false;

    // Initialize the wrapper
    // hidpi initialization happens here
    if (!wm->init(&m_windowsz))
        return false;

    wm->set_window_title(title.c_str());
    wm->set_window_icon(icon_name);

    // Copy over constants that need to have been set by the wrapper
    m_screen_width = wm->screen_width();
    m_screen_height = wm->screen_height();

    GLStateManager::init();

    // TODO: what is the minimal startup here needed so that an error dialog
    // can be shown on not found files?

    m_image = new ImageManager();

    // If the window size is less than the view height, the textures will
    // have to be shrunk. If this isn't the case, then don't create mipmaps,
    // as this appears to make things blurry on some users machines.
    bool need_mips = (m_windowsz.y < 32 * VIEW_MIN_HEIGHT);
    if (!m_image->load_textures(need_mips))
        return false;
    REVIVAL_STAGE1_MARK("tiles initialise: textures loaded");

    calculate_default_options();

    m_crt_font    = load_font(Options.tile_font_crt_file.c_str(),
                              Options.tile_font_crt_size, true);
    m_msg_font    = load_font(Options.tile_font_msg_file.c_str(),
                              Options.tile_font_msg_size, true);
    m_stat_font   = load_font(Options.tile_font_stat_file.c_str(),
                              Options.tile_font_stat_size, true);
    m_tip_font    = load_font(Options.tile_font_tip_file.c_str(),
                              Options.tile_font_tip_size, true);
    m_lbl_font    = load_font(Options.tile_font_lbl_file.c_str(),
                              Options.tile_font_lbl_size, true);
    // XX separate option?
    m_glyph_font  = load_font(Options.tile_font_crt_file.c_str(),
                              Options.tile_font_crt_size, true, false);

    if (!fonts_initialized())
        return false;
    REVIVAL_STAGE1_MARK("tiles initialise: fonts loaded");

    const auto font = tiles.is_using_small_layout() ? m_crt_font : m_lbl_font;
    m_init = TileRegionInit(m_image, font, Options.tile_sidebar_pixels,
                            Options.tile_sidebar_pixels);
    m_region_tile = new DungeonRegion(m_init);
    m_region_tab  = new TabbedRegion(m_init);
    m_region_inv  = new InventoryRegion(m_init);
    m_region_spl  = new SpellRegion(m_init);
    m_region_mem  = new MemoriseRegion(m_init);
    m_region_abl  = new AbilityRegion(m_init);
    m_region_mon  = new MonsterRegion(m_init);
    m_region_skl  = new SkillRegion(m_init);
    m_region_cmd  = new CommandRegion(m_init, ct_action_commands,
                                      ARRAYSZ(ct_action_commands));
    m_region_cmd_meta = new CommandRegion(m_init, ct_system_commands,
                                          ARRAYSZ(ct_system_commands),
                                          "System Commands",
                                          "Execute system commands");
    m_region_cmd_map = new CommandRegion(m_init, ct_map_commands,
                                         ARRAYSZ(ct_map_commands),
                                         "Navigation", "Navigate around map");

    TAB_ITEM    = m_region_tab->push_tab_region(m_region_inv, TILEG_TAB_ITEM);
    TAB_SPELL   = m_region_tab->push_tab_region(m_region_spl, TILEG_TAB_SPELL);
    m_region_tab->push_tab_region(m_region_mem, TILEG_TAB_MEMORISE);
    TAB_ABILITY = m_region_tab->push_tab_region(m_region_abl, TILEG_TAB_ABILITY);
    m_region_tab->push_tab_region(m_region_mon, TILEG_TAB_MONSTER);
    m_region_tab->push_tab_region(m_region_skl, TILEG_TAB_SKILL);
    TAB_COMMAND = m_region_tab->push_tab_region(m_region_cmd, TILEG_TAB_COMMAND);
    m_region_tab->push_tab_region(m_region_cmd_meta,
                                  TILEG_TAB_COMMAND2);
    TAB_NAVIGATION = m_region_tab->push_tab_region(m_region_cmd_map,
                                                   TILEG_TAB_NAVIGATION);
    m_region_tab->activate_tab(TAB_ITEM);

    m_region_msg  = new MessageRegion(m_msg_font);
    m_region_stat = new StatRegion(m_stat_font);
    m_region_crt  = new CRTRegion(m_crt_font);

    m_layers[LAYER_NORMAL].m_regions.push_back(m_region_tile);
    m_layers[LAYER_NORMAL].m_regions.push_back(m_region_msg);
    m_layers[LAYER_NORMAL].m_regions.push_back(m_region_stat);
    m_layers[LAYER_NORMAL].m_regions.push_back(m_region_tab);

    m_layers[LAYER_CRT].m_regions.push_back(m_region_crt);
    REVIVAL_STAGE1_MARK("tiles initialise: regions created");

    cgotoxy(1, 1, GOTO_CRT);

    resize();
    REVIVAL_DIAGNOSTIC("REVIVAL layout: windowsz %dx%d crt %dx%d portrait %d\n",
                       m_windowsz.x, m_windowsz.y, m_region_crt->wx, m_region_crt->wy,
                       revival_portrait() ? 1 : 0);

    REVIVAL_STAGE1_MARK("tiles initialise: complete");
    return true;
}

void TilesFramework::reconfigure_fonts()
{
    // call this if DPI changes to regenerate the font
    for (auto finfo : m_fonts)
        finfo.font->configure_font();
}

FontWrapper* TilesFramework::load_font(const char *font_file, int font_size,
                              bool default_on_fail, bool use_cached)
{
    if (use_cached)
        for (unsigned int i = 0; i < m_fonts.size(); i++)
        {
            font_info &finfo = m_fonts[i];
            if (finfo.name == font_file && finfo.size == font_size)
                return finfo.font;
        }

    FontWrapper *font = FontWrapper::create();

    if (!font->load_font(font_file, font_size))
    {
        delete font;
        if (default_on_fail)
        {
            // TODO: this never happens because load_font will die on a missing
            // font file. This setup needs to be smoothed out, but also maybe
            // MONOSPACE_FONT needs to be validated first.
            mprf(MSGCH_ERROR, "Couldn't find font '%s', falling back on '%s'",
                                            font_file, MONOSPACED_FONT);
            return load_font(MONOSPACED_FONT, 12, false);
        }
        else
            return nullptr;
    }

    font_info finfo;
    finfo.font = font;
    finfo.name = font_file;
    finfo.size = font_size;
    m_fonts.push_back(finfo);

    return font;
}
void TilesFramework::load_dungeon(const crawl_view_buffer &vbuf,
                                  const coord_def &gc)
{
    m_active_layer = LAYER_NORMAL;

    if (m_region_tile)
        m_region_tile->load_dungeon(vbuf, gc);

    if (m_region_map)
    {
        int ox = m_region_tile->mx/2;
        int oy = m_region_tile->my/2;
        coord_def win_start(gc.x - ox, gc.y - oy);
        coord_def win_end(gc.x + ox + 1, gc.y + oy + 1);
        m_region_map->set_window(win_start, win_end);
    }
}

void TilesFramework::load_dungeon(const coord_def &cen)
{
    unwind_var<coord_def> viewp(crawl_view.viewp, cen - crawl_view.viewhalfsz);
    unwind_var<coord_def> vgrdc(crawl_view.vgrdc, cen);
    unwind_var<coord_def> vlos1(crawl_view.vlos1);
    unwind_var<coord_def> vlos2(crawl_view.vlos2);

    crawl_view.calc_vlos();
    viewwindow(false);
    tiles.place_cursor(CURSOR_MAP, cen);
}

bool TilesFramework::update_dpi()
{
    if (crawl_state.tiles_disabled)
        return false;
    if (wm->init_hidpi())
    {
        reconfigure_fonts();
        return true;
    }
    return false;
}

void TilesFramework::resize()
{
    update_dpi();
    calculate_default_options();
    do_layout();
    ui::resize(m_windowsz.x, m_windowsz.y);
    if (wm)
        wm->resize(m_windowsz);
}

void TilesFramework::resize_event(int w, int h)
{
    m_windowsz.x = display_density.apply_game_scale(w);
    m_windowsz.y = display_density.apply_game_scale(h);
    // TODO: does order of this call matter? This is based on a previous
    // version where it was called from outside this function.
    ui::resize(m_windowsz.x, m_windowsz.y);

    update_dpi();
    calculate_default_options();
    do_layout();
    wm->resize(m_windowsz);
}

#ifdef REVIVAL_IOS
bool TilesFramework::revival_sheet_active() const
{
    return m_active_layer == LAYER_NORMAL && m_revival_layout_bag_open
        && m_revival_bag_layout.mode != revival_bag_layout::bag_mode::ordinary;
}

int TilesFramework::revival_sheet_mouse(wm_mouse_event &event)
{
    using namespace revival_bag_layout;
    auto &sheet = m_revival_bag_layout;
    const int x = event.px, y = event.py;
    const control hit = toolbar_hit(sheet, m_revival_layout_keyboard_visible, x, y);
    if (event.event == wm_mouse_event::MOVE)
    {
        if (hit != m_revival_toolbar_press)
            m_revival_toolbar_press = control::none;
        return 0;
    }
    if (event.event == wm_mouse_event::RELEASE)
    {
        const control pressed = m_revival_toolbar_press;
        m_revival_toolbar_press = control::none;
        m_revival_sheet_release = false;
        if (pressed != hit || event.button != wm_mouse_event::LEFT)
            return 0;
        if (hit == control::close)
            revival_close_bag();
        else if (hit == control::keyboard)
            RevivalDismissBagKeyboard();
        else if (hit == control::up || hit == control::down)
        {
            const int delta = hit == control::up ? -1 : 1;
            sheet.row_offset = max(0, min(sheet.logical_rows - sheet.visible_rows,
                                          sheet.row_offset + delta));
            m_region_tab->place(sheet.sheet_x, sheet.clip_y - sheet.row_offset * 44);
            set_need_redraw();
        }
        return 0;
    }
    if (event.event != wm_mouse_event::PRESS)
        return 0;
    m_revival_sheet_release = true;
    m_revival_toolbar_press = control::none;
    if (event.button == wm_mouse_event::LEFT && hit != control::none)
    {
        m_revival_toolbar_press = hit;
        return 0;
    }
    if (!contains_content(sheet, x, y))
    {
        // A tap outside the sheet is not an explicit close choice. Only
        // the Close toolbar button or the native bag toggle may fold it.
        return 0;
    }
    if (!m_region_tab || !m_region_tab->inside(x, y))
        return 0;
    // The actual region and child already have the scrolled screen origin.
    // Keep the stock press, item checks, prompts and command return values.
    const int before = m_region_tab->active_tab();
    const int key = m_region_tab->handle_mouse(event);
    if (revival_sheet_active() && before != m_region_tab->active_tab())
    {
        sheet.row_offset = 0;
        m_region_tab->place(sheet.sheet_x, sheet.clip_y);
        set_need_redraw();
    }
    if (key == CK_NO_KEY || !key)
        return 0;
    return key;
}
#endif

int TilesFramework::handle_mouse(wm_mouse_event &event)
{
    const bool revival_bag_open = !m_map_mode_enabled && revival_panels_bag_open();
    // REVIVAL: trace real game-side mouse routing while diagnosing bag taps.
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    const bool revival_tab_inside = m_region_tab
        && m_region_tab->inside(event.px, event.py);
    const bool revival_dungeon_inside = m_region_tile
        && m_region_tile->inside(event.px, event.py);
    if (revival_bag_open && event.event == wm_mouse_event::PRESS)
        REVIVAL_DIAGNOSTIC("REVIVAL bag mouse: px=%d py=%d button=%d active=%d tab=%d "
                           "tab_inside=%d dungeon_inside=%d\n", event.px, event.py,
                           event.button, m_active_layer,
                           m_region_tab ? m_region_tab->active_tab() : -1,
                           revival_tab_inside ? 1 : 0, revival_dungeon_inside ? 1 : 0);
#endif

    // REVIVAL (iOS): a pending modal wait (more / prompt / yesno) owns
    // every left/right press. The region loop below can execute an
    // inventory item's default action synchronously (tile_item_use);
    // doing that inside a modal getch wedges the game: the wait
    // discards the resulting key, and any follow-up prompt the action
    // raises waits for input with the bag already folded away.
    // Resolve the modal first, returning exactly what the modal
    // fall-through branch near the end of this function returns when
    // no region produces a key, and never let regions see the press.
    if ((mouse_control::current_mode() == MOUSE_MODE_MORE
         || mouse_control::current_mode() == MOUSE_MODE_PROMPT
         || mouse_control::current_mode() == MOUSE_MODE_YESNO)
        && event.event == wm_mouse_event::PRESS
        && (event.button == wm_mouse_event::LEFT
            || event.button == wm_mouse_event::RIGHT))
    {
        REVIVAL_DIAGNOSTIC("REVIVAL modal guard: press during modal wait; resolving modal\n");
#ifdef REVIVAL_IOS
        if (revival_sheet_active())
        {
            m_revival_sheet_release = true;
            m_revival_toolbar_press = revival_bag_layout::control::none;
        }
#endif
        return event.button == wm_mouse_event::LEFT
               ? CK_MOUSE_CLICK : CK_MOUSE_CMD;
    }

#ifdef REVIVAL_IOS
    if (event.event == wm_mouse_event::PRESS)
    {
        m_revival_sheet_release = false;
        m_revival_toolbar_press = revival_bag_layout::control::none;
    }
    if (revival_sheet_active() && mouse_control::current_mode() == MOUSE_MODE_COMMAND
        && !m_map_mode_enabled)
        return revival_sheet_mouse(event);
    if (event.event == wm_mouse_event::MOVE && m_revival_sheet_release)
    {
        m_revival_toolbar_press = revival_bag_layout::control::none;
        return 0;
    }
    if (event.event == wm_mouse_event::RELEASE && m_revival_sheet_release)
    {
        m_revival_sheet_release = false;
        m_revival_toolbar_press = revival_bag_layout::control::none;
        return 0;
    }
#endif

    // REVIVAL (iOS): remember whether this press lands on the pulled-up
    // bag grid, for the item-action trace below. The bag itself stays
    // up after an item action (Aydin ruling, 24 Dec): it folds only
    // on a deliberate close (bag tab toggle or a dungeon tap).
    const bool revival_press_in_bag = revival_bag_open
        && m_active_layer == LAYER_NORMAL
        && event.event == wm_mouse_event::PRESS
        && event.button == wm_mouse_event::LEFT
        && m_region_tab
        && m_region_tab->active_tab() == TAB_ITEM
        && m_region_tab->inside(event.px, event.py);

    // Note: the mouse event goes to all regions in the active layer because
    // we want to be able to start some GUI event (e.g. far viewing) and
    // stop if it moves to another region.
    int return_key = 0;
    for (int i = m_layers[m_active_layer].m_regions.size() - 1; i >= 0 ; --i)
    {
        Region *region = m_layers[m_active_layer].m_regions[i];
#ifdef REVIVAL_IOS
        if (region == m_region_tab && (m_map_mode_enabled || revival_sheet_active()))
            continue;
#endif
        const bool bag_panel_press = revival_bag_open
            && m_active_layer == LAYER_NORMAL
            && event.event == wm_mouse_event::PRESS
            && ((region == m_region_tab
                 && m_region_tab->inside(event.px, event.py))
                || revival_extracted_panel_inside(region, event.px, event.py));
        // TODO enne - what if two regions give a key?
        return_key = region->handle_mouse(event);
        // break after first key handled; to (a) prevent UI cues from
        // interfering with one another and (b) make popups work nicely :D
        if (return_key)
            break;
        // Extracted panels sit above the dungeon. A panel press belongs to
        // that panel even when its child has no command to return.
        if (bag_panel_press)
            return 0;
    }
    // more popup botching - i want the top layer to return a key (to prevent
    // other layers from trying to handle mouse event) and then return zero
    // anyway
    if (return_key == CK_NO_KEY)
        return 0;

    // Let regions take priority in any mouse mode.
    if (return_key)
    {
        // REVIVAL (iOS): the press used/selected a bag item (paging and
        // tab switches return CK_NO_KEY, converted to 0 above, so they
        // keep the bag up). The item action has already happened inside
        // the region's handler. The bag STAYS UP behind it: Aydin ruled
        // (24 Dec) that the inventory remains open until he closes it
        // deliberately (bag tab toggle, or a dungeon tap via the
        // dismissal branch above). An earlier version folded the bag
    // here after every item action, which read in play as the
    // inventory hiding after every tap. Other screen taps also do not
    // dismiss it; closing is reserved for an explicit Close or bag toggle.
        if (revival_press_in_bag)
        {
            REVIVAL_DIAGNOSTIC("REVIVAL bag mouse: item action key=%d at %d,%d; bag stays open\n",
                               return_key, event.px, event.py);
        }
        return return_key;
    }

    // Handle "more" mode globally here, rather than duplicate across regions.
    if ((mouse_control::current_mode() == MOUSE_MODE_MORE
         || mouse_control::current_mode() == MOUSE_MODE_PROMPT
         || mouse_control::current_mode() == MOUSE_MODE_YESNO)
        && event.event == wm_mouse_event::PRESS)
    {
        if (event.button == wm_mouse_event::LEFT)
            return CK_MOUSE_CLICK;
        else if (event.button == wm_mouse_event::RIGHT)
            return CK_MOUSE_CMD;
    }

    return 0;
}

static unsigned int _timer_callback(unsigned int ticks, void *param)
{
    UNUSED(ticks, param);


    return 0;
}

int TilesFramework::getch_ck()
{
    static bool traced_getch = false;
    if (!traced_getch)
    {
        traced_getch = true;
        REVIVAL_STAGE1_MARK("getch_ck entry");
    }
#ifdef REVIVAL_IOS
    revival_movement::ready_scope native_ready;
#endif
    wm_event event;
    cursor_loc last_redraw_loc = m_cur_loc;

    int key = 0;

    // Don't update tool tips etc. in targeting mode.
    const bool mouse_target_mode
                = (mouse_control::current_mode() == MOUSE_MODE_TARGET_PATH
                   || mouse_control::current_mode() == MOUSE_MODE_TARGET_DIR);

    const unsigned int ticks_per_screen_redraw = Options.tile_update_rate;


    m_tooltip.clear();
    m_region_msg->alt_text().clear();
    string prev_msg_alt_text = "";

    if (need_redraw())
        redraw();

    // REVIVAL (iOS): apply any sidebar panel change the touch overlay
    // requested (bag pull-up, stat strip expand/collapse).
    revival_apply_panels();

    while (!key)
    {
        revival_apply_panels();

        if (crawl_state.seen_hups)
            return ESCAPE;

        unsigned int ticks = 0;

#ifdef REVIVAL_IOS
        const bool native_eligible = revival_movement::context().slot
            && mouse_control::current_mode() == MOUSE_MODE_COMMAND
            && !ui::has_layout() && m_active_layer == LAYER_NORMAL
            && !m_map_mode_enabled && crawl_state.game_started
            && crawl_state.need_save && !crawl_state.saving_game
            && !crawl_state.seen_hups && !crawl_state.title_screen;
#ifdef REVIVAL_STAGE1_TRACE
        static bool traceEligibilityInitialized = false;
        static bool traceLastEligibility = false;
        if (!traceEligibilityInitialized || native_eligible != traceLastEligibility)
        {
            traceEligibilityInitialized = true;
            traceLastEligibility = native_eligible;
            char line[192];
            snprintf(line, sizeof(line),
                "swipe eligibility ready=%d slot=%d mode=%d layout=%d layer=%d map=%d game=%d need_save=%d saving=%d hups=%d title=%d",
                native_eligible ? 1 : 0, revival_movement::context().slot ? 1 : 0,
                mouse_control::current_mode(), ui::has_layout() ? 1 : 0,
                static_cast<int>(m_active_layer), m_map_mode_enabled ? 1 : 0,
                crawl_state.game_started ? 1 : 0, crawl_state.need_save ? 1 : 0,
                crawl_state.saving_game ? 1 : 0, crawl_state.seen_hups ? 1 : 0,
                crawl_state.title_screen ? 1 : 0);
            REVIVAL_STAGE1_MARK(line);
        }
#endif
        revival_movement::context().ready(native_eligible);
#endif
        if (wm->wait_event(&event, INT_MAX))
        {
#ifdef REVIVAL_IOS
            if (event.type == WME_CUSTOMEVENT
                && event.custom.code == revival_aim::event_code)
                continue;
            if (event.type == WME_CUSTOMEVENT
                && event.custom.code == revival_more::event_code)
            {
                const auto token = reinterpret_cast<uintptr_t>(event.custom.data2);
                const bool eligible = mouse_control::current_mode() == MOUSE_MODE_MORE
                    && !crawl_state.seen_hups;
                if (!event.custom.data1 && revival_more::context().dequeue(token, eligible))
                    return revival_more::sentinel;
                continue; // Never reach the timer callback or inventory/mouse routing.
            }
            if (event.type == WME_CUSTOMEVENT
                && event.custom.code == revival_movement::event_code)
            {
                const auto token = reinterpret_cast<uintptr_t>(event.custom.data2);
                const auto payload = reinterpret_cast<uintptr_t>(event.custom.data1);
                const int direction = static_cast<int>(payload & revival_movement::direction_mask);
                const auto repeat = payload & ~revival_movement::direction_mask;
                // Keys match SDLWrapper's unmodified SDLK_KP_1..9 translation,
                // including Pad centre (wait); existing user keymaps still apply.
                static const int keypad[] = { CK_NO_KEY, CK_NUMPAD_1, CK_NUMPAD_2,
                    CK_NUMPAD_3, CK_NUMPAD_4, CK_NUMPAD_5, CK_NUMPAD_6,
                    CK_NUMPAD_7, CK_NUMPAD_8, CK_NUMPAD_9 };
                const bool eligible_now = revival_movement::context().slot
                    && mouse_control::current_mode() == MOUSE_MODE_COMMAND
                    && !ui::has_layout() && m_active_layer == LAYER_NORMAL
                    && !m_map_mode_enabled && crawl_state.game_started
                    && crawl_state.need_save && !crawl_state.saving_game
                    && !crawl_state.seen_hups && !crawl_state.title_screen;
                const bool can_emit = revival_movement::context().can_emit(token);
                const bool accepted = direction >= 1 && direction <= 9
                    && revival_movement::context().consume(token, eligible_now, repeat);
#ifdef REVIVAL_STAGE1_TRACE
                static unsigned int tracedConsumes = 0;
                if (tracedConsumes < 100)
                {
                    ++tracedConsumes;
                    char line[160];
                    snprintf(line, sizeof(line),
                        "swipe consume token=%llu snapshot=%llu slot=%d eligible=%d can_emit=%d accepted=%d direction=%d",
                        (unsigned long long)token,
                        (unsigned long long)revival_movement::context().snapshot(),
                        revival_movement::context().slot ? 1 : 0,
                        eligible_now ? 1 : 0, can_emit ? 1 : 0,
                        accepted ? 1 : 0, direction);
                    REVIVAL_STAGE1_MARK(line);
                }
#endif
                if (accepted)
                    return keypad[direction];
                continue;
            }
#endif
            ticks = wm->get_ticks();
            if (!mouse_target_mode && event.type != WME_CUSTOMEVENT)
            {
                tiles.clear_text_tags(TAG_CELL_DESC);
                m_region_msg->alt_text().clear();
            }

            // These WME_* events are also handled, at different times, by a
            // similar bit of code in ui.cc. Roughly, this handling is used
            // during the main game display, and the ui.cc loop is used in the
            // main menu and when there are ui elements on top.
            // TODO: consolidate as much as possible

            switch (event.type)
            {
            case WME_ACTIVEEVENT:
                // When game gains focus back then set mod state clean
                // to get rid of stupid Windows/SDL bug with Alt-Tab.
                if (event.active.gain != 0)
                {
                    wm->set_mod_state(TILES_MOD_NONE);
                    set_need_redraw();
                }
                break;
            case WME_KEYDOWN:
                key        = event.key.keysym.sym;
                m_region_tile->place_cursor(CURSOR_MOUSE, NO_CURSOR);

                // If you hit a key, disable tooltips until the mouse
                // is moved again.
                m_show_tooltip = false;
                wm->remove_timer(m_tooltip_timer_id);
                break;

            case WME_KEYUP:
                m_show_tooltip = false;
                wm->remove_timer(m_tooltip_timer_id);
                break;

            case WME_MOUSEMOTION:
                {
                    // For consecutive mouse events, ignore all but the last,
                    // since these can come in faster than crawl can redraw.
                    if (wm->next_event_is(WME_MOUSEMOTION))
                        continue;

#ifdef REVIVAL_IOS
                    if (m_revival_sheet_release
                        || (revival_sheet_active()
                            && mouse_control::current_mode() == MOUSE_MODE_COMMAND
                            && !m_map_mode_enabled))
                    {
                        m_cur_loc.reg = nullptr;
                        m_show_tooltip = false;
                        m_tooltip.clear();
                        key = handle_mouse(event.mouse_event);
                        break;
                    }
#endif
                    // Record mouse pos for tooltip timer
                    m_mouse.x = event.mouse_event.px;
                    m_mouse.y = event.mouse_event.py;

                    // Find the new mouse location
                    m_cur_loc.reg = nullptr;
                    for (Region *reg : m_layers[m_active_layer].m_regions)
                    {
                        // inside() can return false here for DungeonRegion
                        // order is important: either way, cx and cy need to be set
                        if (reg->mouse_pos(m_mouse.x, m_mouse.y, m_cur_loc.cx, m_cur_loc.cy)
                            && reg->inside(m_mouse.x, m_mouse.y)) {
                            m_cur_loc.reg = reg;
                            m_cur_loc.mode = mouse_control::current_mode();
                            break;
                        }
                    }

                    // If the mouse has left a region, clear any cursors left behind
                    // handle_mouse() is called after this, since it might place cursors
                    if (m_cur_loc.reg != last_redraw_loc.reg)
                    {
                        for (int i = 0; i < CURSOR_MAX; i++)
                            tiles.place_cursor((cursor_type)i, NO_CURSOR);
                    }

                    key = handle_mouse(event.mouse_event);

                    // update_alt_text() handlers may depend on data set in handle_mouse() handler
                    m_region_msg->alt_text().clear();
                    if (m_cur_loc.reg)
                        m_cur_loc.reg->update_alt_text(m_region_msg->alt_text());
                    if (prev_msg_alt_text != m_region_msg->alt_text())
                    {
                        prev_msg_alt_text = m_region_msg->alt_text();
                        set_need_redraw();
                    }

                    wm->remove_timer(m_tooltip_timer_id);
                    m_tooltip_timer_id = wm->set_timer(Options.tile_tooltip_ms, &_timer_callback);
                    m_show_tooltip = false;
                }
               break;

            case WME_MOUSEBUTTONUP:
            case WME_MOUSEBUTTONDOWN:
                key = handle_mouse(event.mouse_event);
                break;

            case WME_QUIT:
#ifdef REVIVAL_IOS
                revival_movement::context().interrupt();
#endif
                crawl_state.seen_hups++;
                return ESCAPE;

            case WME_RESIZE:
                resize_event(event.resize.w, event.resize.h);
                set_need_redraw();
                return CK_REDRAW;

            case WME_MOVE:
                if (update_dpi())
                {
                    resize();
                    set_need_redraw();
                    return CK_REDRAW;
                }
                // intentional fallthrough
            case WME_EXPOSE:
                set_need_redraw();
                // AFAIK no need to return CK_REDRAW, as resize() hasn't been called
                break;

            case WME_CUSTOMEVENT:
            default:
                // This is only used to refresh the tooltip.
                m_show_tooltip = true;
                break;
            }
        }

        if (!mouse_target_mode)
        {
            if (m_show_tooltip)
            {
                tiles.clear_text_tags(TAG_CELL_DESC);
                if (Options.tile_tooltip_ms > 0 && m_tooltip.empty())
                {
                    for (Region *reg : m_layers[m_active_layer].m_regions)
                    {
#ifdef REVIVAL_IOS
                        if (revival_sheet_active())
                            break;
#endif
                        if (!reg->inside(m_mouse.x, m_mouse.y))
                            continue;
                        if (reg->update_tip_text(m_tooltip))
                        {
                            set_need_redraw();
                            break;
                        }
                    }
                }
            }
            else
            {
                if (last_redraw_loc != m_cur_loc)
                    set_need_redraw();

                m_tooltip.clear();
            }

            if (need_redraw()
                || ticks > m_last_tick_redraw
                   && ticks - m_last_tick_redraw > ticks_per_screen_redraw)
            {
                last_redraw_loc = m_cur_loc;
                redraw();
            }
        }
    }

    // We got some input, so we'll probably have to redraw something.
    set_need_redraw();

    return key;
}

static const int map_margin      = 2;
static const int map_stat_margin = 4;
static const int min_stat_height = 13;
static const int min_inv_height  = 4;
static const int max_inv_height  = 8;
static const int max_mon_height  = 3;

// ------------------------------------------------------------------
// REVIVAL (iOS): sidebar panel presentation state.
//
// Directed by Aydin's hands-on play (23 Dec 2026): the inventory bag
// grid is too small to use comfortably and the stat panel shows far
// more than he needs moment to moment. So on his devices the sidebar
// becomes two pull-up panels over a compact default state:
//
//   * Bag: the tab region (inventory grid and friends) is collapsed
//     to zero height until the overlay's bag button pulls it up. When
//     up, its cells are drawn at REVIVAL_BAG_CELL_PX so items are
//     finger-sized. Using/selecting an item folds it away again
//     (see handle_mouse), as does a dungeon tap (overlay-side).
//   * Stats (phone-sized screens only): the stat region collapses to
//     a compact strip — HP, MP and status lights, the lethal facts —
//     printed by a matching branch in output.cc's print_stats. A tap
//     on the strip expands the full panel.
//
// The iOS overlay (ios_controls.mm) owns the buttons and writes this
// state through revival_panels_set(); the writes are atomic because
// overlay callbacks run on the UIKit thread. The game applies pending
// changes on its own thread in getch_ck (revival_apply_panels), the
// same context zoom_dungeon relayouts from. Presentation only: no
// game data, saves or rules are affected.
// ------------------------------------------------------------------

static std::atomic<bool> s_revival_phone_ui{false};
static std::atomic<bool> s_revival_bag_ui{false};
static std::atomic<bool> s_revival_bag_open{false};
static std::atomic<bool> s_revival_stats_open{false};
static std::atomic<bool> s_revival_panels_dirty{false};
static std::atomic<bool> s_revival_aiming{false};
static std::atomic<bool> s_revival_game_active{false};
struct revival_control_geometry
{
    double aspect = 0;
    double safe_top = 0;
    double safe_bottom = 0;
    double cluster_top = 0;
    double safe_left = 0;
    double safe_right = 0;
    double keyboard_x = 0;
    double keyboard_y = 0;
    double keyboard_width = 0;
    double keyboard_height = 0;
    bool keyboard_visible = false;
    bool valid = false;
};
static std::mutex s_revival_control_geometry_mutex;
static revival_control_geometry s_revival_control_geometry;
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
static std::atomic<int64_t> s_revival_panel_request_us{0};

static int64_t revival_now_us()
{
    return std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
#endif

// Tab/inventory cell size (px) while the bag is pulled up.
static const int REVIVAL_BAG_CELL_PX = 44;
// Compact stat strip: height in text lines (HP, MP, then up to three
// lines of status lights) and width in characters.
static const int REVIVAL_STRIP_LINES = 5;
static const int REVIVAL_STRIP_CHARS = 26;

void revival_panels_configure(bool phone_ui, bool bag_ui)
{
    s_revival_phone_ui = phone_ui;
    s_revival_bag_ui = bag_ui;
    s_revival_bag_open = false;
    s_revival_stats_open = false;
    s_revival_panels_dirty = false;
}

extern "C" bool revival_autoverify_item_cell(int *x, int *y)
{
    return x && y && tiles.revival_first_item_center(*x, *y);
}

extern "C" bool revival_autoverify_item_cell_at(int n, int *x, int *y,
                                                   char *desc, int desc_sz)
{
    if (!x || !y || !desc || desc_sz <= 0)
        return false;
    string name;
    if (!tiles.revival_item_center_at(n, *x, *y, name))
        return false;
    snprintf(desc, desc_sz, "%s", name.c_str());
    return true;
}

void revival_panels_set(bool bag_open, bool stats_open)
{
    if (s_revival_bag_open != bag_open || s_revival_stats_open != stats_open)
    {
        s_revival_bag_open = bag_open;
        s_revival_stats_open = stats_open;
        s_revival_panels_dirty = true;
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
        const int64_t now = revival_now_us();
        s_revival_panel_request_us = now;
        REVIVAL_DIAGNOSTIC("REVIVAL bag timing: request bag=%d stats=%d t=%lldus\n",
                           bag_open ? 1 : 0, stats_open ? 1 : 0,
                           static_cast<long long>(now));
#endif
    }
}

bool revival_panels_bag_open()
{
    return s_revival_bag_ui && s_revival_bag_open;
}

bool revival_panels_stats_open()
{
    return s_revival_phone_ui && s_revival_stats_open;
}

bool revival_game_in_progress()
{
    return s_revival_game_active.load();
}

bool revival_publish_control_geometry(double aspect, double safe_top,
                                      double safe_bottom,
                                      double cluster_top, double safe_left,
                                      double safe_right, double keyboard_x,
                                      double keyboard_y, double keyboard_width,
                                      double keyboard_height, bool keyboard_visible)
{
    std::lock_guard<std::mutex> lock(s_revival_control_geometry_mutex);
    const bool valid = std::isfinite(aspect) && std::isfinite(safe_top)
        && std::isfinite(safe_bottom)
        && std::isfinite(cluster_top) && std::isfinite(safe_left)
        && std::isfinite(safe_right) && std::isfinite(keyboard_x)
        && std::isfinite(keyboard_y) && std::isfinite(keyboard_width)
        && std::isfinite(keyboard_height) && aspect > 0
        && safe_top >= 0 && safe_bottom >= 0 && cluster_top >= 0
        && safe_left >= 0 && safe_right >= 0
        && (!keyboard_visible || (keyboard_width > 0 && keyboard_height > 0));
    const revival_control_geometry next = {aspect, safe_top, safe_bottom, cluster_top,
        safe_left, safe_right, keyboard_x, keyboard_y, keyboard_width,
        keyboard_height, keyboard_visible, valid};
    const bool changed = next.valid != s_revival_control_geometry.valid
        || next.aspect != s_revival_control_geometry.aspect
        || next.safe_top != s_revival_control_geometry.safe_top
        || next.safe_bottom != s_revival_control_geometry.safe_bottom
        || next.cluster_top != s_revival_control_geometry.cluster_top
        || next.safe_left != s_revival_control_geometry.safe_left
        || next.safe_right != s_revival_control_geometry.safe_right
        || next.keyboard_x != s_revival_control_geometry.keyboard_x
        || next.keyboard_y != s_revival_control_geometry.keyboard_y
        || next.keyboard_width != s_revival_control_geometry.keyboard_width
        || next.keyboard_height != s_revival_control_geometry.keyboard_height
        || next.keyboard_visible != s_revival_control_geometry.keyboard_visible;
    s_revival_control_geometry = next;
    // Only the first pending geometry update needs to enqueue a wake. Further
    // updates are covered by the same dirty state and the next layout pass.
    bool wants_geometry = s_revival_bag_open || s_revival_aiming;
#ifdef REVIVAL_IOS
    // A late native inset after rotation can also change the zoom cap
    // with the bag closed. Coalesce it into the existing layout wake.
    wants_geometry |= s_revival_bag_ui || revival_aim::context().presented();
#endif
    return changed && wants_geometry
        && !s_revival_panels_dirty.exchange(true);
}

static revival_bag_layout::usable_area _revival_capture_bag_geometry(
    int normal_bottom, int width, int height)
{
    revival_control_geometry geometry;
    {
        std::lock_guard<std::mutex> lock(s_revival_control_geometry_mutex);
        geometry = s_revival_control_geometry;
    }
    return revival_bag_layout::capture(width, height, normal_bottom,
        geometry.aspect, geometry.safe_top, geometry.safe_bottom, geometry.cluster_top,
        geometry.safe_left, geometry.safe_right, geometry.keyboard_x,
        geometry.keyboard_y, geometry.keyboard_width, geometry.keyboard_height,
        geometry.keyboard_visible, geometry.valid);
}

#ifdef REVIVAL_IOS
bool revival_popup_safe_bounds(int width, int height, int *left, int *top,
                               int *right, int *bottom)
{
    if (!left || !top || !right || !bottom || width <= 0 || height <= 0)
        return false;

    revival_control_geometry geometry;
    {
        std::lock_guard<std::mutex> lock(s_revival_control_geometry_mutex);
        geometry = s_revival_control_geometry;
    }
    const auto bounds = revival_popup_layout::safe_bounds(
        width, height, geometry.safe_top, geometry.safe_bottom,
        geometry.safe_left, geometry.safe_right, geometry.cluster_top,
        geometry.valid && std::fabs(geometry.aspect
            - static_cast<double>(width) / height) <= 0.02);
    if (!bounds.valid)
        return false;
    *left = bounds.left;
    *top = bounds.top;
    *right = bounds.right;
    *bottom = bounds.bottom;
    return true;
}
#endif

int revival_tab_cell_px(int fallback)
{
    return revival_panels_bag_open() ? REVIVAL_BAG_CELL_PX : fallback;
}

bool TilesFramework::revival_bag_inside(int px, int py) const
{
#ifdef REVIVAL_IOS
    if (m_revival_layout_bag_open
        && m_revival_bag_layout.mode != revival_bag_layout::bag_mode::ordinary)
    {
        return revival_bag_layout::toolbar_hit(m_revival_bag_layout,
            m_revival_layout_keyboard_visible, px, py)
                != revival_bag_layout::control::none
            || revival_bag_layout::contains_content(m_revival_bag_layout, px, py);
    }
#endif
    if (m_region_tab && m_region_tab->inside(px, py))
        return true;
    for (const auto &tab : m_tabs)
        if (tab.second && tab.second->inside(px, py))
            return true;
    return false;
}

bool TilesFramework::revival_extracted_panel_inside(Region *region,
                                                     int px, int py) const
{
    for (const auto &tab : m_tabs)
        if (tab.second == region && tab.second->inside(px, py))
            return true;
    return false;
}

// True when the bag UI exists and the bag is currently folded away.
// REVIVAL (iOS portrait): stack the phone stat band above the dungeon.
bool TilesFramework::revival_portrait() const
{
    return s_revival_phone_ui && m_windowsz.x < m_windowsz.y;
}

bool TilesFramework::revival_stats_compact() const
{
    return m_revival_layout_stats_compact;
}

bool TilesFramework::revival_compute_stats_compact() const
{
    if (!s_revival_phone_ui)
        return false;
    if (!m_revival_layout_stats_open)
        return true;

    if (!revival_portrait() && m_revival_layout_bag_open
        && m_region_stat && m_region_stat->dy > 0
        && m_region_msg && m_region_msg->dy > 0)
    {
        const int expanded_height = min_stat_height * m_region_stat->dy;
        const int compact_height = REVIVAL_STRIP_LINES * m_region_stat->dy;
        const int min_message = m_region_msg->grid_height_to_pixels(Options.msg_min_height);
        if (m_windowsz.y - expanded_height - min_message < 6 * REVIVAL_BAG_CELL_PX
            && m_windowsz.y - compact_height - min_message >= 2 * REVIVAL_BAG_CELL_PX)
            return true;
    }

    // Keep six finger-sized rows available in portrait when the requested
    // expanded stats plus message and UIKit control exclusions would starve
    // the open bag. Use the stat font's actual line height.
    if (revival_portrait() && m_revival_layout_bag_open
        && m_region_stat && m_region_stat->dy > 0
        && m_region_msg && m_region_msg->dy > 0
        && m_region_tile && m_region_tile->dy > 0
        && m_windowsz.x > 0 && m_windowsz.y > 0)
    {
        const int stat_height = min_stat_height * m_region_stat->dy;
        const int layout_height = m_windowsz.y - stat_height;
        const int min_msg_h = m_region_msg->grid_height_to_pixels(Options.msg_min_height);
        const int max_msg_h = m_region_msg->grid_height_to_pixels(Options.msg_max_height);
        const int max_tile_h = m_region_tile->grid_height_to_pixels(
            max(Options.view_max_height, ENV_SHOW_DIAMETER));
        const fixedp<> scale = m_map_mode_enabled ? Options.tile_map_scale
                                                   : Options.tile_viewport_scale;
        bool overlay = Options.tile_force_overlay;
        int divider;
        if (max_tile_h + min_msg_h <= layout_height && !overlay)
            divider = max(max_tile_h, layout_height - max_msg_h);
        else
        {
            const int available = (layout_height - (overlay ? 0 : min_msg_h))
                / m_region_tile->dy;
            if (available < ENV_SHOW_DIAMETER && scale <= 1.0)
                overlay = true;
            divider = overlay ? layout_height : layout_height - min_msg_h;
        }
        if (overlay)
            divider = layout_height;
        int message_height = layout_height - divider;
        message_height = message_height / m_region_msg->dy * m_region_msg->dy;
        divider = layout_height - message_height;
        const int bag_top = stat_height + (overlay ? min_msg_h : 0);
        const int normal_bottom = overlay ? m_windowsz.y : stat_height + divider;
        const int bottom = min(normal_bottom, m_revival_layout_bag_bottom);
        if (!revival_bag_layout::fits_rows(bag_top, bottom, REVIVAL_BAG_CELL_PX, 6))
            return true;
    }
    return false;
}

static int _revival_stat_lines()
{
    return tiles.revival_stats_compact() ? REVIVAL_STRIP_LINES : min_stat_height;
}

#ifdef REVIVAL_IOS
bool TilesFramework::revival_set_aiming(bool aiming)
{
    const bool old = s_revival_aiming.exchange(aiming);
    // Nested popups invalidate action tickets, but the gameplay buttons
    // must stay out of the way for the lifetime of the outer targeter.
    revival_aim::context().set_presented(aiming || m_map_mode_enabled);
    if (old != aiming)
    {
        do_layout();
        redraw_screen();
    }
    return old;
}

bool TilesFramework::revival_target_mouse(wm_mouse_event &event)
{
    // A press outside the visible map must not select the previous cursor,
    // dismiss the underlying bag or reach an inventory action.
    if (!s_revival_aiming || !revival_aim::context().has_room()
        || !m_region_tile || event.px < 0
        || event.px >= m_region_tile->tile_iw || event.py < m_revival_dungeon_top
        || event.py >= m_revival_dungeon_top + m_region_tile->tile_ih)
        return false;
    if (m_revival_message_overlay && m_region_msg
        && event.py < m_region_msg->sy + m_region_msg->my * m_region_msg->dy)
        return false;
    const int result = m_region_tile->handle_mouse(event);
    return result == CK_MOUSE_MOVE || result == CK_MOUSE_CLICK;
}
#endif

void TilesFramework::revival_apply_panels()
{
    if (!m_region_tab || !m_region_stat)
        return;
    // Menus (CRT layer) keep their own display; the change applies
    // when the main display is back, like a resize would.
    if (m_active_layer != LAYER_NORMAL)
        return;
    if (!s_revival_panels_dirty.exchange(false))
        return;
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    const int64_t requested = s_revival_panel_request_us.load();
    const int64_t apply_start = revival_now_us();
#endif
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    REVIVAL_DIAGNOSTIC("REVIVAL bag timing: apply delay=%lldus\n",
                       static_cast<long long>(apply_start - requested));
    const int64_t layout_start = revival_now_us();
#endif
    do_layout();
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    const int64_t layout_end = revival_now_us();
#endif
    redraw_screen();
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    const int64_t redraw_end = revival_now_us();
#endif
    update_screen();
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    const int64_t update_end = revival_now_us();
    REVIVAL_DIAGNOSTIC("REVIVAL bag timing: layout=%lldus redraw=%lldus update=%lldus total=%lldus\n",
                       static_cast<long long>(layout_end - layout_start),
                       static_cast<long long>(redraw_end - layout_end),
                       static_cast<long long>(update_end - redraw_end),
                       static_cast<long long>(update_end - apply_start));
#endif
}

void TilesFramework::revival_close_bag()
{
    // Called on the game thread for explicit bag-toggle or sheet-Close
    // actions only. Item, dungeon, and outside-sheet taps leave it open.
    s_revival_bag_open = false;
    s_revival_panels_dirty = false;
    do_layout();
    redraw_screen();
    update_screen();
}

bool TilesFramework::revival_first_item_center(int &x, int &y) const
{
    if (!m_region_tab)
        return false;
    auto *inventory = dynamic_cast<InventoryRegion *>(
        m_region_tab->get_tab_region(TAB_ITEM));
    return inventory && inventory->first_item_center(x, y);
}

bool TilesFramework::revival_item_center_at(int n, int &x, int &y,
                                             string &desc) const
{
    if (!m_region_tab)
        return false;
    auto *inventory = dynamic_cast<InventoryRegion *>(
        m_region_tab->get_tab_region(TAB_ITEM));
    return inventory && inventory->item_center_at(n, x, y, desc);
}

static int round_up_to_multiple(int a, int b)
{
    int m = a % b;
    return m == 0 ? a : a + b-m;
}

#ifdef REVIVAL_IOS
// The plane has an odd number of cells with the player in the middle.
// Count only whole cells between the two screen edges: just dividing the
// free height by six can leave half a row clipped at each edge.
static int _revival_zoom_limit(int height, int top, int bottom, int minimum)
{
    top = max(0, top);
    bottom = min(height, bottom);
    for (int cell = (bottom - top) / 6; cell > minimum; --cell)
    {
        const int plane = round_up_to_multiple(height, 2 * cell) + cell;
        const int offset = (plane - height) / 2;
        const int first = (top + offset + cell - 1) / cell;
        const int end = (bottom + offset) / cell;
        if (end - first >= 6)
            return cell;
    }
    return minimum;
}
#endif

/**
 * Calculates and sets the layout of the main game screen, based on the
 * available screen estate (window or screensize) and options.
 */
void TilesFramework::do_layout()
{
    /**
     * XXX: don't layout unless we're in a game / arena
     * this is to prevent layout code from accessing `you` while it's invalid.
     */
    if (in_headless_mode()
        || !species::is_valid(you.species))
    {
        /* HACK: some code called while loading the game calls mprf(), so even
         * if we're not ready to do an actual layout, we should still give the
         * message region a size, to prevent a crash. */
        if (m_region_msg)
        {
            m_region_msg->place(0, 0, 0);
            m_region_msg->resize_to_fit(10000, 10000);
        }
        return;
    }

    // Latch panel requests and control geometry once for this layout. The
    // usable bottom then stays stable across every sizing and placement pass.
#ifdef REVIVAL_IOS
    m_revival_toolbar_press = revival_bag_layout::control::none;
    m_show_tooltip = false;
    m_tooltip.clear();
#endif
    // Only the presentation changes. Restore both original panel choices
    // as soon as the targeting scope ends.
    bool aiming = s_revival_aiming.load();
#ifdef REVIVAL_IOS
    aiming |= m_map_mode_enabled;
#endif
    // The pulled-up bag is persistent presentation state while commands and
    // prompts run. Map mode still temporarily owns the full screen; leaving
    // it restores the bag from the persistent panel state.
    m_revival_layout_bag_open = !m_map_mode_enabled && revival_panels_bag_open();
    m_revival_layout_stats_open = !m_map_mode_enabled && revival_panels_stats_open();

    // View size in pixels is ((dx, dy) * crawl_view.viewsz)
    const fixedp<> scale = m_map_mode_enabled ? Options.tile_map_scale
                                              : Options.tile_viewport_scale;
    ASSERT(scale > 0.0);
    m_region_tile->dx = static_cast<int>(Options.tile_cell_pixels * scale);
    m_region_tile->dy = static_cast<int>(Options.tile_cell_pixels * scale);
#ifdef REVIVAL_IOS
    m_region_tile->dx = m_region_tile->dy = max(1, m_region_tile->dy);
#endif
    const revival_bag_layout::usable_area bag_geometry =
        _revival_capture_bag_geometry(m_windowsz.y, m_windowsz.x, m_windowsz.y);
    m_revival_layout_area = bag_geometry;
    m_revival_layout_geometry_matched = bag_geometry.matched;
    m_revival_layout_safe_left = bag_geometry.safe_left;
    m_revival_layout_safe_right = bag_geometry.safe_right;
    m_revival_layout_keyboard_visible = bag_geometry.keyboard_visible;
    m_revival_layout_bag_bottom = bag_geometry.bottom;
    m_revival_layout_stats_compact = revival_compute_stats_compact();

    int message_y_divider = 0;
    int sidebar_pw;
    // REVIVAL (iOS portrait): keep the vertical layout relative to the
    // space below the stat band; landscape retains a zero offset.
    int revival_top = 0;
    const bool portrait = revival_portrait();
    s_revival_game_active = species::is_valid(you.species);

    // if the screen estate is very small, or if the option is set, choose
    // a layout that is optimal for very small screens
    bool use_small_layout = is_using_small_layout();
    bool message_overlay = Options.tile_force_overlay;

    const int min_msg_h =
                m_region_msg->grid_height_to_pixels(Options.msg_min_height);
    const int max_tile_h =
                m_region_tile->grid_height_to_pixels(
                            max(Options.view_max_height, ENV_SHOW_DIAMETER));

    if (portrait)
    {
        // REVIVAL (iOS portrait): size and place the full-width stat band
        // before laying out the dungeon and message bands below it.
        m_region_stat->resize_to_fit(m_windowsz.x, m_windowsz.y);
        m_region_stat->resize(m_region_stat->mx, _revival_stat_lines());
        const int safe_top = bag_geometry.matched
            ? static_cast<int>(std::ceil(bag_geometry.safe_top * m_windowsz.y))
            : 0;
        m_region_stat->place(0, safe_top, 0);
        m_stat_col = 0;
        m_stat_x_divider = m_windowsz.x;
        sidebar_pw = m_windowsz.x;
        revival_top = safe_top + _revival_stat_lines() * m_region_stat->dy;
    }
    else if (use_small_layout)
    {
        //   * dungeon view, on left, is full height of screen and square
        //   * command tabs are scaled to height of screen and put to far right
        //   * command boxes are hidden (appear when tabs pressed, covering screen)
        //   * stats region squeezed between dungeon and command tabs

        // scale dungeon region to fit *height* of window
        // REVIVAL (iOS phone): don't shrink below an explicitly set
        // zoom (tile_viewport_scale > 1); see the matching note below.
        int available_height_in_tiles = m_windowsz.y / m_region_tile->dy;
        if (available_height_in_tiles < ENV_SHOW_DIAMETER && scale <= 1.0)
        {
            m_region_tile->dy = m_windowsz.y / ENV_SHOW_DIAMETER;
            m_region_tile->dx = m_region_tile->dy;

            available_height_in_tiles = ENV_SHOW_DIAMETER;
        }

        // let's make stats region exactly 9 chars wide, so non 4:3 ratio screens look ok
        //  * this sets the tab region width
        m_region_tab->set_small_layout(true, m_windowsz);
        m_region_tab->resize_to_fit(m_windowsz.x, m_windowsz.y);
        //  * ox tells us the width of screen obscured by the tabs
        sidebar_pw = m_region_tab->grid_width_to_pixels(m_region_tab->ox) / 32
                        + m_region_stat->font().max_width(9);
        m_stat_x_divider = m_windowsz.x - sidebar_pw;
    }
    else
    {
        // normal layout code
        m_region_tab->set_small_layout(false, m_windowsz);
        m_region_tab->resize_to_fit(m_windowsz.x, m_windowsz.y);

        const int sidebar_min_pw = m_region_stat->grid_width_to_pixels(
                                                        Options.tile_min_stat_width_characters);
        // REVIVAL (iOS phone): with the bag folded away and the stat
        // panel collapsed to its compact strip, the sidebar only has
        // to fit the strip — hand the reclaimed width to the dungeon.
        if (revival_stats_compact()
            && s_revival_bag_ui && !m_revival_layout_bag_open)
        {
            sidebar_pw = m_region_stat->grid_width_to_pixels(
                                                        REVIVAL_STRIP_CHARS);
        }
        else
        {
            sidebar_pw = m_region_tab->grid_width_to_pixels(14) - 10;
            if (sidebar_pw > m_windowsz.x / 3)
                sidebar_pw = m_region_tab->grid_width_to_pixels(7) - 10;
            while (sidebar_pw < sidebar_min_pw)
                sidebar_pw += m_region_tab->grid_width_to_pixels(1);
        }

        // Locations in pixels. stat_x_divider is the dividing vertical line
        // between dungeon view on the left and status area on the right.
        // message_y_divider is the horizontal line between dungeon view on
        // the top and message window at the bottom.
        m_stat_x_divider = m_windowsz.x - sidebar_pw - map_stat_margin;
    }

    // Then, the optimal situation without the overlay - we can fit both
    // Options.view_max_height and at least Options.msg_min_height in the space.

    // Reuse the exact native control inset so messages and gameplay do
    // not render under the touch cluster. A docked keyboard may leave too
    // little space for a full sight radius; keep a usable view until KB is
    // dismissed, while retaining the message/control separation.
    m_revival_dungeon_top = revival_top;
    m_revival_content_bottom = bag_geometry.matched
        ? min(m_windowsz.y, bag_geometry.bottom) : m_windowsz.y;
    const bool aim_fits = aiming && bag_geometry.matched
        && m_stat_x_divider >= ENV_SHOW_DIAMETER
        && bag_geometry.bottom >= revival_top + min_msg_h + ENV_SHOW_DIAMETER;
#ifdef REVIVAL_IOS
    revival_aim::context().publish_room(aim_fits);
#endif
    if (aim_fits)
        m_revival_content_bottom = min(m_revival_content_bottom,
                                       bag_geometry.bottom);
    const int layout_height = m_revival_content_bottom - revival_top;
    if (aim_fits && !m_map_mode_enabled)
    {
        // Keep the whole sight radius and its prompt in separate bands,
        // without changing the player's saved zoom or overlay preference.
        const int fit = min(layout_height - min_msg_h, m_stat_x_divider)
                        / ENV_SHOW_DIAMETER;
        m_region_tile->dy = m_region_tile->dx = min(m_region_tile->dy, fit);
        message_overlay = false;
    }
    if (max_tile_h + min_msg_h <= layout_height && !message_overlay)
    {
        message_y_divider = max_tile_h;
        message_y_divider = max(message_y_divider, layout_height -
            m_region_msg->grid_height_to_pixels(Options.msg_max_height));
    }
    else
    {
        int available_height_in_tiles = 0;
        available_height_in_tiles =
            (layout_height - (message_overlay ? 0 : min_msg_h))
                    / m_region_tile->dy;

        // If we can't fit the full LOS to the available space, try using the
        // message overlay.
        if (available_height_in_tiles < ENV_SHOW_DIAMETER && scale <= 1.0)
        {
            message_y_divider = m_windowsz.y;
            message_overlay = true;

            // If using message_overlay isn't enough, scale the dungeon region
            // tiles to fit full LOS into the available space.
            // REVIVAL (iOS phone): skipped when the player has
            // explicitly zoomed in (tile_viewport_scale > 1) — showing
            // part of the LOS at a readable tile size is the point of
            // the phone zoom.
            if (scale <= 1.0
                && layout_height / m_region_tile->dy < ENV_SHOW_DIAMETER)
            {
                m_region_tile->dy = layout_height / ENV_SHOW_DIAMETER;
                m_region_tile->dx = m_region_tile->dy;
            }
        }
        else
            // REVIVAL (iOS portrait): the divider is relative to the
            // layout area, which starts revival_top below the window
            // top (the stat band). m_windowsz.y alone is absolute and
            // starved the message region to zero lines in portrait;
            // revival_top is 0 in every other layout, so the proven
            // landscape numbers are unchanged.
            message_y_divider = layout_height - min_msg_h;
    }

    // Calculate message_y_divider. First off, if we have already decided to
    // use the overlay, we can place the divider to the bottom of the screen.
    if (message_overlay)
        message_y_divider = layout_height;

    // stick message display to the bottom of the window
    int msg_height = layout_height-message_y_divider;
    // this is very slightly off on high-dpi displays, but it should be taken
    // care of by resize_to_fit later
    msg_height = msg_height / m_region_msg->dy * m_region_msg->dy;
    message_y_divider = layout_height - msg_height;

#ifdef REVIVAL_IOS
    // Derive the drawing limit only after the message band and control
    // insets are known. Never overwrite either zoom choice on relayout.
    int visible_bottom = message_y_divider;
    if (bag_geometry.matched && bag_geometry.bottom > revival_top)
        visible_bottom = min(visible_bottom, bag_geometry.bottom - revival_top);
    const int visible_top = message_overlay ? min_msg_h : 0;
    const int minimum = max(1, Options.tile_cell_pixels / 5);
    m_revival_zoom_limit = _revival_zoom_limit(message_y_divider, visible_top,
                                              visible_bottom, minimum);
    m_region_tile->dx = m_region_tile->dy = max(1, min(m_region_tile->dy,
                                                       m_revival_zoom_limit));
#endif

    // Expand dungeon region to cover partial tiles, then offset to keep player centred
    int tile_iw = m_stat_x_divider;
    int tile_ih = message_y_divider;
    int tile_ow = round_up_to_multiple(tile_iw, m_region_tile->dx*2) + m_region_tile->dx;
    int tile_oh = round_up_to_multiple(tile_ih, m_region_tile->dy*2) + m_region_tile->dx;
    m_region_tile->resize_to_fit(tile_ow, tile_oh);
    // REVIVAL (iOS portrait): offset the viewport below the stat band.
    m_region_tile->place(-(tile_ow - tile_iw)/2,
                         revival_top - (tile_oh - tile_ih)/2, 0);
    m_region_tile->tile_iw = tile_iw;
    m_region_tile->tile_ih = tile_ih;
#ifdef REVIVAL_IOS
    m_region_tile->tile_top = revival_top;
#endif

    // Resize and place the message window.
    VColour overlay_col = Options.tile_overlay_col;
    overlay_col.a = (255 * Options.tile_overlay_alpha_percent)/100;
    m_region_msg->set_overlay(message_overlay, overlay_col);
    if (message_overlay)
    {
        m_region_msg->place(0, revival_top, 0);
        // TODO: Maybe add an option to place overlay at the bottom.
        m_region_msg->resize_to_fit(m_stat_x_divider,
                                    min(min_msg_h, layout_height));
    }
    else
    {
        m_region_msg->resize_to_fit(m_stat_x_divider, layout_height
                                    - message_y_divider);
        m_region_msg->place(0, revival_top + tile_ih, 0);
    }

#ifdef REVIVAL_IOS
    // Publish only the rendered dungeon area outside stats and message text.
    // Overlay messages live at the top rather than below the dungeon.
    const int continue_top = message_overlay
        ? m_region_msg->sy + m_region_msg->my * m_region_msg->dy : revival_top;
    if (revival_more::context().publish_area(0, continue_top, m_stat_x_divider,
            revival_top + tile_ih, m_windowsz.x, m_windowsz.y))
        RevivalRefreshMoreControl();
#endif
    if (portrait)
    {
        // REVIVAL (iOS portrait): keep tabs aligned with the full-width band.
        m_stat_col = 0;
    }
    else if (use_small_layout)
    {
        m_stat_col = m_stat_x_divider;

        // place tabs (covering the map view)
        m_region_tab->set_small_layout(true, m_windowsz);
        m_region_tab->resize_to_fit(m_stat_x_divider+m_region_tab->ox*2, message_y_divider-m_tab_margin);

        // place tabs waay to the right (all offsets will be negative)
        m_region_tab->place(m_windowsz.x-m_region_tab->ox, 0);
    }
    else
        m_stat_col = m_stat_x_divider + map_stat_margin;
    if (!portrait)
    {
        m_region_stat->resize_to_fit(sidebar_pw, m_revival_content_bottom);
        m_region_stat->place(m_stat_col, 0, 0);
        // REVIVAL: compact strip height on phones (see _revival_stat_lines).
        m_region_stat->resize(m_region_stat->mx, _revival_stat_lines());
    }

    m_revival_message_overlay = message_overlay;
    layout_statcol();
#ifdef REVIVAL_IOS
    // The final stat grid depends on font metrics, orientation and bag
    // layout. Publish it only after layout_statcol has placed all regions.
    if (revival_panel::context().publish({
            m_windowsz.x, m_windowsz.y, m_stat_x_divider,
            m_region_stat->sx, m_region_stat->ey,
            m_revival_layout_bag_open, m_revival_layout_stats_open}))
    {
        revival_movement::context().interrupt(true);
        RevivalRefreshMoreControl();
    }
#endif

    m_region_crt->place(0, 0, 0);
    m_region_crt->resize_to_fit(m_windowsz.x, m_windowsz.y);

    crawl_view.viewsz.x = m_region_tile->mx;
    crawl_view.viewsz.y = m_region_tile->my;
    crawl_view.msgsz.x = m_region_msg->mx;
    crawl_view.msgsz.y = m_region_msg->my;
#if defined(REVIVAL_VERBOSE_DIAGNOSTICS)
    if (portrait)
    {
        // REVIVAL (iOS portrait): solver inputs/outputs, one line per
        // layout, so a rejected layout can be convicted from numbers.
        // Written to stdout and to revival-layout.log in the crawl dir
        // (the file survives a stalled console stream).
        char revival_line[512];
        snprintf(revival_line, sizeof(revival_line),
                 "REVIVAL do_layout: win %dx%d tile %dx%d statdy %d "
                 "msgdy %d top %d layouth %d maxtileh %d minmsgh %d "
                 "overlay %d divider %d tileiw %d tileih %d "
                 "viewsz %dx%d msgsz %dx%d\n",
                 m_windowsz.x, m_windowsz.y, m_region_tile->dx,
                 m_region_tile->dy, m_region_stat->dy, m_region_msg->dy,
                 revival_top, layout_height, max_tile_h, min_msg_h,
                 message_overlay ? 1 : 0, message_y_divider, tile_iw,
                 tile_ih, crawl_view.viewsz.x, crawl_view.viewsz.y,
                 crawl_view.msgsz.x, crawl_view.msgsz.y);
        printf("%s", revival_line);
        fflush(stdout);
        if (!SysEnv.crawl_dir.empty())
        {
            FILE *revival_log = fopen(
                (SysEnv.crawl_dir + "revival-layout.log").c_str(), "a");
            if (revival_log)
            {
                fputs(revival_line, revival_log);
                fclose(revival_log);
            }
        }
    }
#endif
    if (crawl_view.viewsz.x == 0 || crawl_view.viewsz.y == 0
        || crawl_view.msgsz.y == 0)
    {
        // TODO: if game_scale is too large, it would be better to drop the
        // bad scale first. Also, it is possible to get an unusable but valid
        // layout -- this only really protects against cases that will crash.
        end(1, false,
            "Failed to find a valid window layout:"
            " screen too small or game_scale too large?");
    }
    crawl_view.hudsz.x = m_region_stat->mx;
    crawl_view.hudsz.y = m_region_stat->my;
    crawl_view.init_view();
}

bool TilesFramework::is_using_small_layout()
{
    // REVIVAL (iOS portrait): the stacked bands replace this sidebar layout.
#ifdef REVIVAL_IOS
    // Phone panels use horizontal HP and MP rows in both orientations.
    // The legacy narrow sidebar remaps those rows to the name and title.
    if (s_revival_phone_ui)
        return false;

    // The map has a native command row. Do not expose a second rail of
    // gameplay tabs while the ordinary panels are temporarily hidden.
    if (m_map_mode_enabled)
        return false;
#endif
    if (revival_portrait() || m_revival_layout_bag_open)
        return false;
    if (Options.tile_use_small_layout == maybe_bool::maybe
        && m_stat_font && m_msg_font)
    {
        // Rough estimation of the minimum usable window size
        // Not using Options.tile_font_xxx_size because it's reset on new game
        return m_windowsz.x < (int)(m_stat_font->char_width()*45+m_msg_font->char_width()*55);
    }
    else
        return bool(Options.tile_use_small_layout);
}

#define ZOOM_INC 0.1

void TilesFramework::zoom_dungeon(bool in)
{
#if defined(USE_TILE_LOCAL)
    fixedp<> &current_scale = m_map_mode_enabled ?  Options.tile_map_scale
                                                 :  Options.tile_viewport_scale;
    fixedp<> orig = current_scale;
#ifdef REVIVAL_IOS
    const int base = max(1, Options.tile_cell_pixels);
    const int limit = m_revival_zoom_limit;
    if (limit <= 0)
        return;
    // Round up to the first hundredth which renders the given cell.
    const auto scale_for = [base](int pixels) {
        return fixedp<>::from_scaled((pixels * 100 + base - 1) / base);
    };
    const int drawn = m_region_tile->dy;
    if (in)
    {
        if (drawn >= limit)
            return;
        // Up to 1.0, stock layout fits the entire sight diameter. Skip
        // steps that would draw exactly the same size on short screens.
        const int height = m_revival_content_bottom - m_revival_dungeon_top;
        if (orig <= 1.0 && drawn >= height / ENV_SHOW_DIAMETER)
            current_scale = 1.1;
        else
            current_scale = min(max(1.1, scale_for(limit)), orig + ZOOM_INC);
    }
    else
    {
        // After a rotation the saved scale may exceed the visible one.
        // The first explicit minus should shrink the tile immediately.
        current_scale = max(0.2, min(orig, scale_for(drawn)) - ZOOM_INC);
    }
#else
    // max zoom relative to to tile size that keeps LOS in view
    // REVIVAL (iOS phone): the LOS-fit cap makes zoom-in impossible on
    // short phone screens (a 440pt window caps the scale at ~0.8), so
    // also permit zooming down to a floor of 6 visible dungeon rows.
    fixedp<> los_fit_zoom = fixedp<>(m_windowsz.y) / Options.tile_cell_pixels
                                      / ENV_SHOW_DIAMETER;
    fixedp<> row_floor_zoom = fixedp<>(m_windowsz.y)
                                      / Options.tile_cell_pixels / 6;
    fixedp<> max_zoom = los_fit_zoom > row_floor_zoom ? los_fit_zoom
                                                      : row_floor_zoom;
    current_scale = min(ceil(max_zoom*10)/10, max(0.2,
                    current_scale + (in ? ZOOM_INC : -ZOOM_INC)));
#endif
    do_layout(); // recalculate the viewport setup
    redraw_screen(false);
    if (current_scale != orig)
    {
#ifdef REVIVAL_IOS
        const float shown = static_cast<float>(m_region_tile->dy) / base;
#else
        const float shown = static_cast<float>(current_scale);
#endif
        mprf(MSGCH_PROMPT, "Zooming to %.2f", shown);
    }
    update_screen();
#endif
}

void TilesFramework::deactivate_tab()
{
    m_region_tab->deactivate_tab();
}

void TilesFramework::toggle_tab_icons()
{
    m_region_tab->toggle_tab_icons();
    resize();
    redraw_screen();
    update_screen();
}

void TilesFramework::autosize_minimap()
{
    const int horiz = (m_windowsz.x - m_stat_col - map_margin * 2) / GXM;
    const int vert = (m_statcol_bottom - (m_region_map->sy ? m_region_map->sy
                                                           : m_statcol_top)
                     - map_margin * 2) / GYM;

    int sz = min(horiz, vert);
    if (Options.tile_map_pixels)
        sz = min(sz, Options.tile_map_pixels);
    m_region_map->dx = m_region_map->dy = sz;
}

void TilesFramework::place_minimap()
{
    m_region_map  = new MapRegion(m_map_pixels);

    if (GXM * m_region_map->dx > m_windowsz.x - m_stat_col)
        autosize_minimap();

    m_region_map->resize(GXM, GYM);
    if (m_region_map->dy * GYM > m_statcol_bottom - m_statcol_top)
    {
        delete m_region_map;
        m_region_map = nullptr;
        return;
    }

    m_layers[LAYER_NORMAL].m_regions.push_back(m_region_map);
    m_region_map->place(m_stat_col, m_region_stat->ey, map_margin);

    m_statcol_top = m_region_map->ey;
}

int TilesFramework::calc_tab_lines(const int num_elements)
{
    // Integer division rounded up
    return (num_elements - 1) / m_region_tab->mx + 1;
}

void TilesFramework::place_tab(int idx)
{
    if (idx == -1)
        return;

    int min_ln = 1, max_ln = 1;
    if (idx == TAB_SPELL)
    {
        if (you.spell_no == 0)
        {
            m_region_tab->enable_tab(TAB_SPELL);
            return;
        }
        max_ln = calc_tab_lines(you.spell_no);
    }
    else if (idx == TAB_ABILITY)
    {
        unsigned int talents = your_talents().size();
        if (talents == 0)
        {
            m_region_tab->enable_tab(TAB_ABILITY);
            return;
        }
        max_ln = calc_tab_lines(talents);
    }
    else if (idx == TAB_MONSTER)
        max_ln = max_mon_height;
    else if (idx == TAB_COMMAND)
        min_ln = max_ln = calc_tab_lines(m_region_cmd->n_common_commands);
    else if (idx == TAB_COMMAND2)
        min_ln = max_ln = calc_tab_lines(m_region_cmd_meta->n_common_commands);
    else if (idx == TAB_NAVIGATION)
        min_ln = max_ln = calc_tab_lines(m_region_cmd_map->n_common_commands);
    else if (idx == TAB_SKILL)
        min_ln = max_ln = calc_tab_lines(NUM_SKILLS);

    int lines = min(max_ln, (m_statcol_bottom - m_statcol_top - m_tab_margin)
                            / m_region_tab->dy);
    if (lines >= min_ln)
    {
        TabbedRegion* region_tab = new TabbedRegion(m_init);
        // REVIVAL (iOS): keep a pulled-out tab on the same cell size
        // as the tab region it came from (REVIVAL_BAG_CELL_PX while
        // the bag is up); the placement math below uses that size.
        region_tab->dx = m_region_tab->dx;
        region_tab->dy = m_region_tab->dy;
        region_tab->push_tab_region(m_region_tab->get_tab_region(idx),
                                    m_region_tab->get_tab_tile(idx));
        region_tab->set_bag_layout(m_revival_layout_bag_open);
        m_tabs[idx] = region_tab;
        region_tab->activate_tab(0);
        m_region_tab->disable_tab(idx);
        m_layers[LAYER_NORMAL].m_regions.push_back(region_tab);
        region_tab->place(m_revival_layout_bag_open ? m_region_tab->sx : m_stat_col,
                          m_statcol_bottom
                                     - lines * m_region_tab->dy);
        region_tab->resize(m_region_tab->mx, lines);
        m_statcol_bottom = region_tab->sy - m_tab_margin;
    }
    else
        m_region_tab->enable_tab(idx);
}

void TilesFramework::resize_inventory()
{
    int lines = min(max_inv_height - min_inv_height,
                    (m_statcol_bottom - m_statcol_top) / m_region_tab->dy);

    int prev_size = m_region_tab->wy;

    int tabs_height = m_region_tab->min_height_for_items();
    if (m_revival_layout_bag_open)
        // min_height_for_items is in native 32px icon coordinates. Convert
        // that extent to 44px cell rows using the artwork's native scale.
        tabs_height = round_up_to_multiple(tabs_height, 32) / 32;
    else
        tabs_height = round_up_to_multiple(tabs_height, m_region_tab->dx)
                      / m_region_tab->dx;

    int inventory_rows = max(min_inv_height + lines, tabs_height);
    if (m_revival_layout_bag_open)
        inventory_rows = max(6, min(max_inv_height, m_region_tab->my + max(0, lines)));
    m_region_tab->resize(m_region_tab->mx, inventory_rows);
    // REVIVAL (iOS portrait): grow the pulled-up bag from the bottom of the
    // dungeon band, just above messages; landscape stays window-bottom based.
    // In portrait overlay mode, messages are placed at the stat band's
    // lower edge, so that origin is not the bottom of the playable window.
    int inventory_bottom = revival_portrait() && !m_revival_message_overlay
        ? m_region_msg->sy : m_windowsz.y;
    if (m_revival_layout_bag_open)
        inventory_bottom = min(inventory_bottom, m_revival_layout_bag_bottom);
    const int inventory_x = m_revival_layout_bag_open
        ? (revival_portrait() ? m_revival_layout_safe_left
            : max(m_revival_layout_safe_left,
                  m_revival_layout_safe_right - m_region_tab->wx))
        : m_stat_col;
    m_region_tab->place(inventory_x, inventory_bottom - m_region_tab->wy);

    int delta_y = m_region_tab->wy - prev_size;
    for (tab_iterator it = m_tabs.begin(); it != m_tabs.end(); ++it)
        it->second->place(it->second->sx, it->second->sy - delta_y);

    m_statcol_bottom -= delta_y;
}

void TilesFramework::layout_statcol()
{
    const bool portrait = revival_portrait();
    bool use_small_layout = is_using_small_layout()
        && !m_revival_layout_bag_open;
    if (in_headless_mode())
        return;

    for (tab_iterator it = m_tabs.begin(); it != m_tabs.end(); ++it)
    {
        delete it->second;
        m_layers[LAYER_NORMAL].m_regions.pop_back();
    }
    m_tabs.clear();

    if (m_revival_layout_bag_open)
        for (int idx = 0; idx < m_region_tab->num_tabs(); ++idx)
            m_region_tab->enable_tab(idx);
    else
        m_revival_bag_layout = revival_bag_layout::bag_layout{};

    if (m_region_map)
    {
        delete m_region_map;
        m_region_map = nullptr;
        m_layers[LAYER_NORMAL].m_regions.pop_back();
    }

    if (m_revival_layout_bag_open)
    {
        m_region_tab->set_small_layout(false, m_windowsz);
        m_region_tab->dx = REVIVAL_BAG_CELL_PX;
        m_region_tab->dy = REVIVAL_BAG_CELL_PX;
        m_region_tab->set_bag_layout(true);
        const int stat_bottom = portrait
            ? m_revival_dungeon_top : m_region_stat->ey;
        const int full_top = m_revival_message_overlay
            ? max(stat_bottom, m_region_msg->ey) : stat_bottom;
        const int full_bottom = m_revival_message_overlay
            ? m_windowsz.y : m_region_msg->sy;
        // Landscape messages end at the sidebar. A full-width fallback
        // instead has to avoid the entire message band, in both orientations.
        const int ordinary_top = portrait ? full_top : stat_bottom + m_region_stat->dy;
        const int ordinary_bottom = min(m_revival_layout_bag_bottom,
                                        portrait ? full_bottom : m_windowsz.y);
        const int ordinary_left = max(m_stat_col, m_revival_layout_safe_left);
        const int margins = 2 * m_region_tab->ox;
        const int safe_width = m_revival_layout_safe_right - m_revival_layout_safe_left;
        const int columns = max(0, (safe_width - margins) / REVIVAL_BAG_CELL_PX);
        const bool ordinary_fits =
            ordinary_bottom - ordinary_top >= 6 * REVIVAL_BAG_CELL_PX
            && m_revival_layout_safe_right - ordinary_left
               >= margins + 3 * REVIVAL_BAG_CELL_PX;
        m_revival_bag_layout = revival_bag_layout::plan_bag_layout(
            m_revival_layout_area, full_top, full_bottom, columns, ordinary_fits,
            m_revival_bag_layout.row_offset);
        if (m_revival_bag_layout.mode != revival_bag_layout::bag_mode::ordinary)
        {
            const auto &sheet = m_revival_bag_layout;
            m_statcol_top = full_top;
            m_statcol_bottom = max(full_top, min(full_bottom, m_revival_layout_bag_bottom));
            // A pending/recovery grid is deliberately non-rendered and cannot
            // receive hits. Keep a valid logical capacity for child updates.
            m_region_tab->resize(max(3, columns), sheet.logical_rows);
            m_region_tab->place(sheet.sheet_x,
                                sheet.clip_y - sheet.row_offset * REVIVAL_BAG_CELL_PX);
            return;
        }
    }

    if (use_small_layout)
    {
        // * commands will be on right as tabs
        // * stats will be squeezed in gap between dungeon and commands
        m_statcol_top = 0;
        m_statcol_bottom = m_revival_content_bottom;

        // resize stats to be up to beginning of command tabs
        //  ... this works because the margin (ox) on m_region_tab contains the tabs themselves
        m_region_stat->resize_to_fit((m_windowsz.x - m_stat_x_divider) - m_region_tab->ox*m_region_tab->dx/32, m_statcol_bottom-m_statcol_top);
    }
    else
    {
        m_region_stat->resize(m_region_stat->mx, _revival_stat_lines());

        // REVIVAL (iOS portrait): anchor the stat column at the bottom edge
        // of the top stat band, matching do_layout's pixel calculation.
        m_statcol_top = portrait
            ? m_revival_dungeon_top
            : m_region_stat->ey;
        if (portrait && m_revival_message_overlay)
            m_statcol_top = max(m_statcol_top, m_region_msg->ey);

        // Set the inventory region to minimal size.
        m_region_tab->set_small_layout(false, m_windowsz);
        // REVIVAL (iOS): while the bag is pulled up, lay the tab
        // region out with finger-sized cells (before resize_to_fit,
        // so the column count reflects the bigger cells).
        if (m_revival_layout_bag_open)
        {
            m_region_tab->dx = REVIVAL_BAG_CELL_PX;
            m_region_tab->dy = REVIVAL_BAG_CELL_PX;
        }
        m_region_tab->set_bag_layout(m_revival_layout_bag_open);
        const int bag_safe_width = max(0, m_revival_layout_safe_right
            - max(m_revival_layout_safe_left, m_stat_col));
        m_region_tab->place(m_revival_layout_bag_open
            ? (portrait ? m_revival_layout_safe_left
                : max(m_revival_layout_safe_left,
                      m_revival_layout_safe_right - m_region_tab->wx))
            : (portrait ? 0 : m_stat_col), m_statcol_top);
        // REVIVAL (iOS portrait): stop the bag at the message band.
        int tab_bottom = portrait && !m_revival_message_overlay
            ? m_region_msg->sy : m_windowsz.y;
        if (m_revival_layout_bag_open)
            tab_bottom = min(tab_bottom, m_revival_layout_bag_bottom);
        m_region_tab->resize_to_fit(m_revival_layout_bag_open
                                        ? bag_safe_width
                                        : m_windowsz.x - m_region_tab->sx,
                                    tab_bottom - m_region_tab->sy);
        // The upstream non-bag layout extends about 1/2 tile past the window.
        m_region_tab->resize(m_region_tab->mx
                             + (m_revival_layout_bag_open ? 0 : 1),
                             m_revival_layout_bag_open
                                 ? max(6, min_inv_height) : min_inv_height);
        m_region_tab->place(m_revival_layout_bag_open
            ? (portrait ? m_revival_layout_safe_left
                : max(m_revival_layout_safe_left,
                      m_revival_layout_safe_right - m_region_tab->wx))
            : (portrait ? 0 : m_stat_col),
                            tab_bottom - m_region_tab->wy);
        m_statcol_bottom = m_region_tab->sy - m_tab_margin;

        // REVIVAL (iOS): with the bag folded away, collapse the tab
        // region to zero height at the bottom edge — its icons and
        // grid all draw off-screen — and keep it collapsed through
        // the priority loop below (no inventory growth, no pulled-out
        // tabs; the minimap may still claim the freed column).
        const bool revival_bag_collapsed = s_revival_bag_ui
            && !m_revival_layout_bag_open;
        if (revival_bag_collapsed)
        {
            m_region_tab->resize(m_region_tab->mx, 0);
            m_region_tab->place(portrait ? 0 : m_stat_col, m_windowsz.y);
            m_statcol_bottom = m_revival_content_bottom - m_tab_margin;
        }

        m_region_stat->resize(m_region_stat->mx, _revival_stat_lines());
        // REVIVAL (iOS portrait): m_statcol_top already is the full band
        // height; landscape retains its existing extra text-row margin.
        if (!portrait)
            m_statcol_top += m_region_stat->dy;
        bool resized_inventory = false;

        for (const string &str : Options.tile_layout_priority)
        {
            if (str == "inventory")
            {
                if (!revival_bag_collapsed)
                    resize_inventory();
                resized_inventory = true;
            }
            else if (str == "minimap" || str == "map")
            {
                if (!resized_inventory)
                {
                    if (!revival_bag_collapsed)
                        resize_inventory();
                    resized_inventory = true;
                }
                // REVIVAL (iOS portrait): reserve all remaining width for
                // the stacked dungeon and message bands; create no minimap.
                if (!portrait)
                    place_minimap();
            }
            else if (!(str == "gold_turn" || str == "gold_turns")) // gold_turns no longer does anything
            {
                if (!revival_bag_collapsed)
                    place_tab(m_region_tab->find_tab(str));
            }
        }
        // We stretch the minimap so it is centered in the space left.
        if (m_region_map)
        {
            autosize_minimap();

            m_region_map->place(m_region_stat->sx, m_region_stat->ey,
                                m_region_stat->ex, m_statcol_bottom,
                                map_margin);
            tile_new_level(false, false);
        }
    }
}

void TilesFramework::clrscr()
{
    TextRegion::cursor_region = nullptr;

    if (m_region_stat)
        m_region_stat->clear();
    if (m_region_msg)
        m_region_msg->clear();
    if (m_region_crt)
        m_region_crt->clear();

    cgotoxy(1,1);

    set_need_redraw();
}

int TilesFramework::get_number_of_lines()
{
    return m_region_crt->my;
}

int TilesFramework::get_number_of_cols()
{
    switch (m_active_layer)
    {
    default:
        return 0;
    case LAYER_NORMAL:
        return m_region_msg->mx;
    case LAYER_CRT:
        return m_region_crt->mx;
    }
}

void TilesFramework::cgotoxy(int x, int y, GotoRegion region)
{
    set_cursor_region(region);
    TextRegion::cgotoxy(x, y);
}

GotoRegion TilesFramework::get_cursor_region() const
{
    if (TextRegion::text_mode == m_region_crt)
        return GOTO_CRT;
    if (TextRegion::text_mode == m_region_msg)
        return GOTO_MSG;
    if (TextRegion::text_mode == m_region_stat)
        return GOTO_STAT;

    die("Bogus region");
    return GOTO_CRT;
}

void TilesFramework::set_cursor_region(GotoRegion region)
{
    switch (region)
    {
    case GOTO_CRT:
#ifdef REVIVAL_IOS
        revival_movement::context().interrupt();
#endif
        m_active_layer = LAYER_CRT;
        TextRegion::text_mode = m_region_crt;
        break;
    case GOTO_MSG:
        m_active_layer = LAYER_NORMAL;
        TextRegion::text_mode = m_region_msg;
        break;
    case GOTO_STAT:
        m_active_layer = LAYER_NORMAL;
        TextRegion::text_mode = m_region_stat;
        break;
    default:
        die("invalid cgotoxy region in tiles: %d", region);
        break;
    }
}

// #define DEBUG_TILES_REDRAW
void TilesFramework::redraw()
{
    static bool traced_redraw = false;
    if (!traced_redraw)
    {
        traced_redraw = true;
        REVIVAL_STAGE1_MARK("tiles redraw entry");
    }
#ifdef DEBUG_TILES_REDRAW
    cprintf("\nredrawing tiles");
#endif
    m_need_redraw = false;
    if (in_headless_mode())
        return;

    glmanager->reset_view_for_redraw();

    render_current_regions();

    // Draw tooltip
    if (Options.tile_tooltip_ms > 0 && !m_tooltip.empty())
    {
        const int buffer = 5;
        const coord_def min_pos = coord_def() + buffer;
        const coord_def max_pos = m_windowsz - buffer;
        m_tip_font->render_tooltip(m_mouse.x, m_mouse.y,
                formatted_string(m_tooltip), min_pos, max_pos);
    }
    wm->swap_buffers();

    m_last_tick_redraw = wm->get_ticks();
}

void TilesFramework::maybe_redraw_screen()
{
    // need to call with show_updates=false, which is passed to viewwindow
    if (m_active_layer == LAYER_NORMAL && !crawl_state.game_is_arena())
    {
        redraw_screen(false);
        update_screen();
    }
}

#ifdef REVIVAL_IOS
void TilesFramework::revival_render_sheet()
{
    using namespace revival_bag_layout;
    const auto &sheet = m_revival_bag_layout;
    if (!sheet.toolbar_visible)
        return;
    const int left = sheet.sheet_x, right = left + sheet.sheet_width;
    const int top = sheet.toolbar_y, bottom = sheet.clip_y + sheet.visible_rows * 44;
    glmanager->reset_transform();
    ShapeBuffer base;
    base.add(left, top, right, bottom, VColour(24, 24, 24, 255));
    base.draw();
    if (sheet.mode == bag_mode::scrolling && sheet.visible_rows > 0)
    {
        glmanager->set_scissor(left, sheet.clip_y, sheet.sheet_width, sheet.visible_rows * 44);
        m_region_tab->render();
        glmanager->reset_scissor();
        glmanager->reset_transform();
    }

    const auto label = [&](int x, int width, const string &title, bool dim)
    {
        if (!m_lbl_font || width <= 0)
            return false;
        const formatted_string text(title, dim ? DARKGREY : WHITE);
        const int w = m_lbl_font->string_width(text);
        const int h = m_lbl_font->char_height();
        if (w > width - 4 || h > 44)
            return false;
        m_lbl_font->render_string(x + (width - w) / 2, top + (44 - h) / 2, text);
        return true;
    };
    const auto icon = [&](const button &btn, bool dim)
    {
        const int cx = btn.x + btn.width / 2, cy = top + 22;
        const VColour colour = dim ? VColour(100, 100, 100, 255)
                                   : VColour(225, 225, 225, 255);
        ShapeBuffer glyph;
        if (btn.action == control::up || btn.action == control::down)
        {
            const int direction = btn.action == control::up ? 1 : -1;
            for (int step = 0; step < 6; ++step)
            {
                const int y = cy + direction * (2 * step - 5);
                glyph.add(cx - 2 * step - 1, y - 1,
                          cx - 2 * step + 2, y + 2, colour);
                glyph.add(cx + 2 * step - 1, y - 1,
                          cx + 2 * step + 2, y + 2, colour);
            }
        }
        else if (btn.action == control::keyboard)
        {
            glyph.add(cx - 13, cy - 9, cx + 13, cy - 7, colour);
            glyph.add(cx - 13, cy + 7, cx + 13, cy + 9, colour);
            glyph.add(cx - 13, cy - 7, cx - 11, cy + 7, colour);
            glyph.add(cx + 11, cy - 7, cx + 13, cy + 7, colour);
            for (int row = 0; row < 2; ++row)
                for (int key = 0; key < 5; ++key)
                    glyph.add(cx - 9 + 4 * key, cy - 5 + 4 * row,
                              cx - 7 + 4 * key, cy - 3 + 4 * row, colour);
            glyph.add(cx - 7, cy + 3, cx + 7, cy + 5, colour);
        }
        else
        {
            for (int step = -4; step <= 4; ++step)
            {
                glyph.add(cx + 2 * step - 1, cy + 2 * step - 1,
                          cx + 2 * step + 2, cy + 2 * step + 2, colour);
                glyph.add(cx - 2 * step - 1, cy + 2 * step - 1,
                          cx - 2 * step + 2, cy + 2 * step + 2, colour);
            }
        }
        glyph.draw();
    };
    const bool keys = m_revival_layout_keyboard_visible;
    for (int i = 0; i < 3; ++i)
    {
        const button btn = toolbar_button(sheet, keys, i);
        if (btn.action == control::none)
            continue;
        ShapeBuffer background;
        background.add(btn.x + 1, top + 1, btn.x + btn.width - 1,
                       top + 43, VColour(45, 48, 52, 255));
        background.draw();
        const bool dim = (btn.action == control::up && sheet.row_offset == 0)
            || (btn.action == control::down
                && sheet.row_offset + sheet.visible_rows >= sheet.logical_rows);
        const char *title = btn.action == control::up ? "Up"
            : btn.action == control::down ? "Down"
            : btn.action == control::keyboard ? "Hide keyboard"
            : sheet.mode == bag_mode::recovery && !keys ? "Rotate to fit / Close"
            : "Close";
        if (!label(btn.x, btn.width, title, dim)
            && !label(btn.x, btn.width, btn.action == control::up ? "^"
                : btn.action == control::down ? "v"
                : btn.action == control::keyboard ? "KB"
                : sheet.mode == bag_mode::recovery && !keys ? "Rotate / X" : "X", dim))
        {
            icon(btn, dim);
        }
    }
    if (sheet.mode == bag_mode::scrolling)
    {
        const button prev = toolbar_button(sheet, keys, 1);
        const int x = prev.x + prev.width;
        const int width = toolbar_button(sheet, keys, 2).x - x;
        const string rows = make_stringf("%d-%d/%d", sheet.row_offset + 1,
            sheet.row_offset + sheet.visible_rows, sheet.logical_rows);
        const int idx = m_region_tab->active_tab();
        const auto *child = idx >= 0 ? m_region_tab->get_tab_region(idx) : nullptr;
        const bool status = child
            && label(x, width, child->name() + " " + rows, false);
        if (!status && !label(x, width, rows, false) && sheet.visible_rows > 0)
        {
            // The existing right margin leaves room for a position marker
            // without reducing cells or covering the fixed toolbar labels.
            const int track_top = sheet.clip_y + 4, track_height = bottom - track_top - 4;
            const int total = max(1, sheet.logical_rows);
            const int thumb_height = min(track_height,
                max(6, track_height * sheet.visible_rows / total));
            const int last = max(0, sheet.logical_rows - sheet.visible_rows);
            const int offset = max(0, min(last, sheet.row_offset));
            const int thumb_top = track_top + (last
                ? (track_height - thumb_height) * offset / last : 0);
            ShapeBuffer position;
            position.add(right - 6, track_top, right - 2, track_top + track_height,
                         VColour(68, 68, 68, 255));
            position.add(right - 6, thumb_top, right - 2, thumb_top + thumb_height,
                         VColour(180, 210, 225, 255));
            position.draw();
        }
    }
    glmanager->reset_transform();
}
#endif

void TilesFramework::render_current_regions()
{
    static bool traced_region_render = false;
    if (!traced_region_render)
    {
        traced_region_render = true;
        REVIVAL_STAGE1_MARK("render_current_regions entry");
    }
    for (Region *region : m_layers[m_active_layer].m_regions)
    {
#ifdef REVIVAL_IOS
        if (region == m_region_tab && m_map_mode_enabled)
            continue;
        if (region == m_region_tab && revival_sheet_active())
        {
            revival_render_sheet();
            continue;
        }
#endif
        region->render();
    }
}

void TilesFramework::update_minimap(const coord_def& gc)
{
    if (!m_region_map || !map_bounds(gc))
        return;

    map_feature mf;

    if (!crawl_state.game_is_arena() && gc == you.pos() && you.on_current_level)
        mf = MF_PLAYER;
    else
        mf = get_cell_map_feature(gc);

    // XXX: map_cell show have exclusion info
    if (mf == MF_FLOOR || mf == MF_MAP_FLOOR || mf == MF_WATER
        || mf == MF_DEEP_WATER || mf == MF_LAVA)
    {
        if (is_exclude_root(gc))
            mf = MF_EXCL_ROOT;
        else if (is_excluded(gc))
            mf = MF_EXCL;
    }

    m_region_map->set(gc, mf);
}

void TilesFramework::clear_minimap()
{
    if (m_region_map)
        m_region_map->clear();
}

void TilesFramework::update_minimap_bounds()
{
    if (m_region_map)
        m_region_map->update_bounds();
}

void TilesFramework::update_tabs()
{
    if (Options.tile_show_items.empty() || crawl_state.game_is_arena()
        || in_headless_mode())
    {
        return;
    }

    m_region_tab->update();
    for (tab_iterator it = m_tabs.begin(); it != m_tabs.end(); ++it)
        it->second->update();
}

void TilesFramework::toggle_inventory_display()
{
    int idx = m_region_tab->active_tab();
    m_region_tab->activate_tab((idx + 1) % m_region_tab->num_tabs());
}

void TilesFramework::place_cursor(cursor_type type, const coord_def &gc)
{
    if (in_headless_mode())
        return;
    m_region_tile->place_cursor(type, gc);
}

void TilesFramework::grid_to_screen(const coord_def &gc, coord_def *pc) const
{
    m_region_tile->to_screen_coords(gc, pc);
}

void TilesFramework::clear_text_tags(text_tag_type type)
{
    if (in_headless_mode())
        return;
    m_region_tile->clear_text_tags(type);
}

void TilesFramework::add_text_tag(text_tag_type type, const string &tag,
                                  const coord_def &gc)
{
    if (in_headless_mode())
        return;
    m_region_tile->add_text_tag(type, tag, gc);
}

void TilesFramework::add_text_tag(text_tag_type /*type*/, const monster_info& mon)
{
    // HACK. Large-tile monsters don't interact well with name tags.
    if (mons_class_flag(mon.type, M_TALL_TILE)
        || mons_class_flag(mon.base_type, M_TALL_TILE)
        || mon.mb[MB_NO_NAME_TAG])
    {
        return;
    }

    const coord_def &gc = mon.pos;

    if (mons_is_pghost(mon.type))
    {
        // Beautification hack. "Foo's ghost" is a little bit
        // verbose as a tag. "Foo" on its own should be sufficient.
        tiles.add_text_tag(TAG_NAMED_MONSTER, mon.mname, gc);
    }
    else
        tiles.add_text_tag(TAG_NAMED_MONSTER, mon.proper_name(DESC_PLAIN), gc);
}

const coord_def &TilesFramework::get_cursor() const
{
    return m_region_tile->get_cursor();
}

void TilesFramework::set_need_redraw()
{
    if (in_headless_mode())
        return;

    m_need_redraw = true;
}

bool TilesFramework::need_redraw(unsigned int min_tick_delay) const
{
    unsigned int ticks_passed = (wm->get_ticks() - m_last_tick_redraw);
    if (ticks_passed < min_tick_delay)
        return false;

    return m_need_redraw;
}

int TilesFramework::to_lines(int num_tiles, int tile_height)
{
    return num_tiles * tile_height / get_crt_font()->char_height();
}
#endif
