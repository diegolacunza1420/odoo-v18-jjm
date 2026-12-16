# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class HrApplicant(models.Model):
    _inherit = "hr.applicant"

    def write(self, vals):
        res = super().write(vals)
        if not self or 'stage_id' not in vals:
            return res
        new_stage = self[0].stage_id
        if not new_stage.hired_stage:
            return res

        self.candidate_id._validate_ocr()
        return res

    def _message_set_main_attachment_id(self, attachments, force=False, filter_xml=True):
        res = super()._message_set_main_attachment_id(attachments, force=force, filter_xml=filter_xml)
        for applicant in self:
            candidate = applicant.candidate_id
            attachment = applicant.message_main_attachment_id
            if not candidate or candidate.message_main_attachment_id or attachment:
                continue
            copied = attachment.sudo().copy({
                'res_model': 'hr.candidate',
                'res_id': candidate.id
            })
            candidate._message_set_main_attachment_id(copied)
        return res
