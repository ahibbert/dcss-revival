#ifndef CRAWL_REVIVAL_TOUCH_PICKER_H
#define CRAWL_REVIVAL_TOUCH_PICKER_H

#if defined(REVIVAL_IOS) && defined(USE_TILE_LOCAL)

#include <algorithm>
#include <memory>
#include <vector>

#include "AppHdr.h"
#include "menu.h"
#include "state.h"
#include "revival-touch-target.h"

inline int revival_touch_pick(const string &title,
                              const vector<string> &labels,
                              const string &tag)
{
    class Picker : public Menu
    {
    public:
        explicit Picker(const string &tag)
            : Menu(MF_SINGLESELECT | MF_ARROWS_SELECT, tag, KMC_CONFIRM)
        {
            // Level notes may contain a single long, unspaced word.
            m_ui.title->set_wrap_text(true);
            m_ui.title->set_wrap_long_words(true);
        }

        void add_footer(revival_touch_target_state &touch)
        {
            auto footer = make_shared<ui::Box>(ui::Widget::HORZ);
            auto add = [&](const string &label, command_type cmd) {
                footer->add_child(touch.add(label, [this, &touch, cmd]() {
                    if (alive && !crawl_state.seen_hups && m_ui.popup
                        && ui::top_layout() == m_ui.popup && !process_command(cmd))
                    {
                        *touch.done = true;
                        alive = false;
                    }
                }));
            };
            add("Cancel", CMD_MENU_EXIT);
            add("Up", CMD_MENU_PAGE_UP);
            add("Down", CMD_MENU_PAGE_DOWN);
            m_ui.vbox->add_child(footer);
        }
    };

    if (crawl_state.seen_hups || labels.empty())
        return -1;
    const auto parent = ui::top_layout();
    bool done = false;
    revival_touch_target_state touch;
    touch.done = &done;
    Picker menu(tag);
    menu.set_title(title);
    menu.set_more(string());
    menu.add_entry(new MenuEntry("Cancel", MEL_ITEM, 1, CK_ESCAPE));
    menu_letter key;
    vector<MenuEntry *> rows;
    for (const auto &label : labels)
    {
        auto row = new MenuEntry(label, MEL_ITEM, 1, int(key++));
        menu.add_entry(row);
        rows.push_back(row);
    }
    menu.set_hovered(0);
    menu.add_footer(touch);
    const auto selected = menu.show();
    if (done || crawl_state.seen_hups || parent != ui::top_layout()
        || selected.size() != 1)
    {
        return -1;
    }
    auto it = find(rows.begin(), rows.end(), selected.front());
    return it == rows.end() ? -1 : static_cast<int>(it - rows.begin());
}

#endif
#endif
