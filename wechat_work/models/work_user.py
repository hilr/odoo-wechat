# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import fields, models, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class WorkUser(models.Model):
    """企业微信成员"""
    _name = 'wechat.work.user'
    _description = '企业微信成员'
    _order = 'name'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    # 企业微信字段
    userid = fields.Char(
        string='UserID', required=True, index=True,
        help='成员唯一标识（最大64个字符）'
    )
    name = fields.Char(string='姓名', required=True)
    department_ids = fields.Many2many(
        'wechat.work.department', 'wechat_work_user_dept_rel',
        'user_id', 'department_id',
        string='所属部门',
    )
    position = fields.Char(string='职位')
    mobile = fields.Char(string='手机号', index=True)
    email = fields.Char(string='邮箱')
    wechat_unionid = fields.Char(string='UnionID', size=64, index=True)
    avatar_media_id = fields.Char(string='头像MediaID')
    avatar_url = fields.Char(string='头像URL', size=512)
    gender = fields.Selection([
        ('0', '未知'), ('1', '男'), ('2', '女'),
    ], string='性别', default='0')
    alias = fields.Char(string='别名', help='用户在企业内的别名')
    is_leader = fields.Boolean(string='是否上级')
    isactivate = fields.Boolean(string='是否激活', default=True)
    status = fields.Selection([
        ('1', '已激活'),
        ('2', '已禁用'),
        ('4', '未激活'),
    ], string='状态', default='1')

    # 关联 Odoo
    partner_id = fields.Many2one(
        'res.partner', string='关联联系人',
        index=True, ondelete='set null',
    )
    user_id = fields.Many2one(
        'res.users', string='关联用户',
        index=True, ondelete='set null',
    )

    # 同步信息
    sync_state = fields.Selection([
        ('pending', '待同步'),
        ('syncing', '同步中'),
        ('synced', '已同步'),
        ('failed', '同步失败'),
    ], string='同步状态', default='pending', index=True)
    last_sync_time = fields.Datetime(string='最后同步时间')
    last_error = fields.Text(string='同步错误')
    active = fields.Boolean(string='有效', default=True)

    _sql_constraints = [
        ('userid_company_uniq', 'unique(userid, company_id)',
         'UserID在同公司内必须唯一'),
    ]

    @api.constrains('mobile')
    def _check_mobile(self):
        for rec in self:
            if rec.mobile and not rec.mobile.startswith('+'):
                if not rec.mobile.isdigit():
                    raise UserError('手机号格式不正确')

    def _sync_from_wechat(self, company_id=None, department_id=None):
        """
        从企业微信同步成员列表
        :param department_id: 拉取指定部门的成员（不传则拉取全部）
        企业微信每个部门最多返回1000人，超过需分页
        """
        if not company_id:
            company_id = self.env.company.id

        try:
            from wechatpy.work import WeChatClient
            corp_id = self.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            contact_secret = self.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not contact_secret:
                return False, '未配置 CorpID 或 Contact Secret'

            client = WeChatClient(corp_id, contact_secret)

            # 获取成员列表
            if department_id:
                dept_ids = [department_id]
            else:
                # 获取所有部门 ID
                dept_ids = [d.department_id for d in self.env['wechat.work.department'].search([
                    ('company_id', '=', company_id),
                ])]

            total_synced = 0
            for dept_id in dept_ids:
                offset = 0
                fetch_child = True  # 同时拉取子部门成员

                while True:
                    resp = client.member.list(
                        dept_id,
                        fetch_child=fetch_child,
                        offset=offset,
                    )

                    for user_data in resp:
                        # 避免重复同步
                        user = self.search([
                            ('userid', '=', user_data['userid']),
                            ('company_id', '=', company_id),
                        ])

                        vals = {
                            'userid': user_data['userid'],
                            'name': user_data.get('name', ''),
                            'position': user_data.get('position', ''),
                            'mobile': user_data.get('mobile', ''),
                            'email': user_data.get('email', ''),
                            'gender': user_data.get('gender', '0'),
                            'status': str(user_data.get('status', 1)),
                            'isactivate': user_data.get('status') != 4,
                            'is_leader': user_data.get('is_leader', False),
                            'alias': user_data.get('alias', ''),
                            'avatar_url': user_data.get('avatar', ''),
                            'wechat_unionid': user_data.get('unionid', ''),
                            'company_id': company_id,
                            'sync_state': 'synced',
                            'last_sync_time': fields.Datetime.now(),
                        }

                        # 部门映射
                        dept_ids_list = user_data.get('department', [])
                        if dept_ids_list:
                            dept_records = self.env['wechat.work.department'].search([
                                ('department_id', 'in', dept_ids_list),
                                ('company_id', '=', company_id),
                            ])
                            vals['department_ids'] = [(6, 0, dept_records.ids)]

                        if user:
                            user.write(vals)
                        else:
                            user = self.create(vals)

                        total_synced += 1

                    # 分页检查（企业微信每次最多1000条）
                    if len(resp) < 1000:
                        break
                    offset += 1000

            _logger.info('企业微信成员同步完成，共 %d 个成员', total_synced)
            return True, f'同步完成，共 {total_synced} 个成员'

        except Exception as e:
            _logger.error('企业微信成员同步失败: %s', e)
            return False, str(e)

    def action_sync_single(self):
        """手动同步单个成员"""
        self.ensure_one()
        result = self._sync_from_wechat(
            company_id=self.company_id.id,
        )
        if result[0]:
            self.write({'sync_state': 'synced', 'last_sync_time': fields.Datetime.now()})
        else:
            self.write({'sync_state': 'failed', 'last_error': result[1]})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '同步结果',
                'message': result[1],
                'type': 'success' if result[0] else 'warning',
            }
        }