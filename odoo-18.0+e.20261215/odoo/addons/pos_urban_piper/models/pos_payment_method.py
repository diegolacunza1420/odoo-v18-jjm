# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models, fields, _
from odoo.exceptions import UserError


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    is_delivery_payment = fields.Boolean(
        string='Delivery Payment',
        help='Check this if this payment method is used for online delivery orders.'
    )
    delivery_provider_id = fields.Many2one(
        'pos.delivery.provider',
        string='Delivery Provider',
        help='Responsible delivery provider for online order, e.g., UberEats, Zomato.'
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_pos_urban_piper_payment_method(self):
        if self.env["pos.config"].search([
            ("urbanpiper_payment_methods_ids", "in", self.ids),
            ("urbanpiper_delivery_provider_ids", "in", self.delivery_provider_id.ids),
        ], limit=1):
            raise UserError(
                _(
                    "You cannot delete this payment method because it is linked to a delivery provider that is configured in a POS."
                )
            )

    def write(self, vals):
        if (
            vals.get('active') is False
            and self.env["pos.config"].search([
                ("urbanpiper_payment_methods_ids", "in", self.ids),
                ("urbanpiper_delivery_provider_ids", "in", self.delivery_provider_id.ids),
            ], limit=1)
        ):
            raise UserError(_("You cannot archive this payment method because it is linked to a delivery provider that is configured in a POS."))
        return super().write(vals)
