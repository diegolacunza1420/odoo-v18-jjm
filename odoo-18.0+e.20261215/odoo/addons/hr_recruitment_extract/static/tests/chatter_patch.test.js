import { defineHrRecruitmentExtractModels } from "@hr_recruitment_extract/../tests/hr_recruitment_extract_test_helpers";
import {
    click,
    contains,
    inputFiles,
    openFormView,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { describe, expect, test } from "@odoo/hoot";
import { onRpc, pagerNext } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineHrRecruitmentExtractModels();

test("uploading a file reloads the candidate after switching records", async () => {
    const pyEnv = await startServer();
    const [candidateId_1, candidateId_2] = pyEnv["hr.candidate"].create([
        { partner_name: "first candidate" },
        { partner_name: "second candidate" },
    ]);
    onRpc("hr.candidate", "web_read", ({ args }) => expect.step(`web_read ${args[0]}`));
    await start();
    await openFormView("hr.candidate", candidateId_1, {
        arch: `
            <form>
                <sheet><field name="partner_name"/></sheet>
                <chatter/>
            </form>`,
        resIds: [candidateId_1, candidateId_2],
    });
    await expect.waitForSteps([`web_read ${candidateId_1}`]);
    await pagerNext();
    await expect.waitForSteps([`web_read ${candidateId_2}`]);
    await click(".o-mail-Chatter-attachFiles");
    await inputFiles(".o_input_file", [new File(["cv"], "cv.pdf")]);
    await contains(".o-mail-AttachmentCard[aria-label='cv.pdf']");
    await expect.waitForSteps([`web_read ${candidateId_2}`]);
});

test("uploading a file does not reload other models", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    onRpc("res.partner", "web_read", () => expect.step("web_read"));
    await start();
    await openFormView("res.partner", partnerId, {
        arch: `
            <form>
                <sheet><field name="name"/></sheet>
                <chatter/>
            </form>`,
    });
    await expect.waitForSteps(["web_read"]);
    await click(".o-mail-Chatter-attachFiles");
    await inputFiles(".o_input_file", [new File(["cv"], "cv.pdf")]);
    await contains(".o-mail-AttachmentCard[aria-label='cv.pdf']");
    expect.verifySteps([]);
});
