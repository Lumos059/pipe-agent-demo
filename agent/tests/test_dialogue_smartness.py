import unittest
from unittest.mock import Mock, patch

from app import dialogue, entry, nlu, tools


class ConversationRoutingTests(unittest.TestCase):
    def test_scoring_first_item_updates_task_card_progress(self):
        state = {
            "session_id": "test",
            "step": "S2_FILL",
            "project": {"id": 1, "name": "Project"},
            "batch": {"id": 2, "batchNo": "B-1"},
            "segment": {"id": 3, "code": "FR-S004", "name": "Fire segment"},
            "items": [
                {"code": "A", "name": "First item", "dimName": "Condition", "weight": 50,
                 "ruleType": "QUALITATIVE", "levels": [{"score": 4, "label": "Good"}]},
                {"code": "B", "name": "Second item", "dimName": "Condition", "weight": 50,
                 "ruleType": "QUALITATIVE", "levels": [{"score": 4, "label": "Good"}]},
            ],
            "values": {},
            "cursor": 0,
        }
        java = Mock()

        result = dialogue.handle(state, "我给了4分", java)

        self.assertEqual(result["card"]["done"], 1)
        self.assertEqual(result["card"]["total"], 2)
        self.assertEqual(result["card"]["progress"], 50)
        java.draft.assert_called_once()

    def test_segment_code_keeps_its_professional_prefix(self):
        for code in ("MW-S004", "BW-S004", "GS-S004", "SW-S004", "FR-S004"):
            with self.subTest(code=code):
                self.assertEqual(nlu.segment_code(code), code)
        self.assertEqual(nlu.segment_code("S004"), "MW-S004")

    def test_bare_non_municipal_segment_code_is_not_parsed_as_a_fill_value(self):
        self.assertIsNone(entry.parse("FR-S004"))
        self.assertFalse(nlu.is_skip("MW-S006"))
        self.assertFalse(nlu.is_skip("MW-S006呢"))
        self.assertTrue(nlu.is_skip("-"))
        action = entry.parse("FR-S004 漏损率 12.5")
        self.assertEqual(action.seg_code, "FR-S004")
        self.assertEqual(action.item_text, "漏损率")
        self.assertEqual(action.number, 12.5)

    def test_short_segment_follow_up_reuses_the_previous_detail_question(self):
        state = {
            "session_id": "test",
            "step": "S2_FILL",
            "project": {"id": 2, "name": "Municipal water"},
            "batch": {"id": 1, "batchNo": "B-2026-01"},
            "segment": {"id": 1, "code": "MW-S001", "name": "One"},
            "items": [],
            "values": {},
        }
        history = [
            {"role": "user", "text": "MW-S001的管材、管径、埋深、建设年份分别是什么？"},
            {"role": "agent", "text": "MW-S001的管段属性..."},
            {"role": "user", "text": "MW-S006呢"},
        ]
        java = Mock()
        answer = {"reply": "MW-S006的管段属性...", "options": []}

        with (
            patch("app.dialogue.db.list_recent_messages", return_value=history),
            patch("app.dialogue.tools.detail_lookup", return_value=answer) as lookup,
            patch("app.dialogue.entry.apply") as apply,
        ):
            result = dialogue.handle(state, "MW-S006呢", java)

        self.assertEqual(result["reply"], answer["reply"])
        self.assertEqual(
            lookup.call_args.args[2],
            "MW-S006的管材、管径、埋深、建设年份分别是什么？",
        )
        apply.assert_not_called()

    def test_non_municipal_segment_code_selects_from_the_current_pool(self):
        state = {
            "session_id": "test",
            "step": "S1_PICK_SEGMENT",
            "project": {"id": 6, "name": "Fire project"},
            "batch": {"id": 60, "batchNo": "FIRE-2026"},
            "pool": [{"id": 4, "code": "FR-S004", "name": "Four"}],
        }
        guide = Mock()
        guide.pick_segment.return_value = {"reply": "Selected FR-S004", "options": []}

        with patch("app.dialogue.guide_mod.Guide", return_value=guide):
            result = dialogue.handle(state, "FR-S004", object())

        guide.pick_segment.assert_called_once_with(state, "FR-S004")
        self.assertEqual(result["reply"], "Selected FR-S004")

    def test_segment_list_question_uses_current_pending_segments_not_llm(self):
        state = {
            "session_id": "test",
            "step": "S1_PICK_SEGMENT",
            "project": {"id": 6, "name": "Fire project"},
            "batch": {"id": 60, "batchNo": "FIRE-2026"},
        }
        guide = Mock()
        guide.start.return_value = {
            "reply": "待录管段：\nFR-S005 AI Test Segment 01",
            "options": [{"label": "FR-S005 AI Test Segment 01", "value": "FR-S005"}],
        }

        with (
            patch("app.dialogue.guide_mod.Guide", return_value=guide),
            patch("app.dialogue.llm.enabled", return_value=True),
            patch("app.dialogue._converse") as converse,
        ):
            result = dialogue.handle(state, "有哪些根", object())

        guide.start.assert_called_once_with(state)
        converse.assert_not_called()
        self.assertIn("FR-S005 AI Test Segment 01", result["reply"])
        self.assertEqual(result["options"][0]["value"], "FR-S005")

    def test_detail_lookup_answers_from_segment_attributes_and_saved_item_values(self):
        state = {
            "step": "S2_FILL",
            "project": {"id": 6, "name": "Fire project"},
            "batch": {"id": 60, "batchNo": "FIRE-2026"},
            "segment": {"id": 4, "code": "FR-S004", "name": "Four"},
        }
        java = Mock()
        java.get.return_value = {
            "project": {"name": "Fire project"},
            "batches": [{"id": 60, "batchNo": "FIRE-2026", "stdVersionNo": "V1.1"}],
            "kpi": {"segments": 6, "vetoCount": 2},
        }
        java.segments.return_value = [{
            "id": 4,
            "code": "FR-S004",
            "name": "Four",
            "veto": True,
            "attributes": {
                "管材": "球墨铸铁",
                "管径": "DN300",
                "埋深": "1.2m",
                "建设年份": "2005",
            },
        }]
        java.form.return_value = {
            "segment": {"id": 4, "code": "FR-S004", "name": "Four",
                        "attributes": {
                            "管材": "球墨铸铁",
                            "管径": "DN300",
                            "埋深": "1.2m",
                            "建设年份": "2005",
                        }, "status": "SUBMITTED", "veto": True},
            "standard": {"dimensions": [{
                "name": "管材与管龄",
                "items": [{"code": "AGE", "name": "运行年限（30年/50年节点）", "unit": "年"}],
            }]},
            "existing": [{"code": "AGE", "display": "20", "score": 3}],
            "draftItems": [],
        }

        material = tools.detail_lookup(state, java, "FR-S004的管材是什么？")
        attributes = tools.detail_lookup(
            state, java, "FR-S004的管材、管径、埋深、建设年份分别是什么？"
        )
        age = tools.detail_lookup(state, java, "FR-S004的运行年限是多少？")

        self.assertIn("球墨铸铁", material["reply"])
        for value in ("球墨铸铁", "DN300", "1.2m", "2005"):
            self.assertIn(value, attributes["reply"])
        self.assertIn("20 年", age["reply"])
        self.assertIn("3 分", age["reply"])
        veto = tools.detail_lookup(state, java, "FR-S004有一票否决吗？")
        self.assertIn("命中一票否决", veto["reply"])
        batch_total = tools.detail_lookup(state, java, "本批次有多少管段？")
        self.assertIn("6", batch_total["reply"])

    def test_detail_lookup_is_used_before_open_ended_model_answer(self):
        with (
            patch("app.dialogue.tools.detail_lookup",
                  return_value={"reply": "FR-S004的管材是球墨铸铁。", "options": []}) as lookup,
            patch("app.dialogue._converse") as converse,
        ):
            result = dialogue._answer_or_converse(
                {"project": {"id": 6}, "batch": {"id": 60}},
                "FR-S004的管材是什么？",
                object(),
            )

        lookup.assert_called_once()
        converse.assert_not_called()
        self.assertIn("球墨铸铁", result["reply"])

    def test_detail_capability_question_lists_queryable_facts_without_segment_code(self):
        java = Mock()

        result = tools.detail_lookup(
            {},
            java,
            "我想查询管道的一些细节信息，可以查询哪些？",
        )

        self.assertIn("档案属性", result["reply"])
        self.assertIn("维度分", result["reply"])
        self.assertIn("细项得分", result["reply"])
        java.get.assert_not_called()

    def test_bare_segment_code_returns_concise_overview(self):
        state = {
            "project": {"id": 2, "name": "Municipal water"},
            "batch": {"id": 1, "batchNo": "B-2026-01"},
        }
        java = Mock()
        java.get.return_value = {
            "project": {"name": "Municipal water"},
            "batches": [{"id": 1, "batchNo": "B-2026-01"}],
            "kpi": {},
        }
        java.segments.return_value = [{"id": 8, "code": "MW-S008", "name": "Eight"}]
        java.form.return_value = {
            "segment": {
                "id": 8, "code": "MW-S008", "name": "Eight", "status": "SUBMITTED",
                "score": 73.1, "levelName": "强制更换",
                "attributes": {"管材": "球墨铸铁管"},
            },
            "standard": {"dimensions": [{
                "name": "水质",
                "items": [{"code": "MW-11", "name": "浑浊度", "unit": "NTU"}],
            }]},
            "existing": [{"code": "MW-11", "display": "1.5", "score": 3}],
            "draftItems": [],
        }

        result = tools.detail_lookup(state, java, "MW-S008")

        self.assertIn("73.1", result["reply"])
        self.assertIn("管材=球墨铸铁管", result["reply"])
        self.assertIn("还想看哪个维度或细项", result["reply"])
        self.assertNotIn("已录细项", result["reply"])
        self.assertNotIn("1.5", result["reply"])

    def test_dimension_all_item_score_query_returns_only_that_dimension(self):
        state = {
            "project": {"id": 2, "name": "Municipal water"},
            "batch": {"id": 1, "batchNo": "B-2026-01"},
        }
        java = Mock()
        java.get.return_value = {
            "project": {"name": "Municipal water"},
            "batches": [{"id": 1, "batchNo": "B-2026-01"}],
            "kpi": {},
        }
        java.segments.return_value = [{
            "id": 8,
            "code": "MW-S008",
            "name": "Eight",
        }]
        java.form.return_value = {
            "segment": {"id": 8, "code": "MW-S008", "name": "Eight",
                        "status": "SUBMITTED"},
            "standard": {"dimensions": [
                {"code": "D4", "name": "水质", "items": [
                    {"code": "MW-10", "name": "末梢水游离氯余量", "unit": "mg/L"},
                    {"code": "MW-11", "name": "浑浊度", "unit": "NTU"},
                    {"code": "MW-12", "name": "水质达标率（区域）", "unit": "%"},
                ]},
                {"code": "D5", "name": "压力与服务", "items": [
                    {"code": "MW-13", "name": "管网服务压力合格率", "unit": "%"},
                ]},
            ]},
            "existing": [
                {"code": "MW-10", "display": "0.015", "score": 2},
                {"code": "MW-11", "display": "1.5", "score": 3},
                {"code": "MW-12", "display": "92.5", "score": 2},
                {"code": "MW-13", "display": "91.5", "score": 2},
            ],
            "draftItems": [],
        }

        result = tools.detail_lookup(state, java, "MW-S008的水质各项得分")

        self.assertIn("末梢水游离氯余量：2 分", result["reply"])
        self.assertIn("浑浊度：3 分", result["reply"])
        self.assertIn("水质达标率（区域）：2 分", result["reply"])
        self.assertNotIn("管网服务压力合格率", result["reply"])
        java.result.assert_not_called()

        java.result.return_value = {"dims": [{"name": "水质", "score100": 58.3}]}
        aggregate = tools.detail_lookup(state, java, "MW-S008的水质得分")
        self.assertIn("58.3分", aggregate["reply"])
        java.result.assert_called_once()

    def test_detail_query_during_fill_is_not_sent_to_the_conversation_model(self):
        state = {
            "session_id": "detail-fill",
            "step": "S2_FILL",
            "project": {"id": 2, "name": "Municipal water"},
            "batch": {"id": 1, "batchNo": "B-2026-01"},
            "segment": {"id": 8, "code": "MW-S008", "name": "Eight"},
            "items": [],
            "values": {},
        }
        guide = Mock()
        guide.render_current.return_value = {"options": [{"label": "继续", "value": "继续"}]}
        java = Mock()

        with (
            patch("app.dialogue.guide_mod.Guide", return_value=guide),
            patch("app.dialogue.tools.detail_lookup",
                  return_value={"reply": "水质细项得分...", "options": []}) as lookup,
            patch("app.dialogue._converse") as converse,
        ):
            result = dialogue.handle(state, "MW-S008的水质各项得分", java)

        self.assertIn("水质细项得分", result["reply"])
        self.assertEqual(result["options"][0]["value"], "继续")
        lookup.assert_called_once()
        converse.assert_not_called()

    def test_questions_are_not_mistaken_for_short_commands(self):
        self.assertFalse(dialogue._is_command_like("报告里哪根最差？", "REPORT"))
        self.assertFalse(dialogue._is_command_like("我可以提交吗", "SUBMIT"))
        self.assertTrue(dialogue._is_command_like("生成项目报告", "REPORT"))
        self.assertTrue(dialogue._is_command_like("下一步做什么呢", "NEXT"))

    def test_explicit_standard_question_keeps_the_exact_answer_path(self):
        with (
            patch("app.dialogue._looks_like_standard_lookup", return_value=True),
            patch("app.dialogue._search_standards", return_value=[{"name": "标准"}]),
            patch("app.dialogue.qa.answer", return_value="标准条文答案") as answer,
            patch("app.dialogue._converse") as converse,
        ):
            result = dialogue._answer_or_converse({}, "漏损率标准是多少？", object())

        self.assertEqual(result["reply"], "标准条文答案")
        answer.assert_called_once()
        converse.assert_not_called()

    def test_task_card_exposes_the_active_item_for_a_clearer_summary(self):
        card = dialogue.build_card({
            "step": "S2_FILL",
            "project": {"name": "城北供水管网"},
            "batch": {"batchNo": "B-2026-01"},
            "segment": {"code": "MW-S007", "name": "第7段"},
            "items": [{"name": "运行年限", "dimName": "管材与管龄", "weight": 25}],
            "cursor": 0,
            "values": {},
        })

        self.assertEqual(card["currentItem"], "运行年限")
        self.assertEqual(card["currentIndex"], 1)

    def test_task_card_progress_includes_saved_drafts_and_existing_results(self):
        state = {
            "step": "S2_FILL",
            "items": [
                {"code": "A", "name": "管材"},
                {"code": "B", "name": "漏损率"},
                {"code": "C", "name": "运行年限"},
            ],
            "values": {},
        }

        entry.restore_values(state, {
            "existing": [{"code": "A", "source": "MANUAL", "display": "球墨铸铁"}],
            "draftItems": [
                {"code": "B", "source": "MANUAL", "value": 12.5, "missing": False},
                {"code": "OBSOLETE", "source": "MANUAL", "value": 1, "missing": False},
            ],
        })

        card = dialogue.build_card(state)
        self.assertEqual(card["done"], 2)
        self.assertEqual(card["total"], 3)
        self.assertEqual(card["progress"], 67)
        self.assertEqual(card["currentItem"], "运行年限")
        self.assertEqual(state["cursor"], 2)

    def test_direct_agent_entry_updates_progress_and_next_item(self):
        state = {
            "step": "S2_FILL",
            "project": {"id": 1, "name": "项目"},
            "batch": {"id": 2, "batchNo": "B-1"},
            "segment": {"id": 3, "code": "MW-S001", "name": "一号管段"},
            "items": [
                {
                    "code": "A", "name": "漏损率", "dimName": "运行状况",
                    "ruleType": "NUMERIC", "unit": "%", "defaultSource": "MANUAL",
                },
                {"code": "B", "name": "管龄", "dimName": "基础信息"},
            ],
            "values": {},
            "cursor": 0,
        }
        java = Mock()
        java.segments.return_value = [{"id": 3, "code": "MW-S001", "name": "一号管段"}]
        java.draft.return_value = {}

        with patch("app.tools.context", return_value=(state["project"], state["batch"])):
            entry.apply(state, java, entry.EntryAction(item_text="漏损率", number=12.5))

        card = dialogue.build_card(state)
        self.assertEqual(card["done"], 1)
        self.assertEqual(card["total"], 2)
        self.assertEqual(card["progress"], 50)
        self.assertEqual(card["currentItem"], "管龄")

    def test_task_card_moves_to_submit_when_all_items_are_already_filled(self):
        state = {
            "step": "S2_FILL",
            "items": [{"code": "A"}, {"code": "B"}],
            "values": {"A": {"value": 1}, "B": {"value": 2}},
        }

        entry.refresh_cursor(state)
        card = dialogue.build_card(state)

        self.assertEqual(state["step"], "S3_SUBMIT")
        self.assertEqual(card["progress"], 100)
        self.assertIsNone(card["currentItem"])

    def test_failed_agent_draft_save_does_not_claim_progress(self):
        state = {
            "step": "S2_FILL",
            "project": {"id": 1, "name": "项目"},
            "batch": {"id": 2, "batchNo": "B-1"},
            "segment": {"id": 3, "code": "MW-S001", "name": "一号管段"},
            "items": [{
                "code": "A", "name": "漏损率", "dimName": "运行状况",
                "ruleType": "NUMERIC", "unit": "%", "defaultSource": "MANUAL",
            }],
            "values": {},
            "cursor": 0,
        }
        java = Mock()
        java.segments.return_value = [{"id": 3, "code": "MW-S001", "name": "一号管段"}]
        java.draft.side_effect = RuntimeError("草稿写入失败")

        with (
            patch("app.tools.context", return_value=(state["project"], state["batch"])),
            self.assertRaisesRegex(RuntimeError, "草稿写入失败"),
        ):
            entry.apply(state, java, entry.EntryAction(item_text="漏损率", number=12.5))

        self.assertEqual(state["values"], {})
        self.assertEqual(dialogue.build_card(state)["progress"], 0)

    def test_next_action_uses_headings_without_arrow_separators(self):
        state = {
            "step": "S2_FILL",
            "segment": {"code": "MW-S007"},
            "items": [{"name": "运行年限"}] * 18,
            "cursor": 1,
            "values": {"管材": {"value": "PE"}},
        }
        guide = Mock()
        guide.render_current.return_value = {"reply": "【2/18】运行年限是多少？", "options": []}

        result = dialogue._next_action(state, object(), guide)

        self.assertIn("### 填报进度", result["reply"])
        self.assertIn("### 接下来填写", result["reply"])
        self.assertNotIn("→", result["reply"])
        self.assertNotIn("->", result["reply"])

    def test_acknowledgement_prefix_does_not_swallow_a_real_question(self):
        text = "好的，那你觉得这个项目现在最需要关注什么？"
        with (
            patch("app.dialogue.llm.enabled", return_value=True),
            patch("app.dialogue._converse", return_value={"reply": "先看风险最高的管段。", "options": []}) as converse,
        ):
            result = dialogue.handle({"session_id": "test", "step": "IDLE"}, text, object())

        converse.assert_called_once()
        self.assertEqual(result["reply"], "先看风险最高的管段。")

    def test_freeform_input_during_fill_uses_conversation(self):
        state = {
            "session_id": "test",
            "step": "S2_FILL",
            "items": [{"dimName": "运行状况", "weight": 20, "ruleType": "QUALITATIVE"}],
            "cursor": 0,
            "values": {},
        }
        guide = Mock()
        guide.render_current.return_value = {"reply": "当前填报项", "options": [{"label": "4级", "value": "4"}]}

        with (
            patch("app.dialogue.guide_mod.Guide", return_value=guide),
            patch("app.dialogue.llm.enabled", return_value=True),
            patch("app.dialogue._converse", return_value={"reply": "你担心的点是合理的，我先解释一下。", "options": []}),
        ):
            result = dialogue.handle(state, "我有点担心这项。", object())

        self.assertEqual(result["reply"], "你担心的点是合理的，我先解释一下。")
        self.assertEqual([o["value"] for o in result["options"]], ["4"])

    def test_fill_answer_does_not_repeat_the_whole_question_after_conversation(self):
        state = {"step": "S2_FILL", "items": [{"name": "运行年限"}], "cursor": 0}
        guide = Mock()
        guide.render_current.return_value = {"reply": "重复的填报提示", "options": [{"label": "4级", "value": "4"}]}

        with (
            patch("app.dialogue._looks_like_standard_lookup", return_value=False),
            patch("app.dialogue.llm.enabled", return_value=True),
            patch("app.dialogue._converse", return_value={"reply": "因为管龄会影响更新优先级。", "options": []}),
        ):
            result = dialogue._answer_during_fill(state, object(), guide, "为什么要看这个？")

        self.assertEqual(result["reply"], "因为管龄会影响更新优先级。")
        self.assertNotIn("重复的填报提示", result["reply"])
        self.assertEqual([o["value"] for o in result["options"]], ["4"])


if __name__ == "__main__":
    unittest.main()
