import { expect, test } from "@odoo/hoot";
import { queryAllTexts } from "@odoo/hoot-dom";
import { contains, defineModels, fields, models, onRpc } from "@web/../tests/web_test_helpers";

import { mountViewEditor } from "@web_studio/../tests/view_editor_tests_utils";

class Timeshift extends models.Model {
    _name = "timeshift";

    start = fields.Datetime();
    stop = fields.Datetime();

    _records = [
        {
            start: "2018-11-30 18:30:00",
            stop: "2018-12-31 18:29:59",
        },
    ];
}

defineModels([Timeshift]);

test("can edit default range in gantt view", async () => {
    onRpc("/web_studio/edit_view", async (request) => {
        const { params } = await request.json();
        expect.step("edit_view");
        expect(params.operations[0].new_attrs.default_range).toBe("month");
        return true;
    });

    await mountViewEditor({
        type: "gantt",
        resModel: "timeshift",
        arch: `<gantt date_start="start" date_stop="stop" default_range="week"/>`,
    });

    expect(".o_web_studio_view_renderer .o_gantt_renderer").toHaveCount(1);

    await contains(".o_web_studio_property_default_range .o_select_menu_toggler").click();
    expect(queryAllTexts(".o_select_menu_menu .o_select_menu_item")).toEqual(["This month", "This quarter", "This week", "This year", "Today"]);
    await contains(".o_select_menu_item:contains('This month')").click();

    expect.verifySteps(["edit_view"]);
});
