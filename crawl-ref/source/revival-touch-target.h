#ifndef CRAWL_REVIVAL_TOUCH_TARGET_H
#define CRAWL_REVIVAL_TOUCH_TARGET_H

#if defined(REVIVAL_IOS) && defined(USE_TILE_LOCAL)

#include <algorithm>
#include <functional>
#include <memory>
#include <string>

#include "tilesdl.h"
#include "ui.h"

struct revival_touch_target_state
{
    bool *done;
    int next_id = 0;
    int armed_id = -1;
    ui::Region armed_region;

    void disarm() { armed_id = -1; }

    std::shared_ptr<ui::Text> add(const std::string &label,
                                  std::function<void()> on_activate)
    {
        auto target = std::make_shared<ui::Text>();
        target->set_text(formatted_string("[ " + label + " ]", CYAN));
        target->set_wrap_text(true);
        target->set_margin_for_sdl(4, 8, 4, 8);
        target->min_size().width = 0;
        target->min_size().height = std::max(44,
            static_cast<int>(tiles.get_crt_font()->char_height()) * 2);
        target->expand_h = true;
        const int target_id = next_id++;
        std::weak_ptr<ui::Text> weak_target = target;
        target->on_mousedown_event([this, target_id, weak_target](const ui::MouseEvent& ev) {
            if (ev.button() != ui::MouseEvent::Button::Left)
                return false;
            auto target = weak_target.lock();
            if (!target)
                return true;
            armed_id = target_id;
            armed_region = target->get_region();
            return true;
        });
        target->on_mouseup_event([this, target_id, weak_target, on_activate](const ui::MouseEvent& ev) {
            if (ev.button() != ui::MouseEvent::Button::Left)
                return false;
            auto target = weak_target.lock();
            const bool activate = armed_id == target_id && !*done && target
                && target->get_region() == armed_region
                && target->get_region().contains_point(ev.x(), ev.y());
            disarm();
            if (activate)
                on_activate();
            return true;
        });
        target->on_mouseleave_event([this, target_id](const ui::MouseEvent&) {
            if (armed_id == target_id)
                disarm();
            return true;
        });
        return target;
    }
};

#endif
#endif
