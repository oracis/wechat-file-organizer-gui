# -*- coding: utf-8 -*-
"""V2 词条外移仓：从 wechat_manager.py 分批迁出的界面文案（控制其 250000 字符预算）。

迁移先例：TPL_STRINGS / CLOSE_STRINGS 均由各自模块持有、再 V2_STRINGS.update() 合并；
本模块延续同一机制，词条内容与键名不变，仅存放位置不同。
"""

    # P2-3 检索即报销：内容检索结果直接勾选并生成报销包 / 一键导出报销清单
INV_STRINGS = {
"v2.cc_pack": {"zh": "从检索结果打包报销", "en": "Pack from search"},
"v2.cc_export": {"zh": "一键导出报销清单", "en": "Export checklist"},
"v2.cc_sum": {"zh": "可报销 {n} 份 · 事项 {g} 个 · 合计 {m}", "en": "{n} reimbursable · {g} group(s) · total {m}"},
"v2.cc_sel_sum": {"zh": "已选 {n} 份 · 事项 {g} 个 · 合计 ¥{m}", "en": "Selected {n} · {g} group(s) · ¥{m}"},
"v2.cc_all_sum": {"zh": "可报销 {n} 份 · 合计 ¥{m}（勾选后打包/导出）", "en": "{n} eligible · ¥{m} (select to pack/export)"},
"v2.cc_groups": {"zh": "按事项勾选：", "en": "By group:"},
"v2.cc_from_search": {"zh": "来自内容检索：{n} 份单据，合计 {m}", "en": "From search: {n} doc(s), total {m}"},
"v2.cc_no_eligible": {"zh": "当前检索结果没有可报销单据", "en": "No reimbursable documents in these results"},
"v2.cc_pick_first": {"zh": "请先勾选单据（可按事项一键选择或点全选）", "en": "Select items first (by group or Select All)"},
"v2.cc_export_done": {"zh": "报销清单已导出：{name}", "en": "Checklist exported: {name}"},
"v2.cc_bad_fmt": {"zh": "不支持的报销清单格式", "en": "Unsupported checklist format"},
}
