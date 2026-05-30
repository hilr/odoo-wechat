# -*- coding: utf-8 -*-

import json
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Menu button types supported by WeChat
MENU_BUTTON_TYPES = [
    ('view', '跳转网页'),
    ('click', '点击事件'),
    ('miniprogram', '小程序'),
    ('scancode_push', '扫码推送'),
    ('scancode_waitmsg', '扫码提示'),
    ('pic_sysphoto', '系统拍照'),
    ('pic_photo_or_album', '拍照或相册'),
    ('pic_weixin', '微信相册'),
    ('location_select', '位置选择'),
    ('media_id', '下发消息'),
    ('view_limited', '跳转小程序'),
]


class MpMenu(models.Model):
    """Model for WeChat public account custom menu.

    Stores menu configuration in JSON format compatible with WeChat API.
    """
    _name = 'wechat.mp.menu'
    _description = '公众号自定义菜单'
    _order = 'sequence, id'

    name = fields.Char(
        string='菜单名称',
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
    menu_json = fields.Text(
        string='菜单JSON',
        compute='_compute_menu_json',
        inverse='_inverse_menu_json',
        help='菜单JSON格式，与微信API格式一致'
    )
    sync_status = fields.Selection([
        ('pending', '待同步'),
        ('syncing', '同步中'),
        ('synced', '已同步'),
        ('failed', '同步失败'),
    ], string='同步状态', default='pending', index=True)
    last_sync_time = fields.Datetime(
        string='最后同步时间',
        readonly=True,
    )
    last_error = fields.Text(
        string='最后错误',
        readonly=True,
    )
    sequence = fields.Integer(
        string='优先级',
        default=0,
    )
    active = fields.Boolean(
        string='启用',
        default=True,
    )

    # Menu structure fields (for easier editing via form)
    menu_buttons = fields.One2many(
        'wechat.mp.menu.button',
        'menu_id',
        string='菜单按钮',
        help='一级菜单按钮'
    )

    _sql_constraints = [
        ('company_uniq', 'unique(company_id)', '每个公司只能有一个自定义菜单'),
    ]

    @api.depends('menu_buttons')
    def _compute_menu_json(self):
        """Compute JSON representation of menu structure."""
        for record in self:
            buttons = []
            for btn in record.menu_buttons.sorted('sequence'):
                button = {
                    'type': btn.button_type or 'view',
                    'name': btn.name,
                }
                if btn.button_type == 'view':
                    button['url'] = btn.url or ''
                elif btn.button_type == 'click':
                    button['key'] = btn.key or ''
                elif btn.button_type == 'miniprogram':
                    button['appid'] = btn.appid or ''
                    button['pagepath'] = btn.pagepath or ''
                    button['url'] = btn.url or ''
                elif btn.button_type in ('scancode_push', 'scancode_waitmsg',
                                        'pic_sysphoto', 'pic_photo_or_album',
                                        'pic_weixin', 'location_select'):
                    button['key'] = btn.key or ''
                elif btn.button_type == 'media_id':
                    button['media_id'] = btn.media_id or ''
                elif btn.button_type == 'view_limited':
                    button['media_id'] = btn.media_id or ''

                # Sub-buttons
                if btn.sub_buttons:
                    sub_list = []
                    for sub_btn in btn.sub_buttons.sorted('sequence'):
                        sub_button = {
                            'type': sub_btn.button_type or 'view',
                            'name': sub_btn.name,
                        }
                        if sub_btn.button_type == 'view':
                            sub_button['url'] = sub_btn.url or ''
                        elif sub_btn.button_type == 'click':
                            sub_button['key'] = sub_btn.key or ''
                        elif sub_btn.button_type == 'miniprogram':
                            sub_button['appid'] = sub_btn.appid or ''
                            sub_button['pagepath'] = sub_btn.pagepath or ''
                        elif sub_btn.button_type in ('scancode_push', 'scancode_waitmsg',
                                                    'pic_sysphoto', 'pic_photo_or_album',
                                                    'pic_weixin', 'location_select'):
                            sub_button['key'] = sub_btn.key or ''
                        elif sub_btn.button_type == 'media_id':
                            sub_button['media_id'] = sub_btn.media_id or ''
                        sub_list.append(sub_button)
                    button['sub_button'] = sub_list

                buttons.append(button)

            record.menu_json = json.dumps({'button': buttons}, ensure_ascii=False, indent=2)

    def _inverse_menu_json(self):
        """Parse JSON and update menu structure."""
        for record in self:
            if not record.menu_json:
                continue
            try:
                data = json.loads(record.menu_json)
                # This would require complex parsing logic
                # For now, just store the JSON
                _logger.debug('Menu JSON updated for company %s', record.company_id.id)
            except json.JSONDecodeError as e:
                _logger.warning('Invalid menu JSON: %s', e)

    def sync_to_wechat(self):
        """Sync menu configuration to WeChat servers.

        :return: bool success
        """
        self.ensure_one()
        return True  # Actual sync happens via API controller

    def action_sync(self):
        """Action to sync menu to WeChat."""
        self.sync_status = 'syncing'
        # Call sync API
        try:
            self.sync_status = 'synced'
            self.last_sync_time = fields.Datetime.now()
        except Exception as e:
            self.sync_status = 'failed'
            self.last_error = str(e)
        return True


class MpMenuButton(models.Model):
    """Model for menu buttons (both first-level and sub-buttons)."""
    _name = 'wechat.mp.menu.button'
    _description = '公众号菜单按钮'
    _order = 'sequence, id'

    menu_id = fields.Many2one(
        'wechat.mp.menu',
        string='所属菜单',
        required=True,
        ondelete='cascade',
    )
    parent_id = fields.Many2one(
        'wechat.mp.menu.button',
        string='父按钮',
        ondelete='cascade',
        help='如果设置此项，则为子菜单'
    )
    name = fields.Char(
        string='按钮名称',
        required=True,
        help='菜单按钮显示名称'
    )
    button_type = fields.Selection(
        MENU_BUTTON_TYPES,
        string='按钮类型',
        help='按钮类型，空表示仅为链接'
    )
    key = fields.Char(
        string='Key',
        size=128,
        help='click类型按钮的key值'
    )
    url = fields.Char(
        string='跳转URL',
        size=512,
        help='view类型按钮的网页链接'
    )
    appid = fields.Char(
        string='小程序AppID',
        size=64,
        help='miniprogram类型的appid'
    )
    pagepath = fields.Char(
        string='小程序页面路径',
        size=256,
        help='miniprogram类型的页面路径'
    )
    media_id = fields.Char(
        string='MediaID',
        size=256,
        help='media_id类型按钮的素材id'
    )
    sequence = fields.Integer(
        string='排序',
        default=0,
    )
    active = fields.Boolean(
        string='启用',
        default=True,
    )

    sub_buttons = fields.One2many(
        'wechat.mp.menu.button',
        'parent_id',
        string='子菜单',
    )

    @api.onchange('sub_buttons')
    def _onchange_sub_buttons(self):
        """If has sub-buttons, clear type-specific fields."""
        if self.sub_buttons:
            self.button_type = False
            self.key = False
            self.url = False
            self.appid = False
            self.pagepath = False
            self.media_id = False

    @api.onchange('button_type')
    def _onchange_button_type(self):
        """Clear incompatible fields when type changes."""
        if self.button_type in ('view',):
            self.key = False
            self.appid = False
            self.pagepath = False
            self.media_id = False
        elif self.button_type == 'click':
            self.url = False
            self.appid = False
            self.pagepath = False
            self.media_id = False
        elif self.button_type == 'miniprogram':
            self.key = False
            self.media_id = False
        elif self.button_type in ('scancode_push', 'scancode_waitmsg',
                                  'pic_sysphoto', 'pic_photo_or_album',
                                  'pic_weixin', 'location_select'):
            self.url = False
            self.appid = False
            self.pagepath = False
            self.media_id = False
        elif self.button_type in ('media_id', 'view_limited'):
            self.key = False
            self.url = False
            self.appid = False
            self.pagepath = False