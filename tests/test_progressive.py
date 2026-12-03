# -*- coding: utf-8 -*-
"""
tests/test_progressive.py —— v2 四阶状态递进推演与实用命书渲染端到端测试
==========================================================================
"""
import os
import shutil
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("TMPDIR", os.path.join(ROOT, ".tmp"))

from mingpan import Chart, book as BK, export as E, places as PL, progressive as PG

_n = {"pass": 0, "fail": 0}
_fails = []


def check(cond, label):
    if cond:
        _n["pass"] += 1
    else:
        _n["fail"] += 1
        _fails.append(label)
        print("  ✗ " + label)


def test_progressive_gating_and_book():
    print("\n[1] 四阶顺序门禁、递进结转与单本命书/PDF 渲染")
    r = PL.resolve("银川")
    c = Chart(datetime(1992, 3, 3, 12, 0), gender="男", name="自测男命",
              longitude=r["lon"], place=r["name"], place_meta=r, longitude_source="place")
    tmpd = tempfile.mkdtemp(dir=os.path.join(ROOT, ".tmp"))
    try:
        init_res = PG.init_workspace(
            c, tmpd, years_from=2025, years_to=2026,
            status="34岁，技术研发骨干",
            known_events=["2018:工作晋升"],
            focus="职业发展",
            current_year=2026,
        )
        check(init_res["next"]["step"] == "natal", "init：首步为 natal")
        check(os.path.isfile(init_res["next"]["packet_path"]), "init：生成 01_natal.md")
        check(not init_res["state"]["meta"]["is_infant"], "init：成年盘不跳过校盘")

        # 门禁①：未完成 natal 时拒绝 decades 与 year
        for bad_step, bad_payload, desc in [
            ("decades", {"summary": "s", "decades": [{"label": "d", "start_year": 2021, "end_year": 2030, "direction": "顺", "theme": "t", "ceiling_and_floor": "c", "advice": "a", "carry_over": "x"}]}, "未完成本命不得交大运"),
            ("year:2025", {"year": 2025, "headline": "h", "overall": "o", "career_study": "c", "wealth": "w", "love_family": "l", "health": "h", "action": "a", "check_anchor": "k", "carry_over": "x"}, "未完成大运不得交逐年"),
        ]:
            try:
                PG.apply_step(c, tmpd, bad_payload, step=bad_step)
                check(False, f"门禁：{desc}")
            except ValueError:
                check(True, f"门禁：{desc}")

        # 门禁②：空字段拦截
        try:
            PG.apply_step(c, tmpd, {"headline": "  ", "personality": "p"})
            check(False, "门禁：空白字段被拦截")
        except ValueError:
            check(True, "门禁：空白字段被拦截")

        # 提交 Stage 1 natal
        r1 = PG.apply_step(c, tmpd, {
            "headline": "木火通气而财星待用，靠专业技术与资历稳步向上。",
            "personality": "外和内刚，重原则与条理。",
            "career_wealth": "适合技术研发与系统工程，中年起运步步增厚。",
            "family_marriage": "配偶性格直爽有主见，宜坦诚沟通。",
            "health": "注意肝胆作息与脾胃节律。",
            "yongshen_anchor": "以水木疏土养木为先，补足癸水调候真神。",
            "ceiling_note": "中等偏上专业路线，不走高杠杆投机。",
        })
        check(r1["next_step"] == "calibration", "推进：natal 后进入 calibration")

        # 提交 Stage 1b calibration
        r1b = PG.apply_step(c, tmpd, {
            "summary": "2018戊戌年土旺冲动事业宫印证，盘面喜忌吻合。",
            "verified_events": [{"year": 2018, "prediction_or_match": "工作晋升与岗位调整", "verdict": "准"}],
            "calibrated_rule": "水木通透之年见实质突破，火土过旺之年多高压磨砺。",
        })
        check(r1b["next_step"] == "decades", "推进：calibration 后进入 decades")

        # 提交 Stage 2 decades
        r2 = PG.apply_step(c, tmpd, {
            "summary": "早年打基础，三十岁后丙午运压力与舞台并存。",
            "decades": [{
                "label": "第四步 丙午运（2021–2030 / 第4限田宅宫）",
                "start_year": 2021, "end_year": 2030,
                "direction": "磨砺中有成",
                "theme": "丙火透干照暖且印星生身，担子更重但平台上升。",
                "ceiling_and_floor": "上限为业务骨干或技术负责人，下限亦能保住核心位置不失。",
                "advice": "借团队协作把成果做实，少做无谓内耗。",
                "carry_over": "进入2025年已站稳技术主干位置。",
            }],
        })
        check(r2["next_step"] == "year:2025", "推进：decades 后进入首年 year:2025")

        # 门禁③：严禁跳年（未写 2025 先写 2026）
        y26_payload = {
            "year": 2026,
            "headline": "2026 丙午年 · 岁运并临高压兑现年",
            "overall": "岁运并临加叠忌坐友，工作协作压力明显拉高。",
            "career_study": "核心项目担责重，须稳住团队界面。",
            "wealth": "正财稳而偏财防散，不盲目扩投。",
            "love_family": "夫妻宫引动，多沟通家务分工。",
            "health": "防心火偏旺与晚睡。",
            "action": "聚焦主线交付、控制风险敞口。",
            "check_anchor": "年中项目压力集中但主位不丢即中。",
            "carry_over": "扛过2026高压后，经验与口碑沉淀入2027。",
        }
        try:
            PG.apply_step(c, tmpd, y26_payload)
            check(False, "门禁：严禁跳年（未交2025先交2026）")
        except ValueError as ex:
            check("严禁跳年" in str(ex), f"门禁：严禁跳年拦截提示准确（{ex}）")

        # 提交 2025
        y25_payload = {
            "year": 2025,
            "headline": "2025 乙巳年 · 暗中蓄力调整年",
            "overall": "整体稳中有变，内部节奏切换。",
            "career_study": "承担新模块调研，为明年大项目铺垫。",
            "wealth": "收入平稳，花销略增。",
            "love_family": "家中事务平稳。",
            "health": "注意颈肩与用眼。",
            "action": "梳理技术文档与人脉协作。",
            "check_anchor": "有一次项目角色或职责微调。",
            "carry_over": "带着2025年铺好的新项目基础进入2026丙午高压年。",
        }
        r3a = PG.apply_step(c, tmpd, y25_payload)
        check(r3a["next_step"] == "year:2026", "推进：2025 完成后进入 2026")
        pkt26 = PG.next_step(c, tmpd)
        check("带着2025年铺好的新项目基础进入2026丙午高压年" in pkt26["markdown"],
              "结转：2026 单年全息包顶部成功注入 2025 carry_over")
        check("上限为业务骨干或技术负责人" in pkt26["markdown"],
              "波幅继承：2026 单年全息包顶部注入当步大运波幅上下限")

        # 门禁④：未写完 2026 不得提交 synthesis
        try:
            PG.apply_step(c, tmpd, {"rhythm_overview": "r", "action_plan": "a", "closing": "c"}, step="synthesis")
            check(False, "门禁：未写完流年不得提交 synthesis")
        except ValueError:
            check(True, "门禁：未写完流年不得提交 synthesis")

        # 提交 2026 与 synthesis
        r3b = PG.apply_step(c, tmpd, y26_payload)
        check(r3b["next_step"] == "synthesis", "推进：全部流年写完进入 synthesis")
        r4 = PG.apply_step(c, tmpd, {
            "rhythm_overview": "2025蓄力、2026扛压兑现，整体稳步上行。",
            "action_plan": "深耕核心系统领域，工作重协作落地，生活规律作息。",
            "closing": "稳住底盘，静待水木生发之运。",
        })
        check(r4["next_step"] == "done", "推进：synthesis 后完成全部流程（done）")

        # 合成命书 HTML + PDF
        st = PG.load_state(tmpd)
        bres = BK.render_book(c, st)
        html = bres["html"]
        check(E.audit_html_structure(html) == [], "命书 HTML 结构闸通过（0 问题）")
        check(E.max_depth(html, "details") == 1, "命书 HTML <details> 最大深度为 1")
        check("<table class=\"ledger\">" in html, "命书附录渲染出真实 <table> 表格")
        check("<p>|" not in html, "命书附录不存在塌成竖线的 <p>| 段落")
        check("2025 乙巳年" in html and "2026 丙午年" in html, "命书正文包含全部逐年详批")

        paths = BK.write_outputs(bres, tmpd, pdf=bool(E.find_chrome()))
        check(os.path.isfile(paths["html"]), "命书 HTML 文件落盘")
        if "pdf" in paths:
            check(os.path.isfile(paths["pdf"]), "命书 PDF 文件生成成功")
            import shutil as sh
            if sh.which("pdftoppm") and sh.which("magick"):
                ar = E.audit_pdf_pages(paths["pdf"])
                check(ar["stripe_pages"] == [] and ar["pages"] >= 1,
                      f"命书 PDF 条纹闸通过（{ar['pages']} 页，stripe={ar['stripe_pages']}）")
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def test_infant_auto_skip_and_boundary_alert():
    print("\n[2] 幼童盘自动跳过校盘 + 时辰贴界高危预警")
    # ① 幼童盘（2026年生，不满12岁无过往大事）
    c_inf = Chart(datetime(2026, 6, 1, 10, 0), gender="男", name="幼童测试", longitude=120.0)
    tmpd = tempfile.mkdtemp(dir=os.path.join(ROOT, ".tmp"))
    try:
        res = PG.init_workspace(c_inf, tmpd, years_from=2026, years_to=2027, current_year=2026)
        check(res["state"]["meta"]["is_infant"] is True, "幼童盘：is_infant=True")
        check(res["state"]["stage1b_calibration"]["mode"] == "infant_skip", "幼童盘：stage1b 自动置为 infant_skip")
        PG.apply_step(c_inf, tmpd, {
            "headline": "幼童底盘稳重。", "personality": "安静早慧。",
            "career_wealth": "利学术专业路线。", "family_marriage": "长辈疼爱。",
            "health": "留意作息。", "yongshen_anchor": "喜金水。", "ceiling_note": "稳步求学。",
        })
        check(PG.current_step(PG.load_state(tmpd)) == "decades", "幼童盘：natal 完成后直接跳入 decades")
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)

    # ② 贴界盘：1975-06-12 02:00 女 石嘴山（真太阳时 01:05:53，距 01:00 仅 ~6 分钟）
    r_sz = PL.resolve("石嘴山")
    c_bd = Chart(datetime(1975, 6, 12, 2, 0), gender="女", name="贴界测试",
                 longitude=r_sz["lon"], place=r_sz["name"], longitude_source="place")
    pkt = PG.build_natal_packet(c_bd)
    check("高危贴界预警" in pkt["markdown"] and "临界钟表时刻" in pkt["markdown"],
          "贴界盘：natal 包自动检出距交界<15分钟并输出临界钟表时刻")


def main():
    print("=" * 68)
    print("showmethefate v2 递进管线测试")
    print("=" * 68)
    test_progressive_gating_and_book()
    test_infant_auto_skip_and_boundary_alert()
    print("\n" + "=" * 68)
    print(f"结果：通过 {_n['pass']}　失败 {_n['fail']}")
    if _fails:
        for f in _fails:
            print("  ✗", f)
    print("=" * 68)
    return 0 if _n["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
