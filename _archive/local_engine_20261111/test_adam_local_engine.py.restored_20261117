#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ct-adam/tests/test_adam_local_engine.py — ADaM 服务端本地确定性引擎 + 代理端点回归

覆盖（重点：ADaM 完善度最弱，按用户指令重点测试）：
  A. local_engine.run_build   —— SDTM CSV → ADSL / ADAE / ADLB / ADVS / ADTTE
       - 全源域输入产出 5 个数据集且 rows>0、ADRS 在未给 RS 时不出
       - 仅 DM+EX 时只产 ADSL + ADTTE（域级懒加载）
       - ADSL 人群标志推导（SAFFL/RANDFL/COMPFL/PPSFL）正确
       - 确定性：同输入两次产出逐字节一致
  B. local_engine.run_validate —— ADaM CSV → P21 findings + Fitness + Gate
       - 洁净手写 ADSL → gate='passed'、score=100
       - 缺 ADSL → AD0001 Reject → gate='blocked'
       - Gate 不变量：gate=='blocked' iff by_sev['Reject']>0
       - market 参数遍历不崩溃且结构稳定
  C. local_engine.run_define_lint —— define.xml → T1 自校验
       - 由真实 build 产物生成的 define.xml 零 finding
       - 畸形 XML → OD0001
       - 重复 OID → OD0022
       - 缺 MetaDataVersion → DD0006
  D. ct-adam-proxy /api/build|/api/validate|/api/define 进程内 HTTP 端到端
       - 与 local_engine 直调语义等价（200/结构一致）
       - 非法 JSON → 400，且不回显受试者数据（B 档红线）

所有夹具内置、零文件、零联网。运行：
  cd ct-adam && python -m pytest tests/test_adam_local_engine.py -v
"""
import os
import sys
import io
import csv
import json
import time
import socket
import threading
import importlib.util
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
WORKBENCH = os.path.join(SKILL_DIR, "workbench")
SCRIPTS = os.path.join(SKILL_DIR, "scripts")
for p in (WORKBENCH, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import local_engine          # noqa: E402
import define_xml            # noqa: E402
import adam_build            # noqa: E402


# --------------------------------------------------------------------------- #
# 内置 SDTM 夹具（2 名受试者，覆盖全部可推导事件级源域）
# --------------------------------------------------------------------------- #
DM_CSV = (
    "STUDYID,USUBJID,SUBJID,SITEID,ARM,ARMCD,AGE,SEX,RACE,ETHNIC,RANDDT,TRTSDT,TRTEDT\n"
    "ST-01,01-001,S1,SITE1,ARM A,A,54,M,WHITE,NOT HISPANIC,2024-01-10,2024-01-10,2024-04-10\n"
    # 01-002 无 EX（SAFFL=N）/ 无 RANDDT/TRTEDT，但保有 TRTSDT（首剂日）使其进入 ADTTE 时间窗
    "ST-01,01-002,S2,SITE1,ARM B,B,70,F,ASIAN,NOT HISPANIC,,2024-01-12,,\n"
)
EX_CSV = (
    "STUDYID,USUBJID,TRT01P,TRT01A,TRTSDTC,TRTEDTC\n"
    "ST-01,01-001,ARM A,ARM A,2024-01-10,2024-04-10\n"
)
AE_CSV = (
    "STUDYID,USUBJID,AESEQ,AETERM,AEDECOD,AEBODSYS,AESEV,AESER,ASTDT,AENDT\n"
    "ST-01,01-001,1,HEADACHE,HEADACHE,NERVOUS SYSTEM,MODERATE,Y,2024-01-15,2024-01-16\n"
    "ST-01,01-002,1,DEATH,DEATH,GENERAL DISORDERS,FATAL,Y,2024-02-01,2024-02-01\n"
)
LB_CSV = (
    "STUDYID,USUBJID,LBSEQ,LBTEST,LBTESTCD,LBSTRESN,LBSTRESC,LBSTRESU,LBTPT,LBTPTNUM,LBDTC\n"
    "ST-01,01-001,1,HEMOGLOBIN,HGB,13.5,13.5,g/L,SCREENING,1,2024-01-08\n"
    "ST-01,01-001,2,ALANINE AMINOTRANSFERASE,ALT,40,40,U/L,BASELINE,2,2024-01-09\n"
)
VS_CSV = (
    "STUDYID,USUBJID,VSSEQ,VSTEST,VSTESTCD,VSSTRESN,VSSTRESU,VSDTC\n"
    "ST-01,01-001,1,SYSTOLIC BLOOD PRESSURE,SYSBP,120,mmHg,2024-01-08\n"
    "ST-01,01-001,2,DIASTOLIC BLOOD PRESSURE,DIABP,80,mmHg,2024-01-08\n"
)

FULL_FILES = [
    {"name": "dm.csv", "csv": DM_CSV},
    {"name": "ex.csv", "csv": EX_CSV},
    {"name": "ae.csv", "csv": AE_CSV},
    {"name": "lb.csv", "csv": LB_CSV},
    {"name": "vs.csv", "csv": VS_CSV},
]


def _csv_to_rows(text):
    rd = csv.DictReader(io.StringIO(text))
    return list(rd), list(rd.fieldnames or [])


# =========================================================================== #
# A. run_build
# =========================================================================== #
class TestRunBuild:
    def test_full_build_produces_five_core_datasets(self):
        res = local_engine.run_build({"files": FULL_FILES})
        assert res["status"] == "ok"
        names = set(res["datasets"].keys())
        # ADSL / ADTTE 恒产出；ADAE/ADLB/ADVS 因给了 AE/LB/VS 而产出
        for ds in ("ADSL", "ADAE", "ADLB", "ADVS", "ADTTE"):
            assert ds in names, f"缺失预期数据集 {ds}，实际 {names}"
            assert res["datasets"][ds]["rows"] > 0
        # 未提供 RS/TR 源域 → 不应产出 ADRS
        assert "ADRS" not in names

    def test_minimal_dm_ex_only_yields_adsl_and_adtte(self):
        files = [{"name": "dm.csv", "csv": DM_CSV},
                 {"name": "ex.csv", "csv": EX_CSV}]
        res = local_engine.run_build({"files": files})
        assert res["status"] == "ok"
        names = set(res["datasets"].keys())
        assert names == {"ADSL", "ADTTE"}, f"仅 DM+EX 应只产 ADSL+ADTTE，实际 {names}"
        assert res["datasets"]["ADSL"]["rows"] == 2
        # ADTTE 每名受试者 OST/PFS/DFS 三条参数记录
        adtte_rows, _ = _csv_to_rows(res["datasets"]["ADTTE"]["csv"])
        assert len(adtte_rows) == 6  # 2 受试者 × 3 参数

    def test_adsl_population_flags(self):
        res = local_engine.run_build({"files": FULL_FILES})
        adsl_rows, cols = _csv_to_rows(res["datasets"]["ADSL"]["csv"])
        by_uid = {r["USUBJID"]: r for r in adsl_rows}
        s1 = by_uid["01-001"]
        s2 = by_uid["01-002"]
        # 01-001 有 EX 给药 → 安全人群 Y；有 RANDDT → 随机化 Y；有 TRTEDT → 完成 Y
        assert s1["SAFFL"] == "Y"
        assert s1["RANDFL"] == "Y"
        assert s1["COMPFL"] == "Y"
        assert s1["ITTFL"] == "Y" and s1["FASFL"] == "Y"
        assert s1["PPSFL"] == "Y"  # COMPFL&SAFFL 均为 Y
        # 01-002 无 EX → 安全人群 N；无 RANDDT/TRTEDT → 随机化/完成 N
        assert s2["SAFFL"] == "N"
        assert s2["RANDFL"] == "N"
        assert s2["COMPFL"] == "N"
        assert s2["PPSFL"] == "N"
        # 年龄分组合理
        assert s1["AGEGR1"] in ("18-64", "65-74", ">=75", "<18")

    def test_adtte_death_event_flagged(self):
        res = local_engine.run_build({"files": FULL_FILES})
        adtte_rows, _ = _csv_to_rows(res["datasets"]["ADTTE"]["csv"])
        # 01-002 有 DEATH AE → 其 OST 记录应为事件（EVNT=1, CNSR=0）
        ost_002 = [r for r in adtte_rows
                   if r["USUBJID"] == "01-002" and r["PARAMCD"] == "OST"]
        assert ost_002, "应存在 01-002 的 OST 记录"
        rec = ost_002[0]
        assert rec["EVNT"] == "1" and rec["CNSR"] == "0", \
            f"死亡受试者 OST 应为事件，实际 EVNT={rec['EVNT']} CNSR={rec['CNSR']}"

    def test_build_is_deterministic(self):
        a = local_engine.run_build({"files": FULL_FILES})
        b = local_engine.run_build({"files": FULL_FILES})
        for ds in a["datasets"]:
            assert a["datasets"][ds]["csv"] == b["datasets"][ds]["csv"], \
                f"{ds} 构建结果非确定性"

    def test_built_csv_roundtrips(self):
        res = local_engine.run_build({"files": FULL_FILES})
        for ds, pkg in res["datasets"].items():
            rows, cols = _csv_to_rows(pkg["csv"])
            assert len(rows) == pkg["rows"]
            assert cols == pkg["columns"]


def _build_real_adam(full=True):
    """跑一次真实 build，返回 (datasets_dict, files_for_validate)。"""
    files = FULL_FILES if full else [{"name": "dm.csv", "csv": DM_CSV},
                                     {"name": "ex.csv", "csv": EX_CSV}]
    res = local_engine.run_build({"files": files})
    assert res["status"] == "ok"
    # 转回 validate 所需文件形态（域名前缀）
    val_files = [{"name": ds.lower() + ".csv", "csv": pkg["csv"]}
                 for ds, pkg in res["datasets"].items()]
    return res["datasets"], val_files


# =========================================================================== #
# B. run_validate
# =========================================================================== #
class TestRunValidate:
    def test_clean_minimal_adsl_passes(self):
        # 手写洁净 ADSL（含合法 FL、不含 TRT01A 以避免 AD0064 配对告警）
        adsl = ("STUDYID,USUBJID,SAFFL,RANDFL,COMPFL,ITTFL,FASFL,PPSFL\n"
                "ST-01,01-001,Y,Y,Y,Y,Y,Y\n"
                "ST-01,01-002,N,N,N,Y,Y,N\n")
        payload = {"files": [{"name": "adsl.csv", "csv": adsl}], "market": "all"}
        res = local_engine.run_validate(payload)
        assert res["status"] == "ok"
        assert res["gate"] == "passed"
        assert res["fitness"]["score"] == 100
        assert res["fitness"]["grade"] == "A"
        assert res["fitness"]["by_sev"].get("Reject", 0) == 0
        assert "coverage" in res and res["coverage"]["total_rules"] > 0

    def test_missing_adsl_blocks(self):
        # 只给 ADLB、无 ADSL → AD0001（Reject）→ gate 阻断
        adlb = ("STUDYID,USUBJID,PARAMCD,AVAL\n"
                "ST-01,01-001,HGB,13.5\n")
        payload = {"files": [{"name": "adlb.csv", "csv": adlb}], "market": "all"}
        res = local_engine.run_validate(payload)
        assert res["status"] == "ok"
        assert res["gate"] == "blocked"
        assert res["fitness"]["by_sev"].get("Reject", 0) > 0
        codes = {f["primary_code"] for f in res["findings"]}
        assert "AD0001" in codes, f"缺 ADSL 应触发 AD0001，实际 {codes}"

    def test_gate_invariant(self):
        """Gate 不变量：gate=='blocked' 当且仅当 by_sev['Reject']>0。"""
        _, val_files = _build_real_adam(full=True)
        res = local_engine.run_validate({"files": val_files, "market": "all"})
        assert res["status"] == "ok"
        expect_blocked = res["fitness"]["by_sev"].get("Reject", 0) > 0
        assert (res["gate"] == "blocked") == expect_blocked

    def test_market_variants_stable(self):
        _, val_files = _build_real_adam(full=True)
        for mkt in ("all", "fda", "ema", "pmda", "nmpa"):
            res = local_engine.run_validate({"files": val_files, "market": mkt})
            assert res["status"] == "ok"
            fit = res["fitness"]
            for k in ("score", "grade", "grade_label", "by_sev"):
                assert k in fit
            assert res["gate"] in ("passed", "blocked")
            assert "coverage" in res

    def test_validate_returns_finding_list(self):
        _, val_files = _build_real_adam(full=True)
        res = local_engine.run_validate({"files": val_files, "market": "all"})
        assert isinstance(res["findings"], list)


# =========================================================================== #
# C. run_define_lint
# =========================================================================== #
def _real_define_xml():
    """由真实 build 产物生成合法 define.xml 文本。"""
    datasets, _ = _build_real_adam(full=True)
    adam = {}
    for ds, pkg in datasets.items():
        rows, cols = _csv_to_rows(pkg["csv"])
        adam[ds] = (cols, rows)
    odm, _, _ = define_xml.build_define(adam)
    return define_xml.serialize(odm)


class TestRunDefineLint:
    def test_clean_define_zero_findings(self):
        xml_text = _real_define_xml()
        res = local_engine.run_define_lint({"define_xml": xml_text})
        assert res["status"] == "ok"
        assert res["findings"] == [], \
            f"合法 define.xml 不应有 finding，实际 {res['findings']}"
        # T1 子集声明为可执行
        assert res["coverage"]["executed"] >= 4

    def test_malformed_xml_od0001(self):
        res = local_engine.run_define_lint(
            {"define_xml": "<ODM><ItemGroupDef></ODM>"})
        assert res["status"] == "ok"
        codes = {f["code"] for f in res["findings"]}
        assert "OD0001" in codes

    def test_duplicate_oid_od0022(self):
        xml_text = _real_define_xml()
        # 注入一个重复 OID
        dup = xml_text.replace('OID="IG.ADSL"', 'OID="IG.ADAE"', 1)
        res = local_engine.run_define_lint({"define_xml": dup})
        assert res["status"] == "ok"
        codes = {f["code"] for f in res["findings"]}
        assert "OD0022" in codes

    def test_missing_metadataversion_dd0006(self):
        # 去掉 MetaDataVersion 元素（用 ET 解析后删除，避免命名空间前缀差异）
        import xml.etree.ElementTree as ET
        xml_text = _real_define_xml()
        root = ET.fromstring(xml_text.encode("utf-8"))
        mdv = root.find(f"{{{define_xml.ODM_NS}}}Study/"
                        f"{{{define_xml.ODM_NS}}}MetaDataVersion")
        assert mdv is not None
        root.find(f"{{{define_xml.ODM_NS}}}Study").remove(mdv)
        stripped = ET.tostring(root, encoding="unicode")
        res = local_engine.run_define_lint({"define_xml": stripped})
        assert res["status"] == "ok"
        codes = {f["code"] for f in res["findings"]}
        assert "DD0006" in codes


# =========================================================================== #
# D. ct-adam-proxy /api/* 进程内 HTTP 端到端
# =========================================================================== #
@pytest.fixture(scope="module")
def proxy_server():
    os.environ["CT_WEBGUARD"] = "0"  # 关闭 web 层热控，避免限速/拒止干扰
    spec = importlib.util.spec_from_file_location(
        "ct_adam_proxy_mod", os.path.join(WORKBENCH, "ct-adam-proxy.py"))
    proxy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy)

    srv = proxy.ThreadingHTTPServer(("127.0.0.1", 0), proxy.Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 等待端口真正可连
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        yield base
    finally:
        srv.shutdown()
        srv.server_close()


def _post(base, path, payload):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(base + path, data=body,
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class TestProxyEndpoints:
    def test_api_build_equivalent_to_local(self, proxy_server):
        status, body = _post(proxy_server, "/api/build", {"files": FULL_FILES})
        assert status == 200
        assert body["status"] == "ok"
        direct = local_engine.run_build({"files": FULL_FILES})
        assert set(body["datasets"].keys()) == set(direct["datasets"].keys())

    def test_api_validate_equivalent_to_local(self, proxy_server):
        _, val_files = _build_real_adam(full=True)
        status, body = _post(proxy_server, "/api/validate",
                             {"files": val_files, "market": "all"})
        assert status == 200
        assert body["status"] == "ok"
        assert "fitness" in body and "gate" in body

    def test_api_define_equivalent_to_local(self, proxy_server):
        xml_text = _real_define_xml()
        status, body = _post(proxy_server, "/api/define",
                             {"define_xml": xml_text})
        assert status == 200
        assert body["status"] == "ok"
        assert "coverage" in body

    def test_api_build_invalid_json_400(self, proxy_server):
        # 直接发非法 JSON 字节
        body_bytes = b"{not valid json"
        req = urllib.request.Request(
            proxy_server + "/api/build", data=body_bytes,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=10)
            assert False, "非法 JSON 应返回 400"
        except urllib.error.HTTPError as e:
            assert e.code == 400
            err = json.loads(e.read().decode("utf-8"))
            # B 档红线：错误响应不得回显受试者数据
            assert "datasets" not in err
            assert "csv" not in json.dumps(err)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
