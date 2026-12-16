import { describe, expect, test } from "@odoo/hoot";
import {
    assertSteps,
    click,
    contains,
    start,
    startServer,
    step,
} from "@mail/../tests/mail_test_helpers";
import {
    getService,
    mockService,
    mountWithCleanup,
    serverState,
} from "@web/../tests/web_test_helpers";
import { defineKnowledgeModels } from "@knowledge/../tests/knowledge_test_helpers";
import { KnowledgeCommentsThread } from "@knowledge/comments/comment/comment";

describe.current.tags("desktop");
defineKnowledgeModels();

test("Expand article.thread opens linked article", async () => {
    const pyEnv = await startServer();
    const articleId = pyEnv["knowledge.article"].create({
        name: "Thread tests",
        body: `
            <h1>Thread tests</h1>
            <p>Hello World</p>
        `,
    });
    const thread = pyEnv["knowledge.article.thread"].create({
        article_id: articleId,
    });
    const messageThreadNotif = pyEnv["mail.message"].create({
        author_id: serverState.partnerId,
        body: "Howdy Neighbor",
        needaction: true,
        model: "knowledge.article.thread",
        res_id: thread,
    });
    pyEnv["mail.notification"].create({
        mail_message_id: messageThreadNotif,
        notification_status: "sent",
        notification_type: "inbox",
        res_partner_id: serverState.partnerId,
    });
    mockService("action", {
        doAction(action, params) {
            expect(Boolean(params?.additionalContext?.res_id)).toBe(true);
            expect(action).toBe("knowledge.ir_actions_server_knowledge_home_page");
            step("knowledge_action_called");
        },
    });
    await start();
    await click(".o-mail-DiscussSystray-class .fa-comments");
    await click(".o-mail-NotificationItem");
    await contains(".o-mail-ChatWindow");
    await click("[title='Open Actions Menu']");
    await click(".o-dropdown-item", { text: "Open Form View" });
    await assertSteps(["knowledge_action_called"]);
    await contains(".o-mail-ChatWindow", { count: 0 });
});

test("Comment shows the default avatar when its last message has no author", async () => {
    const pyEnv = await startServer();
    const articleId = pyEnv["knowledge.article"].create({ name: "Thread tests" });
    const threadId = pyEnv["knowledge.article.thread"].create({ article_id: articleId });
    pyEnv["mail.message"].create({
        author_id: false,
        body: "Hello world",
        email_from: "bob@example.com",
        model: "knowledge.article.thread",
        res_id: threadId,
    });
    await start();
    const commentsState = getService("knowledge.comments").getCommentsState();
    commentsState.threadRecords[threadId] = { id: threadId, is_resolved: false };
    commentsState.threads[threadId] = getService("mail.store").Thread.insert({
        id: threadId,
        model: "knowledge.article.thread",
    });
    await commentsState.threads[threadId].fetchNewMessages();
    await mountWithCleanup(KnowledgeCommentsThread, {
        componentEnv: { threadHeights: {} },
        props: {
            horizontalDimensions: { left: 0, width: 100 },
            threadId: threadId.toString(),
            top: 0,
        },
    });
    await contains(
        ".o_knowledge_comment_small_ui img[data-src='/mail/static/src/img/smiley/avatar.jpg']"
    );
});
