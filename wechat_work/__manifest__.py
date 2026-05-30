# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'WeChat Work 企业微信',
    'version': '18.0.1.0.0',
    'depends': ['wechat_base'],
    'category': 'Communication',
    'summary': '企业微信集成：通讯录同步、消息推送、外部联系人管理',
    'author': 'Odoo WeChat Team',
    'website': 'https://github.com/odoo-wechat/odoo-wechat',
    'license': 'LGPL-3',
    'auto_install': False,
    'data': [
        'security/wechat_work_security.xml',
        'data/sync_crons.xml',
        'views/res_config_settings_form.xml',
        'views/work_department_form.xml',
        'views/work_department_list.xml',
        'views/work_user_form.xml',
        'views/work_user_list.xml',
        'views/work_tag_form.xml',
        'views/work_tag_list.xml',
        'views/work_external_contact_form.xml',
        'views/work_external_contact_list.xml',
        'views/work_message_form.xml',
        'views/work_message_list.xml',
        'views/work_mass_message_form.xml',
        'views/work_mass_message_list.xml',
    ],
    'installable': True,
    'application': False,
}