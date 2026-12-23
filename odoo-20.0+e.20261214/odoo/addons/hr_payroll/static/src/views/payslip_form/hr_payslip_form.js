import { onMounted, onWillDestroy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

export class PayslipFormModel extends RelationalModel {
    _getNextConfig() {
        const config = super._getNextConfig(...arguments);
        // input changes are only logged in the chatter when they come from this form, which
        // recomputes the payslip when its worked days change
        config.context = { ...config.context, payslip_log_input_changes: true, payslip_form_auto_compute: true };
        return config;
    }
}

const FIELDS_TO_SAVE_AND_COMPUTE = ["employee_id", "version_id", "date_from", "date_to"];
const FIELDS_TO_SAVE = ["line_ids"];
// the inputs and the worked days are recomputed server side on write, see hr.payslip.write()
const FIELDS_TO_CONFIRM = ["input_line_ids", "worked_days_line_ids"];

export class PayslipFormController extends FormController {
    setup() {
        super.setup();
        onWillDestroy(() => (this._destroyed = true));
        onMounted(() => this._computeNewPayslip());
    }

    async create() {
        await super.create(...arguments);
        await this._computeNewPayslip();
    }

    // a new payslip with a prefilled employee, e.g. created from the employee form, is saved and
    // computed right away, the others once the user sets the employee
    async _computeNewPayslip() {
        const root = this.model.root;
        if (root.isNew && this._canAutoCompute(root)) {
            await this._saveAndCompute();
        }
    }

    onRecordChanged(record, changes) {
        super.onRecordChanged(...arguments);
        const root = this.model.root;
        // while the user is asked, the next changes (a second one from the date picker, the values
        // restored by the discard) must not ask again
        if (this._waitingConfirmation || record !== root || !this._canAutoCompute(root)) {
            return;
        }
        if (FIELDS_TO_SAVE_AND_COMPUTE.some((f) => f in changes)) {
            this._confirmManualChanges(
                _t(
                    "Changing the employee, the version or the period will recompute the payslip and discard the manual changes made to its lines.\nDo you want to proceed?"
                ),
                () => this._saveAndCompute()
            );
        } else if (FIELDS_TO_CONFIRM.some((f) => f in changes)) {
            // lines edited in an editable list are saved with the payslip, by the user
            const editsLineInList = FIELDS_TO_CONFIRM.some((f) => {
                const line = f in changes && root.data[f].editedRecord;
                // a line saved from a dialog (the cards) is still in edition when the parent is
                // notified, but flagged _noUpdateParent (see StaticList.validateExtendedRecord)
                return line && !line._noUpdateParent;
            });
            if (editsLineInList) {
                return;
            }
            this._confirmManualChanges(
                _t(
                    "Changing the inputs will recompute the payslip and discard the manual changes made to its lines.\nDo you want to proceed?"
                ),
                () => this._saveOutsideDialog()
            );
        } else if ("struct_id" in changes) {
            this._confirmManualChanges(
                _t(
                    "Changing the structure will recompute the payslip and discard the manual changes made to its lines.\nDo you want to proceed?"
                ),
                () => root.save()
            );
        } else if (FIELDS_TO_SAVE.some((f) => f in changes)) {
            // the payslip lines are recomputed server side on write
            root.save();
        }
    }

    // the lines edited in an editable list are saved by the user: ask before the save recomputes
    // the payslip, as for the inputs saved automatically
    async save(params) {
        const root = this.model.root;
        if (this._canAutoCompute(root)) {
            const changes = await root.getChanges();
            if (FIELDS_TO_CONFIRM.some((f) => f in changes)) {
                let saved = false;
                await this._confirmManualChanges(
                    _t(
                        "Changing the inputs will recompute the payslip and discard the manual changes made to its lines.\nDo you want to proceed?"
                    ),
                    async () => (saved = await super.save(params))
                );
                return saved;
            }
        }
        return super.save(params);
    }

    /**
     * Ask the user before a change recomputes a payslip with manually modified lines, then apply
     * the change, or discard it when they refuse.
     *
     * @param {string} body
     * @param {Function} apply saves the change, awaited before the next changes can ask again
     */
    async _confirmManualChanges(body, apply) {
        const root = this.model.root;
        if (!root.data.line_ids.records.some((line) => line.data.manually_modified)) {
            return apply();
        }
        this._waitingConfirmation = true;
        try {
            const confirmed = await new Promise((resolve) => {
                this.dialogService.add(ConfirmationDialog, {
                    body,
                    confirm: () => resolve(true),
                    cancel: () => resolve(false),
                    dismiss: () => resolve(false),
                });
            });
            // the next changes are still ignored while applying: the lines are only reset once
            // the payslip is saved
            if (confirmed) {
                await apply();
            } else {
                await root.discard();
            }
        } finally {
            this._waitingConfirmation = false;
        }
    }

    getStaticActionMenuItems() {
        return {
            ...super.getStaticActionMenuItems(),
            compute: {
                isAvailable: () => this._canAutoCompute(this.model.root),
                sequence: 5,
                icon: "refresh",
                description: _t("Compute"),
                callback: () => this._saveAndCompute(),
            },
        };
    }

    _canAutoCompute(record) {
        return record.data.state === "draft" && !record.data.credit_note && record.data.employee_id;
    }

    // Save & New keeps the dialog of the input open on a new input, which belongs to the current
    // list: saving the payslip now reloads the list and strands that input (crash when it is
    // saved). Wait for the dialog of the inputs to close, the payslip is then saved once with all
    // the inputs. Other dialogs (the payslip itself opened in a dialog) do not matter.
    _saveOutsideDialog() {
        this._pendingSave ||= (async () => {
            while (document.querySelector(".o_dialog .o_hr_payslip_input_form")) {
                await new Promise((resolve) => setTimeout(resolve, 100));
            }
            this._pendingSave = null;
            if (!this._destroyed) {
                return this.model.root.save();
            }
        })();
        return this._pendingSave;
    }

    // the save does not compute the payslip itself, see hr.payslip.write()
    async _saveAndCompute() {
        const root = this.model.root;
        this.ui.block();
        try {
            if (!(await root.save())) {
                return;
            }
            try {
                await this.orm.call("hr.payslip", "compute_sheet", [[root.resId]]);
            } finally {
                await root.load();
            }
        } finally {
            this.ui.unblock();
        }
    }
}

export const payslipFormView = {
    ...formView,
    Model: PayslipFormModel,
    Controller: PayslipFormController,
};

registry.category("views").add("hr_payslip_form", payslipFormView);
