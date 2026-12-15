import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from abcde.agent import research
from abcde.extended import ExtendedIndex, build, index_dir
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

    def test_extended_retrieval_resumes_and_fuses_bm25_with_bge(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "extended.sqlite"
            with closing(sqlite3.connect(source)) as db:
                db.executescript("""
                    CREATE TABLE passages(collection,title,section,text,source);
                    CREATE TABLE stats(name,documents,passages);
                    INSERT INTO stats VALUES ('TCMOC',1,2), ('ModelScope',2,2);
                    INSERT INTO passages VALUES
                      ('TCMOC','甲','一','失眠时容易醒。','source-1'),
                      ('TCMOC','乙','一','整夜未能安睡。','source-2'),
                      ('ModelScope','丙','一','失眠者睡眠不佳。','source-3'),
                      ('ModelScope','丁','一','天气晴朗。','source-4');
                """)
            encoder = Mock(
                signature="test",
                device="cpu",
                info={"dimensions": 2},
                **{"embed_query.return_value": np.array([1, 0], dtype="float32")},
            )
            encoder.encode.side_effect = [
                np.array([[0.8, 0.6], [1, 0]], dtype="float32"),
                InterruptedError(),
                np.array([[0.9, 0.43], [0, 1]], dtype="float32"),
            ]
            directory = index_dir(source, encoder)
            with patch("abcde.extended.CHUNK_SIZE", 2):
                with self.assertRaises(InterruptedError):
                    build(source, encoder)
                self.assertFalse((directory / "ready.json").exists())
                build(source, encoder)
            self.assertEqual(encoder.encode.call_count, 3)
            index = ExtendedIndex(source, directory, encoder)

            ranked = index.search("失眠", 3, dense_query="总是睡不着")
            self.assertEqual({row[0] for row in ranked}, {1, 2, 3})
            self.assertIn(ranked[0][0], (1, 3))
            self.assertEqual(ranked[-1][0], 2)
            encoder.embed_query.assert_called_once_with("总是睡不着")
            self.assertEqual(
                [row[0] for row in index.search("失眠", 4, "ModelScope")], [3]
            )
            del index
