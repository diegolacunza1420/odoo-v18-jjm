from odoo.exceptions import AccessDenied, UserError
from odoo.tests import HttpCase, JsonRpcException, new_test_user, tagged
from odoo.tools import mute_logger

from .common import CommonOboxTest


class TestOboxQueue(CommonOboxTest):
    def _pending(self, action_type):
        return self.env["obox.queue"].search([
            ("obox_id", "=", self.obox.id),
            ("action_type", "=", action_type),
            ("status", "=", "pending"),
        ])

    def test_a_unique_action_is_refused_while_one_is_waiting(self):
        self.obox._queue_action("restart", "/odoo/restart")

        with self.assertRaises(UserError):
            self.obox._queue_action("restart", "/odoo/restart")

    def test_an_action_being_processed_still_blocks_the_next_one(self):
        """The constraint looks at every action that is not done yet."""
        self.obox._queue_action("restart", "/odoo/restart")
        self.obox.get_next_actions()  # the Obox took it, it is now processing

        with self.assertRaises(UserError):
            self.obox._queue_action("restart", "/odoo/restart")

    def test_a_non_unique_action_is_always_queued(self):
        first = self.obox._queue_action("test", "/odoo/health")
        second = self.obox._queue_action("test", "/odoo/health")

        self.assertNotEqual(first, second)
        self.assertEqual(len(self._pending("test")), 2)

    def test_only_obox_managers_fetch_pending_actions(self):
        self.obox._queue_action("test", "/odoo/health")
        for groups in ["base.group_user", "base.group_portal"]:
            user = new_test_user(self.env, login=groups, groups=groups)
            with self.subTest(groups=groups), self.assertRaises(AccessDenied):
                self.obox.with_user(user).get_next_actions()
        self.assertEqual(len(self._pending("test")), 1)

        manager = new_test_user(self.env, login="obox_manager", groups="base.group_user,obox.group_obox_user")
        self.assertEqual(len(self.obox.with_user(manager).get_next_actions()), 1)


@tagged("post_install", "-at_install")
class TestOboxActionResult(HttpCase, CommonOboxTest):
    def _answer(self, serial_number, token, action):
        return self.make_jsonrpc_request("/obox/action_result", {
            "serial_number": serial_number,
            "token": token,
            "action_uuid": action.uuid,
            "result": {"ok": True},
        })

    def test_a_box_answers_its_own_action(self):
        action = self.obox._queue_action("test", "/odoo/health")

        self._answer("TEST", "test_obox_token", action)

        self.assertEqual(action.status, "done")

    def test_a_box_answers_an_action_sent_to_every_box(self):
        action = self.env["obox.queue"].create({"action_type": "test", "payload": {"url": "/odoo/health"}})

        self._answer("TEST", "test_obox_token", action)

        self.assertEqual(action.status, "done")

    def test_a_box_cannot_answer_the_action_of_another_box(self):
        self.env["obox.obox"].create({"name": "Other", "serial_number": "OTHER", "state": "02_paired", "token": "other_token"})
        action = self.obox._queue_action("test", "/odoo/health")

        with self.assertRaises(JsonRpcException), mute_logger("odoo.http"):
            self._answer("OTHER", "other_token", action)

        self.assertEqual(action.status, "pending")


@tagged("post_install", "-at_install")
class TestOboxQueueRoute(HttpCase, CommonOboxTest):
    def test_the_obox_fetches_its_pending_actions_through_its_route(self):
        self.obox._queue_action("test", "/odoo/health")

        actions = self.make_jsonrpc_request("/obox/get_next_actions", {
            "serial_number": self.obox.serial_number,
            "token": self.obox.token,
        })

        self.assertEqual(len(actions), 1)
