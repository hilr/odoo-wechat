# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
import logging

from odoo import fields, http
from odoo.http import request

from wechatpy.work.crypto import WeChatWorkCrypto

_logger = logging.getLogger(__name__)


class WechatWorkCallbackController(http.Controller):
    """企业微信事件回调处理"""

    @http.route('/wechat/work/callback/<int:company_id>',
                type='http', auth='public', methods=['GET', 'POST'],
                csrf=False)
    def callback(self, company_id, **kwargs):
        """
        企业微信回调入口
        GET: URL验证（echostr解密返回）
        POST: 接收事件推送（消息/变更事件）
        """
        setting = request.env['wechat.setting'].sudo().search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if not setting:
            _logger.warning("企业微信回调：公司 %s 无配置记录", company_id)
            return 'company not found'

        msg_signature = kwargs.get('msg_signature', '')
        timestamp = kwargs.get('timestamp', '')
        nonce = kwargs.get('nonce', '')
        echostr = kwargs.get('echostr', '')

        if request.httprequest.method == 'GET':
            return self._verify_url(setting, msg_signature, timestamp, nonce, echostr)

        return self._handle_event(setting, msg_signature, timestamp, nonce)

    def _verify_url(self, setting, msg_signature, timestamp, nonce, echostr):
        """URL验证：解密 echostr 并返回"""
        if not all([setting.wechat_token, setting.wechat_aes_key, setting.wechat_corp_id]):
            _logger.warning("企业微信回调验证：未配置 token/aes_key/corp_id")
            return 'config missing'

        if not echostr:
            return 'echostr missing'

        try:
            crypto = WeChatWorkCrypto(
                setting.wechat_token,
                setting.wechat_aes_key,
                setting.wechat_corp_id,
            )
            echostr_str = crypto.decrypt_message(echostr, msg_signature, timestamp, nonce)
            if isinstance(echostr_str, bytes):
                echostr_str = echostr_str.decode('utf-8')

            _logger.info("企业微信回调验证成功: setting=%s", setting.name)
            return echostr_str
        except Exception as e:
            _logger.error("企业微信URL验证失败: %s", e)
            return f'verify failed: {e}'

    def _handle_event(self, setting, msg_signature, timestamp, nonce):
        """处理事件推送"""
        if not all([setting.wechat_token, setting.wechat_aes_key, setting.wechat_corp_id]):
            return self._fail_response('config missing')

        try:
            crypto = WeChatWorkCrypto(
                setting.wechat_token,
                setting.wechat_aes_key,
                setting.wechat_corp_id,
            )
            xml_data = request.httprequest.data
            msg_dict = crypto.decrypt_message(xml_data, msg_signature, timestamp, nonce)

            if isinstance(msg_dict, bytes):
                msg_dict = msg_dict.decode('utf-8')

            msg_type = msg_dict.get('MsgType')
            event = msg_dict.get('Event')
            _logger.info("企业微信事件: type=%s, event=%s", msg_type, event)

            if msg_type == 'event':
                self._on_event(setting, msg_dict)
            elif msg_type in ('text', 'image', 'voice', 'video', 'file'):
                self._on_message(setting, msg_dict)
            else:
                _logger.warning("未处理的消息类型: %s", msg_type)

            return 'success'
        except Exception as e:
            _logger.error("企业微信事件处理失败: %s", e)
            return self._fail_response(str(e))

    def _on_event(self, setting, msg_dict):
        """事件分发"""
        event = msg_dict.get('Event')
        handlers = {
            'change_contact': self._on_change_contact,
            'change_external_contact': self._on_change_external_contact,
        }
        handler = handlers.get(event)
        if handler:
            handler(setting, msg_dict)

    def _on_message(self, setting, msg_dict):
        self._log_message(setting, msg_dict, 'inbound')

    def _on_change_contact(self, setting, msg_dict):
        """通讯录变更事件"""
        change_type = msg_dict.get('ChangeType')
        _logger.info("通讯录变更: type=%s, setting=%s", change_type, setting.name)

        if 'user' in change_type:
            request.env['wechat.work.user'].sudo().with_delay()._sync_from_wechat(
                company_id=setting.company_id.id,
            )
        elif 'party' in change_type:
            request.env['wechat.work.department'].sudo().with_delay()._sync_from_wechat(
                company_id=setting.company_id.id,
            )

    def _on_change_external_contact(self, setting, msg_dict):
        """外部联系人变更"""
        change_type = msg_dict.get('ChangeType')
        ext_userid = msg_dict.get('ExternalUserID')
        user_id = msg_dict.get('UserID')

        if change_type in ('add_external_contact', 'update_external_contact'):
            request.env['wechat.work.external.contact'].sudo().with_delay()._sync_from_wechat(
                company_id=setting.company_id.id,
                user_id=user_id,
            )
        elif change_type == 'del_external_contact':
            contact = request.env['wechat.work.external.contact'].sudo().search([
                ('external_userid', '=', ext_userid),
                ('company_id', '=', setting.company_id.id),
            ], limit=1)
            if contact:
                contact.write({'active': False})

    def _log_message(self, setting, msg_dict, direction):
        try:
            request.env['wechat.work.message.log'].sudo().create({
                'company_id': setting.company_id.id,
                'direction': direction,
                'msgid': msg_dict.get('MsgId', ''),
                'from_user': msg_dict.get('FromUserName', ''),
                'to_user': msg_dict.get('ToUserName', ''),
                'msg_type': msg_dict.get('MsgType', ''),
                'content': msg_dict.get('Content', ''),
                'event_type': msg_dict.get('Event', ''),
                'event_key': msg_dict.get('EventKey', ''),
            })
        except Exception:
            pass

    def _fail_response(self, message):
        return f'<xml><return_code><![CDATA[FAIL]]></return_code><return_msg><![CDATA[{message}]]></return_msg></xml>'


class WechatWorkJsSdk(http.Controller):
    """企业微信 JS SDK 域名验证（参考 cd-feng/OdooWechat）"""

    @http.route('/<string:filename>.txt', type='http', auth='public', methods=['GET'])
    def verify_jsdk_file(self, filename, **kw):
        """
        读取企业微信 JS SDK 校验文件内容
        用于企业微信「应用设置 → 企业可信IP」等场景的域名验证
        """
        setting = request.env['wechat.setting'].sudo().search([
            ('wechat_js_sdk_file_name', '=', f'{filename}.txt'),
        ], limit=1)

        if not setting or not setting.wechat_js_sdk_file:
            return request.not_found()

        content = base64.b64decode(setting.wechat_js_sdk_file)
        return request.make_response(
            content,
            [('Content-Type', 'text/plain; charset=utf-8')],
        )