import threading
import unittest

from abcde.agent import research
from abcde.library import Library
from scripts.verify_corpus import verify


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library()

    def test_default_core_encoder(self):
        info = self.lib.encoder.info
        self.assertEqual(info["model"], "BAAI/bge-small-zh-v1.5")
        self.assertEqual(self.lib.encoder.vectors.shape, (len(self.lib.rows), 512))
        self.assertEqual(info["method"], "BM25 + BGE-zh + RRF")
        self.assertFalse(hasattr(self.lib, "vectorizer"))

    def test_full_snapshot(self):
        verify()

    def test_english_alias_and_book_filter(self):
        self.assertIn("人參", {x["term"] for x in self.lib.lookup("ginseng")})
        hits = self.lib.search("人參 人銜 鬼蓋", 5, book="神农本草经")
        self.assertTrue(any("人銜" in x["text"] for x in hits))
        self.assertTrue(all(x["book"] == "神農本草經" for x in hits))

    def test_read_does_not_cross_page(self):
        first = self.lib.describe(0)
        self.assertTrue(
            all(p["page"] == first["page"] for p in self.lib.read(first["id"]))
        )

    def test_bad_citation_cannot_escape(self):
        def fabricated(*args):
            return {
                "action": "answer",
                "claims": [
                    {
                        "claim": "unverified",
                        "quote": "a fabricated quote",
                        "id": "missing",
                    }
                ],
            }

        result = research(
            self.lib, "查证原文", lambda _: None, threading.Event(), model=fabricated
        )
        self.assertEqual(result["status"], "abstained")

    def test_cancellation_prevents_call(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(InterruptedError):
            research(
                self.lib,
                "查证",
                lambda _: None,
                stop,
                model=lambda *args: self.fail("unexpected model call"),
            )
