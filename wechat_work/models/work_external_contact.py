# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api


class WorkExternalContact(models.Model):
    """企业微信外部联系人（客户）"""
    _name = 'wechat.work.external.contact'
    _description = '企业微信外部联系人'
    _order = 'name'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    external_userid = fields.Char(
        string='ExternalUserID', required=True, index=True,
        help='外部联系人 UserID（以wo开头的字符串）'
    )
    name = fields.Char(string='姓名', required=True)
    type = fields.Selection([
        ('1', '微信用户'),
        ('2', '企业用户'),
    ], string='用户类型', default='1')
    gender = fields.Selection([
        ('0', '未知'), ('1', '男'), ('2', '女'),
    ], string='性别', default='0')
    avatar = fields.Char(string='头像URL', size=512)
    corp_name = fields.Char(string='企业名称')
    corp_full_name = fields.Char(string='企业全称')
    unionid = fields.Char(string='UnionID', size=64, index=True)
    position = fields.Char(string='职位')
    birthday = fields.Char(string='生日')

    # 跟进成员
    follow_user_ids = fields.Many2many(
        'wechat.work.user', 'wechat_work_contact_user_rel',
        'contact_id', 'user_id',
        string='跟进成员',
        help='添加了此联系人的企业成员'
    )

    # 关联 Odoo
    partner_id = fields.Many2one(
        'res.partner', string='关联联系人',
        index=True, ondelete='set null',
    )
    user_id = fields.Many2one(
        'res.users', string='关联用户',
        index=True, ondelete='set null',
    )

    # 标签
    tag_ids = fields.Many2many(
        'wechat.work.tag', 'wechat_work_ext_contact_tag_rel',
        'contact_id', 'tag_id',
        string='客户标签',
    )

    # 同步信息
    sync_state = fields.Selection([
        ('pending', '待同步'),
        ('syncing', '同步中'),
        ('synced', '已同步'),
        ('failed', '同步失败'),
    ], string='同步状态', default='pending', index=True)
    last_sync_time = fields.Datetime(string='最后同步时间')
    active = fields.Boolean(string='有效', default=True)

    _sql_constraints = [
        ('ext_userid_company_uniq', 'unique(external_userid, company_id)',
         'ExternalUserID在同公司内必须唯一'),
    ]

    def _sync_from_wechat(self, company_id=None, user_id=None):
        """
        从企业微信同步外部联系人
        :param user_id: 指定成员的 userid，只拉取该成员的客户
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

            contacts = []
            if user_id:
                # 拉取指定成员的客户列表
                resp = client.external_contact.list(user_id)
                contacts = resp if isinstance(resp, list) else resp.get('external_userid', [])
            else:
                # 拉取所有成员的客户（遍历所有 work_user）
                work_users = self.env['wechat.work.user'].search([
                    ('company_id', '=', company_id),
                    ('status', '=', '1'),  # 只拉已激活的
                ])
                seen = set()
                for wu in work_users:
                    try:
                        resp = client.external_contact.list(wu.userid)
                        ext_ids = resp if isinstance(resp, list) else resp.get('external_userid', [])
                        for eid in ext_ids:
                            if eid not in seen:
                                seen.add(eid)
                                contacts.append(eid)
                    except Exception:
                        pass

            total_synced = 0
            for ext_userid in contacts:
                try:
                    ext_data = client.external_contact.get(ext_userid)
                except Exception:
                    continue

                # 获取跟进成员
                followers = ext_data.get('follow_user', [])
                follower_user_ids = []
                for f in followers:
                    wu = self.env['wechat.work.user'].search([
                        ('userid', '=', f.get('userid')),
                        ('company_id', '=', company_id),
                    ], limit=1)
                    if wu:
                        follower_user_ids.append(wu.id)

                contact = self.search([
                    ('external_userid', '=', ext_userid),
                    ('company_id', '=', company_id),
                ])

                vals = {
                    'external_userid': ext_userid,
                    'name': ext_data.get('name', ''),
                    'type': str(ext_data.get('type', 1)),
                    'gender': str(ext_data.get('gender', 0)),
                    'avatar': ext_data.get('avatar', ''),
                    'corp_name': ext_data.get('corp_name', ''),
                    'unionid': ext_data.get('unionid', ''),
                    'position': ext_data.get('position', ''),
                    'company_id': company_id,
                    'sync_state': 'synced',
                    'last_sync_time': fields.Datetime.now(),
                    'follow_user_ids': [(6, 0, follower_user_ids)],
                }

                if contact:
                    contact.write(vals)
                else:
                    contact = self.create(vals)
                total_synced += 1

            _logger.info('企业微信外部联系人同步完成，共 %d 个', total_synced)
            return True, f'同步完成，共 {total_synced} 个外部联系人'

        except Exception as e:
            _logger.error('企业微信外部联系人同步失败: %s', e)
            return False, str(e)


# 需要 logging
import logging
_logger = logging.getLogger(__name__)