# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def write(self, vals):
        res = super().write(vals)
        if name := vals.get("name"):
            # sudo: session/usage records are system-managed, keep their name in sync with the chat
            self.sudo().ai_session_ids.usage_ids.name = name
        return res
