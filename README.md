<p align="center"><img src="web/mark.svg" width="64" alt="AbcdE"></p>
<h1 align="center">AbcdE Agent</h1>
<p align="center"><strong>A Chinese-language symptom consultation assistant with classical and modern health sources</strong></p>
<p align="center"><a href="README.md">English</a> &nbsp; / &nbsp; <a href="README.zh-CN.md">简体中文</a></p>
<p align="center"><a href="#quick-start"><img src="https://img.shields.io/badge/Quick_start-Python_3.12-245640" alt="Quick start"></a> <a href="data/README.md"><img src="https://img.shields.io/badge/Corpus-8%2C455_passages-425b54" alt="8,455 passages"></a> <a href="evaluation/README.md"><img src="https://img.shields.io/badge/Evaluation-60_live_runs-476b68" alt="60 live runs"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/Code-AGPLv3%2B-555a55" alt="Code license"></a></p>

Describe a symptom in everyday Chinese, answer follow-up questions, and inspect the sources. The default consultation checks a limited set of warning signs, searches the local collection, and retrieves MedlinePlus information by topic. It offers educational guidance and care navigation. It has no clinical validation and cannot establish a diagnosis or prescribe treatment. Routine turns send the conversation and relevant excerpts to DeepSeek by default. MedlinePlus receives only mapped public topics. An installed TCMOC / ModelScope index is searched alongside the core corpus. The patient workspace supports browser-local conversations, local text-note import, cited answers, a symptom notebook and explicit export. Conversations and drafts survive reloads in the same browser profile. Clearing site data removes those records.

**🏡 Home page**

![AbcdE home page with the Start Consultation button](assets/welcome.png)

Model-assisted interviews include the earlier questions and replies. The model plans its remaining questions from the initial complaint and revises the plan after each answer. Each follow-up has clickable replies and accepts free text. The model can give an assessment as soon as the available details support one. The server enforces a maximum of five follow-ups. Later details update the assessment in the same conversation. The closing answer gives a provisional impression, supporting observations, traditional treatment principles and an actionable next step. When the reported clues match a verified classical passage, the answer also explains the formula in its historical context. Red flags take priority over completing an interview.

<a name="quick-start"></a>

## 🚀 Quick start

Requires **Python 3.12+**, SQLite with FTS5 (included with standard CPython builds), and a DeepSeek account for model-assisted answers. The complete primary corpus is included in the clone. On first launch the service downloads [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5), from its pinned ModelScope mirror, verifies all six files, and encodes all 8,455 core passages. Allow several minutes on CPU. For offline startup, point `ABCDE_BGE_MODEL_DIR` to an existing model directory containing the tokenizer, config and safetensors. Keep the model and the index cache under `ABCDE_HOME` available for later launches; the model directory can also be elsewhere.

```sh
git clone https://github.com/kz0321/AbcdE_Agent.git
cd AbcdE_Agent
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# PowerShell:
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/verify_corpus.py
```

For optional model synthesis and the research API, set `DEEPSEEK_API_KEY` **in the shell that starts the server**. For PowerShell 7 use `$env:DEEPSEEK_API_KEY = Read-Host -MaskInput 'DeepSeek key'`. In Bash use `read -rs DEEPSEEK_API_KEY && export DEEPSEEK_API_KEY`. Then:

```sh
python -m abcde
```

Open the **[AbcdE home page](http://127.0.0.1:8788/)** and select **开始问诊**, or visit the [consultation workspace](http://127.0.0.1:8788/consult/) directly. First launch builds an index from the published data. Set `ABCDE_HOME` to choose a cache drive; use `--port` to change the service port. The default model is `deepseek-flash`; `DEEPSEEK_MODEL` overrides it. Indexing and core retrieval run locally. A research request sends the question and retrieved passages to DeepSeek. Keep the service on loopback. The backend records tool names and outcomes, never hidden reasoning. Recent runs are held in server process memory. The browser saves conversations locally and supports cancellation.

**💬 Today's consultation**

![Today's consultation workspace with the symptom input and suggested prompts](assets/consult.png)

[Patient-query retrieval comparison](evaluation/symptom-benchmark.md) / [Consultation response](assets/consult-answer.png) / [Mobile layout](assets/consult-mobile.png)

## 📚 Corpus

| Collection | Distribution | Reader provenance |
|---|---|---|
| Eight Wikisource work trees | All 155 pinned revisions and 8,455 searchable passages in this repository | Book, section, passage ID, full text, permanent revision URL |
| TCMOC | Full upstream download and local indexing, all 701 source files locked by Git blob ID | Upstream file and pinned commit |
| ModelScope TCM pretraining corpus | Full local import of the 810,643,668-byte JSON; verified SHA-256 | Dataset, original record number, local segment; not attributed to a classical edition |

The eight digital witnesses are *Huangdi Neijing*, *Nanjing*, *Shennong Bencao Jing*, *Shanghan Lun*, *Jingui Yaolüe*, *Maijing*, *Wenbing Tiaobian*, and *Bencao Gangmu*. Completeness refers to the specified source snapshots. Historical editions and transcription quality vary.

The verified extended build indexes **112,975 TCMOC passages** and **402,704 ModelScope passages from 67,234 records**. Together the three collections provide 524,134 source-specific segments. Overlap between witnesses is retained. [Build inventory](data/build-report.json) · [Live extended-source check](evaluation/extended-check.json)

```sh
# Optional full-source build. Use a drive with several GB free.
python scripts/fetch_extended.py
```

The build creates BM25 and BGE indexes for both full collections. If you already have `extended.sqlite`, run `python -m abcde.extended` with the same `ABCDE_HOME` to add the hybrid indexes without downloading the corpus again. The command also resumes interrupted BGE encoding. The workbench uses the extended collections once both indexes are ready.

## ⚙️ How it works

1. **Search.** The core and extended indexes combine SQLite FTS5 BM25 over normalized Chinese bigrams with local **BAAI/bge-small-zh-v1.5** embeddings (normalized CLS vectors). Reciprocal rank fusion merges lexical and dense rankings within the selected search scope. Citations retain their original text and source links.
2. **Inspect.** The bounded DeepSeek tool loop can look up a bilingual alias, search again with a narrower query, or open a source passage and its neighbors in the same wiki page. Explicitly named core works constrain the final sources. Each step is visible in the workbench.
3. **Verify.** Each returned claim must carry an observed source ID and an exact, contiguous quote from that passage. Invalid references trigger a repair or an abstention. This checks provenance and exact quotation; interpreting historical texts and assessing clinical assertions require independent expertise.

## 📊 Historical literature-mode evaluation (LSA release)

Twenty documented questions were run in three modes against the same core corpus and model. These are a small project-authored evaluation, separate from the literature archive.

| Mode | Expected source passage(s) among final citations, 16 answerable | Abstained on 4 absent questions |
|---|---:|---:|
| Single retrieval | 10 / 16 | 4 / 4 |
| Single retrieval with term expansion | 14 / 16 | 4 / 4 |
| Multi-step agent | 14 / 16 | 4 / 4 |

The multi-step run used more calls and did not exceed term expansion on the aggregate marker score. [Questions, metric definitions and failure cases](evaluation/README.md) · [All 60 live traces](evaluation/results.json)

## 🧪 Reproduce

```sh
python -m unittest discover -s tests -v
python -m evaluation.run    # billed provider calls; writes evaluation/results.json
```

For browser acceptance, install Playwright separately, run `python -m playwright install chromium`, start the server, and run `python scripts/check_consult_ui.py`. This exercises the patient workspace, real retrieval, outbound-data disclosure and failure handling. The same script accepts a desktop browser executable and the [desktop-agent-ui](https://github.com/Ludi-Herry/desktop-agent-ui) clipping audit.

This repository is the **2026 open-source reconstruction** of AbcdE. Its retrieval pipeline, published corpus and historical release evaluation are documented separately. [Code license](LICENSE) · [Data licenses](data/README.md) · [Upstream credits](THIRD_PARTY_NOTICES.md)
