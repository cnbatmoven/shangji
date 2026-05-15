# 系统架构

## 模块边界

```mermaid
flowchart LR
  A[数据源] --> B[Collector]
  B --> C[原始公告]
  C --> D[清洗与标准化]
  D --> E[去重与项目合并]
  E --> F[(PostgreSQL)]
  E --> G[(OpenSearch)]
  E --> H[(MinIO)]
  F --> I[FastAPI]
  G --> I
  I --> J[React 管理台]
  I --> K[企微/钉钉/飞书/邮件]
```

## 数据流

1. Collector 按数据源配置拉取列表页和详情页。
2. 原始 HTML、PDF、Word、Excel 或图片进入原始层，保留来源、抓取时间和内容哈希。
3. 清洗管道提取统一字段，例如项目名称、采购人、地区、金额、截止时间。
4. 去重服务按来源链接、标题、采购人、发布时间、内容哈希生成项目指纹。
5. 结构化数据写入 PostgreSQL，全文内容同步到 OpenSearch，附件保存到 MinIO。
6. 后端 API 提供检索、筛选、订阅、项目分派和看板能力。

## 当前增强链路

- Redis Job：前端同步按钮先创建 `collector` 任务，任务状态写入 Redis，再由后端后台任务或 `scripts/job-worker.py` 执行。
- OpenSearch：公告入库后写入 `tenders_v1`，商机库查询优先走 `/api/v1/search/tenders`，搜索不可用时回退 PostgreSQL。
- 微信公众号：左侧“微信公众号”页面维护 `config/wechat-mp-sources.json`，同步时创建 `wechat_mp` 任务。
- MinIO 附件归档：附件入库为 `pending`，授权允许的附件可通过 `/api/v1/attachments/archive` 或 `attachment_archive` Job 保存到 MinIO。

## 设计原则

- 原始内容永远保留，结构化结果可以重算。
- 所有公告保留原始链接，内部展示提示以原公告为准。
- 采集器按来源隔离，单个来源失败不影响整体任务。
- 去重只合并项目视图，不删除来源记录。
- 企业 SRM、第三方商业平台、登录后台必须确认授权后接入。
