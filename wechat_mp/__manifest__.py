# -*- coding: utf-8 -*-
{
    'name': 'WeChat Public Account',
    'version': '18.0.1.0.0',
    'depends': ['wechat_base'],
    'category': 'Communication',
    'summary': '微信公众号/订阅号消息管理、菜单、模板消息',
    'description': """
WeChat Public Account Module
=============================
微信公众号模块，提供以下功能：

* 消息接收与自动回复
* 关键字自动回复规则
* 自定义菜单管理
* 模板消息发送
* 群发消息
* 用户管理

支持订阅号和服务号的所有基本功能。
    """,
    'author': 'WeChat Team',
    'website': 'https://github.com/yourname/odoo-wechat',
    'license': 'LGPL-3',
    'auto_install': False,
    'data': [
        'security/wechat_mp_security.xml',
        'views/mp_message_rule_views.xml',
        'views/mp_menu_views.xml',
        'views/mp_template_message_views.xml',
        'views/mp_mass_message_views.xml',
        'views/mp_user_views.xml',
        'views/mp_message_log_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}