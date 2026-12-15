# AbcdE corpus

The core corpus is shipped **in full**. `originals.jsonl.gz` contains the complete source wikitext of each selected page revision. `passages.jsonl.gz` contains its searchable reading text. `sources.json` records the work, page, revision, permanent URL, source SHA-256 and passage count. IDs use `revision-paragraph`. The snapshot covers the root and all main-namespace subpages under each of the eight named works at collection time. Page trees can contain alternate editions, incomplete transcriptions and contents pages. It is an archive of these digital witnesses, not a critical edition.

**Attribution and license.** Original transcriptions and editorial markup by [Chinese Wikisource contributors](https://zh.wikisource.org/). Each permanent source URL leads to the revision and its page history (作者与贡献者). Text as distributed here is under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); extraction, paragraph regrouping and retrieval annotations by AbcdE. Preserve attribution, revision links and the same license when redistributing the text. Ancient underlying works and modern digital transcriptions have distinct provenance. Known editorial and navigation material is removed from the search derivative. Full revision sources are retained separately.

`terms.tsv` is a hand-curated search aid, not a clinical ontology or an assertion of exact equivalence across historical works. Columns contain classical form, modern search form, English search term and an editorial note. Homonyms and broad English glosses require source inspection. Original AbcdE terminology annotations and release evaluation files are provided under CC BY 4.0.

## Extended local collections

* [TCMOC](https://github.com/lab99x/tcmoc) — every TXT and Markdown file under `books/` at the commit in `tcmoc-lock.json`. That manifest contains the Git blob ID for **every** file. No repository-wide redistribution license was identified. The downloader collects source files from upstream into the user's own archive.
* [ModelScope TCM pretraining corpus](https://www.modelscope.cn/datasets/joshuaHe/tcm_pretrain_corpus) — every record in `tcm_pretrain_corpus_processed.json`, SHA-256 `0e6021b2ef6b18d7a1c5d391806a8c8ddfcd97bf4955eebdc49b881c4ff4fcd7`. The dataset card lists Apache-2.0. Record-level bibliographic information is limited. The UI identifies these as modern records and includes ordinal record numbers, never inventing book or page provenance.

Run `python scripts/fetch_extended.py` to build both collections. Alternatively pass existing files to `python scripts/build_extended.py --tcmoc PATH --modern FILE`. Both input inventories are verified before a completed database replaces the previous one. For an existing `extended.sqlite`, run `python -m abcde.extended` to build or resume its BM25 and BGE indexes. `ABCDE_HOME` selects the index location. Leave room for the SQLite corpus, the BM25 index and about 1 GiB of 512-dimensional float32 vectors. The workbench uses reciprocal rank fusion within the selected search scope and sends relevant excerpts to the configured DeepSeek account for synthesis.

## Reproduction

`python scripts/verify_corpus.py` checks all original texts and paragraph IDs against the locked snapshot without accessing the network. `python scripts/build_corpus.py` rebuilds from its pinned revisions; template expansion on a live wiki can evolve independently. Use `--refresh` only to create a new snapshot. Evaluation questions live in the separate `evaluation/` directory.
