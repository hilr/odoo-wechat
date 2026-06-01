# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, exceptions, _


class WechatSetting(models.Model):
    """企业微信配置模型（替代 ir.config_parameter）"""
    _name = 'wechat.setting'
    _description = '企业微信配置'

    active = fields.Boolean('Active', default=True)
    company_id = fields.Many2one(
        'res.company', string='公司', required=True,
        default=lambda self: self.env.company, index=True,
    )
    name = fields.Char(string='配置名称', required=True)

    # 基础凭证
    wechat_corp_id = fields.Char(string='CorpID', required=True)
    wechat_agent_id = fields.Char(string='AgentID', required=True)
    wechat_secret = fields.Char(string='Secret', required=True)

    # 通讯录专用 Secret（可与上面的应用 Secret 不同）
    wechat_contact_secret = fields.Char(string='通讯录Secret')

    # 回调配置
    wechat_token = fields.Char(string='回调Token', size=32)
    wechat_aes_key = fields.Char(string='EncodingAESKey', size=43)
    wechat_callback_enabled = fields.Boolean(string='启用事件回调', default=True)

    # 同步选项
    wechat_sync_enabled = fields.Boolean(string='启用通讯录同步', default=False)
    wechat_auto_sync = fields.Boolean(string='自动同步', default=False)
    wechat_sync_interval = fields.Integer(
        string='同步间隔(分钟)', default=60,
        help='定时同步任务的执行间隔'
    )

    # 用户创建选项
    wechat_create_users = fields.Boolean(
        string='同步时创建Odoo用户',
        default=False,
        help='同步员工时，自动为没有关联用户的员工创建 Odoo 登录账号'
    )
    wechat_default_password = fields.Char(
        string='默认密码',
        default='Qwer1234!',
        help='自动创建用户时使用的默认密码'
    )

    # JS SDK 文件（企业微信自建应用需验证域名时使用）
    wechat_js_sdk_file_name = fields.Char(string='JS SDK文件名')
    wechat_js_sdk_file = fields.Binary(string='JS SDK校验文件', attachment=True)

    description = fields.Text(string='备注说明')

    _sql_constraints = [
        ('company_unique', 'unique(company_id)',
         '每家公司只能有一条企业微信配置'),
    ]

    def get_client(self, use_contact_secret=False):
        """
        获取 WeChatClient 实例
        :param use_contact_secret: 是否使用通讯录专用 Secret
        """
        self.ensure_one()
        if use_contact_secret and self.wechat_contact_secret:
            secret = self.wechat_contact_secret
        else:
            secret = self.wechat_secret

        if not self.wechat_corp_id or not secret:
            raise exceptions.ValidationError(
                _('请先配置企业微信的 CorpID 和 Secret')
            )

        from wechatpy.work import WeChatClient
        return WeChatClient(self.wechat_corp_id, secret)

    @api.model
    def get_company_setting(self, company_id):
        """根据 company_id 获取配置记录"""
        return self.search([('company_id', '=', company_id)], limit=1)

    @api.model
    def get_corp_and_secret(self, company_id):
        """返回 (corp_id, secret) 元组"""
        setting = self.get_company_setting(company_id)
        if not setting:
            raise exceptions.ValidationError(
                _('公司 %s 未配置企业微信', company_id)
            )
        return setting.wechat_corp_id, setting.wechat_secret

    def get_callback_url(self):
        """生成回调 URL"""
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        return f"{base_url}/wechat/work/callback/{self.company_id.id}"

    def _sync_departments(self):
        """同步部门数据"""
        self.ensure_one()
        client = self.get_client(use_contact_secret=True)
        dept_model = self.env['wechat.work.department']

        try:
            dept_data = client.department.list()
            dept_model._sync_from_wechat(
                company_id=self.company_id.id,
                dept_data=dept_data,
            )
            return True, f"同步 {len(dept_data)} 个部门"
        except Exception as e:
            return False, str(e)

    def _sync_users(self):
        """同步成员数据"""
        self.ensure_one()
        client = self.get_client(use_contact_secret=True)
        user_model = self.env['wechat.work.user']

        try:
            all_users = []
            dept_ids = [d.department_id for d in self.env['wechat.work.department'].search([
                ('company_id', '=', self.company_id.id)
            ])]

            for dept_id in (dept_ids or [1]):
                try:
                    users = client.member.list(dept_id, fetch_child=True)
                    all_users.extend(users)
                except Exception:
                    continue

            user_model._sync_from_wechat(
                company_id=self.company_id.id,
                user_data_list=all_users,
            )
            return True, f"同步 {len(all_users)} 个成员"
        except Exception as e:
            return False, str(e)

    def _sync_and_create_users(self):
        """同步并创建 Odoo 用户"""
        self.ensure_one()

        # 同步成员
        ok, msg = self._sync_users()
        if not ok:
            return ok, msg

        # 创建用户
        if self.wechat_create_users:
            emp_model = self.env['hr.employee'].sudo()
            try:
                emp_model.create_wechat_users(
                    company_id=self.company_id.id,
                    default_password=self.wechat_default_password,
                )
            except Exception as e:
                return False, f"同步成功但创建用户失败：{e}"

        return True, msg