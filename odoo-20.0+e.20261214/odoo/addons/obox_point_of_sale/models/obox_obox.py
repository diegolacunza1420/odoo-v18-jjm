# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, api
from odoo.exceptions import AccessDenied


class OboxObox(models.Model):
    _name = 'obox.obox'
    _inherit = ['pos.load.mixin', 'obox.obox']

    @api.model
    def _load_pos_data_fields(self, config):
        return ['serial_number', 'name', 'local_ip']

    @api.model
    def _load_pos_data_domain(self, data):
        return [('id', 'in', data['pos.printer'].proxy_obox_id.ids)]

    def write(self, vals):
        if 'name' not in vals:
            return super().write(vals)
        printers = self.env['pos.printer']._get_obox_auto_named_printers(self.device_ids)
        res = super().write(vals)
        printers.sudo()._update_obox_auto_name()
        return res

    def create_job(self, payload):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_groups('point_of_sale.group_pos_user,obox.group_obox_user'):
            raise AccessDenied()
        job = self.env['obox.queue'].sudo().create({
            'obox_id': self.id,
            'payload': payload,
        })
        return [job.uuid]
