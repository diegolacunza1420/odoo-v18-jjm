import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { Component, Plugin, providePlugins, useProps, xml } from "@odoo/owl";
import { defineModels, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { mailModels } from "@mail/../tests/mail_test_helpers";

import { AccountReportController as realAccountReportController } from "@account_reports/components/account_report/controller";
import { AccountReportSearchBar } from "@account_reports/components/account_report/search_bar/search_bar";

defineModels(mailModels);

async function typeSearch(text) {
    const input = document.querySelector(".o_searchview_input");
    input.value = text;
    input.dispatchEvent(new InputEvent("input", { bubbles: true }));
    await animationFrame();
}

function makeControllerWrapper(lines) {
    class AccountReportController extends Plugin {
        reportLoadingPromise = Promise.resolve();
        lines = lines;
        options() { return { search_bar: true }; }
        setLineSearchMatch() {
            realAccountReportController.prototype.setLineSearchMatch.call(this);
            expect.step("setLineSearchMatch");
        }
        invalidateVisibleLines() { expect.step("invalidateVisibleLines"); }
    }

    class SearchBarWrapper extends Component {
        static template = xml`<AccountReportSearchBar t-props="this.props"/>`;
        static components = { AccountReportSearchBar };
        props = useProps();
        setup() {
            providePlugins([AccountReportController]);
        }
    }
    return SearchBarWrapper;
}

const ROOT_ID = "~account.report~0|~account.report.line~1";
const OTHER_ROOT_ID = "~account.report~0|~account.report.line~2";

function makeLine(id, name, level, parentId = null) {
    return { id, name, level, parent_id: parentId };
}

function makeChild(index, name) {
    return makeLine(`${ROOT_ID}|~account.move.line~${index}`, name, 3, ROOT_ID);
}

function makeController(lines, query) {
    return {
        lines,
        searchBarInput: query,
        options: () => ({ search_bar: true }),
        invalidateVisibleLines() {},
        insertLines: realAccountReportController.prototype.insertLines,
        setLineSearchMatch: realAccountReportController.prototype.setLineSearchMatch,
    };
}

test("non-matching lines get search_match set to false", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Revenue", level: 0 },
        { id: "~account.report~0|~account.report.line~2", name: "Expenses", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("revenue");

    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(false);
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("search is case-insensitive", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Revenue", level: 0 },
        { id: "~account.report~0|~account.report.line~2", name: "Expenses", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("REVENUE");

    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(false);
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("partial query matches substrings in line names", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Product Sales", level: 0 },
        { id: "~account.report~0|~account.report.line~2", name: "Service Revenue", level: 0 },
        { id: "~account.report~0|~account.report.line~3", name: "Expenses", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("Sales");

    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(false);
    expect(lines[2].search_match).toBe(false);
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("empty query sets all lines as matching and removes filter option", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Revenue", level: 0 },
        { id: "~account.report~0|~account.report.line~2", name: "Expenses", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));

    // Apply a non-empty search first to put some lines in a non-matching state.
    await typeSearch("revenue");
    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(false);

    // Clearing the input resets every line to visible.
    await typeSearch("");

    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(true);
    expect.verifySteps([
        "setLineSearchMatch",
        "invalidateVisibleLines",
        "setLineSearchMatch",
        "invalidateVisibleLines",
    ]);
});

test("child match makes ancestor lines visible", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Parent", level: 0 },
        { id: '~account.report~0|~account.report.line~1|{"groupby": "fake"}~res.fake~1', name: "Child Match", level: 1 },
        { id: "~account.report~0|~account.report.line~2", name: "Unrelated", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("child");

    expect(lines[0].search_match).toBe(true);  // Parent becomes visible
    expect(lines[1].search_match).toBe(true);  // Matched line
    expect(lines[2].search_match).toBe(false); // Unrelated top-level sibling
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("parent match makes all descendant lines visible", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Parent Match", level: 0 },
        { id: '~account.report~0|~account.report.line~1|{"groupby": "fake"}~res.fake~1', name: "Child", level: 1 },
        { id: '~account.report~0|~account.report.line~1|{"groupby": "fake"}~res.fake~1|{"groupby": "fake2"}~res.fake2~1', name: "Grandchild", level: 2 },
        { id: "~account.report~0|~account.report.line~2", name: "Sibling", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("parent");

    expect(lines[0].search_match).toBe(true);  // Matched line
    expect(lines[1].search_match).toBe(true);  // Child carried down
    expect(lines[2].search_match).toBe(true);  // Grandchild carried down
    expect(lines[3].search_match).toBe(false); // Same-level sibling stops propagation
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("sibling of matched line does not inherit search_match", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Parent", level: 0 },
        { id: '~account.report~0|~account.report.line~1|{"groupby": "fake"}~res.fake~1', name: "Matching Child", level: 1 },
        { id: '~account.report~0|~account.report.line~1|{"groupby": "fake"}~res.fake~2', name: "Other Child", level: 1 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines));
    await typeSearch("matching");

    expect(lines[0].search_match).toBe(true);  // Parent becomes visible
    expect(lines[1].search_match).toBe(true);  // Matched child
    expect(lines[2].search_match).toBe(false); // Sibling at same level not matched
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("initialQuery prop triggers search on mount", async () => {
    const lines = [
        { id: "~account.report~0|~account.report.line~1", name: "Revenue", level: 0 },
        { id: "~account.report~0|~account.report.line~2", name: "Expenses", level: 0 },
    ];
    await mountWithCleanup(makeControllerWrapper(lines), { props: { initialQuery: "revenue" } });
    await animationFrame();

    expect(lines[0].search_match).toBe(true);
    expect(lines[1].search_match).toBe(false);
    expect.verifySteps(["setLineSearchMatch", "invalidateVisibleLines"]);
});

test("unfolded lines below a matching parent are matching", async () => {
    const lines = [
        { ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: true },
        { ...makeLine(OTHER_ROOT_ID, "600000 Expenses", 1), search_match: false },
    ];
    const controller = makeController(lines, "4000");
    controller.insertLines(1, 0, [makeChild(1, "INV/2026/00001"), makeChild(2, "INV/2026/00002")]);

    expect(lines.map((line) => line.search_match)).toEqual([true, true, true, false]);
});

test("loaded lines below a parent shown only because of a child are checked on their own name", async () => {
    // The parent doesn't match: it's only shown because "INV/2026/00002" does.
    const lines = [
        { ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: true },
        { ...makeChild(1, "INV/2026/00001"), search_match: false },
        { ...makeChild(2, "INV/2026/00002"), search_match: true },
    ];
    const controller = makeController(lines, "00002");
    controller.insertLines(3, 0, [makeChild(3, "INV/2026/00003"), makeChild(4, "INV/2026/00002 (bis)")]);

    expect(lines.map((line) => line.search_match)).toEqual([true, false, true, false, true]);
});

test("a matching inserted line makes its ancestors visible", async () => {
    const lines = [{ ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: false }];
    const controller = makeController(lines, "00002");
    controller.insertLines(1, 0, [makeChild(1, "INV/2026/00001"), makeChild(2, "INV/2026/00002")]);

    expect(lines.map((line) => line.search_match)).toEqual([true, false, true]);
});

test("lines outside the inserted range are not checked again", async () => {
    // "600000 Expenses" doesn't match the query: keeping it at true proves it was not looked at.
    const lines = [
        { ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: true },
        { ...makeLine(OTHER_ROOT_ID, "600000 Expenses", 1), search_match: true },
    ];
    const controller = makeController(lines, "4000");
    controller.insertLines(1, 0, [makeChild(1, "INV/2026/00001")]);

    expect(lines.map((line) => line.search_match)).toEqual([true, true, true]);
});

test("inserted lines are matching when the search is empty", async () => {
    const lines = [{ ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: true }];
    const controller = makeController(lines, "");
    controller.insertLines(1, 0, [makeChild(1, "INV/2026/00001"), makeChild(2, "INV/2026/00002")]);

    expect(lines.map((line) => line.search_match)).toEqual([true, true, true]);
});

test("inserting no lines at the end of the report does nothing", async () => {
    const lines = [{ ...makeLine(ROOT_ID, "400000 Product Sales", 1), search_match: true }];
    const controller = makeController(lines, "4000");
    controller.insertLines(1, 0, []);

    expect(lines.map((line) => line.search_match)).toEqual([true]);
});
