import { _t } from "@web/core/l10n/translation";
import { AccountReportController } from "@account_reports/components/account_report/controller";
import { AccountReportFilters } from "@account_reports/components/account_report/filters/filters";

export class L10nBePartnerVatListingFilters extends AccountReportFilters {
    get filterExtraOptionsData() {
        return {
            ...super.filterExtraOptionsData,
            partner_vat_listing_show_excluded: {
                name: _t("Excluded Partners"),
                show: this.controller.cachedFilterOptions().partner_vat_listing_exclusion_enabled,
            },
        };
    }

    get selectedExtraOptions() {
        const selectedExtraOptions = super.selectedExtraOptions;
        if (!this.controller.cachedFilterOptions().partner_vat_listing_show_excluded) {
            return selectedExtraOptions;
        }
        const excludedPartnersName = _t("With Excluded Partners");
        return selectedExtraOptions
            ? `${selectedExtraOptions}, ${excludedPartnersName}`
            : excludedPartnersName;
    }
}

AccountReportController.registerCustomComponent(L10nBePartnerVatListingFilters);
