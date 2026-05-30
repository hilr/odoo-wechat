# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import fields, models, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class WorkDepartment(models.Model):
    """企业微信部门"""
    _name = 'wechat.work.department'
    _description = '企业微信部门'
    _order = 'full_path'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    department_id = fields.Integer(
        string='部门ID', required=True, index=True,
        help='企业微信中的部门 ID（整数）'
    )
    name = fields.Char(string='部门名称', required=True)
    parent_id = fields.Many2one(
        'wechat.work.department', string='上级部门',
        index=True, ondelete='cascade',
    )
    parent_path = fields.Char(string='上级路径', index=True)
    full_path = fields.Char(
        string='完整路径', compute='_compute_full_path', store=True,
        help='如：/总公司/技术部/后端组'
    )
    order = fields.Integer(
        string='排序', default=0,
        help='部门排序序号，值越小越靠前'
    )
    level = fields.Integer(
        string='层级', compute='_compute_level', store=True,
    )
    active = fields.Boolean(string='有效', default=True)

    # 同步信息
    sync_state = fields.Selection([
        ('pending', '待同步'),
        ('syncing', '同步中'),
        ('synced', '已同步'),
        ('failed', '同步失败'),
    ], string='同步状态', default='pending', index=True)
    last_sync_time = fields.Datetime(string='最后同步时间')
    last_error = fields.Text(string='同步错误')

    _sql_constraints = [
        ('dept_company_uniq', 'unique(department_id, company_id)',
         '部门ID在同公司内必须唯一'),
    ]

    @api.depends('name', 'parent_id.full_path')
    def _compute_full_path(self):
        for rec in self:
            if rec.parent_id:
                rec.full_path = f"{rec.parent_id.full_path}/{rec.name}"
            else:
                rec.full_path = f"/{rec.name}"

    @api.depends('parent_id')
    def _compute_level(self):
        for rec in self:
            if rec.parent_id:
                rec.level = rec.parent_id.level + 1
            else:
                rec.level = 0

    @api.constrains('department_id')
    def _check_department_id(self):
        if self.department_id < 1:
            raise UserError('部门ID必须大于0')

    def _sync_from_wechat(self, company_id=None):
        """
        从企业微信同步部门列表
        返回 (success, message) 元组
        """
        if not company_id:
            company_id = self.env.company.id

        try:
            from wechatpy.work import WeChatClient
            corp_id = self.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            secret = self.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not secret:
                return False, '未配置 CorpID 或 Secret'

            client = WeChatClient(corp_id, secret)
            dept_list = client.department.list()

            # 企业微信返回的部门是扁平列表（无 parent 关系）
            # parentid=1 表示根部门，parentid=0 也可能表示根部门
            self_ids = set()
            for dept_data in dept_list:
                dept = self.search([
                    ('department_id', '=', dept_data['id']),
                    ('company_id', '=', company_id),
                ])
                vals = {
                    'department_id': dept_data['id'],
                    'name': dept_data['name'],
                    'order': dept_data.get('order', 0),
                    'company_id': company_id,
                    'sync_state': 'synced',
                    'last_sync_time': fields.Datetime.now(),
                }

                # 找 parent
                if dept_data.get('parentid') and dept_data['parentid'] != 0:
                    parent = self.search([
                        ('department_id', '=', dept_data['parentid']),
                        ('company_id', '=', company_id),
                    ], limit=1)
                    if parent:
                        vals['parent_id'] = parent.id

                if dept:
                    dept.write(vals)
                else:
                    dept = self.create(vals)
                self_ids.add(dept.id)

            # 标记未出现的为失效（可选）
            _logger.info('企业微信部门同步完成，共 %d 个部门', len(self_ids))
            return True, f'同步完成，共 {len(self_ids)} 个部门'

        except Exception as e:
            _logger.error('企业微信部门同步失败: %s', e)
            return False, str(e)