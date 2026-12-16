# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api


class FollowupManualReminder(models.TransientModel):
    _inherit = 'account_followup.manual_reminder'

    snailmail = fields.Boolean()
    snailmail_cost = fields.Float(string='Stamps', readonly=True, compute='_compute_snailmail_cost')

    def _get_defaults_from_followup_line(self, followup_line):
        defaults = super()._get_defaults_from_followup_line(followup_line)
        defaults['print'] = followup_line.send_letter
        return defaults

    @api.depends('partner_id', 'snailmail')
    def _compute_snailmail_cost(self):
        for record in self:
            # One letter is sent to each followup contact, or to the partner itself,
            # see account.followup.report._send_snailmail
            followup_contacts = record.partner_id._get_all_followup_contacts() or record.partner_id
            record.snailmail_cost = len(followup_contacts)

    def _get_wizard_options(self):
        # OVERRIDE account_followup/wizard/followup_manual_reminder.py
        options = super()._get_wizard_options()
        options['snailmail'] = self.snailmail
        return options
