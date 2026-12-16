import { fields, models } from "@web/../tests/web_test_helpers";

export class HrCandidate extends models.ServerModel {
    _name = "hr.candidate";

    partner_name = fields.Char();
}
