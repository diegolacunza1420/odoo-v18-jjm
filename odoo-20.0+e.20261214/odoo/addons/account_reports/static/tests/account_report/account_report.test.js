import { expect, queryAll, queryFirst, resize, test, waitUntil } from "@odoo/hoot";
import { advanceTime } from "@odoo/hoot-mock";

import {
    click,
    contains,
    mailModels,
} from  "@mail/../tests/mail_test_helpers";

import {
    defineModels,
    getService,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { WebClient } from "@web/webclient/webclient";
import { download } from "@web/core/network/download";

// Due to dependency with mail module, we have to define their models for our tests.
defineModels(mailModels);

const getOptionMockResponse = {
    "companies": [],
    "variants_source_id": 14,
    "has_inactive_variants": false,
    "available_variants": [],
    "selected_variant_id": 14,
    "sections_source_id": 14,
    "sections": [],
    "has_inactive_sections": false,
    "report_id": 14,
    "date": {
        "string": "2025",
        "period_type": "year",
        "date_from": "2025-01-01",
        "date_to": "2025-12-31",
        "default_opening_date": "this_year"
    },
    "filter_date": {
        "filters": {
            "month": {
                "key": "month",
                "start_day": 1,
                "start_month": 1,
                "months_per_period": 1,
            },
            "quarter": {
                "key": "quarter",
                "start_day": 1,
                "start_month": 1,
                "months_per_period": 3,
            },
            "year": {
                "key": "year",
                "start_day": 1,
                "start_month": 1,
                "months_per_period": 12,
            },
        }
    },
    "available_horizontal_groups": [],
    "selected_horizontal_group_id": null,
    "account_type": [],
    "all_entries": false,
    "aml_ir_filters": [],
    "buttons": [],
    "export_mode": null,
    "hide_0_lines": false,
    "multi_currency": false,
    "partner": false,
    "partner_categories": [],
    "selected_partner_ids": [],
    "partner_ids": [],
    "selected_partner_categories": [],
    "unreconciled": false,
    "rounding_unit": "decimals",
    "rounding_unit_names": {
        "decimals": ".$",
    },
    "search_bar": false,
    "unfold_all": false,
    "unfolded_lines": [],
    "column_headers": [],
    "columns": [
        {
            "name": "A column",
            "column_group_index": 0,
            "expression_label": "a_column",
            "sortable": false,
            "figure_type": "string",
            "blank_if_zero": false,
            "style": ""
        },
    ],
    "column_groups": {0: {"forced_options": {}, "forced_domain": []}
    },
    "custom_display_config": {},
    "filters": {},
    "user_groups": {},
};

const getReportInformationMockResponse = {
    "caret_options": {},
    "column_headers_render_data": {"level_colspan": [1], "level_repetitions": [1], "custom_subheaders": []},
    "column_groups_totals": {0: {}},
    "context": {},
    "annotations": {},
    "lines": [
        {
            "id": "~account.report~14|~res.partner~1",
            "name": "A partner",
            "columns": [
                {
                    "auditable": false,
                    "blank_if_zero": false,
                    "column_group_index": 0,
                    "currency": null,
                    "currency_symbol": "",
                    "digits": 1,
                    "expression_label": "a_column",
                    "figure_type": "string",
                    "green_on_positive": false,
                    "has_sublines": false,
                    "is_zero": false,
                    "name": "",
                    "no_format": null,
                    "report_line_id": null,
                    "sortable": false
                },
            ],
            "level": 1,
            "trust": "normal",
            "unfoldable": true,
            "unfolded": false,
            "expand_function": "some_expand_function"
        },
    ],
    "warnings": {},
    "report": { "company_name": "YourCompany", "company_country_code": "US", "company_currency_symbol": "$", "name": "A report", "root_report_id": "account.report()"}
};

const getExpandedLinesMockResponse = [
    {
        "id": "~account.report~14|~res.partner~1|0~account.move.line~1",
        "parent_id": "~account.report~14|~res.partner~1",
        "name": "first move line",
        "columns": [
            {
                "auditable": false,
                "blank_if_zero": false,
                "column_group_index": 0,
                "currency": null,
                "currency_symbol": "$",
                "digits": 1,
                "expression_label": "a_column",
                "figure_type": "string",
                "green_on_positive": false,
                "has_sublines": false,
                "is_zero": false,
                "name": "first value",
                "no_format": "first value",
                "report_line_id": null,
                "sortable": false
            },
        ],
        "level": 3
    },
    {
        "id": "~account.report~14|~res.partner~1|0~account.move.line~11",
        "parent_id": "~account.report~14|~res.partner~1",
        "name": "second move line",
        "columns": [
            {
                "auditable": false,
                "blank_if_zero": false,
                "column_group_index": 0,
                "currency": null,
                "currency_symbol": "$",
                "digits": 1,
                "expression_label": "a_column",
                "figure_type": "string",
                "green_on_positive": false,
                "has_sublines": false,
                "is_zero": false,
                "name": "second value",
                "no_format": "second value",
                "report_line_id": null,
                "sortable": false
            },
        ],
        "level": 3
    },
];


test("Test unfold loaded line", async() => {
    async function mockRpcReport({ method, model }) {
        if (model === 'account.report') {
            if (method === 'get_options') {
                return getOptionMockResponse;
            }
            if (method === 'get_report_information') {
                return getReportInformationMockResponse;
            }
            if (method === 'get_expanded_lines') {
                mockRpcReport.getExpandedLineCallCount = (mockRpcReport.getExpandedLineCallCount || 0) + 1;
                return getExpandedLinesMockResponse;
            }
            if (method === "get_annotations_from_client") {
                return [];
            }
        }
    }
    onRpc(mockRpcReport);

    await mountWithCleanup(WebClient);
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "account_report",
        params: {},
    })

    await click(".btn_foldable");
    await contains(".unfolded", { count: 1 });
    await click(".btn_foldable");
    await contains(".unfolded", { count: 0 });
    await click(".btn_foldable");
    await contains(".unfolded", { count: 1 });

    // Only one call to get_expanded_lines, as we unfolded/folded/unfolded the same line
    expect(mockRpcReport.getExpandedLineCallCount).toEqual(1);
});

test("Unfold lines answered out of order", async () => {
    // The lower line is still waiting for the server when the upper one, unfolded after it, gets its children
    const lowerLineAnswer = Promise.withResolvers();
    onRpc(async ({ args, method, model }) => {
        if (model === "account.report") {
            if (method === "get_options") {
                return getOptionMockResponse;
            }
            if (method === "get_report_information") {
                const [partnerA] = getReportInformationMockResponse.lines;
                return {
                    ...getReportInformationMockResponse,
                    lines: [partnerA, { ...partnerA, id: "~account.report~14|~res.partner~2", name: "B partner" }],
                };
            }
            if (method === "get_expanded_lines") {
                const lineId = args[2];
                const partnerName = lineId.endsWith("~1") ? "A" : "B";
                if (partnerName === "B") {
                    await lowerLineAnswer.promise;
                }
                return [{
                    ...getExpandedLinesMockResponse[0],
                    id: `${lineId}|0~account.move.line~1`,
                    parent_id: lineId,
                    name: `${partnerName} move line`,
                }];
            }
            if (method === "get_annotations_from_client") {
                return [];
            }
        }
    });

    await mountWithCleanup(WebClient);
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "account_report",
        params: {},
    });

    await click(".btn_foldable:eq(1)");
    await click(".btn_foldable:first");
    await contains(".unfolded", { count: 1 });
    lowerLineAnswer.resolve();
    await contains(".line_name:contains('B move line')");
    expect(queryAll(".line_name").map((line) => line.textContent)).toEqual([
        "A partner",
        "A move line",
        "B partner",
        "B move line",
    ]);
});

test("can execute account report download actions", async function () {
    patchWithCleanup(download, {
        _download: async ({ url, data }) => {
            expect.step(url);
            expect(data).toEqual(
                {
                    model: "some_model",
                    options: {
                        someOption: true,
                    },
                    output_format: "pdf",
                },
                { message: "should give the correct data" }
            );
            return Promise.resolve();
        },
    });

    await mountWithCleanup(WebClient);
    await getService("action").doAction({
        data: {
            model: "some_model",
            options: {
                someOption: true,
            },
            output_format: "pdf",
        },
        type: "ir_actions_account_report_download",
    });

    expect.verifySteps(["/account_reports"]);
});

test("make sure the virtual grid is somewhat working", async () => {
    async function mockRpcReport({ method, model }) {
        if (model === 'account.report') {
            if (method === 'get_options') {
                return getOptionMockResponse;
            }
            if (method === 'get_report_information') {
                return getReportInformationMockResponse;
            }
            if (method === 'get_expanded_lines') {
                // duplicate the lines 100 times to get 200 lines so the scrolling has some effect.
                return getExpandedLinesMockResponse.flatMap(line => {
                    const copies = [];
                    for (let i = 0; i < 100; i++) {
                        copies.push({
                            ...line,
                            id: line.id + "_" + i,
                            name: line.name + " " + i,
                        });
                    }
                    return copies;
                });
            }
            if (method === "get_annotations_from_client") {
                return [];
            }
        }
    }
    onRpc(mockRpcReport);

    await mountWithCleanup(WebClient);
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "account_report",
        params: {},
    });

    await click(".btn_foldable");
    await contains(".unfolded", { count: 1 });
    expect(document.querySelectorAll('tr[data-id="line"]').length).toBeLessThan(100, { message: "should not have rendered all the lines of the report" });
    expect(':nth-child(1 of tr:not(.o_hidden)[data-id="line"])').toHaveText("A partner");
    await contains(':nth-child(2 of tr:not(.o_hidden)[data-id="line"])');

    // prevent the window size to be the height of the table.
    await resize({ height: 800 });
    // wait for the resize event to fire, and the virtual grid to recompute (500 should be enough as it takes ~50ms in reality)
    await advanceTime(500, { animationFrame: true });

    let scrollContainer = document.querySelector(".o_account_report_scroll_container");
    if ((await getService("ui")).isSmall) {
        // On mobile, the scroll container changes since the layout change.
        scrollContainer = document.querySelector(".account_report");
    }
    const tbody = scrollContainer.querySelector("tbody");
    const topSpacer = tbody.querySelector("tr:first-child");
    const bottomSpacer = tbody.querySelector("tr:last-child");
    const getSpacerHeight = (el) => parseFloat(el.style.height) || 0;

    expect(getSpacerHeight(topSpacer)).toBe(0, { message: "top spacer should be 0 at scroll top" });
    expect(getSpacerHeight(bottomSpacer)).toBeGreaterThan(0, { message: "bottom spacer should account for unrendered lines below" });

    scrollContainer.scrollTop = document.querySelector(':nth-last-child(1 of tr:not(.o_hidden)[data-id="line"])').offsetTop;
    await advanceTime(500, { animationFrame: true });
    expect(':nth-child(1 of tr:not(.o_hidden)[data-id="line"])').not.toHaveText("A partner");
    expect(':nth-last-child(1 of tr:not(.o_hidden)[data-id="line"])').not.toHaveText("second move line 99 second value");

    scrollContainer.scrollTop = scrollContainer.scrollHeight;
    await advanceTime(500, { animationFrame: true });
    expect(':nth-last-child(1 of tr:not(.o_hidden)[data-id="line"])').toHaveText("second move line 99 second value");

    expect(getSpacerHeight(topSpacer)).toBeGreaterThan(0, { message: "top spacer should account for unrendered lines above" });
    expect(getSpacerHeight(bottomSpacer)).toBe(0, { message: "bottom spacer should be 0 at scroll bottom" });

    // Record the DOM rows at the bottom to verify they are reused (not recreated) when scrolling back up.
    const rowsAtBottom = [...document.querySelectorAll('tr[data-id="line"]')];

    scrollContainer.scrollTop = 0;
    await advanceTime(500, { animationFrame: true });
    expect(':nth-child(1 of tr:not(.o_hidden)[data-id="line"])').toHaveText("A partner");
    expect(':nth-last-child(1 of tr:not(.o_hidden)[data-id="line"])').not.toHaveText("second move line 99 second value");

    // The virtual grid reuses existing DOM rows rather than destroying and recreating them.
    const rowsAtTop = [...document.querySelectorAll('tr[data-id="line"]')];
    expect(rowsAtTop.length).toBe(rowsAtBottom.length, { message: "scrolling should not create or destroy DOM rows" });
    const rowsAtTopSet = new Set(rowsAtTop);
    for (const row of rowsAtBottom) {
        expect(rowsAtTopSet.has(row)).toBe(true, { message: "every DOM row from the bottom should still be present at the top" });
    }
});

test.tags("desktop");
test("virtual grid shows the top lines after a slow reload re-creates the scroll container", async () => {
    const lines = Array.from({ length: 200 }, (_, i) => ({
        ...getReportInformationMockResponse.lines[0],
        id: `~account.report~14|~res.partner~${i + 1}`,
        name: `Partner ${i}`,
        unfoldable: false,
        expand_function: null,
    }));
    let getOptionsCount = 0;
    let pendingReportInformation = null;
    onRpc(({ method, model }) => {
        if (model !== "account.report") {
            return;
        }
        if (method === "get_options") {
            // Return other options on reload, so the report information isn't taken from the cache.
            getOptionsCount++;
            if (getOptionsCount === 1) {
                return getOptionMockResponse;
            }
            return {
                ...getOptionMockResponse,
                date: { ...getOptionMockResponse.date, string: "Q4 2025", period_type: "quarter", date_from: "2025-10-01" },
            };
        }
        if (method === "get_report_information") {
            const response = { ...getReportInformationMockResponse, lines };
            return pendingReportInformation ? pendingReportInformation.promise.then(() => response) : response;
        }
        if (method === "get_annotations_from_client") {
            return [];
        }
    });

    await mountWithCleanup(WebClient);
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "account_report",
        params: {},
    });
    await resize({ height: 800 });
    await advanceTime(500, { animationFrame: true });

    const firstLine = ':nth-child(1 of tr:not(.o_hidden)[data-id="line"])';
    const oldScrollContainer = document.querySelector(".o_account_report_scroll_container");
    oldScrollContainer.scrollTop = oldScrollContainer.scrollHeight;
    await advanceTime(500, { animationFrame: true });
    expect(firstLine).not.toHaveText("Partner 0");

    // Change the date filter, with a report information slow enough for the loading spinner
    // to replace the table, and so the scroll container.
    pendingReportInformation = Promise.withResolvers();
    await click(".o_control_panel button:has(i[data-icon=calendar_today])");
    await click(".dropdown-item.date_filter_quarter");
    await waitUntil(() => !queryFirst(".o_account_report_scroll_container"));

    pendingReportInformation.resolve();
    const newScrollContainer = await waitUntil(() => queryFirst(".o_account_report_scroll_container"));
    expect(newScrollContainer).not.toBe(oldScrollContainer);
    expect(newScrollContainer).toHaveProperty("scrollTop", 0);

    // The new container is at the top, so the virtual grid must render the first lines, without any scroll event.
    await waitUntil(() => queryFirst(firstLine)?.textContent.includes("Partner 0"), {
        message: "the virtual grid should render the first lines in the new scroll container",
    });
    expect(firstLine).toHaveText("Partner 0");
    expect(newScrollContainer).toHaveProperty("scrollTop", 0);
    expect(".o_account_report_scroll_container").toHaveCount(1);
});
