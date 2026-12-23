import { AiSession } from "@ai/discuss/core/common/ai_session_model";

import { patch } from "@web/core/utils/patch";

patch(AiSession.prototype, {
    setup() {
        super.setup(...arguments);
        /** Cumulated LLM cost of the session (internal users only). */
        this.cost = 0;
    },
});
