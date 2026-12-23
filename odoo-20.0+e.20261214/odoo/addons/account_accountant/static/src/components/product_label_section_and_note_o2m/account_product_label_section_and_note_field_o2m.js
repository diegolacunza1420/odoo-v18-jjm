import {
    ProductLabelSectionAndNoteListRender,
    ProductLabelSectionAndNoteOne2Many,
    productLabelSectionAndNoteOne2Many,
} from "@account/components/product_label_section_and_note_o2m/product_label_section_and_note_field_o2m";
import { registry } from "@web/core/registry";

export class AccountProductLabelSectionAndNoteListRender extends ProductLabelSectionAndNoteListRender {
    setup() {
        super.setup();
        this.knownRecordIdsWithProduct = new Set(this.recordIdsWithProduct);
    }

    get recordIdsWithProduct() {
        return this.props.list.records
            .filter((record) => record.data.product_id)
            .map((record) => record.id);
    }

    revealProductColumnOnNewProduct() {
        const recordIds = this.recordIdsWithProduct;
        const newProductRecordIds = recordIds.filter((id) => !this.knownRecordIdsWithProduct.has(id));
        this.knownRecordIdsWithProduct = new Set(recordIds);
        if (
            newProductRecordIds.length &&
            "product_id" in this.optionalActiveFields &&
            !this.optionalActiveFields["product_id"]
        ) {
            this.optionalActiveFields["product_id"] = true;
            this.saveOptionalActiveFields();
        }
    }

    getActiveColumns() {
        this.revealProductColumnOnNewProduct();
        return super.getActiveColumns();
    }
}

export class AccountProductLabelSectionAndNoteOne2Many extends ProductLabelSectionAndNoteOne2Many {
    static components = {
        ...super.components,
        ListRenderer: AccountProductLabelSectionAndNoteListRender,
    };
}

export const accountProductLabelSectionAndNoteOne2Many = {
    ...productLabelSectionAndNoteOne2Many,
    component: AccountProductLabelSectionAndNoteOne2Many,
};

registry
    .category("fields")
    .add(
        "account_product_label_section_and_note_field_o2m",
        accountProductLabelSectionAndNoteOne2Many
    );
