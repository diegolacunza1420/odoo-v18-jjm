import {
    insertText,
    mockGetMedia,
    patchVoiceMessageAudio,
    setupChatHub,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { Mp3Encoder } from "@mail/discuss/voice_message/common/mp3_encoder";
import { loadLamejs } from "@mail/discuss/voice_message/common/voice_message_service";
import { patchable } from "@mail/discuss/voice_message/common/voice_recorder";

import { animationFrame, waitFor, waitForNone, describe, expect, test } from "@odoo/hoot";
import { press } from "@odoo/hoot-dom";
import { patch } from "@web/core/utils/patch";

import { Command, contains, getService, onRpc, serverState } from "@web/../tests/web_test_helpers";
import { defineAIModels } from "../ai_test_helpers";

describe.current.tags("desktop");
defineAIModels();

test("posting in ai chat starts callback-driven response generation", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Agent Partner" });
    const aiAgentId = pyEnv["ai.agent"].create({
        name: "Agent Partner",
        partner_id: partnerId,
        sources_ids: [Command.create({ name: "instructions.txt" })],
    });
    const channelId = pyEnv["discuss.channel"].create({
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partnerId }),
        ],
        channel_type: "ai_chat",
        ai_agent_id: aiAgentId,
    });
    pyEnv["ai.session"].create({
        agent_id: aiAgentId,
        channel_id: channelId,
        loop_state: "ready",
    });
    onRpc("/ai/start_session_advance", () => {
        expect.step("start session advance");
        return {
            loop_state: "waiting_model",
        };
    });
    setupChatHub({ opened: [channelId] });
    await start();
    await waitFor(".o-mail-ChatWindow");
    await contains("button[title='More Actions']").click();

    // Test session options buttons
    await contains("button[name='toggle-web-search']").click();
    await waitFor("button[name='toggle-web-search'] input[type='checkbox']:checked");

    await contains("button[name='toggle-restrict-to-resources']").click();
    await waitFor("button[name='toggle-web-search'] input[type='checkbox']:not(:checked)");
    await waitFor("button[name='toggle-restrict-to-resources'] input[type='checkbox']:checked");

    await contains("button[name='toggle-think-longer']").click();
    await waitFor("button[name='toggle-think-longer'] input[type='checkbox']:checked");

    await contains("button[name='toggle-action-auto-approve']").click();
    await waitFor("button[name='toggle-action-auto-approve'] input[type='checkbox']:checked");

    await contains(".o-mail-ChatWindow .o-mail-Composer-input").click();
    await insertText(".o-mail-ChatWindow .o-mail-Composer-input", "AI is bad at writing code");
    await press("Enter");
    await expect.waitForSteps(["start session advance"]);
});

test("loop state controls sending while the agent or its subagent is busy", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Agent Partner" });
    const aiAgentId = pyEnv["ai.agent"].create({
        name: "Agent Partner",
        partner_id: partnerId,
    });
    const channelId = pyEnv["discuss.channel"].create({
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partnerId }),
        ],
        channel_type: "ai_chat",
        ai_agent_id: aiAgentId,
    });
    const sessionId = pyEnv["ai.session"].create({
        agent_id: aiAgentId,
        channel_id: channelId,
        loop_state: "ready",
    });
    onRpc("/ai/start_session_advance", () => {
        expect.step("start session advance");
        getService("mail.store")["ai.session"].get(sessionId).loop_state = "waiting_model";
        return {
            loop_state: "waiting_model",
        };
    });
    setupChatHub({ opened: [channelId] });
    await start();
    await waitFor(".o-mail-ChatWindow");
    await contains(".o-mail-ChatWindow .o-mail-Composer-input").click();
    await insertText(".o-mail-ChatWindow .o-mail-Composer-input", "First message");
    await press("Enter");
    await expect.waitForSteps(["start session advance"]);
    await insertText(".o-mail-ChatWindow .o-mail-Composer-input", "Second message");
    await waitFor(".o-mail-Composer button[name='send-message']:disabled");
    await waitFor(".o-ai-tool-status:contains(Thinking)");
    await waitForNone(".o-mail-ChatWindow-typing");
    const store = getService("mail.store");
    for (const loop_state of ["waiting_child", "waiting_client_result"]) {
        store["ai.session"].insert({ id: sessionId, loop_state });
        await waitFor(".o-mail-Composer button[name='send-message']:disabled");
        await waitFor(".o-ai-tool-status:contains(Thinking)");
    }
    for (const loop_state of ["waiting_confirmation", "waiting_answer", "ready"]) {
        store["ai.session"].insert({ id: sessionId, loop_state });
        await waitFor(".o-mail-Composer button[name='send-message']:enabled");
        await waitForNone(".o-ai-tool-status");
    }
    const child = store["ai.session"].insert({
        id: sessionId + 1,
        channel_id: channelId,
        parent_session_id: sessionId,
    });
    for (const loop_state of ["waiting_confirmation", "waiting_answer"]) {
        child.loop_state = loop_state;
        await waitFor(".o-mail-Composer button[name='send-message']:disabled");
    }
    child.loop_state = "ready";
    await waitFor(".o-mail-Composer button[name='send-message']:enabled");

    onRpc("/ai/resume_pending_interaction", async (request) => {
        const { params } = await request.json();
        expect(params.session_id).toBe(child.id);
        expect(params.resume_token).toBe("child-confirmation");
        expect(params.response).toEqual({ kind: "confirmation", value: "confirm_once" });
        expect.step("child confirmed");
        child.loop_state = "ready";
        return { loop_state: "ready", interactionConsumed: true };
    });
    child.loop_state = "waiting_confirmation";
    child.userInputRequest = {
        type: "confirmation",
        body: "Create the contact?",
        choices: [{ label: "Yes, do it", value: "confirm_once" }],
        resumeToken: "child-confirmation",
    };
    const prompt = ".o_ai_user_input_request";
    await waitFor(prompt);
    expect(prompt + " .fw-bold").toHaveText("Agent Partner");
    await contains(prompt + " button:contains('Yes, do it')").click();
    await expect.waitForSteps(["child confirmed"]);
    await waitForNone(prompt);

    // Livechat retains the native typing indicator while callbacks are pending.
    store["discuss.channel"].get(channelId).channel_type = "livechat";
    child.loop_state = "waiting_model";
    await waitFor(".o-mail-ChatWindow-typing");
    child.loop_state = "ready";
    await waitForNone(".o-mail-ChatWindow-typing");
});

const USER_INPUT_REQUEST_SELECTOR = ".o_ai_user_input_request";

async function startAiChatDictation(onTranscription) {
    patch(Mp3Encoder.prototype, {
        encode() {},
        finish() {
            return [new Int8Array(1)];
        },
    });
    patch(patchable, {
        makeFile: () => new File([new Uint8Array(100)], "voice.mp3", { type: "audio/mp3" }),
    });
    mockGetMedia();
    patchVoiceMessageAudio();
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Agent Partner" });
    const aiAgentId = pyEnv["ai.agent"].create({ name: "Agent Partner", partner_id: partnerId });
    const channelId = pyEnv["discuss.channel"].create({
        channel_member_ids: [
            Command.create({ partner_id: serverState.partnerId }),
            Command.create({ partner_id: partnerId }),
        ],
        channel_type: "ai_chat",
        ai_agent_id: aiAgentId,
    });
    const sessionId = pyEnv["ai.session"].create({
        agent_id: aiAgentId,
        channel_id: channelId,
        loop_state: "waiting_model",
    });
    onRpc("/ai/transcription", onTranscription);
    setupChatHub({ opened: [channelId] });
    await start();
    await loadLamejs();
    await contains(".o-mail-Composer button[title^='Voice Message']").click();
    await waitFor(".o-mail-VoiceRecorder");
    const store = getService("mail.store");
    return {
        channel: store["discuss.channel"].get(channelId),
        /** The AI asks for a confirmation */
        askConfirmation() {
            const session = store["ai.session"].get(sessionId);
            session.loop_state = "waiting_confirmation";
            session.userInputRequest = {
                type: "confirmation",
                body: "Create the project?",
                choices: [{ label: "Yes, do it", value: "confirm_once" }],
                resumeToken: "dictation-confirmation",
            };
        },
    };
}

test("AI user input request waits for the voice dictation to end", async () => {
    const { promise: transcriptionDone, resolve: resolveTranscription } = Promise.withResolvers();
    const { channel, askConfirmation } = await startAiChatDictation(async () => {
        expect.step("transcription");
        await transcriptionDone;
        return { status: "success", text: "Spoken words" };
    });
    askConfirmation();
    await animationFrame();
    await waitFor(".o-mail-Composer .o-mail-VoiceRecorder");
    await waitForNone(USER_INPUT_REQUEST_SELECTOR);

    await contains(".o-mail-VoiceRecorder button[title^='Convert to text']").click();
    await expect.waitForSteps(["transcription"]);
    await waitForNone(".o-mail-VoiceRecorder");
    await waitFor(".o-mail-Composer");
    await waitForNone(USER_INPUT_REQUEST_SELECTOR);

    resolveTranscription();
    await waitFor(USER_INPUT_REQUEST_SELECTOR);
    // the composer hides until the question is answered, the dictated text is kept
    await waitForNone(".o-mail-Composer");
    expect(channel.composer.composerText.trim()).toBe("Spoken words");
});

test("sending a dictation doesn't skip the AI user input request it deferred", async () => {
    onRpc("/ai/resume_pending_interaction", () => expect.step("request skipped"));
    onRpc("/mail/message/post", () => expect.step("message posted"));
    const { channel, askConfirmation } = await startAiChatDictation(() => ({
        status: "success",
        text: "Spoken words",
    }));
    askConfirmation();
    await animationFrame();
    await waitForNone(USER_INPUT_REQUEST_SELECTOR);

    // enter stops the recording, then adds the transcribed text to the composer, but doesn't actually send the message to the AI
    await press("Enter");
    await waitFor(USER_INPUT_REQUEST_SELECTOR);
    await waitForNone(".o-mail-Composer");
    expect(channel.composer.composerText.trim()).toBe("Spoken words");
    expect.verifySteps([]);
});
