# local_engine 归档（2026-11-11）

用户裁定（2026-11-11）：外发 Coze 端点已具备安全保证，**不做本地引擎重复建设**；
将来私有/本地部署时直接把统一 Coze 镜像部署为本地（端点与线上同构），即获得
同等的离线能力。故本目录归档此前重建的服务端本地引擎及其测试（原路径
workbench/local_engine.py + tests/test_adam_local_engine.py，19 用例全绿），
proxy 中的 /api/build|/api/validate|/api/define 接线已同步移除。

如需恢复：将两个文件移回原路径 + 在 ct-adam-proxy.py 的 do_POST 中恢复
`_local_route` 分发（归档前的实现见本目录内文件的注释）。

## 二次归档 · 2026-11-12

11-12 远端同步把上述两份文件重新带回工作位置（`workbench/local_engine.py` +
`tests/test_adam_local_engine.py`），导致 4 个 `/api/build|validate|define`
端点用例失败：当前 proxy 只剩 `/api/coze` 透传，响应体不含这些测试期望的
`status` 字段。按同一裁定二次归档，未改变任何业务实现：

- `*.restored_20261112`：11-12 从工作位置 **Move** 回来的副本；与本目录
  11-11 原副本 MD5 逐字节一致，故原文件保持不动、未覆盖、未删除。
- 新增 `ct-adam/tests/test_webguard_proxy.py` Part E 两条护栏
  （`test_local_engine_not_restored` / `test_proxy_has_no_local_compute_routes`），
  机检归档物不得回灌、proxy 不得复活本地计算路由。

验证：ct-adam pytest 全量通过（本地引擎端点用例不再被收集）。
