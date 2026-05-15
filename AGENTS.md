# 项目 Agent 开发约束

本项目的验证策略以 `docs/testing-system.md` 为准。任何增量功能模块开发、修复或重构，都必须同时评估测试影响。

## 默认验证入口

优先运行：

```powershell
.\scripts\test-all.ps1
```

该脚本会执行后端 pytest、前端 Vitest、前端 TypeScript/Vite 构建。

## 增量测试要求

- 新增 API：补 API 合约测试。
- 新增 connector：补离线 fixture 回放测试，不让默认测试依赖真实网站。
- 修改清洗、去重、分类、URL 判断：补纯逻辑单测和回归测试。
- 修改授权、任务调度、归档、收藏：补状态机或幂等性测试。
- 修改前端 API client：补 Vitest 请求构造、错误处理和 204 响应测试。
- 修改核心页面：至少评估是否需要组件测试；跨页面闭环评估 Playwright E2E。
- 修复线上 bug：先沉淀最小复现，再修复，并记录到 `docs/bug-ledger.md`。
- 同类 bug 第二次出现：更新或建议更新项目测试规则；如果具有跨项目通用性，建议更新全局 `project-validation-system` skill。

最终回复必须说明已运行的测试命令、覆盖到的风险、仍需 integration/E2E/live_source 验证的风险。
