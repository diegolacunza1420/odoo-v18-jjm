# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import _, api, Command, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.tools import html_sanitize, is_html_empty

_logger = logging.getLogger(__name__)


class RequestAppraisal(models.TransientModel):
    _name = 'request.appraisal'
    _inherit = 'mail.composer.mixin'
    _description = "Request an Appraisal"

    @api.model
    def default_get(self, fields):
        result = super(RequestAppraisal, self).default_get(fields)
        if not set(fields) & set(['employee_id', 'template_id', 'recipient_ids']):
            return result
        if self.env.context.get('default_appraisal_id'):
            appraisal = self.env['hr.appraisal'].browse(self.env.context['default_appraisal_id'])
            template, recipients = self._get_template_and_recipients(appraisal)
            result.update({
                'template_id': template.id,
                'recipient_ids': [Command.set(recipients.ids)],
                'employee_id': appraisal.employee_id.id,
                'appraisal_id': appraisal.id,
            })
        return result

    @api.model
    def _get_template_and_recipients(self, appraisal):
        employee = appraisal.employee_id
        managers = appraisal.manager_ids
        if self.env.user.employee_id in managers:
            template = self.env.ref('hr_appraisal.mail_template_appraisal_request', raise_if_not_found=False)
            recipients = self._get_recipients(employee)
        elif employee.user_id == self.env.user:
            template = self.env.ref('hr_appraisal.mail_template_appraisal_request_from_employee', raise_if_not_found=False)
            recipients = self._get_recipients(managers)
        else:
            template = self.env.ref('hr_appraisal.mail_template_appraisal_request', raise_if_not_found=False)
            recipients = self._get_recipients(employee | managers)
        return template, recipients

    @api.model
    def _get_recipients(self, employees):
        partners = self.env['res.partner']
        employees_with_user = employees.filtered('user_id')

        for employee in employees_with_user:
            partners |= employee.user_id.partner_id

        for employee in employees - employees_with_user:
            employee_work_email = tools.email_normalize(employee.work_email)
            if employee_work_email:
                name_email = tools.formataddr((employee.name, employee_work_email))
                partners |= self.env['res.partner'].sudo().find_or_create(name_email)
        return partners

    appraisal_id = fields.Many2one('hr.appraisal', required=True)
    user_body = fields.Html('User Contents')
    author_id = fields.Many2one(
        'res.partner', 'Author', required=True,
        default=lambda self: self.env.user.partner_id.id,
    )
    employee_id = fields.Many2one('hr.employee', 'Appraisal Employee')
    recipient_ids = fields.Many2many('res.partner', string='Recipients', required=True)

    @api.constrains('template_id', 'appraisal_id')
    def _check_template_id(self):
        """Check the default templates are used.

        This is necessary as the template is rendered as superuser.
        """
        for appraisal_request in self.filtered('template_id'):
            template = appraisal_request.template_id
            appraisal = appraisal_request.appraisal_id
            expected_template, _recipients = appraisal_request._get_template_and_recipients(appraisal)
            if template != expected_template:
                raise ValidationError(_(
                    'Appraisal for %(appraisal_title)s should be using template "%(template_name)s" instead of "%(wrong_template_name)s"',
                    appraisal_title=appraisal.display_name,
                    template_name=expected_template.display_name,
                    wrong_template_name=template.display_name,
                ))

    @api.depends('appraisal_id', 'employee_id', 'template_id')
    def _compute_subject(self):
        self._check_template_id()
        for wizard_su in self.filtered(lambda w: w.employee_id and w.template_id).sudo():
            wizard_su.subject = wizard_su.template_id._render_template(
                wizard_su.template_id.subject,
                'res.users',
                self.env.user.ids,
                engine='inline_template',
                options={'post_process': True}
            )[self.env.user.id]

    @api.depends('appraisal_id', 'template_id', 'recipient_ids', 'user_body')
    def _compute_body(self):
        self._check_template_id()
        for wizard in self:
            user_body = wizard.user_body
            user_body = user_body if not is_html_empty(html_sanitize(user_body, strip_style=True, strip_classes=True)) else False
            if wizard.template_id:
                appraisal = wizard.appraisal_id
                ctx = {
                    'employee_to_name': ', '.join(wizard.recipient_ids.sorted('name').mapped('name')),
                    'author_name': wizard.author_id.name,
                    'author_mail': wizard.author_id.email,
                    'recipient_users': wizard.recipient_ids.mapped('user_ids'),
                    'url': f'{appraisal.get_base_url()}/mail/view?model=hr.appraisal&res_id={appraisal.id}',
                    'user_body': user_body
                }
                wizard.body = self.with_context(ctx).sudo()._render_template(
                    wizard.template_id.body_html,
                    'res.users',
                    self.env.user.ids,
                    engine='qweb',
                    options={'post_process': False}
                )[self.env.user.id]
            elif not wizard.body:
                wizard.body = ''

    # Overrides of mail.composer.mixin
    @api.depends('subject')  # fake trigger otherwise not computed in new mode
    def _compute_render_model(self):
        self.render_model = 'hr.appraisal'

    def action_invite(self):
        """ Post the wizard content on the appraisal and notify the recipients.
            The content is not rendered again as it contains user input. """
        self.ensure_one()
        appraisal = self.appraisal_id

        appraisal.with_context(mail_post_autofollow=True).message_post(
            author_id=self.author_id.id,
            body=self.body,
            email_layout_xmlid='mail.mail_notification_light',
            message_type='comment',
            partner_ids=self.recipient_ids.ids,
            subject=self.subject,
            attachment_ids=self.template_id.attachment_ids.ids,
        )

        return {
            'view_mode': 'form',
            'res_model': 'hr.appraisal',
            'type': 'ir.actions.act_window',
            'target': 'current',
            'res_id': appraisal.id,
        }
