# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    sendcloud_parcel_ref = fields.Json("Sendcloud Parcel Reference", copy=False) # List of : int (common shipping) or List<int> (multicollo shipping)
    sendcloud_return_parcel_ref = fields.Json("Sendcloud Return Parcel Ref", copy=False)

    def _retrieve_warehouse_name(self):
        self.ensure_one()
        return self.location_id.warehouse_id.name

    def _is_intra_europe(self):
        from_eu = self.picking_type_id.warehouse_id.partner_id.country_id.code in self.env.ref('base.europe').country_ids.mapped('code')
        to_eu = self.partner_id.country_id.code in self.env.ref('base.europe').country_ids.mapped('code')
        return from_eu and to_eu
