import { fields, models } from "@web/../tests/web_test_helpers";

export class HrApplicant extends models.ServerModel {
    _name = "hr.applicant";

    partner_name = fields.Char();
}
