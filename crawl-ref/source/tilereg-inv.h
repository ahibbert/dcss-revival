#ifdef USE_TILE_LOCAL
#pragma once

#include "tilereg-grid.h"

class InventoryRegion : public GridRegion
{
public:
    InventoryRegion(const TileRegionInit &init);

    virtual void update() override;
    virtual int handle_mouse(wm_mouse_event &event) override;
    bool first_item_center(int &x, int &y) const;
    bool item_center_at(int n, int &x, int &y, string &desc) const;
    virtual bool update_tip_text(string &tip) override;
    virtual bool update_tab_tip_text(string &tip, bool active) override;
    virtual bool update_alt_text(string &alt) override;

    virtual const string name() const override { return "Inventory"; }

protected:
    virtual void pack_buffers() override;
    virtual void draw_tag() override;
    virtual void activate() override;

private:
    bool _is_next_button(int idx);
    bool _is_prev_button(int idx);
    int _real_item_count();
};

#endif
