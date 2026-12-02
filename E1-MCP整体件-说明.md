# E1 · 整体件封装 = 标准 MCP Server（写卡/读卡/检索/验证 四口）2026-11-27

> 设计文档 E1 原文：N-API/Cython→编译件+WASM 双版。**设计定案（2026-11-27）改令：
> E/F 按标准 MCP Server 输出——信卡库=标准 MCP 插件（一个 Server 谁都能插），禁私有接口。**
> 本件按定案执行，编译件/WASM 口径作废（改动标注见 CHANGES.md §二）。
> 落点 `src/xinka_mcp/server.py`。真插实测：协议客户端真跑在案（可复跑，见 §三）；
> Codex 真插为联调留档（内部档案不随仓）——随仓摘要见 `docs/releases/v1/build-report.md`。

## 一、形制（谁都能插）

- **标准 MCP Server**：stdio 传输、newline-delimited JSON-RPC 2.0、协议版 2025-06-18
  （兼容 2025-03-26 / 2024-11-05）；标准面只有
  `initialize / notifications/initialized / tools/list / tools/call / ping`——
  **禁私有接口**（未知 method 一律 -32601 拒，验收 1.8 真跑验）。
- **四口=四个 MCP 工具**（谁的 agent 都能插，Claude Code / Codex / 任意 MCP 客户端）：
  `xinka_write_card`（写卡）/ `xinka_read_card`（读卡）/ `xinka_search`（检索）/
  `xinka_validate`（验证）。
- 接入件（任意客户端通用形）：command=`python3`，args=`[<路径>/src/xinka_mcp/server.py]`，
  env=`XINKA_LIBRARY`（库根=用户本地明文库）/`XINKA_ANCHOR_BASE`（锚基）。
- **纯文本零第三方**：Python 3.9+ 标准库手写协议面（不用 mcp SDK——红线零依赖），
  stdout 只走协议，日志走 stderr。

## 二、整体件语义（防拆）

- 四口是唯一入口：B1/B2 闸门、A2/A3 存储幂等防尸变、D1 拉布四段全在 Server 内部，
  调用方只见口不见件（D2 整体件语义延伸到协议面）；
- 写卡口内含验证（同 validate 判据）——不存在"绕验证直写"的口；
- 检索口=拉布四段整体件（点查→扩散→合分→回写），对账头随行（四数）。

## 三、真插实测（⑥，真跑不是自称——证据=随仓摘要+可复跑配方）

> 口径（2026-12-03 修）：真插证据两类——**随仓摘要**（`docs/releases/v1/build-report.md`，
> 发版包内实跑数字）与**可复跑配方**（下）。out/ 目录是本地产物面（.gitignore 不随仓），
> 不作在仓证据指；要证据就复跑配方或看随仓摘要。

1. **协议客户端真插**（`tests/run_mcp_client_test.py`，独立进程 spawn Server 走真
   JSON-RPC）：四口 + F2 上行原子卡 全通。复跑配方：`python3 tests/run_mcp_client_test.py`
   （报告由该件落本地 out/ 目录，产物不随仓）；
2. **Codex 真插真调**（codex exec 挂 `[mcp_servers.xinka]`，真调）：四口各 (completed)，
   返回真 JSON（admitted card_id=xc-a38d2a8e4358 rev1、读卡回读、检索对账 1/0/1/1）。
   实录留内部工程档案**不随仓、仓内无复跑件**（未达如实：Codex 真插留待联调补跑）；
   随仓摘要见 `docs/releases/v1/build-report.md`。
   Codex 接入实录：其 MCP 工具默认要审批，配置
   `mcp_servers.<名>.default_tools_approval_mode="approve"` 放行（按各客户端自身的审批机制配置）。

## 四、未达如实

- 只做 stdio 传输；streamable-HTTP 传输**未做**（MCP 规范另一传输面，本波不吹）；
- 编译件/WASM 防拆（原 E1 口径）**未做**——定案改令后作废；当前防拆=协议面整体件+
  拆副本，二进制防拆不冒充；
- 工具名用英文 ASCII（xinka_*），中文名在描述与契约里——部分客户端对非 ASCII
  工具名支持未验，保守处理；
- 并发：Server 单进程顺序处理，多客户端并发写**未做压测**（存储层 git 提交串行，
  竞态未验）。
