# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import fields, http
from odoo.http import request
from odoo.service import security

from wechatpy.work import WeChatClient

_logger = logging.getLogger(__name__)


class WechatWorkApiController(http.Controller):
    """企业微信 REST API（供 Odoo 内部调用或外部系统集成）"""

    # ------------------------------------------------------------------
    # 发送消息
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/message/send',
                type='json', auth='user', methods=['POST'])
    def send_message(self, **kwargs):
        """
        发送企业微信消息（单发/群发）
        请求体:
        {
            "msg_type": "text",
            "content": "消息内容",
            "to_users": ["user1", "user2"],      # userid 列表
            "to_departments": [1, 2],            # 部门 ID 列表
            "to_tags": [1, 2],                   # 标签 ID 列表
            "agent_id": "1000001",
        }
        """
        data = request.jsonrequest

        try:
            company_id = request.env.user.company_id.id
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            secret = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_secret')

            if not corp_id or not secret:
                return {'success': False, 'error': '未配置企业微信'}

            client = WeChatClient(corp_id, secret)
            agent_id = data.get('agent_id') or request.env['ir.config_parameter'].sudo().get_param(
                'wechat_work.default_agent_id'
            )

            msg_type = data.get('msg_type', 'text')
            content = data.get('content', '')

            to_users = data.get('to_users', [])
            to_depts = data.get('to_departments', [])
            to_tags = data.get('to_tags', [])

            if to_users:
                if msg_type == 'text':
                    result = client.message.send_text(
                        agent_id=int(agent_id) if agent_id else None,
                        user_ids=to_users,
                        content=content,
                    )
                elif msg_type == 'markdown':
                    result = client.message.send_text(
                        agent_id=int(agent_id) if agent_id else None,
                        user_ids=to_users,
                        content=content,
                    )  # 企业微信 markdown 也用 text 类型
                else:
                    return {'success': False, 'error': f'不支持的消息类型: {msg_type}'}

            elif to_depts:
                if msg_type == 'text':
                    result = client.message.send_text(
                        agent_id=int(agent_id) if agent_id else None,
                        to_departments=to_depts,
                        content=content,
                    )

            elif to_tags:
                if msg_type == 'text':
                    result = client.message.send_text(
                        agent_id=int(agent_id) if agent_id else None,
                        to_tags=to_tags,
                        content=content,
                    )
            else:
                return {'success': False, 'error': '未指定接收人'}

            return {'success': True, 'msg_id': result.get('msgid')}

        except Exception as e:
            _logger.error("企业微信消息发送失败: %s", e)
            return {'success': False, 'error': str(e)}

    # ------------------------------------------------------------------
    # 批量发送（异步）
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/message/batch',
                type='json', auth='user', methods=['POST'])
    def batch_send(self, **kwargs):
        """批量发送消息（创建草稿后群发）"""
        data = request.jsonrequest

        mass = request.env['wechat.work.mass.message'].create({
            'company_id': request.env.user.company_id.id,
            'name': data.get('name', '批量消息'),
            'msg_type': data.get('msg_type', 'text'),
            'content': data.get('content', ''),
            'media_id': data.get('media_id', ''),
            'filter_type': data.get('filter_type', 'all'),
            'send_type': data.get('send_type', 'group'),
            'state': 'draft',
        })

        return {'success': True, 'mass_id': mass.id}

    # ------------------------------------------------------------------
    # 成员列表
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/users',
                type='json', auth='user', methods=['GET'])
    def list_users(self, department_id=None, fetch_child=True, **kwargs):
        """获取企业成员列表"""
        try:
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            contact_secret = request.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not contact_secret:
                return {'success': False, 'error': '未配置企业微信'}

            client = WeChatClient(corp_id, contact_secret)
            dept_id = int(department_id) if department_id else 1
            resp = client.member.list(dept_id, fetch_child=bool(fetch_child))

            users = [{
                'userid': u.get('userid'),
                'name': u.get('name'),
                'department': u.get('department', []),
                'position': u.get('position', ''),
                'mobile': u.get('mobile', ''),
                'email': u.get('email', ''),
                'status': u.get('status'),
            } for u in resp]

            return {'success': True, 'users': users, 'count': len(users)}

        except Exception as e:
            _logger.error("获取企业成员列表失败: %s", e)
            return {'success': False, 'error': str(e)}

    # ------------------------------------------------------------------
    # 部门列表
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/departments',
                type='json', auth='user', methods=['GET'])
    def list_departments(self, **kwargs):
        """获取部门列表"""
        try:
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            contact_secret = request.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not contact_secret:
                return {'success': False, 'error': '未配置企业微信'}

            client = WeChatClient(corp_id, contact_secret)
            dept_list = client.department.list()

            depts = [{
                'id': d.get('id'),
                'name': d.get('name'),
                'parentid': d.get('parentid'),
                'order': d.get('order'),
            } for d in dept_list]

            return {'success': True, 'departments': depts, 'count': len(depts)}

        except Exception as e:
            _logger.error("获取部门列表失败: %s", e)
            return {'success': False, 'error': str(e)}

    # ------------------------------------------------------------------
    # 触发同步
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/contacts/sync',
                type='json', auth='user', methods=['POST'])
    def sync_contacts(self, scope='all', **kwargs):
        """
        触发通讯录同步
        scope: all(全部) / department(指定部门) / user(指定成员)
        """
        company_id = request.env.user.company_id.id

        if scope in ('all', 'department'):
            result = request.env['wechat.work.department'].sudo()._sync_from_wechat(company_id)

        if scope in ('all', 'user'):
            result = request.env['wechat.work.user'].sudo()._sync_from_wechat(company_id)

        if scope in ('all', 'tag'):
            result = request.env['wechat.work.tag'].sudo()._sync_from_wechat(company_id)

        return {'success': True, 'message': '同步已触发'}

    # ------------------------------------------------------------------
    # 外部联系人详情
    # ------------------------------------------------------------------
    @http.route('/api/wechat/work/external_contact/<ext_userid>',
                type='json', auth='user', methods=['GET'])
    def get_external_contact(self, ext_userid, **kwargs):
        """获取外部联系人详情"""
        try:
            corp_id = request.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            contact_secret = request.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not contact_secret:
                return {'success': False, 'error': '未配置企业微信'}

            client = WeChatClient(corp_id, contact_secret)
            ext_data = client.external_contact.get(ext_userid)

            return {'success': True, 'contact': ext_data}

        except Exception as e:
            _logger.error("获取外部联系人详情失败: %s", e)
            return {'success': False, 'error': str(e)}