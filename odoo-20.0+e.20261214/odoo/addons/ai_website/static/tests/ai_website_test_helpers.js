import { Store } from "@mail/../tests/mock_server/store";
import { queryOne } from "@odoo/hoot-dom";
import { MockServer, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { loadBundle } from "@web/core/assets";
import { session } from "@web/session";
import { setupWebsiteBuilder } from "@website/../tests/builder/website_helpers";

export async function setupAiWebsiteBuilder(websiteContent, options = {}) {
    const { openEditor = true, ...rest } = options;
    const result = await setupWebsiteBuilder(websiteContent, { ...rest, openEditor: false });
    const targetDoc = queryOne(":iframe");
    await loadBundle("ai_website.ai_assets", { targetDoc });
    await loadBundle("ai_website.ai_editor_assets", { targetDoc });
    if (openEditor) {
        await result.openBuilderSidebar();
    }
    return result;
}

/**
 * `setupWebsiteBuilder` mounts the web client without the messaging init data
 * that the real session provides (and that mail's `start()` mocks), so the mail
 * store has no `self_user` and channels never resolve their `self_member_id` (this is needed for some flows)
 * Provide it lazily, as the mock server is only started by `setupWebsiteBuilder`.
 */
export function patchSessionStoreData() {
    patchWithCleanup(session, {
        get storeData() {
            const store = new Store();
            MockServer.env["res.users"]._init_store_data(store);
            return store.as_dict();
        },
    });
}
