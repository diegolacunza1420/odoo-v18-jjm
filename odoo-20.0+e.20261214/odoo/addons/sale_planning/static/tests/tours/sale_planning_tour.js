import { registry } from "@web/core/registry";

const planningTestTour = registry.category("web_tour.tours").get("planning_test_tour");

registry.category("web_tour.tours").add("sale_planning_test_tour", {
    steps: () => [
        ...planningTestTour.steps(),
        {
            trigger: ".o_notification:contains(Open shifts and sales orders assigned)",
            content: "Wait for the shifts to be auto planned",
        },
        {
            trigger: ".o_gantt_pill.opacity-25",
            content: "Wait for the auto planned shifts to be highlighted",
        },
        {
            // Any reload of the gantt view clears its cell selection. Removing the
            // filter starts the last one and supersedes those still pending.
            trigger: ".o_searchview_facet:contains(Shifts Planned) .o_facet_remove",
            content: "Stop highlighting the auto planned shifts",
            run: "click",
        },
        {
            trigger: ".o_gantt_renderer:not(:has(.o_gantt_pill.opacity-25))",
            content: "Wait for the gantt view to be reloaded",
        },
        {
            trigger: ".o_gantt_cell.o_gantt_hoverable",
            content: "Click on magnify icon to see list of sale order",
            run: "click",
        },
        {
            trigger: ".o_multi_selection_buttons button:contains(Plan)",
            content: "click on Plan button",
            run: "click",
        },
        {
            trigger: "tr.o_data_row td[data-tooltip='Junior Developer']",
            content: "Select the slot and plan orders",
            run: "click",
        },
        {
            trigger: ".o_gantt_pill span:contains(Junior Developer)",
            content: "Check the naming format when SO is selected from magnify icon",
        },
    ],
});
