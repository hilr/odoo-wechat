# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class WorkTag(models.Model):
    """企业微信标签（成员标签）"""
    _name = 'wechat.work.tag'
    _description = '企业微信标签'
    _order = 'tagname'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    tagid = fields.Integer(
        string='标签ID', required=True, index=True,
        help='企业微信中的标签 ID'
    )
    tagname = fields.Char(string='标签名', required=True)
    tag_type = fields.Selection([
        ('department_tag', '部门标签'),
        ('custom_tag', '自定义标签'),
    ], string='标签类型', default='custom_tag')
    user_count = fields.Integer(
        string='成员数', compute='_compute_user_count', store=True,
    )
    active = fields.Boolean(string='有效', default=True)

    _sql_constraints = [
        ('tag_company_uniq', 'unique(tagid, company_id)',
         '标签ID在同公司内必须唯一'),
    ]

    @api.depends('work_user_ids')
    def _compute_user_count(self):
        for rec in self:
            rec.user_count = len(rec.work_user_ids)

    work_user_ids = fields.Many2many(
        'wechat.work.user', 'wechat_work_tag_user_rel',
        'tag_id', 'user_id',
        string='标签成员',
    )

    def _sync_from_wechat(self, company_id=None):
        """从企业微信同步标签列表"""
        if not company_id:
            company_id = self.env.company.id

        try:
            from wechatpy.work import WeChatClient
            corp_id = self.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            contact_secret = self.env['ir.config_parameter'].sudo().get_param('wechat_work.contact_secret')

            if not corp_id or not contact_secret:
                return False, '未配置 CorpID 或 Secret'

            client = WeChatClient(corp_id, contact_secret)
            tag_list = client.tag.list()

            count = 0
            for tag_data in tag_list:
                tag = self.search([
                    ('tagid', '=', tag_data['tagid']),
                    ('company_id', '=', company_id),
                ])
                vals = {
                    'tagid': tag_data['tagid'],
                    'tagname': tag_data['tagname'],
                    'company_id': company_id,
                }

                if tag:
                    tag.write(vals)
                else:
                    tag = self.create(vals)
                count += 1

            _logger.info('企业微信标签同步完成，共 %d 个标签', count)
            return True, f'同步完成，共 {count} 个标签'

        except Exception as e:
            _logger.error('企业微信标签同步失败: %s', e)
            return False, str(e)