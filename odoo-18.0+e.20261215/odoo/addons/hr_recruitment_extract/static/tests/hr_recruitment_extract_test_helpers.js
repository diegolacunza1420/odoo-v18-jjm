import { HrCandidate } from "@hr_recruitment_extract/../tests/mock_server/mock_models/hr_candidate";
import { mailModels } from "@mail/../tests/mail_test_helpers";
import { defineModels } from "@web/../tests/web_test_helpers";

export const hrRecruitmentExtractModels = { ...mailModels, HrCandidate };

export function defineHrRecruitmentExtractModels() {
    return defineModels(hrRecruitmentExtractModels);
}
