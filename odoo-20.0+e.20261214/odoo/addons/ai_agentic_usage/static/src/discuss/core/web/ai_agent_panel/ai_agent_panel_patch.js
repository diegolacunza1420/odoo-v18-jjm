import { AiAgentPanel } from "@ai_agentic/discuss/core/web/ai_agent_panel/ai_agent_panel";
import { formatAiCost } from "@ai_usage/views/fields/ai_cost_field";

import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

patch(AiAgentPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
        this.store = useService("mail.store");
    },

    get activeTabId() {
        if (this.aiSession && this.state.activeTabIds[this.agent?.id] === "usage") {
            return "usage";
        }
        return super.activeTabId;
    },

    /** The panel is only shown in the Discuss app, next to the chat it describes. */
    get aiSession() {
        return this.store.discuss.thread?.channel?.aiSession;
    },

    get sessionCost() {
        return formatAiCost(this.aiSession.cost);
    },

    async openBuyCredits() {
        const url = await this.orm.call("iap.account", "get_credits_url", ["odoo_ai"]);
        browser.open(url, "_blank");
    },
});
