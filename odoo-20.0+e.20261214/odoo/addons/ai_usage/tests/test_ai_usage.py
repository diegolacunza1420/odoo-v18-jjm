# Part of Odoo. See LICENSE file for full copyright and licensing details.
from unittest.mock import patch

from odoo.tests import new_test_user, tagged
from odoo.tools import hmac

from odoo.addons.ai.tests.common import TestAICallbackCommon
from odoo.addons.ai.utils.ai_utils import call_odoo_ai
from odoo.addons.base.tests.files import PNG_B64
from odoo.addons.bus.tests.common import BusCase, BusResult


@tagged("post_install", "-at_install")
class TestAIUsage(TestAICallbackCommon, BusCase):
    _iap_cost = 0.25

    def _deliver_iap_callbacks(self):
        """Same as the parent, with a cost on each completion result."""
        while self._iap_requests:
            submitted = self._iap_requests.popleft()
            if submitted["usage"] == "channel_name":
                content = self.mock_text_response(self._iap_channel_name)
            else:
                content = next(self._iap_replies)
            llm_result = {
                "result": {
                    "role": "assistant",
                    "content": content,
                    "provider_metadata": {},
                },
                "cost": self._iap_cost,
            }
            response = self.url_open(
                "/ai/completion_result_ready",
                json={
                    "request_uuid": submitted["request_uuid"],
                    "llm_result": llm_result,
                    "llm_error": False,
                    "signature": hmac(None, "odoo_ai-webhook", (
                        submitted["request_uuid"], llm_result, False,
                    ), secret=submitted["webhook_secret"]),
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIsNone(response.json())
        self.env.invalidate_all()

    def mock_iap_transport(self, response):
        return patch('odoo.addons.ai.utils.ai_utils.call_odoo_ai_transport', return_value=response)

    def _mock_sync_completion(self, cost):
        return self.mock_iap_transport({
            'result': {'role': 'assistant', 'content': self.mock_text_response("Done"), 'provider_metadata': {}},
            'cost': cost,
        })

    def test_chat_usage(self):
        """A chat has a single usage record, cumulating the cost of its sub-agents and its tools,
        named after the chat and kept after the chat is garbage collected."""
        child_agent = self.env['ai.agent'].create({'name': 'Child Agent'})
        self.agent_with_sources.allowed_agent_ids = child_agent
        root = self._create_ai_session(self.agent_with_sources)
        start_tool = self.env.ref('ai.ir_actions_server_start_session')
        start_call = self.mock_tool_response(start_tool, {'agent_id': child_agent.id, 'message': 'Do the work'})
        with (
            self.mock_iap_transport({'embeddings': [[0.1] * 1536], 'cost': 0.2}),
            self.mock_callback_completions([
                start_call, self.mock_text_response("Child done"), self.mock_text_response("Root done"),
            ]),
            self.mock_default_tools(start_tool),
        ):
            self._post_user_message_on_session(root, "Delegate this")
        child = self.env['ai.session'].sudo().search([('parent_session_id', '=', root.id)])
        self.assertEqual(root.loop_state, 'ready')
        self.assertFalse(child.usage_ids)
        # The RAG query embedding, 3 conversation completions (root, child, root) and the channel name
        self.assertRecordValues(root.usage_ids, [{
            'name': 'Test conversation',
            'agent_id': self.agent_with_sources.id,
            'user_id': self.env.user.id,
            'cost': 1.2,
            'has_session': True,
        }])

        # A request made by a tool of the chat (e.g. web search) is charged to the chat, and published
        self.assertEqual(root._get_tool_execution_context()['ai_usage_session_id'], root.id)
        with (
            self._mock_sync_completion(0.3),
            self.assertBus(BusResult(
                (root.channel_id, "internal_users"),
                "mail.record/insert",
                {"ai.session": [{"id": root.id, "cost": 1.5}]},
            )),
        ):
            self.env['ai.session'].with_context(ai_usage_session_id=root.id)._get_direct_response(
                "Instructions", self.mock_text_response("Search"), usage='web_search',
            )
            self.env.cr.postcommit.run()
        root.channel_id.name = "Renamed conversation"
        usage = root.usage_ids
        self.assertRecordValues(usage, [{'name': 'Renamed conversation', 'cost': 1.5}])
        self.assertEqual(usage.action_open_chat()['tag'], 'mail.store_insert')

        # The autovacuum deletes the channel, cascading to its sessions
        root.channel_id.sudo().unlink()
        self.assertRecordValues(usage, [{'session_id': False, 'has_session': False, 'cost': 1.5}])
        self.assertFalse(usage.action_open_chat())

    def test_usage_outside_of_chat(self):
        """Each request outside of a chat has its own record, named after its usage or its agent."""
        image_response = {
            'result': {'role': 'assistant', 'content': [
                {'type': 'inline_data', 'mimetype': 'image/png', 'data': PNG_B64},
            ], 'provider_metadata': {}},
            'cost': 0.5,
        }
        with self._mock_sync_completion(0.1):
            self.env['ai.session']._get_direct_response("Instructions", self.mock_text_response("Fill"), usage='ai_field')
            self.env['ai.session']._get_direct_response("Instructions", self.mock_text_response("Fill"))
        with self.mock_iap_transport({
            'embeddings': [[0.1] * 1536],
            'result': {'role': 'assistant', 'content': self.mock_text_response("Done"), 'provider_metadata': {}},
            'cost': 0.2,
        }):
            # The RAG embedding and the completion are named after the agent
            self.agent_with_sources.with_env(self.env)._generate_single_response([{'type': 'text', 'text': "What is Odoo?"}])
            self.env['ai.embedding']._get_embeddings([{'content': 'Text'}], 'model', 'document')
        with self.mock_iap_transport(image_response):
            self.env['ai.tool']._generate_image_attachments("A red bike", [], "Bike")
        with self.mock_iap_transport({'cost': 0.3}):
            call_odoo_ai(self.env, '2/new_feature', {'usage': {'tokens': 10}})
        # Requests without cost are not recorded
        with self.mock_iap_transport({'cost': 0}):
            call_odoo_ai(self.env, '1/get_default_embedding_model', {}, add_iap_token=False)
        self.assertRecordValues(self.env['ai.usage'].search([], order='id'), [
            {'session_id': False, 'name': 'Other: AI field update', 'agent_id': False, 'user_id': self.env.uid, 'cost': 0.1},
            {'session_id': False, 'name': 'Other: 1/get_completions_sync', 'agent_id': False, 'user_id': self.env.uid, 'cost': 0.1},
            {'session_id': False, 'name': 'Other: Test Agent with sources', 'agent_id': self.agent_with_sources.id, 'user_id': self.env.uid, 'cost': 0.2},
            {'session_id': False, 'name': 'Other: Test Agent with sources', 'agent_id': self.agent_with_sources.id, 'user_id': self.env.uid, 'cost': 0.2},
            {'session_id': False, 'name': 'Other: embeddings', 'agent_id': False, 'user_id': self.env.uid, 'cost': 0.2},
            {'session_id': False, 'name': 'Other: Image Generation', 'agent_id': False, 'user_id': self.env.uid, 'cost': 0.5},
            {'session_id': False, 'name': 'Other: 2/new_feature', 'agent_id': False, 'user_id': self.env.uid, 'cost': 0.3},
        ])

    def test_feature_usage(self):
        """The requests of a feature (composer, transcription) are named after it."""
        user = new_test_user(self.env, "ai_user", groups="base.group_user")
        self.authenticate(user.login, user.login)
        systray_composer = self.env.ref('ai.ai_systray_action')
        prompt_composer = self.env.ref('ai.ai_mail_template_prompt_evaluator')
        with self._mock_sync_completion(0.1):
            self.make_jsonrpc_request("/ai/get_direct_response", {'prompt': "Hi", 'interface_key': 'systray_ai_button'})
            self.env['mail.render.mixin']._render_template(
                '<div class="o_editor_prompt"><div class="o_editor_prompt_content">Greet</div></div>',
                'res.partner', self.env.user.partner_id.ids, engine='qweb', options={'eval_ai_prompts': True},
            )
        with self.mock_iap_transport({'cost': 0.3}):
            self.make_jsonrpc_request("/ai/transcription/report_realtime_session_usage", {
                'iap_transaction_token': 'token', 'usage': {'input_tokens': 10},
            })
        self.assertRecordValues(self.env['ai.usage'].search([], order='id'), [
            {'name': f'Other: {systray_composer.name}', 'agent_id': systray_composer.ai_agent_id.id, 'user_id': user.id, 'cost': 0.1},
            {'name': f'Other: {prompt_composer.name}', 'agent_id': prompt_composer.ai_agent_id.id, 'user_id': self.env.uid, 'cost': 0.1},
            {'name': 'Other: realtime_transcription', 'agent_id': False, 'user_id': user.id, 'cost': 0.3},
        ])

    def test_admin_views_usage(self):
        """An admin sees the usage from the IAP account, and opens the chat of another user
        read-only, without joining it."""
        session = self._create_ai_session(self.agent)
        session._add_completion_cost(0.5)
        with self._mock_sync_completion(0.1):
            self.env['ai.session']._get_direct_response("Instructions", self.mock_text_response("Fill"), usage='ai_action')
        self.env.cr.postcommit.run()
        other_service = self.env['iap.service'].create({
            'name': 'Other', 'description': 'Other', 'technical_name': 'other_service', 'unit_name': 'Credits', 'integer_balance': True,
        })
        ai_account, other_account = self.env['iap.account'].create([
            {'service_id': self.env.ref('ai.iap_service_odoo_ai').id},
            {'service_id': other_service.id},
        ])
        # The chat and the completion outside of it
        self.assertEqual(ai_account.ai_usage_count, 2)
        self.assertEqual(other_account.ai_usage_count, 0)

        other_admin = new_test_user(self.env, "other_admin", groups="base.group_system")
        action = session.usage_ids.with_user(other_admin).action_open_chat()
        self.assertEqual(action['tag'], 'mail.store_insert')
        # The store is lazy: build it to read the channel fields as the other admin
        store_values = action['params']['store_values']._build_result()
        self.assertEqual(store_values['discuss.channel'][0]['id'], session.channel_id.id)
        self.assertFalse(session.channel_id.with_user(other_admin).is_member)
