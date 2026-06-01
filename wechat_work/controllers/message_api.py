# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WechatWorkApiController(http.Controller):
    """企业微信 REST API（参考 cd-feng/OdooWechat 写法）"""

    @http.route('/api/wechat/work/message/send',
                type='json', auth='user', methods=['POST'])
    def send_message(self, **kwargs):
        """
        发送企业微信消息
        {
            "msg_type": "text",
            "content": "消息内容",
            "to_users": ["user1", "user2"],   # userid 列表
            "to_departments": [1, 2],         # 部门 ID 列表
            "to_tags": [1, 2],                # 标签 ID 列表
            "agent_id": "1000001",
        }
        """
        data = request.jsonrequest
        company_id = request.env.user.company_id.id

        setting = request.env['wechat.setting'].sudo().search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if not setting:
            return {'success': False, 'error': '未配置企业微信'}

        try:
            client = setting.get_client()
            agent_id = data.get('agent_id') or setting.wechat_agent_id
            msg_type = data.get('msg_type', 'text')
            content = data.get('content', '')
            to_users = data.get('to_users', [])
            to_depts = data.get('to_departments', [])
            to_tags = data.get('to_tags', [])

            if to_users:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    user_ids=to_users,
                    content=content,
                )
            elif to_depts:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    to_departments=to_depts,
                    content=content,
                )
            elif to_tags:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    to_tags=to_tags,
                    content=content,
                )
            else:
                return {'success': False, 'error': '未指定接收人'}

            _logger.info('企业微信消息发送成功: msgid=%s', result.get('msgid'))
            return {'success': True, 'msg_id': result.get('msgid')}

        except Exception as e:
            _logger.error('企业微信消息发送失败: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/work/message/batch',
                type='json', auth='user', methods=['POST'])
    def batch_send(self, **kwargs):
        """批量发送消息（创建草稿）"""
        data = request.jsonrequest
        company_id = request.env.user.company_id.id

        mass = request.env['wechat.work.mass.message'].create({
            'company_id': company_id,
            'name': data.get('name', '批量消息'),
            'msg_type': data.get('msg_type', 'text'),
            'content': data.get('content', ''),
            'media_id': data.get('media_id', ''),
            'filter_type': data.get('filter_type', 'all'),
            'send_type': data.get('send_type', 'group'),
            'state': 'draft',
        })
        return {'success': True, 'mass_id': mass.id}

    @http.route('/api/wechat/work/users',
                type='json', auth='user', methods=['GET'])
    def list_users(self, department_id=None, fetch_child=True, **kwargs):
        """获取企业成员列表"""
        company_id = request.env.user.company_id.id
        setting = request.env['wechat.setting'].sudo().search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if not setting:
            return {'success': False, 'error': '未配置企业微信'}

        try:
            client = setting.get_client(use_contact_secret=True)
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
            _logger.error('获取成员列表失败: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/work/departments',
                type='json', auth='user', methods=['GET'])
    def list_departments(self, **kwargs):
        """获取部门列表"""
        company_id = request.env.user.company_id.id
        setting = request.env['wechat.setting'].sudo().search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if not setting:
            return {'success': False, 'error': '未配置企业微信'}

        try:
            client = setting.get_client(use_contact_secret=True)
            dept_list = client.department.list()

            depts = [{
                'id': d.get('id'),
                'name': d.get('name'),
                'parentid': d.get('parentid'),
                'order': d.get('order'),
            } for d in dept_list]

            return {'success': True, 'departments': depts, 'count': len(depts)}
        except Exception as e:
            _logger.error('获取部门列表失败: %s', e)
            return {'success': False, 'error': str(e)}

    @http.route('/api/wechat/work/contacts/sync',
                type='json', auth='user', methods=['POST'])
    def sync_contacts(self, scope='all', **kwargs):
        """触发通讯录同步"""
        company_id = request.env.user.company_id.id
        data = request.jsonrequest or {}

        setting = request.env['wechat.setting'].sudo().get_company_setting(company_id)
        if not setting:
            return {'success': False, 'error': '未配置企业微信'}

        # 同步部门
        if scope in ('all', 'department'):
            setting._sync_departments()

        # 同步成员
        if scope in ('all', 'user'):
            setting._sync_users()

        # 同步标签
        if scope in ('all', 'tag'):
            self.env['wechat.work.tag'].sudo()._sync_from_wechat(company_id)

        return {'success': True, 'message': f'同步已触发 (scope={scope})'}

    @http.route('/api/wechat/work/external_contact/<ext_userid>',
                type='json', auth='user', methods=['GET'])
    def get_external_contact(self, ext_userid, **kwargs):
        """获取外部联系人详情"""
        company_id = request.env.user.company_id.id
        setting = request.env['wechat.setting'].sudo().search([
            ('company_id', '=', company_id),
            ('active', '=', True),
        ], limit=1)

        if not setting:
            return {'success': False, 'error': '未配置企业微信'}

        try:
            client = setting.get_client(use_contact_secret=True)
            ext_data = client.external_contact.get(ext_userid)
            return {'success': True, 'contact': ext_data}
        except Exception as e:
            _logger.error('获取外部联系人详情失败: %s', e)
            return {'success': False, 'error': str(e)}