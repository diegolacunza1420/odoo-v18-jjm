import { describe, expect, test } from "@odoo/hoot";
import { advanceTime, animationFrame } from "@odoo/hoot-mock";
import {
    clickSave,
    contains,
    defineModels,
    models,
    mountView,
    onRpc,
    selectFieldDropdownItem,
} from "@web/../tests/web_test_helpers";
import { defineHrPayrollModels } from "@hr_payroll/../tests/hr_payroll_test_helpers";
import { HrPayslip } from "@hr_payroll/../tests/mock_server/mock_models/hr_payslip";
import { HrPayslipLine } from "@hr_payroll/../tests/mock_server/mock_models/hr_payslip_line";
import { HrSalaryRule } from "@hr_payroll/../tests/mock_server/mock_models/hr_salary_rule";

class HrPayslipInput extends models.ServerModel {
    _name = "hr.payslip.input";
}

defineHrPayrollModels();
defineModels([HrPayslipInput]);
describe.current.tags("desktop");

const PAYSLIP_FORM_ARCH = `
    <form js_class="hr_payslip_form">
        <field name="employee_id"/>
        <field name="state" invisible="1"/>
        <field name="credit_note" invisible="1"/>
        <field name="line_ids">
            <list>
                <field name="name"/>
                <field name="manually_modified"/>
            </list>
        </field>
        <field name="input_line_ids">
            <list editable="bottom">
                <field name="salary_rule_id" domain="[]"/>
                <field name="name"/>
                <field name="amount"/>
            </list>
        </field>
    </form>
`;
const INPUTS = ".o_field_widget[name=input_line_ids]";

test("input lines edited in an editable list are only saved with the payslip", async () => {
    HrSalaryRule._records.push({ id: 1, name: "Cost-of-living allowance" });
    HrPayslip._records.push({ id: 1, employee_id: 100, state: "draft", credit_note: false });
    onRpc("web_save", () => {
        expect.step("web_save");
    });

    await mountView({ type: "form", resModel: "hr.payslip", resId: 1, arch: PAYSLIP_FORM_ARCH });

    await contains(`${INPUTS} .o_field_x2many_list_row_add button`).click();
    expect(`${INPUTS} .o_data_row.o_selected_row`).toHaveCount(1);
    expect.verifySteps([]);

    await selectFieldDropdownItem("salary_rule_id", "Cost-of-living allowance");
    await contains(`${INPUTS} .o_data_row [name=amount] input`).edit("250");
    expect(`${INPUTS} .o_data_row.o_selected_row`).toHaveCount(1);
    expect.verifySteps([]);

    await clickSave();
    expect.verifySteps(["web_save"]);
    expect(`${INPUTS} .o_data_row`).toHaveCount(1);
    expect(`${INPUTS} .o_data_row [name=salary_rule_id]`).toHaveText("Cost-of-living allowance");
    expect(`${INPUTS} .o_data_row [name=amount]`).toHaveText("250.00");
});

test("saving input lines edited in an editable list asks before discarding manual changes", async () => {
    HrSalaryRule._records.push({ id: 1, name: "Cost-of-living allowance" });
    HrPayslipLine._records.push({ id: 1, slip_id: 1, name: "Basic Salary", manually_modified: true });
    HrPayslip._records.push({
        id: 1,
        employee_id: 100,
        state: "draft",
        credit_note: false,
        line_ids: [1],
    });
    onRpc("web_save", () => {
        expect.step("web_save");
    });

    await mountView({ type: "form", resModel: "hr.payslip", resId: 1, arch: PAYSLIP_FORM_ARCH });

    await contains(`${INPUTS} .o_field_x2many_list_row_add button`).click();
    await selectFieldDropdownItem("salary_rule_id", "Cost-of-living allowance");
    await contains(`${INPUTS} .o_data_row [name=amount] input`).edit("250");
    await clickSave();
    await animationFrame();
    expect(".modal-body").toHaveText(/^Changing the inputs will recompute the payslip/);
    expect.verifySteps([]);

    await contains(".modal .btn-primary").click();
    expect.verifySteps(["web_save"]);
    expect(".modal").toHaveCount(0);
});

const PAYSLIP_CARDS_ARCH = `
    <form js_class="hr_payslip_form">
        <field name="employee_id"/>
        <field name="state" invisible="1"/>
        <field name="credit_note" invisible="1"/>
        <field name="line_ids">
            <list>
                <field name="name"/>
                <field name="manually_modified"/>
            </list>
        </field>
        <field name="input_line_ids" mode="kanban">
            <kanban>
                <templates>
                    <t t-name="card">
                        <field name="salary_rule_id"/>
                        <field name="amount"/>
                    </t>
                </templates>
            </kanban>
            <form>
                <group class="o_hr_payslip_input_form">
                    <field name="salary_rule_id" domain="[]"/>
                    <field name="amount"/>
                </group>
            </form>
        </field>
    </form>
`;

test("inputs added from the cards dialog with Save & New", async () => {
    HrSalaryRule._records.push(
        { id: 1, name: "Cost-of-living allowance" },
        { id: 2, name: "Bonus" }
    );
    HrPayslip._records.push({ id: 1, employee_id: 100, state: "draft", credit_note: false });
    // a real save takes time: the list is reloaded while the dialog already shows the next input
    onRpc("web_save", async () => {
        expect.step("web_save");
        await new Promise((resolve) => setTimeout(resolve, 200));
    });

    await mountView({ type: "form", resModel: "hr.payslip", resId: 1, arch: PAYSLIP_CARDS_ARCH });

    await contains(`${INPUTS} .o-kanban-button-new`).click();
    await selectFieldDropdownItem("salary_rule_id", "Cost-of-living allowance");
    await contains(".modal [name=amount] input").edit("250");
    await contains(".modal .o_form_button_save_new").click();

    await selectFieldDropdownItem("salary_rule_id", "Bonus");
    await contains(".modal [name=amount] input").edit("100");
    await contains(".modal .o_form_button_save_new").click();
    expect.verifySteps([]);
    await contains(".modal .o_form_button_cancel").click();
    await advanceTime(500);

    // one save for both inputs, once the dialog is closed
    expect.verifySteps(["web_save"]);
    expect(`${INPUTS} article.o_kanban_record`).toHaveCount(2);
});

test("input saved with Save & New is saved with the payslip when the next dialog is cancelled", async () => {
    HrSalaryRule._records.push({ id: 1, name: "Cost-of-living allowance" });
    HrPayslip._records.push({ id: 1, employee_id: 100, state: "draft", credit_note: false });
    onRpc("web_save", () => {
        expect.step("web_save");
    });

    await mountView({ type: "form", resModel: "hr.payslip", resId: 1, arch: PAYSLIP_CARDS_ARCH });

    await contains(`${INPUTS} .o-kanban-button-new`).click();
    await selectFieldDropdownItem("salary_rule_id", "Cost-of-living allowance");
    await contains(".modal [name=amount] input").edit("250");
    await contains(".modal .o_form_button_save_new").click();
    expect.verifySteps([]);

    await contains(".modal .o_form_button_cancel").click();
    await advanceTime(500);
    expect.verifySteps(["web_save"]);
    expect(`${INPUTS} article.o_kanban_record`).toHaveCount(1);
});

test("an input saved from the cards dialog saves the payslip once the dialog is closed", async () => {
    HrSalaryRule._records.push({ id: 1, name: "Cost-of-living allowance" });
    HrPayslip._records.push({ id: 1, employee_id: 100, state: "draft", credit_note: false });
    onRpc("web_save", () => {
        expect.step("web_save");
    });

    await mountView({ type: "form", resModel: "hr.payslip", resId: 1, arch: PAYSLIP_CARDS_ARCH });

    await contains(`${INPUTS} .o-kanban-button-new`).click();
    await selectFieldDropdownItem("salary_rule_id", "Cost-of-living allowance");
    await contains(".modal [name=amount] input").edit("250");
    await contains(".modal .o_form_button_save").click();
    await advanceTime(500);
    expect.verifySteps(["web_save"]);
});
