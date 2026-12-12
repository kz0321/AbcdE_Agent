import threading
import unittest
from unittest.mock import Mock

import requests

from abcde.consult import consult


class ConsultationTests(unittest.TestCase):
    def setUp(self):
        self.lib = Mock()
        self.lib.search.return_value = [
            {"text": "有人不得眠", "book": "示例医籍", "source": "https://example.org"}
        ]
        self.lib.read.return_value = []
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
        self.assertEqual(r["phase"], "assessment")
        self.assertEqual(r["followup"], "")
        self.assertIn("面诊", r["summary"])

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
                "phase": "ask",
            },
        ]

        def model(messages, *_):
            self.assertEqual(
                [m["role"] for m in messages],
                ["system", "user", "assistant", "user", "assistant", "user"],
            )
            self.assertIn("半夜醒", messages[2]["content"])
            return {
                "urgency": "uncertain",
                "phase": "ask",
                "impression": "偏向睡眠维持困难。",
                "principle": "还要区分虚烦与痰热。",
                "basis": "夜间醒后难以再睡。",
                "next_step": "记录夜醒和日间影响。",
                "question": "白天精神好吗？",
            }

        r = self.ask("不能", online=False, personalize=True, history=hist, model=model)
        self.assertEqual(r["phase"], "assessment")
        self.assertEqual(r["followup"], "")
        self.assertIn("记录夜醒", r["summary"])

    def test_early_exit_and_poor_evidence(self):
        for text in ("我总觉得不舒服", "我最近睡不好"):
            r = self.ask(text, online=False, finalize=True)
            self.assertEqual(r["phase"], "assessment")
            self.assertFalse(r["followup"])
            self.assertTrue(r["summary"])
        r = self.ask("饭后反酸，躺下更明显", online=False)
        self.assertEqual(r["phase"], "assessment")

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
                "question": "白天困吗？",
            }

        r = self.ask("困", history=hist, online=False, personalize=True, model=repeat)
        self.assertEqual(r["phase"], "assessment")
        self.assertFalse(r["followup"])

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
            ("入睡难，白天乏力，晚上心烦，还有吞咽困难", False),
        ]:
            with self.subTest(patient=patient):
                r = self.ask(patient, online=False, finalize=True)
                self.assertEqual("酸枣仁汤" in r["summary"], expected)
                if expected:
                    self.assertEqual(r["claims"][-1]["quote"], row["text"])
        self.lib.read.return_value = []
        self.assertNotIn(
            "酸枣仁汤", self.ask("失眠心烦疲倦", online=False, finalize=True)["summary"]
        )

    def test_extended_quote_reaches_model_alongside_core(self):
        self.lib.extended_search.return_value = [
            {
                "text": "久不得眠。",
                "book": "扩展语料",
                "source": "local",
                "collection": "TCMOC",
            }
        ]

        def model(messages, *_):
            self.assertIn("久不得眠。", messages[-1]["content"])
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
        self.assertNotIn("model_status", r)
        self.assertIn("还需辨别虚实", r["summary"])

    def test_vague_swallowing_symptom_can_be_clarified_or_closed(self):
        case = "饭后反酸，吞咽时有点不适"
        r = self.ask(case, online=False)
        self.assertIn("食物", r["followup"])
        r = self.ask(case, online=False, finalize=True)
        self.assertEqual(r["phase"], "assessment")
        self.assertIn("急诊", r["summary"])
        self.assertNotIn("方义参考", r["summary"])

    def test_cancellation(self):
        self.stop.set()
        with self.assertRaises(InterruptedError):
            self.ask("咳嗽")
