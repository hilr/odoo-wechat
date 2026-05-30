===================================
WeChat Base - 微信基础模块
===================================

概述
----

微信集成的核心基础模块，为所有其他微信相关模块提供底层支持。
**所有其他微信模块都依赖此模块**，必须最先安装。

功能特性
--------

- **公司级凭证管理**：在「公司表单 → WeChat」中配置 AppID、AppSecret、Token、AESKey
- **Access Token 管理**：自动缓存、自动刷新，存储在 ``ir.config_parameter`` 中
- **Webhook 控制器**：统一接收微信服务器回调，支持签名验证和 AES 解密
- **消息记录**：存储所有入站和出站微信消息，支持自动清理（默认 90 天）
- **用户 Mixin**：为 ``res.partner`` 添加微信用户字段（OpenID、UnionID、关注状态等）
- **API 请求 Mixin**：提供统一的 ``get/post/json`` 方法，自动处理 Token 续期


安装
----

.. code-block:: bash

   pip install "wechatpy>=1.8" cryptography

将模块放入 Odoo addons 路径，然后从 Apps 界面安装。


配置
----

1. 进入「设置 → 公司 → 选择公司」
2. 切换到「WeChat」标签页，填写：

   - **AppID**：来自微信公众平台
   - **AppSecret**：来自微信公众平台
   - **Token**：随机字符串，用于签名验证（需与微信后台一致）
   - **EncodingAESKey**：43位随机字符，用于消息加解密（可选，推荐开启）

3. 在微信公众平台配置服务器地址：

   - URL: ``https://your-domain.com/wechat/webhook/<company_id>``
   - Token: 与上方 Token 一致
   - EncodingAESKey: 与上方一致
   - 消息加解密方式: **安全模式**


HTTP 路由
---------

+--------------------------------+----------+--------------------------------+
| 路由                           | 方法     | 说明                           |
+================================+==========+================================+
| /wechat/webhook/<company_id>    | GET/POST | 微信服务器回调入口（主要）      |
+--------------------------------+----------+--------------------------------+
| /wechat/callback/<company_id>   | GET/POST | 备用回调路由                    |
+--------------------------------+----------+--------------------------------+
| /wechat/health                 | GET      | 健康检查                       |
+--------------------------------+----------+--------------------------------+

**GET 请求**：URL 验证（首次配置时微信服务器发起）
**POST 请求**：接收消息和事件推送


数据模型
--------

``res.company`` 扩展字段
~~~~~~~~~~~~~~~~~~~~~~~~

==============  ===============================================
字段             说明
==============  ===============================================
wechat_app_id     微信公众号 AppID
wechat_app_secret 微信公众号 AppSecret
wechat_token      回调 Token
wechat_aes_key    消息加解密 AESKey
wechat_access_token    缓存的 Access Token
wechat_token_expire    Token 过期时间
wechat_token_auto_refresh  是否自动刷新 Token（默认 True）
==============  ===============================================

``wechat.message`` - 微信消息记录
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

所有入站和出站微信消息的存储模型。

==============  ===============================================
字段             说明
==============  ===============================================
company_id       公司
msgid            微信消息 ID
from_user        发送方 OpenID
to_user          接收方 OpenID
msg_type         消息类型（text/image/voice/video/shortvideo/location/link/event）
content          消息内容（文本消息的正文）
direction        方向（inbound 入站 / outbound 出站）
event_type       事件类型（subscribe/unsubscribe/CLICK/VIEW 等）
event_key        事件 Key
state            处理状态（pending/processing/done/failed）
==============  ===============================================

``wechat.user.mixin`` - 微信用户 Mixin
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

抽象 Mixin，继承到 ``res.partner`` 后添加以下字段：

==============  ===============================================
字段             说明
==============  ===============================================
wechat_openid             OpenID
wechat_unionid            UnionID（需绑定开放平台）
wechat_subscribe          关注状态（subscribed/unsubscribed/never）
wechat_subscribe_time      关注时间
wechat_subscribe_scene    关注场景
wechat_language           语言（zh_CN / zh_TW / en）
wechat_nickname           昵称（存储，不直接写 res.partner.name）
wechat_headimg            头像 URL
wechat_group_id           用户分组 ID
wechat_remark             员工备注
==============  ===============================================

**使用方式**：

.. code-block:: python

   class ResPartner(models.Model):
       _inherit = 'res.partner'
       _mixin_class = 'wechat.user.mixin'

       # 或在 XML 中通过 <field name="wechat_openid" ...> 引用

``wechat.request.mixin`` - API 请求 Mixin
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

抽象 Mixin，提供统一的微信 API 调用方法，自动处理 Token 续期。

==============  ===============================================
方法             说明
==============  ===============================================
_wechat_get(company_id, url, ...)    发起 GET 请求
_wechat_post(company_id, url, ...)  发起 POST 请求
_wechat_json(company_id, url, ...)  发起 JSON 请求
==============  ===============================================

**使用示例**：

.. code-block:: python

   class MyModel(models.Model):
       _inherit = 'wechat.request.mixin'

       def get_user_info(self, company_id, openid):
           return self._wechat_get(
               company_id,
               'https://api.weixin.qq.com/cgi-bin/user/info',
               params={'openid': openid, 'lang': 'zh_CN'}
           )

错误重试：若返回 40001（token 过期），自动刷新 token 后重试一次。


Webhook 扩展
------------

子模块可通过继承 ``WeChatCP`` 类实现自定义消息处理：

.. code-block:: python

   from odoo import http
   from wechat_base.controllers.main import WeChatBaseController

   class MyCallbackController(WeChatBaseController):

       def _on_text(self, message):
           """处理文本消息"""
           # 自定义处理逻辑
           super()._on_text(message)

       def _on_subscribe(self, message):
           """处理关注事件"""
           super()._on_subscribe(message)
           # 创建用户记录、发送欢迎消息等

子类可 override 的方法：

==============  ===============================================
方法             触发时机
==============  ===============================================
_on_text         收到文本消息
_on_image        收到图片消息
_on_voice        收到语音消息
_on_video        收到视频消息
_on_location     收到位置消息
_on_link         收到链接消息
_on_subscribe    用户关注
_on_unsubscribe  用户取消关注
_on_click        自定义菜单点击
_on_scan         扫描二维码
_on_view         点击菜单跳转链接
_on_location_event  上报位置
==============  ===============================================


配置参数（ir.config_parameter）
------------------------------

+----------------------------------+--------+--------------------------------+
| 参数 key                         | 默认值 | 说明                           |
+==================================+========+================================+
| wechat.token.cache_ttl           | 7200   | Token 缓存有效期（秒，默认2小时）|
+----------------------------------+--------+--------------------------------+
| wechat.message.keep_days         | 90     | 消息保留天数                    |
+----------------------------------+--------+--------------------------------+
| wechat.api.retry_count            | 2      | API 调用失败重试次数            |
+----------------------------------+--------+--------------------------------+


定时任务
--------

- **微信消息清理**：每天执行，删除超过 90 天的消息记录（可配置）


安全说明
--------

- AppSecret 和 AESKey 等敏感信息仅保存在数据库，不写入代码
- 回调 URL 建议使用 HTTPS（微信支付必须 HTTPS）
- 建议配置防火墙，仅允许微信服务器 IP 访问回调接口


已知限制
--------

- Token 刷新依赖有效的 AppID 和 AppSecret
- 消息加密为可选功能，但建议开启（微信推荐）
- 旧消息超过保留天数后自动删除，不可恢复


许可证
------

LGPL-3