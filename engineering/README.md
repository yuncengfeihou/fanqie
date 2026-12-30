# 跨项目维护包 · apk-to-product 2.0

开发流程的权威源在 [apk-to-product/SKILL.md](apk-to-product/SKILL.md)。包内只含流程、案例、模板和一个离线记录检查器，不含 APK、业务代码、用户配置或账户数据。番茄产品自己的运行指南仍是 fanqie-api/skills 下的独立文件。

## 在本项目使用

工作区 AGENTS.md 直接指向本目录。旧 .agents 发现目录只读，自动加载的旧版不能视为已更新。工作区维护版和产品级 fanqie-novel 使用指南的权限与版本分别管理。

1. 选任务类型，读 [执行工作流](apk-to-product/references/workflow.md) 和 [具体用例](apk-to-product/references/acceptance-examples.md)。
2. 新项目复制 [SPEC](apk-to-product/templates/SPEC.md) 和 [RESULT](apk-to-product/templates/RESULT.md) 后填写。已有合同的项目沿用原 ID 与强制项，不重开立项。
3. 从本目录执行以下命令。模板保留两个未执行的例子，预期退出 2。

```powershell
python -B -X utf8 apk-to-product/scripts/check_acceptance.py apk-to-product/templates/SPEC.md apk-to-product/templates/RESULT.md
```

## 迁移到另一工作区

取 [apk-to-product-2.0.zip](apk-to-product-2.0.zip)。压缩包顶层已含 apk-to-product 文件夹。在目标工作区有明确写权限时，可把这一层放到 .agents/skills/ 下。已有同名包时先备份并对比本地变更，不重复套目录，不覆盖其他项目配置。检查目标路径为 .agents/skills/apk-to-product/SKILL.md，参考资料、模板及 scripts 应与入口同级。新会话检查发现结果，再跑模板的未执行示例。

验收前检查当前目标的包身份、用户约定和数据边界。任何案例中的通道或数值只说明当时的现象。无需复制番茄产品目录或历史证据。
