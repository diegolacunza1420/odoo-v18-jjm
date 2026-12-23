from markupsafe import Markup

from odoo.tests import TransactionCase, freeze_time
from odoo import Command


@freeze_time('2025-01-01 08:00:00')
class TestWorksheetStudioFields(TransactionCase):
    """ Fields added with Studio in the worksheet notebook page of the shift
    form view must be displayed in the intervention report, after the
    worksheet properties. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.worksheet_template = cls.env['worksheet.template'].create({
            'name': 'Studio worksheet',
            'res_model': 'planning.slot',
            'worksheet_properties_definition': [
                {'name': 'serial', 'type': 'char', 'string': 'Serial Number', 'default': False},
            ],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Customer A'})

        # Simulate fields created with Studio on planning.slot
        slot_model = cls.env['ir.model']._get('planning.slot')
        cls.env['ir.model.fields'].create([{
            'model_id': slot_model.id,
            'name': name,
            'field_description': description,
            'ttype': ttype,
            'state': 'manual',
            **extra,
        } for name, description, ttype, extra in [
            ('x_studio_reference', 'Reference', 'char', {}),
            ('x_studio_notes', 'Notes', 'text', {}),
            ('x_studio_level', 'Level', 'selection', {
                'selection_ids': [
                    Command.create({'value': 'low', 'name': 'Low', 'sequence': 1}),
                    Command.create({'value': 'high', 'name': 'High', 'sequence': 2}),
                ],
            }),
            ('x_studio_done', 'Done', 'boolean', {}),
            ('x_studio_contact_id', 'Contact', 'many2one', {'relation': 'res.partner'}),
            ('x_studio_hidden', 'Hidden', 'char', {}),
        ]])

        # Simulate what the view customization Studio does in the worksheet page
        cls.env['ir.ui.view'].create({
            'name': 'planning.slot.form.studio.worksheet',
            'model': 'planning.slot',
            'inherit_id': cls.env.ref('planning_field_service_worksheet.planning_view_form').id,
            'priority': 99,
            'arch': """
                <data>
                    <xpath expr="//page[@name='worksheet']//field[@name='worksheet_properties']" position="after">
                        <field name="x_studio_reference"/>
                        <field name="x_studio_hidden" invisible="True"/>
                    </xpath>
                    <xpath expr="//page[@name='worksheet']/group" position="after">
                        <group name="studio_columns">
                            <group name="studio_left">
                                <field name="x_studio_notes"/>
                                <field name="x_studio_level"/>
                            </group>
                            <group name="studio_right">
                                <field name="x_studio_done"/>
                                <field name="x_studio_contact_id" string="Main Contact"/>
                            </group>
                        </group>
                    </xpath>
                </data>
            """,
        })

        cls.contact = cls.env['res.partner'].create({'name': 'Studio Contact'})
        cls.slot = cls.env['planning.slot'].create({
            'partner_id': cls.partner.id,
            'worksheet_template_id': cls.worksheet_template.id,
            'start_datetime': '2025-01-01 08:00:00',
            'end_datetime': '2025-01-01 12:00:00',
            'x_studio_reference': 'REF-42',
            'x_studio_hidden': 'SHOULD-NOT-BE-PRINTED',
            'x_studio_notes': 'First line\nSecond line',
            'x_studio_level': 'high',
            'x_studio_done': True,
            'x_studio_contact_id': cls.contact.id,
        })

    def _render_report(self):
        return self.env['ir.actions.report']._render_qweb_html(
            'planning_field_service.intervention_report', self.slot.ids,
        )[0].decode()

    def test_studio_fields_formatted(self):
        """ Studio fields of the worksheet page are appended to the formatted
        worksheet properties, invisible ones are skipped and multi-column
        groups are kept as columns. """
        self.slot.worksheet_properties = {'serial': 'SN-001'}
        self.assertTrue(self.slot.has_studio_worksheet_fields)
        self.assertTrue(self.slot._is_intervention_report_available())

        self.assertListEqual(self.slot._get_props_formatted(), [
            {'type': 'char', 'name': 'Serial Number', 'value': 'SN-001'},
            {'type': 'char', 'name': 'Reference', 'value': 'REF-42', 'readonly': True},
            {
                'type': 'studio_columns',
                'columns': [
                    [
                        {'type': 'text', 'name': 'Notes', 'value': Markup('First line<br>\nSecond line'), 'readonly': True},
                        {'type': 'selection', 'name': 'Level', 'value': 'High', 'readonly': True},
                    ],
                    [
                        {'type': 'boolean', 'name': 'Done', 'value': True, 'readonly': True},
                        {'type': 'many2one', 'name': 'Main Contact', 'value': 'Studio Contact', 'readonly': True},
                    ],
                ],
            },
        ])

    def test_studio_fields_in_report(self):
        """ This test ensures that when both studio and worksheet properties are present, both are printed on the report. """
        self.slot.worksheet_properties = {'serial': 'SN-001'}
        html = self._render_report()
        for expected in (
            'Serial Number', 'SN-001',
            'Reference', 'REF-42',
            'Notes', 'First line<br>\nSecond line',
            'Level', 'High',
            'Done',
            'Main Contact', 'Studio Contact',
        ):
            self.assertIn(expected, html)
        self.assertNotIn('SHOULD-NOT-BE-PRINTED', html, "Invisible Studio fields must not be printed")

    def test_studio_fields_in_report_without_properties_set(self):
        """ This test ensures that when none of the worksheet properties are set on the shift, the properties
        are not printed on the report, while the studio fields of the worksheet page still are. """
        html = self._render_report()
        self.assertNotIn('Serial Number', html, "Unset worksheet properties must not be printed")
        for expected in (
            'Worksheet',
            'Reference', 'REF-42',
            'Notes', 'First line<br>\nSecond line',
            'Level', 'High',
            'Done',
            'Main Contact', 'Studio Contact',
        ):
            self.assertIn(expected, html)
        self.assertNotIn('SHOULD-NOT-BE-PRINTED', html, "Invisible Studio fields must not be printed")

    def test_studio_fields_hidden_with_page(self):
        """ This test ensures that studio fields are not printed when the worksheet page is invisible
        (no worksheet template on the shift). """
        self.slot.worksheet_template_id = False
        self.assertTrue(self.slot._is_intervention_report_available())
        self.assertFalse([
            prop for prop in self.slot._get_props_formatted()
            if prop['name'] in ('Reference', 'Notes', 'Level', 'Done', 'Main Contact')
            or prop['type'] == 'studio_columns'
        ])
