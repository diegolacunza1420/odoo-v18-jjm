from odoo.exceptions import AccessDenied
from odoo.tests import TransactionCase, new_test_user


class TestOboxPos(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.obox = cls.env["obox.obox"].create({
            "name": "Test Obox",
            "serial_number": "POS-TEST",
            "state": "02_paired",
            "token": "dummy",
        })
        cls.other_obox = cls.env["obox.obox"].create({
            "name": "Other Obox",
            "serial_number": "POS-OTHER",
            "state": "02_paired",
            "token": "dummy-other",
        })
        cls.pos_config = cls.env["pos.config"].create({
            "name": "Obox Shop",
        })

    def test_the_pos_loads_the_obox_behind_its_printers(self):
        printer = self.env["pos.printer"].create({
            "name": "Kitchen printer",
            "printer_type": "obox",
            "proxy_obox_id": self.obox.id,
        })
        data = {"pos.config": self.pos_config, "pos.printer": printer}

        domain = self.env["obox.obox"]._load_pos_data_domain(data)

        self.assertEqual(self.env["obox.obox"].search(domain), self.obox)

    def test_the_pos_loads_no_obox_without_a_printer_behind_one(self):
        data = {"pos.config": self.pos_config, "pos.printer": self.env["pos.printer"]}

        domain = self.env["obox.obox"]._load_pos_data_domain(data)

        self.assertFalse(self.env["obox.obox"].search(domain))

    def test_the_pos_loads_the_serial_of_the_box_behind_a_printer(self):
        device = self.env["obox.device"].create({
            "name": "Kitchen",
            "identifier": "usb_kitchen",
            "type": "printer",
            "obox_id": self.obox.id,
        })
        printer = self.env["pos.printer"].create({
            "name": "Kitchen printer",
            "printer_type": "obox",
            "obox_device_id": device.id,
        })

        self.assertIn("obox_serial", self.env["pos.printer"]._load_pos_data_fields(self.pos_config))
        self.assertEqual(printer.obox_serial, "POS-TEST")

    def test_the_pos_session_loads_oboxes_and_their_devices(self):
        models = self.env["pos.session"]._load_pos_data_models(self.pos_config)

        self.assertIn("obox.obox", models)
        self.assertIn("obox.device", models)

    def test_a_print_job_is_queued_on_its_obox(self):
        payload = {"url": "/cgi-bin/epos/service.cgi", "body": "<epos-print/>"}

        uuids = self.obox.create_job(payload)

        job = self.env["obox.queue"].search([("uuid", "in", uuids)])
        self.assertEqual(job.obox_id, self.obox)
        self.assertEqual(job.payload, payload)

    def test_only_pos_users_and_obox_managers_queue_jobs(self):
        payload = {"url": "/odoo/health", "method": "GET"}
        cashier = new_test_user(self.env, login="cashier", groups="point_of_sale.group_pos_user")
        obox_manager = new_test_user(self.env, login="obox_manager", groups="base.group_user,obox.group_obox_user")

        self.assertTrue(self.obox.with_user(obox_manager).create_job(payload))
        self.assertTrue(self.obox.with_user(cashier).create_job(payload))
        self.env.ref("obox_point_of_sale.access_obox_queue_user").unlink()
        self.assertTrue(self.obox.with_user(cashier).create_job(payload))
        for groups in ["base.group_user", "base.group_portal"]:
            user = new_test_user(self.env, login=groups, groups=groups)
            with self.subTest(groups=groups), self.assertRaises(AccessDenied):
                self.obox.with_user(user).create_job(payload)
