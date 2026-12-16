import { beforeEach, expect, test } from "@odoo/hoot";
import { click } from "@odoo/hoot-dom";
import { animationFrame, mockVibrate } from "@odoo/hoot-mock";
import {
    defineModels,
    getService,
    mountWebClient,
    onRpc,
    serverState,
} from "@web/../tests/web_test_helpers";
import { mailModels } from "@mail/../tests/mail_test_helpers";

import { WebClientEnterprise } from "@web_enterprise/webclient/webclient";

defineModels(mailModels);

let clientData;

beforeEach(() => {
    clientData = {
        action: {
            tag: "stock_barcode_client_action",
            type: "ir.actions.client",
            res_model: "stock.picking",
            context: {},
        },
        currentState: {
            actions: {},
            data: {
                records: {
                    "barcode.nomenclature": [
                        {
                            id: 1,
                            rule_ids: [],
                        },
                    ],
                    "stock.location": [],
                    "stock.move.line": [],
                    "stock.picking": [],
                },
                nomenclature_id: 1,
            },
            groups: {},
        },
    };
    onRpc("/stock_barcode/get_barcode_data", () => Promise.resolve(clientData.currentState));
    onRpc("/stock_barcode/get_specific_barcode_data", () => ({}));
    onRpc("/stock_barcode/save_barcode_data", () => ({ records: {} }));
    onRpc("stock.quant", "get_stock_barcode_data_records", () => ({
        records: { "stock.quant": [] },
    }));
});

const mountBarcodeClient = async () => {
    await mountWebClient({ WebClient: WebClientEnterprise });
    await getService("action").doAction(clientData.action);
};

async function scan(barcode) {
    getService("barcode").bus.trigger("barcode_scanned", { barcode });
    await animationFrame();
}

test("scan another product after packing a partial line with mandatory put in pack", async () => {
    mockVibrate(() => true);
    clientData.action.context.active_id = 1;
    Object.assign(clientData.currentState.data.records, {
        "product.product": [
            { id: 1, barcode: "P1", display_name: "P1", tracking: "none", uom_id: 1 },
            { id: 2, barcode: "P2", display_name: "P2", tracking: "none", uom_id: 1 },
        ],
        "stock.location": [
            {
                id: 1,
                barcode: "WH-STOCK",
                display_name: "WH/Stock",
                name: "Stock",
                parent_path: "1/",
            },
            {
                id: 2,
                barcode: "CUSTOMER",
                display_name: "Customers",
                name: "Customers",
                parent_path: "",
            },
        ],
        "stock.move.line": [
            {
                id: 1,
                product_id: 1,
                product_uom_id: 1,
                location_id: 1,
                location_dest_id: 2,
                quantity: 2,
                qty_done: 0,
                package_id: false,
                result_package_id: false,
            },
            {
                id: 2,
                product_id: 2,
                product_uom_id: 1,
                location_id: 1,
                location_dest_id: 2,
                quantity: 1,
                qty_done: 0,
                package_id: false,
                result_package_id: false,
            },
        ],
        "stock.picking": [
            {
                id: 1,
                name: "WH/OUT/00001",
                state: "assigned",
                picking_type_code: "outgoing",
                picking_type_id: 1,
                location_id: 1,
                location_dest_id: 2,
                move_ids: [],
                move_line_ids: [1, 2],
                user_id: serverState.userId,
            },
        ],
        "stock.picking.type": [{ id: 1, name: "Delivery Orders" }],
        "stock.quant": [],
        "stock.quant.package": [
            { id: 1, name: "PACK0001", location_id: false, package_type_id: false, quant_ids: [] },
        ],
        "stock.package.type": [],
        "uom.uom": [{ id: 1, name: "Units", factor: 1, rounding: 0.01 }],
    });
    clientData.currentState.data.config = {
        barcode_separator_regex: ".^",
        play_sound: false,
        restrict_put_in_pack: "mandatory",
        restrict_scan_dest_location: "no",
    };
    Object.assign(clientData.currentState.groups, {
        group_tracking_lot: true,
        group_uom: false,
    });
    await mountBarcodeClient();
    await scan("P1");
    // Scanning P2 is blocked until P1 is packed
    await scan("P2");
    expect(".o_notification").toHaveCount(1);
    expect(".o_notification").toHaveText(/You must scan a package or put in pack/);
    expect(".o_barcode_line.o_selected .o_product_label").toHaveText("P1");
    await click(".o_notification_close");
    await animationFrame();
    expect(".o_notification").toHaveCount(0);
    await scan("PACK0001");
    expect(".o_barcode_line").toHaveCount(3);
    expect(".o_barcode_line.o_selected .o_product_label").toHaveText("P1");
    expect(".o_barcode_line.o_selected .qty-done").toHaveText("0");
    await scan("P2");
    expect(".o_notification").toHaveCount(0);
    expect(".o_barcode_line.o_selected .o_product_label").toHaveText("P2");
    expect(".o_barcode_line.o_selected .qty-done").toHaveText("1");
});
