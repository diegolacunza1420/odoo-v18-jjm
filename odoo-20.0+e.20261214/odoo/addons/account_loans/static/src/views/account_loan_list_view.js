import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { fileUploadListView } from "@account/views/file_upload_list/file_upload_list_view";
import { FileUploadListRenderer } from "@account/views/file_upload_list/file_upload_list_renderer";

export class AccountLoanListRenderer extends FileUploadListRenderer {
    setup() {
        super.setup();
        this.dropZoneTitle = _t("Drop an amortization schedule to create a new loan.");
    }
}

export const accountLoanListView = {
    ...fileUploadListView,
    Renderer: AccountLoanListRenderer,
};

registry.category("views").add("account_loan_list", accountLoanListView);
