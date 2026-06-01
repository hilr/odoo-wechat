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
    order = fields.Char(string='排序值', default='0')
    level = fields.Integer(
        string='层级', compute='_compute_level', store=True,
    )
    active = fields.Boolean(string='有效', default=True)

    # 企业微信额外信息
    wechat_leader = fields.Char(string='部门负责人UserID')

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
            rec.full_path = (rec.parent_id.full_path + '/' + rec.name) if rec.parent_id else ('/' + rec.name)

    @api.depends('parent_id')
    def _compute_level(self):
        for rec in self:
            rec.level = (rec.parent_id.level + 1) if rec.parent_id else 0

    @api.constrains('department_id')
    def _check_department_id(self):
        for rec in self:
            if rec.department_id < 1:
                raise UserError('部门ID必须大于0')

    def _sync_from_wechat(self, company_id=None, dept_data=None):
        """
        从企业微信同步部门列表，或直接接收外部传入的 dept_data
        优先使用外部传入的 dept_data（避免重复调用 API）
        """
        if not company_id:
            company_id = self.env.company.id

        if dept_data is None:
            setting = self.env['wechat.setting'].sudo().get_company_setting(company_id)
            if not setting:
                return False, '未配置企业微信'
            try:
                client = setting.get_client(use_contact_secret=True)
                dept_data = client.department.list()
            except Exception as e:
                _logger.error('获取企业微信部门数据失败: %s', e)
                return False, str(e)

        if not dept_data:
            _logger.warning('未收到任何部门数据')
            return True, '无更新'

        # 预加载已有部门，减少查询
        existing = {
            d.department_id: d
            for d in self.search([('company_id', '=', company_id)])
        }

        new_vals, update_vals = [], []
        dept_id_map = {}  # wechat_id -> id

        for data in dept_data:
            wid = data['id']
            vals = {
                'department_id': wid,
                'name': data['name'],
                'order': str(data.get('order', 0)),
                'wechat_leader': data.get('department_leader', ''),
                'company_id': company_id,
                'sync_state': 'synced',
                'last_sync_time': fields.Datetime.now(),
            }
            if wid in existing:
                update_vals.append((existing[wid].id, vals))
                dept_id_map[wid] = existing[wid].id
            else:
                new_vals.append(vals)
                dept_id_map[wid] = None  # 等创建后填充

        # 批量更新
        updated_count, new_count = 0, 0
        if update_vals:
            for dept_id, vals in update_vals:
                self.browse(dept_id).write(vals)
                updated_count += 1

        # 批量创建
        if new_vals:
            created = self.create(new_vals)
            new_count = len(created)
            for dept in created:
                dept_id_map[dept.department_id] = dept.id

        # 处理父子关系（避免重复 search）
        for data in dept_data:
            wid = data.get('parentid', 0)
            if wid and wid in dept_id_map and dept_id_map[data['id']]:
                self.browse(dept_id_map[data['id']]).write({'parent_id': dept_id_map[wid]})

        _logger.info('企业微信部门同步完成: 更新%d，新增%d', updated_count, new_count)
        return True, f'更新 {updated_count} 条，新增 {new_count} 条'

    def _sync_departments_from_setting(self):
        """从 wechat.setting 模型触发同步"""
        for setting in self.env['wechat.setting'].search([('active', '=', True)]):
            self._sync_from_wechat(company_id=setting.company_id.id)