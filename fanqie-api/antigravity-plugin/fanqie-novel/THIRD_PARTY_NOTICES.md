# 第三方参考与许可说明

本工具包含/依赖以下来源：

1. `pua_tables.json` 的两套 PUA 字符映射表由 [hesan1232/fanqie.koplugin](https://github.com/hesan1232/fanqie.koplugin)
   项目中的 `fanqie/webpua.lua`、`fanqie/rankpua.lua` 转换而来；该项目采用 **GNU GPL v3**。
   转换后的映射表仅用于解码接口返回的混淆文本，未包含该项目的其他源代码。
2. `official_api.py` 原样复用本机已有 `tomato-novel-download` 技能中的官方阅读链接口与签名实现。
3. 参数与协议交叉参考：

   - [hesan1232/fanqie.koplugin](https://github.com/hesan1232/fanqie.koplugin)
   - [zack-sys/FQWeb](https://github.com/zack-sys/FQWeb)
   - [wengchengjian/fanqie-rank-mcp](https://github.com/wengchengjian/fanqie-rank-mcp)

若公开分发本目录，请随附 GPLv3 许可文本并遵守相应义务；仅本地个人使用时也建议保留本说明。
