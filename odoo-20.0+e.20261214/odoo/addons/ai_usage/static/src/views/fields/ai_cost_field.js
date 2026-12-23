import { registry } from "@web/core/registry";
import { formatFloat } from "@web/core/utils/numbers";
import { nbsp } from "@web/core/utils/strings";
import { FloatField, floatField } from "@web/views/fields/float/float_field";

// Up to 4 decimals, at least 2 (e.g. "0.0012", "1.50")
const COST_FORMAT_OPTIONS = { digits: [69, 4], minDigits: 2 };

/**
 * Format a AI cost: an amount in euros, with up to 4 decimals so that the
 * cost of the cheap requests (e.g. embeddings) is not shown as 0.
 *
 * The costs are floats rather than monetary values (that would be rounded to the cent): the
 * currency is added here, in the list cells as well as in their aggregates (sums of the groups,
 * total), the pivot and the graph.
 *
 * @param {number} value
 * @returns {string}
 */
export function formatAiCost(value) {
    return `${formatFloat(value || 0, COST_FORMAT_OPTIONS)}${nbsp}€`;
}

export class AiCostField extends FloatField {
    get formattedValue() {
        return formatAiCost(this.value);
    }
}

export const aiCostField = {
    ...floatField,
    component: AiCostField,
    supportedTypes: ["float"],
};

registry.category("fields").add("ai_cost", aiCostField);
registry.category("formatters").add("ai_cost", formatAiCost);
