# 招投标信息整合平台

Docker 部署在受限网络下可使用镜像源或本地缓存构建，详见 [Docker Deployment Fallbacks](docs/docker-deployment.md)。

企业内部使用的招投标公告整合平台骨架，目标是每天自动汇聚多来源公告，完成清洗、去重、检索、订阅和商机分发。

## 技术栈

- 后端：Python FastAPI + SQLAlchemy + Alembic
- 数据库：PostgreSQL
- 搜索：OpenSearch
- 缓存/队列：Redis
- 文件存储：MinIO
- 采集：Python connector 框架，后续可扩展 Scrapy / Playwright
- 前端：React + Vite + TypeScript + Ant Design

## 目录结构

```text
backend/      FastAPI 服务、数据模型、API、迁移
collector/    数据采集器、连接器、清洗管道
frontend/     内部 Web 管理台
docs/         架构、字段、数据源接入说明
scripts/      本地开发脚本
```

## 核心产品文档

- [数据源清单](docs/data-source-list.md)
- [字段标准](docs/field-standard.md)
- [MVP 产品原型](docs/mvp-prototype.md)
- [三类数据源 MVP 方案](docs/three-source-mvp.md)
- [广告营销业务可行性分析](docs/marketing-tender-feasibility.md)
- [商业公开平台接入评估](docs/commercial-platform-assessment.md)
- [投标信息微信公众号接入设计](docs/wechat-official-account-integration.md)

## 本地启动

1. 复制环境变量：

```powershell
Copy-Item .env.example .env
```

2. 启动基础设施：

```powershell
docker compose up -d postgres redis opensearch minio
```

3. 启动后端：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

API 文档地址：<http://127.0.0.1:8010/docs>

4. 启动前端：

```powershell
cd frontend
npm install
npm run dev
```

前端地址：<http://127.0.0.1:5180>

5. 运行采集器示例：

```powershell
cd collector
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m collector.runner --source mock
```

6. 写入第一批公开公告来源：

```powershell
.\scripts\collect-public.ps1 -Pages 1 -Limit 50
```

也可以单独运行：

```powershell
.\scripts\collect-ccgp.ps1 -Pages 1 -Limit 50
.\scripts\collect-ggzy.ps1 -Limit 50
```

同步商业公共平台游客可见商机：

```powershell
.\scripts\collect-commercial-visible.ps1 -Limit 50
```

触发异步采集任务也可以走 Redis Job 接口，前端“同步公开源/同步商业可见”已使用该方式；独立 worker 可用：

```powershell
python scripts\job-worker.py
```

商业平台或合作企业后台导出的 CSV 可以导入：

```powershell
python scripts\import-tenders-csv.py `
  --file docs\templates\tender-import-template.csv `
  --source-name "乙方宝付费订阅" `
  --source-type third_party `
  --base-url https://www.yfbzb.com/ `
  --auth-required `
  --owner "业务运营"
```

投标信息微信公众号文章线索可以先通过 CSV 导入：

```powershell
python scripts\import-tenders-csv.py `
  --file docs\templates\wechat-mp-import-template.csv `
  --source-name "投标信息微信公众号" `
  --source-type media_account `
  --base-url https://mp.weixin.qq.com/ `
  --auth-required `
  --auth-basis "内部订阅授权；仅导入可见文章链接和摘要" `
  --owner "数据运营"
```

也可以配置为每日同步。先复制配置模板并填入两个指定公众号：

```powershell
Copy-Item config\wechat-mp-sources.example.json config\wechat-mp-sources.json
```

支持两种同步方式：

- `wechat_freepublish_api`：公众号运营方授权后，填写 `WECHAT_MP_1_APP_ID` / `WECHAT_MP_1_APP_SECRET` 等环境变量，按微信公众平台发布能力接口同步。
- `article_csv`：每天同步指定文章链接清单，不抓未授权历史消息。

手动运行一次：

```powershell
.\scripts\sync-wechat-mp.ps1
```

安装 Windows 每日定时任务，默认每天 08:00 同步：

```powershell
.\scripts\install-wechat-mp-daily-task.ps1 -At "08:00"
```

前端也提供独立入口：左侧菜单“微信公众号”。该页面可维护两个或多个公众号配置，保存到 `config\wechat-mp-sources.json`，并手动触发同步。

重建 OpenSearch 索引：

```powershell
python scripts\reindex-opensearch.py
```

归档待处理附件到 MinIO：

```powershell
.\scripts\archive-attachments.ps1 -Limit 20
```

当前接入栏目：

- 中央公告 / 公开招标公告：<http://www.ccgp.gov.cn/cggg/zygg/gkzb/>
- 地方公告 / 公开招标公告：<http://www.ccgp.gov.cn/cggg/dfgg/gkzb/>
- 全国公共资源交易平台 / 首页交易公告：<https://www.ggzy.gov.cn/>
- 中国招标投标公共服务平台 / 招标公告、中标候选人、中标结果：<https://bulletin.cebpubservice.com/>
- 中央政府采购网 / 批量集中采购、电子卖场、电子询价：<https://www.zycg.gov.cn/>
- 浙江省公共资源交易服务平台 / 政府采购、工程建设、国企采购公开栏目：<https://ggzy.zj.gov.cn/>
- 江苏政府采购网 / 采购公告、更正、结果、资格预审等公开栏目：<http://www.ccgp-jiangsu.gov.cn/>
- 乙方宝 / 移动端游客可见广告营销标讯：<https://m.yfbzb.com/>
- 有单 iBrief / 游客可见营销商机：<https://ibrief.cn/>
- 投标信息微信公众号 / 授权文章线索导入：<https://mp.weixin.qq.com/>

7. 写入 MVP 演示数据：

```powershell
python scripts\seed-mvp.py
```

## 下一步接入建议

优先接入 3 类来源：

1. 官方公共源：已接入中国政府采购网、全国公共资源交易平台、中国招标投标公共服务平台、中央政府采购网、浙江省公共资源交易服务平台、江苏政府采购网；下一步继续补北京、上海、广东等重点省市源。
2. 行业重点源：央企/国企电子采购平台、招标代理机构网站。
3. 企业目标源：重点客户官网、SRM 供应商门户、邮件订阅。

每个来源都应先写入 `docs/source-onboarding.md` 中的数据源登记表，再实现 connector。
