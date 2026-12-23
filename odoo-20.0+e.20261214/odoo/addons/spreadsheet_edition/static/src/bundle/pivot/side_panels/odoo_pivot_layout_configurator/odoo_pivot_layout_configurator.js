import { useProps, types, usePlugin } from "@odoo/owl";
import { components, helpers, registries } from "@odoo/o-spreadsheet";
import { ODOO_AGGREGATORS, getRelationalFieldDefinition } from "@spreadsheet/pivot/pivot_helpers";
import { useService } from "@web/core/utils/hooks";
import { SidepanelModelFieldSelector } from "../../../components/sidepanel_model_field_selector/sidepanel_model_field_selector";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";

const { PivotLayoutConfigurator } = components;
const { isDateOrDatetimeField } = helpers;
const { pivotRegistry } = registries;

// Types of the fields whose nested fields can be used as dimension
const NESTED_FIELD_TYPES = new Set(["many2one", "one2many", "properties"]);

export class OdooPivotLayoutConfigurator extends PivotLayoutConfigurator {
    static template = "spreadsheet_edition.OdooPivotLayoutConfigurator";
    static components = {
        ...PivotLayoutConfigurator.components,
        SidepanelModelFieldSelector,
    };

    debugMode = usePlugin(DebugModePlugin);

    setup() {
        super.setup(...arguments);
        this.odooProps = useProps({
            addDraftField: types.function(),
        });
        this.fieldService = useService("field");
        this.AGGREGATORS = ODOO_AGGREGATORS;
    }

    async addColumnDimension(fieldName) {
        const definition = await getRelationalFieldDefinition(
            this.props.definition.model,
            fieldName,
            this.fieldService
        );
        this.odooProps.addDraftField(fieldName, definition);
        super.addColumnDimension(fieldName);
    }

    async addRowDimension(fieldName) {
        const definition = await getRelationalFieldDefinition(
            this.props.definition.model,
            fieldName,
            this.fieldService
        );
        this.odooProps.addDraftField(fieldName, definition);
        super.addRowDimension(fieldName);
    }

    get allDimensions() {
        return this.props.definition.rows.concat(this.props.definition.columns);
    }

    filterField(field, path) {
        const { isGroupable } = pivotRegistry.get("ODOO");
        const fullField = path ? `${path}.${field.name}` : field.name;
        const isFieldAlreadyPresent = isDateOrDatetimeField(field)
            ? this.props.unusedGranularities[fullField]?.size === 0
            : this.allDimensions.some((f) => f.fieldName === fullField);
        if (NESTED_FIELD_TYPES.has(field.type) && field.groupable) {
            return { isFieldAlreadyPresent };
        }
        if (isGroupable(field) && !isFieldAlreadyPresent) {
            return true;
        }
        return false;
    }
}
