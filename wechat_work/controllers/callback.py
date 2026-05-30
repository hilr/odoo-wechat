# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import time

from odoo import fields, http
from odoo.http import request
from odoo import SUPERUSER_ID

from wechatpy.work import WeChatClient
from wechatpy.exceptions import InvalidSignatureException
from wechatpy.work.crypto import WeChatWorkCrypto
from wechatpy.utils import check_signature as wechat_check_signature

_logger = logging.getLogger(__name__)


class WechatWorkCallbackController(http.Controller):
    """企业微信事件回调处理"""

    # GET /wechat/work/callback/<int:company_id>  - URL验证
    # POST /wechat/work/callback/<int:company_id> - 接收事件

    @http.route('/wechat/work/callback/<int:company_id>',
                type='http', auth='public', methods=['GET', 'POST'],
                csrf=False)
    def callback(self, company_id, **kwargs):
        """
        企业微信回调入口
        GET: URL验证（echostr解密返回）
        POST: 接收事件推送（消息/变更事件）
        """
        company = request.env['res.company'].sudo().browse(company_id)
        if not company.exists():
            _logger.warning("企业微信回调：公司 %s 不存在", company_id)
            return 'company not found'

        msg_signature = kwargs.get('msg_signature', '')
        timestamp = kwargs.get('timestamp', '')
        nonce = kwargs.get('nonce', '')
        echostr = kwargs.get('echostr', '')

        if request.httprequest.method == 'GET':
            # URL验证
            return self._verify_url(company, msg_signature, timestamp, nonce, echostr)

        # POST: 处理事件推送
        return self._handle_event(company, msg_signature, timestamp, nonce)

    def _verify_url(self, company, msg_signature, timestamp, nonce, echostr):
        """URL验证：解密 echostr 并返回"""
        try:
            token = request.env['ir.config_parameter'].sudo().get_param('wechat_work.token')
            aes_key = request.env['ir.config_parameter'].sudo().get_param('wechat_work.aes_key')
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')

            if not all([token, aes_key, corp_id]):
                _logger.warning("企业微信回调验证：未配置 token/aes_key/corp_id")
                return 'config missing'

            if not echostr:
                return 'echostr missing'

            # 解密 echostr
            crypto = WeChatWorkCrypto(token, aes_key, corp_id)
            echostr_bytes = crypto.decrypt_message(echostr, msg_signature, timestamp, nonce)
            # 解密后是纯文本内容
            echostr_str = echostr_bytes.decode('utf-8')

            _logger.info("企业微信回调验证成功: company=%s", company.id)
            return echostr_str

        except Exception as e:
            _logger.error("企业微信URL验证失败: %s", e)
            return f'verify failed: {e}'

    def _handle_event(self, company, msg_signature, timestamp, nonce):
        """处理事件推送"""
        try:
            token = request.env['ir.config_parameter'].sudo().get_param('wechat_work.token')
            aes_key = request.env['ir.config_parameter'].sudo().get_param('wechat_work.aes_key')
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')

            if not all([token, aes_key, corp_id]):
                return self._fail_response('config missing')

            # 读取原始请求体
            xml_data = request.httprequest.data

            # 使用 crypto 解密
            crypto = WeChatWorkCrypto(token, aes_key, corp_id)
            msg_dict = crypto.decrypt_message(xml_data, msg_signature, timestamp, nonce)

            if isinstance(msg_dict, bytes):
                msg_dict = msg_dict.decode('utf-8')

            _logger.info("企业微信事件: msg_type=%s, event=%s",
                        msg_dict.get('MsgType'), msg_dict.get('Event'))

            # 分发处理
            msg_type = msg_dict.get('MsgType')
            event = msg_dict.get('Event')

            if msg_type == 'event':
                self._on_event(company, msg_dict)
            elif msg_type in ('text', 'image', 'voice', 'video', 'file'):
                self._on_message(company, msg_dict)
            else:
                _logger.warning("未知消息类型: %s", msg_type)

            return 'success'

        except Exception as e:
            _logger.error("企业微信事件处理失败: %s", e)
            return self._fail_response(str(e))

    def _on_event(self, company, msg_dict):
        """处理事件推送"""
        event = msg_dict.get('Event')

        handlers = {
            'change_contact': self._on_change_contact,
            'change_external_contact': self._on_change_external_contact,
            'subscribe': self._on_subscribe,
            'unsubscribe': self._on_unsubscribe,
        }

        handler = handlers.get(event)
        if handler:
            handler(company, msg_dict)

    def _on_message(self, company, msg_dict):
        """处理普通消息"""
        # 记录消息日志
        self._log_message(company, msg_dict, direction='inbound')

    def _on_change_contact(self, company, msg_dict):
        """通讯录变更事件：成员/部门/标签变更"""
        change_type = msg_dict.get('ChangeType')
        _logger.info("通讯录变更事件: type=%s, company=%s", change_type, company.id)

        # create_user / update_user / delete_user
        # create_party / update_party / delete_party
        # 触发对应模型的同步
        if 'user' in change_type:
            # 触发成员同步
            request.env['wechat.work.user'].with_delay()._sync_from_wechat(
                company_id=company.id,
            )
        elif 'party' in change_type:
            # 触发部门同步
            request.env['wechat.work.department'].with_delay()._sync_from_wechat(
                company_id=company.id,
            )

    def _on_change_external_contact(self, company, msg_dict):
        """外部联系人变更事件"""
        change_type = msg_dict.get('ChangeType')
        ext_userid = msg_dict.get('ExternalUserID')
        user_id = msg_dict.get('UserID')  # 跟进成员

        _logger.info("外部联系人变更: type=%s, ext_userid=%s, user=%s",
                    change_type, ext_userid, user_id)

        if change_type in ('add_external_contact', 'update_external_contact'):
            # 触发外部联系人同步
            request.env['wechat.work.external.contact'].with_delay()._sync_from_wechat(
                company_id=company.id,
                user_id=user_id,
            )
        elif change_type == 'del_external_contact':
            # 标记为无效
            contact = request.env['wechat.work.external.contact'].search([
                ('external_userid', '=', ext_userid),
                ('company_id', '=', company.id),
            ], limit=1)
            if contact:
                contact.write({'active': False})

    def _on_subscribe(self, company, msg_dict):
        """成员订阅事件（扫码关注等）"""
        _logger.info("成员订阅事件: company=%s", company.id)

    def _on_unsubscribe(self, company, msg_dict):
        """成员取消订阅事件"""
        _logger.info("成员取消订阅事件: company=%s", company.id)

    def _log_message(self, company, msg_dict, direction='inbound'):
        """记录消息日志"""
        try:
            msg_log = request.env['wechat.work.message.log'].sudo()
            msg_log.create({
                'company_id': company.id,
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
        """返回失败响应"""
        return f'<xml><return_code><![CDATA[FAIL]]></return_code><return_msg><![CDATA[{message}]]></return_msg></xml>'