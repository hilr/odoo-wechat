# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import fields, models, api
from odoo.exceptions import UserError
from odoo import SUPERUSER_ID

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

    # 头像
    avatar_media_id = fields.Char(string='头像MediaID')
    avatar_url = fields.Char(string='头像URL', size=512)
    avatar_binary = fields.Binary(
        string='头像', attachment=True,
        help='下载并存储的头像二进制数据'
    )

    gender = fields.Selection([
        ('0', '未知'), ('1', '男'), ('2', '女'),
    ], string='性别', default='0')

    alias = fields.Char(string='别名', help='企业在内的别名')
    is_leader = fields.Boolean(string='是否上级', default=False)
    isactivate = fields.Boolean(string='是否激活', default=True)
    status = fields.Selection([
        ('1', '已激活'),
        ('2', '已禁用'),
        ('4', '未激活'),
        ('5', '已退出'),
    ], string='状态', default='1')

    # 工号（从 extattr 提取）
    job_number = fields.Char(string='工号', index=True)

    # 关联 Odoo
    partner_id = fields.Many2one(
        'res.partner', string='关联联系人',
        index=True, ondelete='set null',
    )
    user_id = fields.Many2one(
        'res.users', string='关联用户',
        index=True, ondelete='set null',
    )

    # 关联 hr.employee（同步后绑定）
    employee_id = fields.Many2one(
        'hr.employee', string='关联员工',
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
            if rec.mobile and not rec.mobile.startswith('+') and not rec.mobile.replace(' ', '').replace('-', '').isdigit():
                _logger.warning('手机号格式可能不正确: %s', rec.mobile)

    def _sync_from_wechat(self, company_id=None, department_id=None, user_data_list=None):
        """
        从企业微信同步成员列表
        优先使用外部传入的 user_data_list（避免重复调用 API）
        :param company_id: 公司 ID
        :param department_id: 指定部门 ID（不传则遍历所有部门）
        :param user_data_list: 外部已获取的成员数据列表
        """
        if not company_id:
            company_id = self.env.company.id

        if user_data_list is None:
            setting = self.env['wechat.setting'].sudo().get_company_setting(company_id)
            if not setting:
                return False, '未配置企业微信'
            try:
                client = setting.get_client(use_contact_secret=True)
                user_data_list = []
                dept_model = self.env['wechat.work.department']

                # 获取所有部门
                if department_id:
                    dept_ids = [department_id]
                else:
                    dept_ids = [d.department_id for d in dept_model.search([
                        ('company_id', '=', company_id)
                    ])] or [1]

                for did in dept_ids:
                    try:
                        users = client.member.list(did, fetch_child=True)
                        user_data_list.extend(users)
                    except Exception as e:
                        _logger.warning('拉取部门 %d 成员失败: %s', did, e)
                        continue

            except Exception as e:
                _logger.error('获取企业微信成员数据失败: %s', e)
                return False, str(e)

        if not user_data_list:
            return True, '无成员数据'

        # 预加载已有成员
        existing = {u.userid: u for u in self.search([('company_id', '=', company_id)])}
        # 预加载部门映射
        dept_model = self.env['wechat.work.department']
        dept_mapping = {
            d.department_id: d.id
            for d in dept_model.search([('company_id', '=', company_id)])
        }

        gender_map = {'1': 'male', '2': 'female'}
        new_vals, update_vals = [], []
        new_count, update_count = 0, 0

        for data in user_data_list:
            wid = data['userid']
            dept_ids_4m2m = [
                dept_mapping[did]
                for did in data.get('department', [])
                if did in dept_mapping
            ]

            # 提取 extattr 里的工号
            job_number = next((
                attr.get('value')
                for attr in data.get('extattr', {}).get('attrs', [])
                if attr.get('name') == '工号'
            ), None)

            vals = {
                'userid': wid,
                'name': data.get('name', ''),
                'position': data.get('position', ''),
                'mobile': data.get('mobile', ''),
                'email': data.get('email', ''),
                'gender': gender_map.get(str(data.get('gender', '0')), 'other'),
                'status': str(data.get('status', 1)),
                'isactivate': data.get('status', 1) != 4,
                'is_leader': data.get('is_leader', False),
                'alias': data.get('alias', ''),
                'avatar_url': data.get('avatar', ''),
                'wechat_unionid': data.get('unionid', ''),
                'job_number': job_number,
                'department_ids': [(6, 0, dept_ids_4m2m)],
                'company_id': company_id,
                'sync_state': 'synced',
                'last_sync_time': fields.Datetime.now(),
            }

            if wid in existing:
                update_vals.append((existing[wid].id, vals))
                update_count += 1
            else:
                new_vals.append(vals)
                new_count += 1

        # 批量更新
        if update_vals:
            for uid, vals in update_vals:
                self.browse(uid).write(vals)

        # 批量创建
        if new_vals:
            self.create(new_vals)

        _logger.info('企业微信成员同步完成: 更新%d，新增%d', update_count, new_count)
        return True, f'更新 {update_count} 条，新增 {new_count} 条'

    def action_sync_single(self):
        """手动同步单个成员"""
        self.ensure_one()
        ok, msg = self._sync_from_wechat(company_id=self.company_id.id)
        if ok:
            self.write({'sync_state': 'synced', 'last_sync_time': fields.Datetime.now()})
        else:
            self.write({'sync_state': 'failed', 'last_error': msg})
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': '同步结果',
                'message': msg,
                'type': 'success' if ok else 'warning',
            }
        }

    @api.model
    def create_wechat_users(self, company_id, default_password='Qwer1234!'):
        """
        为同步的成员创建 Odoo 用户（参考 cd-feng/OdooWechat）
        规则：
        1. 只为 user_id 为空的成员创建用户
        2. 使用 wechat_id (userid) 作为 login
        3. 绑定 employee_id
        """
        res_user = self.env['res.users'].sudo()
        hr_employee = self.env['hr.employee'].sudo()

        # 查找需要创建用户的成员
        members = self.search([
            ('company_id', '=', company_id),
            ('user_id', '=', False),
            ('userid', '!=', False),
        ])

        if not members:
            _logger.info('没有需要创建用户的成员')
            return 0

        # 预加载已有 login，防止冲突
        existing_logins = {u.login for u in res_user.search([])}
        created = 0

        user_group = self.env.ref('base.group_user').id

        for member in members:
            if member.userid in existing_logins:
                _logger.warning('login %s 已存在，跳过', member.userid)
                continue

            try:
                user = res_user.create({
                    'name': member.name,
                    'login': member.userid,
                    'password': default_password,
                    'company_id': member.company_id.id,
                    'groups_id': [(6, 0, [user_group])],
                })
                member.write({'user_id': user.id})
                existing_logins.add(member.userid)
                created += 1

                # 尝试关联 hr.employee
                emp = hr_employee.search([
                    ('company_id', '=', member.company_id.id),
                    ('wechat_id', '=', member.userid),
                ], limit=1)
                if emp:
                    emp.write({
                        'user_id': user.id,
                        'work_email': member.email or emp.work_email,
                        'work_phone': member.mobile or emp.work_phone,
                    })
                    member.write({'employee_id': emp.id})

            except Exception as e:
                _logger.error('为成员 %s 创建用户失败: %s', member.name, e)

        _logger.info('成功创建 %d 个 Odoo 用户', created)
        return created

    @api.model
    def get_emp_by_wechat_id(self, userid, company_id=None):
        """根据企业微信 userid 查找成员"""
        domain = [('userid', '=', userid)]
        if company_id:
            domain.append(('company_id', '=', company_id))
        return self.with_user(SUPERUSER_ID).search(domain, limit=1)

    def _download_avatar(self):
        """下载头像到本地"""
        for rec in self.filtered(lambda r: r.avatar_url and not r.avatar_binary):
            try:
                import requests
                resp = requests.get(rec.avatar_url, timeout=5)
                if resp.status_code == 200:
                    rec.avatar_binary = resp.content
            except Exception:
                pass