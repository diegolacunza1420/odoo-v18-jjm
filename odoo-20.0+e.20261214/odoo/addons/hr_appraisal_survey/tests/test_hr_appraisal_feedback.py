# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import new_test_user, tagged, TransactionCase

@tagged('-at_install', 'post_install')
class TestHrAppraisalFeedback(TransactionCase):

    def setUp(self):
        super(TestHrAppraisalFeedback, self).setUp()

        group = self.env.ref('hr_appraisal.group_hr_appraisal_user').id
        self.user = self.env['res.users'].create({
            'name': 'Test',
            'login': 'test',
            'group_ids': [(6, 0, [group])],
            'notification_type': 'email',
        })

        self.user_work_contact = self.env['res.partner'].create({
            'name': 'Me Myself and I',
            'email': 'mymyselfandi@example.com',
        })

        self.user_employee = self.env['hr.employee'].create({
            'name': 'Me Myself and I',
            'user_id': self.user.id,
            'work_contact_id': self.user_work_contact.id
        })
        self.test_employee = self.env['hr.employee'].create({
            'name': 'John Smith'
        })
        self.manager = self.env['hr.employee'].create({
            'name': 'Mr. Manager'
        })

        self.appraisal = self.env['hr.appraisal'].create({
            'employee_id': self.test_employee.id,
            'manager_ids': [self.manager.id],
            'state': '2_pending',
        })

        self.appraisal_survey = self.env['survey.survey'].create({
            'title': 'appraisal feedback',
            'questions_layout': 'one_page',
            'questions_selection': 'all',
            'access_mode': 'public',
            'survey_type': 'appraisal',
            'question_and_page_ids': [Command.create({
                'title': 'How was your collaboration?',
                'question_type': 'text_box',
            })],
        })

    def test_appraisal_feedback_deadline(self):
        today = fields.Date.context_today(self.appraisal)
        feedback = self.env['appraisal.ask.feedback'].create({
            'appraisal_id': self.appraisal.id,
            'partner_ids': [self.user_employee.work_contact_id.id],
            'deadline': today,
            'survey_template_id': self.appraisal_survey.id,
        })
        feedback.action_send()
        feedback['deadline'] = today + relativedelta(months=1)
        feedback.action_send()

        survey_input = self.env['survey.user_input'].search([('appraisal_id', '=', self.appraisal.id)])
        self.assertEqual(feedback['deadline'], survey_input['deadline'].date())

        # by the way, check that completed_survey_count is computed correctly
        survey_input._mark_done()
        self.assertEqual(self.appraisal.completed_survey_count, 1)

    def test_appraisal_feedback_empty_survey(self):
        self.appraisal_survey.question_and_page_ids.unlink()
        feedback = self.env['appraisal.ask.feedback'].create({
            'appraisal_id': self.appraisal.id,
            'partner_ids': [self.user_employee.work_contact_id.id],
            'deadline': fields.Date.context_today(self.appraisal),
            'survey_template_id': self.appraisal_survey.id,
        })
        with self.assertRaises(UserError):
            feedback.action_send()
        self.assertFalse(self.env['survey.user_input'].search([('appraisal_id', '=', self.appraisal.id)]))

    def test_appraisee_cannot_read_own_feedback(self):
        """ The appraised employee can't read the feedback asked about them, whatever their appraisal rights. """
        appraisee_user = self.env['res.users'].create({
            'name': 'John Smith',
            'login': 'john_smith',
        })
        self.test_employee.user_id = appraisee_user
        self.env['appraisal.ask.feedback'].create({
            'appraisal_id': self.appraisal.id,
            'partner_ids': [self.user_employee.work_contact_id.id],
            'deadline': fields.Date.context_today(self.appraisal),
            'survey_template_id': self.appraisal_survey.id,
        }).action_send()
        answer = self.env['survey.user_input'].search([('appraisal_id', '=', self.appraisal.id)])
        self.env['survey.user_input.line'].create({
            'user_input_id': answer.id,
            'question_id': self.appraisal_survey.question_ids.id,
            'answer_type': 'text_box',
            'value_text_box': 'Great collaboration',
        })
        answer._mark_done()

        for group in ('base.group_user', 'hr_appraisal.group_hr_appraisal_user', 'hr_appraisal.group_hr_appraisal_manager'):
            appraisee_user.group_ids = [Command.set(self.env.ref(group).ids)]
            for user, can_read in ((appraisee_user, False), (self.user, True)):
                inputs = self.env['survey.user_input'].with_user(user).search([('appraisal_id', '=', self.appraisal.id)])
                lines = self.env['survey.user_input.line'].with_user(user).search([('user_input_id.appraisal_id', '=', self.appraisal.id)])
                self.assertEqual(bool(inputs), can_read)
                self.assertEqual(bool(lines), can_read)

    def test_appraisal_feedback_todo_for_officer(self):
        """ Ensure that asking feedback to an officer gives the to-do to their employee user, not the partner user. """
        partner_user = new_test_user(self.env, login='partner_user', groups='hr_appraisal.group_hr_appraisal_user')
        self.user_employee.work_contact_id.user_id = partner_user
        feedback = self.env['appraisal.ask.feedback'].create({
            'appraisal_id': self.appraisal.id,
            'partner_ids': [self.user_employee.work_contact_id.id],
            'deadline': fields.Date.context_today(self.appraisal) + relativedelta(months=1),
            'survey_template_id': self.appraisal_survey.id,
        })
        feedback.action_send()
        self.assertEqual(self.appraisal.activity_ids.user_id, self.user,
            "The to-do should go to the user of the employee asked for feedback")
