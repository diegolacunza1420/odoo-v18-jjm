import { after, test, expect, getFixture } from "@odoo/hoot";
import { registerTemplate } from "@web/core/templates";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";

definePosModels();

/**
 * Python receipt templates (e.g. the receipt style) are fetched from the server when the POS
 * starts, which the unit test mock server does not provide: register a stub instead.
 */
function registerReceiptStyleTemplate() {
    after(
        registerTemplate(
            "point_of_sale.pos_order_receipt_style",
            "/l10n_at_pos",
            `<t t-name="point_of_sale.pos_order_receipt_style"><style/></t>`
        )
    );
}

test("closing receipt iframe exposes the elements needed for printing", async () => {
    registerReceiptStyleTemplate();
    const store = await setupPosEnv();
    const container = document.createElement("div");
    container.id = "receipt-iframe-container";
    getFixture().appendChild(container);

    const iframe = await store.ticketPrinter.generateIframe("l10n_at_pos.ClosingReceipts", {
        config: store.config,
        heading: "October 2026",
        data: { receipt_number: "42" },
        qrImage: "",
        raw_data: { gross_amount_standard: "120.00" },
        mappedName: { gross_amount_standard: "Gross Amount Standard" },
    });
    const printer = { _instance: { getStyle: () => ({ maxWidth: 512, fontSize: 22 }) } };
    await store.ticketPrinter.setIframeSizeFromPrinter(iframe, printer);

    const receipt = iframe.contentDocument.getElementById("pos-receipt");
    expect(receipt.querySelector("head #printer-receipt-style")).not.toBe(null);
    expect(receipt).toHaveText(/Gross Amount Standard\s*120.00/);
});
