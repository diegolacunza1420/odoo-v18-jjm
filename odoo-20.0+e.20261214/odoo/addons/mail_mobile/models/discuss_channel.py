# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _notify_thread_by_ocn(self, message, recipients_data, **kwargs):
        return super()._notify_thread_by_ocn(message, [r for r in recipients_data if r["notif"] == "web_push"], **kwargs)

    def _notify_by_ocn_prepare_payload(self, message, receiver_ids, force_record_name=False):
        payload = super()._notify_by_ocn_prepare_payload(message, receiver_ids, force_record_name=force_record_name)
        payload['action'] = 'mail.action_discuss'
        record_name = force_record_name or message.record_name
        if self.channel_type == 'chat':
            payload['subject'] = payload['author_name']
            payload['type'] = 'chat'
            payload['android_channel_id'] = 'DirectMessage'
        elif self.channel_type == 'channel':
            payload['subject'] = "#%s - %s" % (record_name, payload['author_name'])
            payload['android_channel_id'] = 'ChannelMessage'
        else:
            payload['subject'] = "#%s" % (record_name)
        # FIXME: mobile apps use old "mail.channel" and cannot be changed on iOS
        payload['model'] = 'mail.channel'
        return payload
