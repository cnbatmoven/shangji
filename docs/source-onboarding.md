# 数据源接入规范

新增数据源前，先完成登记和合规确认。

## 登记表

| 字段 | 内容 |
| --- | --- |
| 来源名称 | 例如：中国政府采购网 |
| 来源类型 | official / government / enterprise / agency / third_party |
| 接入模式 | public_web / email_subscription / file_import / authorized_account |
| 来源网址 | 入口 URL |
| 覆盖范围 | 全国 / 省市 / 行业 / 客户 |
| 公告类型 | 招标、采购、变更、中标、废标 |
| 接入方式 | API / 静态网页 / 动态网页 / 邮件 / 文件 / 授权后台 |
| 是否需要登录 | 是/否 |
| 授权依据 | 公开页面 / 采购合同 / 客户授权 / 内部账号授权 |
| 频率建议 | 1 小时 / 4 小时 / 每日 |
| 负责人 | 数据源维护人 |

## 接入模式

| 模式 | 适用场景 | 准入边界 |
| --- | --- | --- |
| public_web | 官网采购栏目、公共资源平台、游客可见公告页、公开搜索接口 | 不登录、不绕验证码、不抓会员或付费内容，保留原文链接 |
| email_subscription | 供应商门户邮件通知、企业采购邮件订阅、内部转发公告 | 只解析授权邮箱收到的内容和附件，保留邮件来源 |
| file_import | 后台导出的 CSV/Excel/PDF、运营整理文件、第三方数据包 | 文件来源需要可追溯，商业数据需有采购或授权依据 |
| authorized_account | 客户或供应商明确授权的账号后台、开放平台授权 API | 只采集账号可见范围，不绕过验证码、权限或访问控制 |

## 模式配置

模式差异化配置统一写入 `access_config`：

| 模式 | 配置字段 |
| --- | --- |
| public_web | `list_url`、`public_api_url`、`detail_url_pattern`、`list_selector`、`detail_selector`、`pagination_rule` |
| email_subscription | `mailbox`、`folder`、`sender_filter`、`subject_keywords`、`attachment_policy`、`link_extraction_rule` |
| file_import | `file_formats`、`template_name`、`upload_channel`、`import_owner`、`filename_rule` |
| authorized_account | `portal_login_url`、`account_owner`、`auth_scope`、`credential_storage`、`mfa_owner`、`session_refresh` |

## Connector 要求

1. 每个 connector 只负责一个来源或一组结构相同的来源。
2. 返回 `RawTender` 标准对象，不直接写数据库。
3. 请求必须设置超时、User-Agent 和合理频率。
4. 不绕过验证码、付费墙、登录限制或访问控制。
5. 解析失败时保留原始 URL 和错误信息，方便后续排查。
