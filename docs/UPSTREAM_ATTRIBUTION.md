# 来源与边界

[官方仓库快照](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1) 固定为 7578e890e346fad139e34ce8900fd6b72ef7ccb1。保留根目录 LICENSE，MIT，Copyright (c) 2019 Sebastián Ramírez。使用固定提交，未声称它是发布标签。

|上游|本仓库处理|
|---|---|
|backend/app/models.py、core/security.py|保留 User、UserRegister、UserPublic、UpdatePassword 和密码哈希、JWT 签发逻辑。删去 Item 关系，增加 revision 与按用户过滤。|
|frontend/src/components/ui/button.tsx、lib/utils.ts|复用 shadcn 按钮与 cn，适配本地导入。保留 React、Vite、TanStack 技术选择，改代码路由。|
|上游 Python 3.14、uv、Bun、生成式客户端、管理员与 Item 示例|本机使用 3.12、pip、npm，重新实现业务 API、请求封装及 OpenAPI 类型生成。迁移针对新数据库，不能直接升级上游库。|
|上游 Compose、Traefik、邮件和云发布工作流|改成本地开发拓扑和测试 CI，未启用自动发布。|
|上游测试|保留在 Git 基线，当前套件只统计新增 PowerHub 测试，旧测试依赖旧端点与示例业务，未运行，不计入通过数。|

首次工作区另有忽略目录 .upstream。其他副本可执行 git ls-tree -r --name-only 7578e89 backend/tests frontend/tests 查看原始列表。新增实现、文档、截图和测试均由 Codex 辅助完成。学习者需独立复盘后再声明掌握程度。
