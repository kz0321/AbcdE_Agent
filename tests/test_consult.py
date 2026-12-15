import threading
import unittest
from unittest.mock import Mock

import requests

from abcde.consult import consult
from abcde.interview import CHEST_TIMING_QUESTION, PAIN_LOCATION_QUESTION


class ConsultationTests(unittest.TestCase):
    def setUp(self):
        self.lib = Mock()
        self.lib.search.return_value = [
            {"text": "有人不得眠", "book": "示例医籍", "source": "https://example.org"}
        ]
        self.lib.read.return_value = []
        self.completed = [
            {"patient": "不太确定。", "summary": "", "followup": q, "phase": "ask"}
            for q in (
                "哪儿不舒服？",
                "什么时候明显？",
                "做什么会缓解？",
                "近来怎样？",
                "多久了？",
            )
        ]
        self.stop = threading.Event()
        self.events = []

    def ask(self, text, **opts):
        return consult(self.lib, text, self.events.append, self.stop, **opts)

    def test_urgent_before_any_retrieval(self):
        web = Mock(side_effect=AssertionError)
        result = self.ask("我胸痛，喘不过气", fetch=web)
        self.assertEqual(result["urgency"], "urgent")
        self.lib.search.assert_not_called()
        web.assert_not_called()

    def test_hybrid_does_not_send_case_text(self):
        ref = {
            "url": "https://medlineplus.gov/insomnia.html",
            "title": "Insomnia",
            "excerpt": "Sleep",
        }
        fetch = Mock(return_value=ref)
        result = self.ask("最近躺下很久才睡着，没有胸痛", fetch=fetch)
        fetch.assert_called_once_with("insomnia")
        self.assertIn("躺下很久才睡着", self.lib.search.call_args.kwargs["dense_query"])
        self.assertEqual(result["claims"][0]["quote"], "有人不得眠")
        self.assertEqual(result["web"], [ref])

    def test_offline_and_failed_web(self):
        fetch = Mock(side_effect=requests.Timeout)
        self.assertIn(
            "未联网", self.ask("饭后反酸", online=False, fetch=fetch)["web_status"]
        )
        fetch.assert_not_called()
        self.assertIn("未获得", self.ask("饭后反酸", fetch=fetch)["web_status"])

    def test_out_of_scope(self):
        fetch = Mock(return_value=None)
        r = self.ask("我总觉得不舒服", fetch=fetch)
        fetch.assert_called_once_with("talkingwithyourdoctor")
        self.assertEqual(r["urgency"], "uncertain")
        self.lib.search.assert_called_once()

    def test_additional_information(self):
        r = self.ask("这几天睡不着\n补充：越来越严重", online=False)
        self.assertEqual(r["phase"], "ask")
        self.assertTrue(r["followup"])

    def test_legacy_joined_replies_also_complete_after_five(self):
        r = self.ask(
            "最近反酸\n补充：饭后明显\n补充：两周了\n补充：偶尔嗳气\n补充：下午明显\n补充：没有换药",
            online=False,
        )
        self.assertEqual(r["phase"], "assessment")
        self.assertFalse(r["followup"])

    def test_bad_model_reference_falls_back(self):
        r = self.ask(
            "这几天睡不着",
            online=False,
            personalize=True,
            model=lambda *a: {
                "urgency": "uncertain",
                "discussion": "参见[W9]",
                "question": "多久？",
            },
        )
        self.assertIn("模型未返回", r["model_status"])
        self.assertNotIn("W9", r["summary"])

    def test_model_declined_by_default(self):
        r = self.ask(
            "睡不着",
            online=False,
            model=lambda *a: self.fail("sent symptoms without opt-in"),
        )
        self.assertTrue(r["followup"])

    def test_dialogue_roles_and_bound(self):
        hist = [
            {
                "patient": "总是睡不着",
                "summary": "初步考虑睡眠困难。",
                "followup": "入睡慢，还是半夜醒？",
                "phase": "ask",
            },
            {
                "patient": "后者",
                "summary": "偏向睡眠维持困难。",
                "followup": "醒来能再睡吗？",
                "options": ["很快再睡着", "很难再睡着", "说不清"],
                "plan": ["醒来能再睡吗？", "白天精力受了多大影响？", "最近有换药吗？"],
                "phase": "ask",
            },
        ]

        def model(messages, *_):
            self.assertEqual(
                [m["role"] for m in messages],
                ["system", "user", "assistant", "user", "assistant", "user"],
            )
            self.assertIn("半夜醒", messages[2]["content"])
            self.assertIn("很难再睡着", messages[4]["content"])
            self.assertIn("白天精力受了多大影响", messages[-1]["content"])
            self.assertNotIn("醒来能再睡吗", messages[-1]["content"])
            return {
                "urgency": "uncertain",
                "phase": "ask",
                "impression": "偏向睡眠维持困难。",
                "principle": "",
                "basis": "夜间醒后难以再睡。",
                "next_step": "记录夜醒和日间影响。",
                "plan": ["白天精神好吗？", "最近有换药吗？"],
                "options": ["白天精神好", "白天很困"],
            }

        r = self.ask("不能", online=False, personalize=True, history=hist, model=model)
        self.assertEqual(r["phase"], "ask")
        self.assertEqual(r["followup_number"], 3)
        self.assertEqual(r["followup"], "白天精神好吗？")
        self.assertEqual(r["plan"], ["白天精神好吗？", "最近有换药吗？"])

    def test_each_cycle_has_its_own_five_question_budget(self):
        history = []
        for i, text in enumerate(
            (
                "饭后反酸",
                "还有口苦",
                "直接给结论",
                "两三周了",
                "今天想起还会嗳气",
                "没什么变化",
                "容易口干",
                "醒来时更明显",
                "不太确定",
                "不太确定",
                "不太确定",
                "还没试过药",
            )
        ):
            r = self.ask(text, history=history, online=False, finalize=True)
            step = i % 6
            if step < 5:
                self.assertGreaterEqual(len(r["options"]), 3)
                self.assertEqual(r["followup"], r["plan"][0])
                self.assertLessEqual(len(r["plan"]), 5 - step)
                self.assertEqual((r["phase"], r["followup_number"]), ("ask", step + 1))
                self.assertNotIn(
                    r["followup"], [t["followup"] for t in history[i - step :]]
                )
                self.assertNotIn("方药建议", r["summary"])
                if i == 0:
                    self.assertNotIn("饭后或躺下", r["followup"])
                if i == 6:
                    self.assertEqual(r["followup"], "口干在什么时候更明显？")
                    query = self.lib.search.call_args.kwargs["dense_query"]
                    self.assertIn("饭后反酸", query)
                    self.assertIn("容易口干", query)
            else:
                self.assertEqual((r["phase"], r["followup"]), ("assessment", ""))
                self.assertIn("方药建议", r["summary"])
            history.append(
                dict(
                    patient=text,
                    summary=r["summary"],
                    followup=r["followup"],
                    phase=r["phase"],
                )
            )

    def test_reopening_with_prior_context_rejects_an_immediate_routine_assessment(self):
        history = [
            {
                "patient": "两周来很难入睡",
                "summary": "目前以入睡困难为主。",
                "followup": "",
                "phase": "assessment",
            }
        ]
        assessment = {
            "phase": "assessment",
            "urgency": "uncertain",
            "impression": "先留意口干。",
            "basis": "刚补充了口干。",
            "principle": "先分清发生时间。",
            "next_step": "记录口干出现的时间。",
        }
        model = Mock(return_value=assessment)
        r = self.ask(
            "容易口干", history=history, online=False, personalize=True, model=model
        )
        self.assertEqual((r["phase"], r["followup_number"]), ("ask", 1))
        self.assertEqual(r["followup"], "口干在什么时候更明显？")
        messages = model.call_args_list[0].args[0]
        self.assertIn("已回答 0 次追问", messages[0]["content"])
        self.assertEqual(messages[1]["content"], history[0]["patient"])
        self.assertEqual(messages[2]["content"], history[0]["summary"])
        self.assertIn("容易口干", messages[-1]["content"])
        self.assertEqual(model.call_count, 2)

        history.append({"patient": "容易口干", **r})
        enough = self.ask(
            "是早晨醒的时候",
            history=history,
            online=False,
            personalize=True,
            model=Mock(return_value=assessment.copy()),
        )
        self.assertEqual(enough["phase"], "assessment")
        urgent = self.ask(
            "现在喘不过气", history=history[:1], model=model, personalize=True
        )
        self.assertEqual(urgent["phase"], "urgent")
        self.assertEqual(model.call_count, 2)

    def test_assistant_question_does_not_report_red_flags(self):
        hist = [
            {
                "patient": "最近睡不好",
                "summary": "睡眠困难。",
                "followup": "现在有胸痛吗？",
                "phase": "ask",
            }
        ]
        self.assertNotEqual(
            self.ask("没有", history=hist, online=False)["urgency"], "urgent"
        )
        self.assertEqual(
            self.ask("有", history=hist, online=False)["urgency"], "urgent"
        )
        hist[0]["followup"] = "现在有没有胸痛？"
        self.assertEqual(self.ask("有", history=hist, online=False)["phase"], "urgent")

    def test_same_question_is_not_repeated(self):
        hist = [
            {
                "patient": "睡不着",
                "summary": "睡眠不佳。",
                "followup": "白天困吗？",
                "phase": "ask",
            }
        ]

        def repeat(*args):
            return {
                "urgency": "uncertain",
                "phase": "ask",
                "impression": "可能有睡眠困难。",
                "principle": "睡不安稳还需分清虚实。",
                "basis": "你说晚上睡不着。",
                "next_step": "记录作息。",
                "plan": ["白天困吗？", "多久开始的？"],
            }

        r = self.ask("困", history=hist, online=False, personalize=True, model=repeat)
        self.assertEqual(r["phase"], "ask")
        self.assertNotEqual(r["followup"], "白天困吗？")

    def test_formula_needs_matching_clues_and_verified_passage(self):
        row = {
            "id": "2598887-31",
            "book": "金匱要略",
            "text": "虛勞虛煩不得眠，酸棗仁湯主之。",
            "source": "local",
        }
        self.lib.read.return_value = [row]
        for patient, expected in [
            ("入睡难，白天乏力，晚上心烦", True),
            ("入睡难，白天乏力，没有心烦", False),
            ("入睡难，白天乏力，心烦。刚说心烦不准确，其实只是累", False),
            ("入睡难，白天乏力，心烦。更正一下，没有心烦", False),
            ("入睡难，白天乏力，晚上心烦，还有吞咽困难", False),
        ]:
            with self.subTest(patient=patient):
                r = self.ask(patient, online=False, history=self.completed)
                self.assertEqual("酸枣仁汤" in r["summary"], expected)
                if expected:
                    self.assertEqual(r["claims"][-1]["quote"], row["text"])
        self.lib.read.return_value = []
        self.assertNotIn(
            "酸枣仁汤",
            self.ask("失眠心烦疲倦", online=False, history=self.completed)["summary"],
        )

    def test_assessment_names_only_matching_herbs_with_verified_citations(self):
        rows = {
            "2666804-27": "腰膝痛，補中，益精氣，堅筋骨，強志。",
            "2688469-163": "【主治】腰背強，關機緩急，周痺寒濕膝痛。",
        }
        self.lib.read.side_effect = lambda pid: (
            [{"id": pid, "text": rows[pid], "book": "本草綱目", "source": "local"}]
            if pid in rows
            else []
        )
        text = "这几天腰酸、早上僵硬，歇后能缓"
        result = self.ask(text, online=False, history=self.completed)
        self.assertIn("杜仲", result["summary"])
        self.assertIn("狗脊", result["summary"])
        for i, claim in enumerate(result["claims"], 1):
            self.assertIn(f"[L{i}]", result["summary"])
            self.assertIn(claim["quote"], claim["evidence"]["text"])

        self.assertNotIn("古籍药材参考", self.ask(text, online=False)["summary"])
        for report in (text + "，现在还腿麻", "没有腰酸，只是肩膀发僵"):
            with self.subTest(report=report):
                result = self.ask(report, online=False, history=self.completed)
                self.assertNotIn("古籍药材参考", result["summary"])

        rows["2688469-163"] = "版本缺少待核对的原文。"
        result = self.ask(text, online=False, history=self.completed)
        self.assertIn("杜仲", result["summary"])
        self.assertNotIn("狗脊", result["summary"])

    def test_semantic_extended_quote_reaches_model_alongside_core(self):
        self.lib.extended_search.return_value = [
            {
                "text": "整夜没能睡安稳。",
                "book": "扩展语料",
                "source": "local",
                "collection": "TCMOC",
            }
        ]

        def model(messages, *_):
            self.assertIn("整夜没能睡安稳。", messages[-1]["content"])
            self.assertIn("有人不得眠", messages[-1]["content"])
            return {
                "phase": "assessment",
                "urgency": "uncertain",
                "impression": "入睡困难。",
                "basis": "你说入睡要很久。",
                "principle": "还需辨别虚实。",
                "next_step": "先记下入睡时间。",
                "question": "",
            }

        r = self.ask(
            "睡不着", extended=True, personalize=True, online=False, model=model
        )
        self.assertEqual(
            self.lib.extended_search.call_args.kwargs["dense_query"], "睡不着"
        )
        self.assertNotIn("model_status", r)
        self.assertEqual(r["phase"], "assessment")
        self.assertFalse(r["followup"])
        self.assertNotIn("options", r)
        self.assertIn("方药建议", r["summary"])

    def test_model_cannot_ask_after_fifth_reply(self):
        def insist(*_):
            return dict(
                phase="ask",
                urgency="uncertain",
                question="还要问第六次吗？",
                options=["是", "否"],
                impression="主诉属于入睡困难。",
                basis="入睡需要一小时。",
                principle="辨治从不寐入手。",
                next_step="先固定起床时间。",
            )

        r = self.ask(
            "入睡常要一小时。",
            history=self.completed,
            personalize=True,
            online=False,
            model=insist,
        )
        self.assertEqual(r["phase"], "assessment")
        self.assertNotIn("options", r)
        self.assertNotIn("第六次", r["summary"])
        self.assertFalse(r["followup"])

    def test_invalid_generated_options_fall_back_to_a_matched_pair(self):
        def invalid(*_):
            return dict(
                phase="ask",
                urgency="uncertain",
                plan=["你会口苦吗？"],
                options="是或否",
                impression="先了解一下睡眠。",
                basis="你说很难入睡。",
                principle="辨治从不寐入手。",
                next_step="先固定起床时间。",
            )

        r = self.ask("睡不着", personalize=True, online=False, model=invalid)
        self.assertIn("model_status", r)
        self.assertIn("睡", r["followup"])
        self.assertIn("主要是入睡困难", r["options"])

    def test_bundled_swallow_pain_is_clarified_before_chest_triage(self):
        question = "咽下去时喉咙或胸口会疼"
        model = Mock(side_effect=AssertionError("local clarification should run first"))
        result = self.ask(question, online=False, personalize=True, model=model)
        self.assertEqual(result["followup"], PAIN_LOCATION_QUESTION)
        self.assertEqual(result["phase"], "ask")
        self.assertNotIn("120", result["summary"])
        history = [
            {
                "patient": question,
                "summary": result["summary"],
                "followup": result["followup"],
                "phase": "ask",
            }
        ]
        throat = self.ask("吞咽时喉咙疼", history=history, online=False)
        self.assertNotEqual(throat["followup"], CHEST_TIMING_QUESTION)
        self.assertNotEqual(throat["phase"], "urgent")
        timing = self.ask("胸口疼", history=history, online=False)
        self.assertEqual(timing["followup"], CHEST_TIMING_QUESTION)
        history.append(
            {
                "patient": "胸口疼",
                "summary": timing["summary"],
                "followup": timing["followup"],
                "phase": "ask",
            }
        )
        swallow_only = self.ask(
            "胸口只在吞咽时疼",
            history=history,
            online=False,
            personalize=True,
            model=model,
        )
        self.assertEqual(swallow_only["phase"], "assessment")
        self.assertEqual(swallow_only["urgency"], "prompt")
        self.assertIn("是否需要检查食管", swallow_only["summary"])
        self.assertEqual(
            self.ask("有", history=history, online=False)["phase"], "urgent"
        )

    def test_swallow_trigger_does_not_hide_other_red_flags(self):
        for patient in (
            "吞咽时胸口疼，平时也会疼",
            "吞咽时胸口疼，静坐时胸口也疼",
            "咽东西时胸口疼，还在冒冷汗",
            "喉咙疼，不能吞咽口水",
            "不吞咽的时候胸口也疼",
        ):
            with self.subTest(patient=patient):
                self.assertEqual(self.ask(patient, online=False)["phase"], "urgent")
        for patient in (
            "胸口疼只在吞咽时",
            "吞咽时胸骨后灼痛",
            "吞咽时胸口疼，不吞咽时胸口不疼",
            "咽下去时喉咙疼",
        ):
            with self.subTest(patient=patient):
                self.assertNotEqual(self.ask(patient, online=False)["phase"], "urgent")

    def test_reject_model_question_combining_throat_and_chest(self):
        model = Mock(
            return_value={
                "phase": "ask",
                "urgency": "uncertain",
                "impression": "先确认疼痛的位置。",
                "plan": ["咽下去时喉咙或胸口会疼吗？"],
                "options": ["会疼", "不会疼"],
            }
        )
        r = self.ask("最近反酸", online=False, personalize=True, model=model)
        self.assertEqual(model.call_count, 2)
        self.assertNotIn("喉咙或胸口", r["followup"])
        self.assertIn("model_status", r)

    def test_vague_swallowing_symptom_can_be_clarified_or_closed(self):
        case = "饭后反酸，吞咽时有点不适"
        r = self.ask(case, online=False)
        self.assertIn("食物", r["followup"])
        r = self.ask(case, online=False, history=self.completed)
        self.assertEqual(r["phase"], "assessment")
        self.assertIn("急诊", r["summary"])
        self.assertNotIn("方义参考", r["summary"])

    def test_cancellation(self):
        self.stop.set()
        with self.assertRaises(InterruptedError):
            self.ask("咳嗽")
