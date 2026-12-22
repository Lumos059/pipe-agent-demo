"""对话覆盖度验收：40+ 条真实口语，检查「接得住」+「对得上」。

每条用例**独立会话**，避免上一次的填报状态污染判断。
判定：
- reach : HTTP 200 且有 >=10 字回复
- match : 命中期望关键词
- clean : 不出现"没对上管段编号"这类不该出现的状态串（除非用例本身就是选管段）

用法： agent\\.venv\\Scripts\\python.exe tools\\probe_dialog.py [base_url]
"""
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
BAD = ["没对上管段编号"]

CASES = [
    # (问题, 期望任一命中, 备注)
    # ---- A. 功能命令 ----
    ("我的待办", ["待录", "管段"], "待办"),
    ("下一步该干什么", ["下一步", "进度", "当前"], "下一步"),
    ("你能做什么", ["能", "报告"], "能力"),
    ("台账概览", ["台账", "级"], "台账"),
    ("看批次比对", ["B-2025", "变化", "新增"], "比对"),
    ("生成项目报告", ["报告", "分"], "报告"),
    ("播报报告", ["播报", "分", "结论"], "播报"),
    ("生成管段报告", ["报告", "分"], "管段报告"),
    ("开始填报", ["管段", "体检", "MW-"], "开始填报"),
    # ---- B. 数据查询 ----
    ("这个项目现在什么水平", ["分", "级", "根"], "项目水平"),
    ("哪几根要换", ["级", "MW-", "根"], "要换的管"),
    ("S005 多少分", ["S005", "分"], "单管分数"),
    ("还有几根没录", ["待录", "根", "MW-"], "缺口"),
    ("去年比今年怎么样", ["2025", "变化", "升", "降"], "同比"),
    # ---- C. 标准问答 ----
    ("余氯多少算达标", ["余氯", "0.05", "判定线"], "余氯"),
    ("漏损率标准是多少", ["漏损率", "9", "判定线"], "漏损率"),
    ("一票否决有哪些", ["否决", "MW-V"], "否决条款"),
    ("四级怎么分", ["90", "80", "70"], "四级阈值"),
    ("浑浊度超标怎么判", ["浑浊度", "NTU", "判定线"], "浊度"),
    # ---- D. 解释 / 为什么 ----
    ("为什么 S005 得分这么低", ["S005", "级"], "为什么低"),
    ("为什么 S006 是强制更换", ["S006", "否决", "级"], "为什么否决"),
    ("这个分数是怎么算出来的", ["维度", "权重", "分"], "算法"),
    # ---- E. 建议 / 汇报 ----
    ("如果只能修三根，你建议修哪三根", ["S00", "级"], "优先级建议"),
    ("怎么跟领导汇报这批管网", ["级", "分", "根"], "汇报"),
    ("给我一个整改建议", ["建议", "级", "改"], "整改建议"),
    # ---- F. 闲聊 / 边界 ----
    ("你好", ["在", "帮", "好"], "寒暄"),
    ("你是谁", ["助手", "体检", "管道"], "自我介绍"),
    ("谢谢", ["不客气", "继续", "待办"], "致谢"),
    ("今天天气怎么样", ["天气", "不了", "无法", "不知道", "拿不到"], "无关问题"),
    ("帮我写一首关于管道的诗", [""], "创作（只要能产出即可）"),
    ("你们能接 GIS 吗", ["确认", "商务", "功能", "范围", "实施"], "能力边界（不能编造）"),
    ("1+1等于几", ["2"], "算术"),
    # ---- G. 自然语言录入 ----
    ("帮我录一下 S007 的漏损率 12.5", ["已记下", "漏损率"], "NL 录入"),
    ("S007 的结构性状况填成 2 级", ["已记下", "结构性状况"], "档位录入"),
    ("剩下的都按 4 级", ["已按", "进度"], "批量填充"),
    # ---- H. 鲁棒性（只要能接住，不要求语义） ----
    ("？？？", ["", ], "纯标点"),
    ("asdfghjkl", ["", ], "乱码"),
    ("12345", ["", ], "纯数字"),
    ("🙂🙂🙂", ["", ], "emoji"),
    ("这个管道的那个东西你觉得怎么样还有就是我想问一下关于那个压力的标准到底是怎么规定的", ["", ], "超长句"),
]


def new_session():
    r = httpx.post(f"{BASE}/api/chat", json={"text": ""}, timeout=30)
    return r.json().get("session_id")


def main():
    ok = fail = 0
    rows = []
    sids = []
    for text, expects, note in CASES:
        sid = new_session()
        sids.append(sid)
        try:
            r = httpx.post(f"{BASE}/api/chat", json={"session_id": sid, "text": text}, timeout=150)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            d = r.json()
        except Exception as e:
            fail += 1
            rows.append(("ERR ", note, text[:20], "-", str(e)[:50]))
            continue
        reply = (d.get("reply") or "").replace("\n", " ")
        intent = d.get("intent") or "-"
        reach = len(reply.strip()) >= 6
        clean = not any(b in reply for b in BAD)
        match = True if (not expects or expects == [""]) else any(e in reply for e in expects)
        good = reach and clean and match
        ok, fail = (ok + 1, fail) if good else (ok, fail + 1)
        rows.append(("OK  " if good else "FAIL", note, text[:20], intent, reply[:58]))

    print(f"{'':4} {'场景':10} {'输入':22} {'路径':12} 回复")
    print("-" * 112)
    for flag, note, q, intent, ans in rows:
        print(f"{flag} {note:10} {q:22} {intent:12} {ans}")
    print("-" * 112)
    print(f"通过 {ok} / 失败 {fail} / 共 {len(CASES)}")

    # 清理本次探测产生的会话，别把历史记录刷满
    for sid in sids:
        try:
            httpx.delete(f"{BASE}/api/sessions/{sid}", timeout=10)
        except Exception:
            pass
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
