import { expect, test } from "@odoo/hoot";
import { formatRefundInfo } from "@l10n_it_pos/app/overrides/helpers/utils";

test("refund reference fields are separated by a single space", () => {
    expect(formatRefundInfo("918", "1", "06102026", "99IEB062700")).toBe(
        "REFUND 0918 0001 06102026 99IEB062700"
    );
    expect(formatRefundInfo(918, 1, "06102026", "99IEB062700")).toBe(
        "REFUND 0918 0001 06102026 99IEB062700"
    );
});

test("missing refund reference fields leave no extra space", () => {
    expect(formatRefundInfo(false, false, false, "99IEB062700")).toBe("REFUND 99IEB062700");
    expect(formatRefundInfo("918", false, "06102026", "99IEB062700")).toBe(
        "REFUND 0918 06102026 99IEB062700"
    );
});
