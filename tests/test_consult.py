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
        self.assertEqual(result["claims"][0]["quote"], "不得眠")
        self.assertEqual(result["web"], [ref])

    def test_offline_and_failed_web(self):
        fetch = Mock(side_effect=requests.Timeout)
        self.assertIn(
            "未联网", self.ask("饭后反酸", online=False, fetch=fetch)["web_status"]
        )
        fetch.assert_not_called()
        self.assertIn("未获得", self.ask("饭后反酸", fetch=fetch)["web_status"])

    def test_out_of_scope(self):
        r = self.ask("我总觉得不舒服")
        self.assertEqual(r["urgency"], "uncertain")
        self.lib.search.assert_not_called()

    def test_additional_information(self):
        r = self.ask("这几天睡不着\n补充：越来越严重", online=False)
        self.assertIn("面诊", r["followup"])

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

    def test_cancellation(self):
        self.stop.set()
        with self.assertRaises(InterruptedError):
            self.ask("咳嗽")
