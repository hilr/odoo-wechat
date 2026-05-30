# -*- coding: utf-8 -*-

from odoo import api, fields, models


class MpUser(models.Model):
    """Model extending wechat_base wechat_user for public account users.

    Stores public account specific user data like group, scene, etc.
    """
    _name = 'wechat.mp.user'
    _description = '公众号用户'
    _inherit = 'wechat.user.mixin'
    _table = 'wechat_mp_user'

    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )

    # Additional MP-specific fields
    group_id = fields.Char(
        string='用户组ID',
        size=64,
        index=True,
        help='公众号用户分组ID'
    )
    group_name = fields.Char(
        string='用户组名称',
        size=128,
        help='公众号用户分组名称'
    )
    subscribe_scene = fields.Char(
        string='关注场景',
        size=128,
        help='关注场景值'
    )
    qr_scene = fields.Char(
        string='场景二维码参数',
        size=64,
        help='场景二维码参数（数字）'
    )
    qr_scene_str = fields.Char(
        string='场景二维码字符串',
        size=64,
        help='场景二维码参数（字符串）'
    )
    remark = fields.Char(
        string='员工备注',
        size=128,
        help='员工对用户的备注'
    )

    # Tag management
    tag_ids = fields.Many2many(
        'wechat.mp.user.tag',
        'wechat_mp_user_tag_rel',
        'user_id', 'tag_id',
        string='用户标签',
    )

    # Statistics
    message_count = fields.Integer(
        string='消息数',
        readonly=True,
        default=0,
        help='用户发送的消息总数'
    )
    last_message_time = fields.Datetime(
        string='最后消息时间',
        readonly=True,
    )

    _sql_constraints = [
        ('openid_company_uniq', 'unique(wechat_openid, company_id)',
         '同一公司内OpenID不能重复'),
    ]

    @api.model
    def create_from_subscribe(self, company_id, event_data):
        """Create or update user from subscribe event.

        :param company_id: int company ID
        :param event_data: dict event data from WeChat
        :return: user record
        """
        openid = event_data.get('FromUserName', '')
        if not openid:
            return None

        # Search existing user
        user = self.search([
            ('wechat_openid', '=', openid),
            ('company_id', '=', company_id),
        ], limit=1)

        vals = {
            'company_id': company_id,
            'wechat_openid': openid,
            'wechat_subscribe': 'subscribed',
            'wechat_subscribe_time': fields.Datetime.now(),
        }

        # Handle event key for scene
        event_key = event_data.get('EventKey', '')
        if event_key:
            # Remove prefix 'qrscene_' if present
            if event_key.startswith('qrscene_'):
                event_key = event_key[8:]
            if event_key.isdigit():
                vals['qr_scene'] = event_key
            else:
                vals['qr_scene_str'] = event_key

        # Handle scene
        scene = event_data.get('Event', '')
        if scene:
            vals['subscribe_scene'] = event_data.get('Event', '')

        if user:
            user.write(vals)
        else:
            # Get basic user info from WeChat API
            user_info = self._fetch_user_info(company_id, openid)
            if user_info:
                vals.update({
                    'wechat_nickname': user_info.get('nickname', ''),
                    'wechat_headimg': user_info.get('headimgurl', ''),
                    'wechat_language': user_info.get('language', 'zh_CN'),
                    'group_id': user_info.get('groupid', ''),
                    'wechat_remark': user_info.get('remark', ''),
                })
            user = self.create(vals)

        return user

    def update_from_unsubscribe(self):
        """Update user status on unsubscribe."""
        self.write({
            'wechat_subscribe': 'unsubscribed',
        })

    def _fetch_user_info(self, company_id, openid):
        """Fetch user info from WeChat API.

        :param company_id: int company ID
        :param openid: str user openid
        :return: dict user info or None
        """
        try:
            company = self.env['res.company'].browse(company_id)
            access_token = company.sudo().wechat_access_token

            if not access_token:
                return None

            import requests
            url = f'https://api.weixin.qq.com/cgi-bin/user/info?access_token={access_token}&openid={openid}&lang=zh_CN'
            response = requests.get(url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if data.get('errcode') is None or data.get('errcode') == 0:
                    return data

        except Exception:
            pass

        return None

    def action_sync_user_info(self):
        """Sync user info from WeChat API."""
        self.ensure_one()
        user_info = self._fetch_user_info(self.company_id.id, self.wechat_openid)
        if user_info:
            self.sync_wechat_user_info(user_info)
            return True
        return False


class MpUserTag(models.Model):
    """Model for public account user tags."""
    _name = 'wechat.mp.user.tag'
    _description = '公众号用户标签'

    name = fields.Char(
        string='标签名称',
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    tag_id = fields.Char(
        string='微信标签ID',
        size=64,
        help='微信平台返回的标签ID'
    )
    user_count = fields.Integer(
        string='用户数',
        compute='_compute_user_count',
        readonly=True,
    )
    active = fields.Boolean(
        string='启用',
        default=True,
    )

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         '同一公司内标签名称不能重复'),
    ]

    def _compute_user_count(self):
        """Compute number of users with this tag."""
        for record in self:
            count = self.env['wechat.mp.user'].search_count([
                ('tag_ids', 'in', record.id),
            ])
            record.user_count = count

    def sync_to_wechat(self):
        """Sync tag to WeChat API."""
        self.ensure_one()
        # Implementation would call WeChat API
        pass


class MpUserGroup(models.Model):
    """Model for public account user groups."""
    _name = 'wechat.mp.user.group'
    _description = '公众号用户组'

    name = fields.Char(
        string='组名称',
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    group_id = fields.Char(
        string='微信组ID',
        size=64,
        help='微信平台返回的组ID'
    )
    user_count = fields.Integer(
        string='用户数',
        readonly=True,
        default=0,
    )
    active = fields.Boolean(
        string='启用',
        default=True,
    )

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         '同一公司内组名称不能重复'),
    ]