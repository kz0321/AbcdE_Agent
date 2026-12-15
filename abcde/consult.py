"""Patient intake. Local evidence retrieval, public topic lookup and contextual model synthesis."""

import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

from .interview import (
    CHEST_SITE,
    CHEST_TIMING_QUESTION,
    PAIN_LOCATION_QUESTION,
    QUESTION_COUNT,
    REVIEW_QUESTION,
    SWALLOW_FLOW_QUESTION,
    THROAT_SITE,
    combines_pain_sites,
    local,
    local_options,
)
from .library import norm

# Input aliases, local literature terms, public MedlinePlus topic, TCM interview, next question.
TOPICS = [
    (
        "(?:很久|好久).{0,4}睡着|睡不着|睡不著|失眠|睡不好|睡不踏实|易醒|早醒|难入睡|入睡难",
        "不寐 不得眠",
        "insomnia",
        "中医问诊常用“不寐”描述入睡或维持睡眠困难；还要区分入睡慢、夜间易醒和早醒。",
        "大约持续几周？每周几晚？白天是否困倦，最近是否开始服药或增加咖啡因？",
    ),
    (
        "排便难|便秘|大便干|大便硬|解不出|拉不出|解一次大号|排不出大便",
        "大便难 大便秘",
        "constipation",
        "中医问诊会区分大便干硬与便意明显却无力排出。两者需要追问的伴随症状不同。",
        "上次排便是什么时候？能排气吗？有没有腹痛、呕吐或血便？",
    ),
    (
        "反酸|烧心|酸水|嘴里冒酸",
        "吞酸 吐酸",
        "gerd",
        "这类主诉可从中医所说的“吞酸”问起，尤其要了解与进食、平卧和嗳气的关系。",
        "持续多久了？是餐后或躺下更明显吗？有没有吞咽困难、黑便或体重下降？",
    ),
    (
        "耳鸣|耳朵.{0,5}嗡|耳.{0,3}响声",
        "耳鸣 耳中鸣",
        "tinnitus",
        "耳中持续有声可归入“耳鸣”主诉；起病快慢、单侧或双侧以及听力变化对就医判断很重要。",
        "是一边还是两边？听力有没有突然下降？如有突发听力下降，请今天就医。",
    ),
    (
        "眩晕|头晕|眼前.{0,8}转|天旋地转",
        "目眩 头眩",
        "dizzinessandvertigo",
        "“眩晕”问诊先要区分天旋地转、站起时发黑和走路不稳。",
        "每次多久？是否随体位变化？有新发的言语不清、肢体无力或走路困难吗？",
    ),
    (
        "咳嗽|咳痰|一直咳|干咳",
        "咳嗽 咳逆",
        "cough",
        "中医问诊会进一步区分干咳和有痰的咳嗽，并了解昼夜变化。",
        "咳了几天？有没有发热、喘、胸痛或咳血？",
    ),
    (
        "肚子胀|腹胀|肚子鼓|肚子.{0,4}咕噜",
        "腹满 肠鸣",
        "gas",
        "中医问诊常从“腹满”“肠鸣”区分胀感和肠鸣音，再问与饮食和排便的关系。",
        "是餐后更明显吗？排便或排气后会缓解吗？有无持续腹痛或呕吐？",
    ),
    (
        "拉肚子|腹泻|便稀|稀便|水样便",
        "泄泻 下利",
        "diarrhea",
        "中医常从“泄泻”问起，需了解次数、便质、腹痛和饮食变化。",
        "一天几次？还能喝水、正常小便吗？是否发烧或便中有血？",
    ),
    (
        "恶心|想吐|作呕|吐了|呕吐|干呕",
        "呕吐 干呕",
        "nauseaandvomiting",
        "中医问诊会辨别只有恶心、干呕还是确实吐出食物，并询问与进食的关系。",
        "持续多久了？能留住水吗？有没有剧烈腹痛或呕血？",
    ),
    (
        "鼻塞|鼻子堵|鼻子不通|鼻子.{0,2}堵",
        "鼻塞 鼻窒",
        "rhinitis",
        "中医问诊会区分单侧或双侧鼻塞，并询问鼻涕、气味变化与发作时段。",
        "持续多久了？是否伴面部疼痛、发热、喷嚏或眼睛发痒？",
    ),
    (
        "头痛|头疼|脑袋疼",
        "头痛 头风",
        "headache",
        "“头痛”问诊通常要了解部位、性质、诱因和伴随症状。",
        "是新出现的吗？多快达到最痛？有没有发热、颈部僵硬或肢体无力？",
    ),
    (
        "睡着.{0,12}汗|夜里.{0,6}出汗|盗汗|坐着.{0,5}出汗|也会冒汗",
        "盗汗 自汗",
        "sweat",
        "中医问诊会区分睡着后出汗和清醒时不活动也出汗。出汗并非某一证型独有。",
        "是夜间为主吗？最近有发热、体重下降或新用药吗？",
    ),
    (
        "叹.{0,3}气|长吁短叹",
        "太息 善太息",
        "stress",
        "反复叹气可从古籍所说的“太息”问起；还需区分心情变化和呼吸不畅。",
        "在休息或活动时更明显？是否真的觉得气不够用？",
    ),
    (
        "容易饿|很快又饿|总是饿",
        "善饥 消谷",
        "bloodglucose",
        "中医问诊会记录饮食后多久又有饥饿感。还需留意口渴、尿量和体重，以便医生判断是否需要检查血糖。",
        "最近体重有变化吗？有没有比往常更口渴、小便更多？",
    ),
    (
        "口苦|嘴里发苦|嘴巴苦",
        "口苦 口中苦",
        "tasteandsmelldisorders",
        "中医会把口苦连同进食时间、反酸和口干一起询问，单凭口苦不能判断病因。",
        "是清晨还是餐后明显？最近有反酸、口腔不适或新用药吗？",
    ),
    (
        "手脚.{0,4}(?:凉|冰冷)|手.{0,5}脚.{0,5}冰凉",
        "手足冷 手足寒",
        "raynaudsdisease",
        "手脚发冷需要先区别遇冷后的短暂变化和持续、单侧的异常；不能据此直接判断为阳虚。",
        "两侧是否对称？指尖是否变白、变紫或疼痛？",
    ),
    (
        "嘴巴.{0,4}干|口干|舌头.{0,3}干",
        "口干 舌燥",
        "drymouth",
        "中医问诊会把口干与实际饮水量、是否夜间更重分别记录，也需了解药物影响。",
        "最近用药、饮水或尿量有什么变化？",
    ),
]
URGENT = re.compile(
    r"(?:水|口水|唾液)(?:也|都)?(?:完全)?(?:咽不下|吞不下)|(?:无法|不能)(?:吞咽|咽下|吞下)(?:口水|唾液|水)|喘不过气|呼吸困难|透不过气|无法呼吸|说不出整句|嘴唇发紫|口角歪|半边.{0,5}(?:无力|麻木)|(?:突然|突发).{0,8}(?:说不清|言语不清|无力|剧烈头痛)|雷击样头痛|昏迷|失去意识|呕血|吐血|大量出血|要自杀|想自杀|cannot breathe|can't breathe"
)
CHEST_PAIN = re.compile(
    r"胸痛|胸疼|(?:胸口|胸部|胸骨后|胸前|心口)[^，。；！？,.!?;]{0,8}?(?:疼|痛|压|紧|闷)|chest pain"
)
SWALLOW_WHEN = r"(?:(?:吞咽|咽东西|咽食物|咽下去|吞东西|吞下去|咽口水)(?:的时候|时)|一(?:吞咽|咽|吞)(?:就|便)|(?:吃东西|喝水)往下咽时)"
SWALLOW_LINKED_CHEST = re.compile(
    rf"(?<![不没]){SWALLOW_WHEN}[，,]?\s*(?:(?:{THROAT_SITE})(?:或|或者|和|、|还是))?"
    rf"(?:觉得|感觉|会|才|就|有点|有些|又|也|都|\s)*(?P<chest>胸痛|胸疼|{CHEST_SITE}(?:里面|里|有点|有些|明显|会|就|才|都|也|发|刺|灼|\s)*(?:疼|痛))"
    rf"|(?P<only>{CHEST_SITE})(?:只|仅)(?:在)?(?:吞咽|咽东西|咽下去)(?:的)?(?:时候|时)?(?:才|会|就)?(?:疼|痛)"
)
SWALLOW_ONLY_PAIN = re.compile(
    rf"(?<![不没]){SWALLOW_WHEN}[^。！？；，、,.!?;]{{0,16}}(?:疼|痛|不适|灼)"
)
SEVERE_CHEST = re.compile(
    r"(?:胸痛|胸口痛|胸口疼).{0,5}(?:剧烈|难忍)|(?:剧烈|难忍)的?(?:胸痛|胸口痛|胸口疼)|胸口.{0,5}(?:压榨|压迫感|被压住)"
)
NEG = re.compile(
    r"(?:没有|没出现|没觉得|无|否认|并无|未出现|不伴|不觉得|不|没)(?:明显|持续|任何)?$"
)


def affirmed(pattern, text):
    return any(
        not NEG.search(text[max(0, m.start() - 8) : m.start()])
        for m in re.finditer(pattern, text)
    )


def chest_triage(text):
    """Distinguish explicitly swallow-triggered pain from standalone chest symptoms."""
    linked = {
        match.start("chest" if match.group("chest") else "only")
        for match in SWALLOW_LINKED_CHEST.finditer(text)
    }
    for match in CHEST_PAIN.finditer(text):
        following = text[match.end() :]
        if re.match(
            r"[，, ]*(?:只|仅)(?:在)?(?:吞咽|咽东西|咽下去)(?:时|的时候)", following
        ):
            linked.add(match.start())
        if NEG.search(text[max(0, match.start() - 8) : match.start()]) or re.search(
            r"(?:不|没|没有)(?:会|觉得|明显)?(?:疼|痛|压|紧|闷)$", match.group()
        ):
            continue
        if match.start() not in linked:
            return True, bool(linked)
    urgent_with_swallowing = bool(linked) and affirmed(
        r"冒冷汗|明显气促|快晕倒|疼得厉害|(?:不吞咽(?:时|的时候)?|平时|静坐时|活动时|运动时|走路时)(?:也|仍|还)(?:会)?(?:疼|痛|闷|紧)",
        text,
    )
    return affirmed(SEVERE_CHEST, text) or urgent_with_swallowing, bool(linked)


def triage_context(history, text):
    # A short location answer inherits the trigger of the immediately preceding question.
    entries = [(turn["patient"], turn["followup"]) for turn in history]
    entries.append((text, ""))
    replies = []
    previous = ""
    for patient, followup in entries:
        reply = norm(patient).strip()
        if previous == PAIN_LOCATION_QUESTION:
            site = re.fullmatch(
                r"(?:在|就是)?(胸口|胸骨后|喉咙|嗓子)(?:会)?(?:疼|痛)?[。！]?", reply
            )
            if site:
                reply = f"吞咽时{site[1]}疼"
            elif re.fullmatch(
                r"(?:两个地方|两处)(?:都)?(?:会)?(?:疼|痛)[。！]?", reply
            ):
                reply = "吞咽时喉咙疼；吞咽时胸口疼"
        replies.append(reply)
        previous = norm(followup)
    return "；".join(replies)


def web_topic(topic):
    # Fixed vocabulary only; prefer the exact MedlinePlus topic URL when available.
    query = {
        "raynaudsdisease": "cold hands",
        "bloodglucose": "blood glucose",
        "sweat": "sweat",
        "gerd": "gastroesophageal reflux",
        "talkingwithyourdoctor": "talking with your doctor",
        "dizzinessandvertigo": "dizziness and vertigo",
        "nauseaandvomiting": "nausea and vomiting",
    }.get(topic, topic)
    url = "https://wsearch.nlm.nih.gov/ws/query?" + urlencode(
        {"db": "healthTopics", "term": query, "retmax": 3, "rettype": "brief"}
    )
    try:
        resp = requests.get(url, timeout=(3, 7))
        resp.raise_for_status()
        content = resp.content
    except requests.ConnectionError:
        # Some Windows networks negotiate this endpoint only with the native TLS stack.
        native = (
            Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "curl.exe"
        )
        if os.name != "nt" or not native.is_file():
            raise
        try:
            content = subprocess.run(
                [
                    str(native),
                    "-q",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    "12",
                    "--proto",
                    "=https",
                    url,
                ],
                check=True,
                capture_output=True,
                timeout=14,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).stdout
        except (subprocess.SubprocessError, OSError) as exc:
            raise requests.ConnectionError("Health source unavailable") from exc
    for doc in ET.fromstring(content).findall("./list/document"):
        url = doc.get("url", "")
        loc = urlsplit(url)
        if loc.scheme != "https" or loc.netloc != "medlineplus.gov":
            continue

        def field(key, doc=doc):
            raw = doc.findtext(f"content[@name='{key}']") or ""
            return " ".join(BeautifulSoup(raw, "html.parser").stripped_strings)

        title, summary = field("title"), field("FullSummary")
        if (
            title
            and summary
            and (loc.path == f"/{topic}.html" or query.lower() in title.lower())
        ):
            return {"title": title, "url": url, "excerpt": summary[:500]}
    return None


# Each reference points to an exact, dose-free sentence in the bundled edition.
# Both patient-reported clues are required before considering it for display.
FORMULAS = (
    (
        "insomnia",
        r"虚烦|心烦|烦躁",
        r"疲乏|乏力|劳累|疲倦",
        "2598887-31",
        "虛勞虛煩不得眠，酸棗仁湯主之。",
        "《金匮要略》谈到人疲乏、心里却烦得睡不安时，用酸枣仁汤来说明养血安神的思路。是否属于这种虚烦，还要结合用药和舌脉辨别。",
    ),
    (
        "constipation",
        r"干硬|干结|大便干|又干又硬",
        r"小便频|小便多|小便次数多",
        "2607901-92",
        "大便則鞕，其脾為約，麻子仁丸主之。",
        "《伤寒论》讲脾约，举的是麻子仁丸：大便干硬、兼小便较频时，辨的是津液不足以润肠。若便质偏软、主要是无力排出，辨治方向就不同。",
    ),
    (
        "gerd",
        r"嗳气|打嗝",
        r"胃脘.{0,3}(?:痞|堵|胀满)|胃里.{0,4}堵",
        "2607901-73",
        "心下痞鞕，噫氣不除者，旋覆代赭湯主之。",
        "《伤寒论》用旋覆代赭汤讲解胃脘痞堵、嗳气不止时的降逆思路。还要辨有无胃虚、痰阻，单凭酸水上涌不足以选方。",
    ),
    (
        "gas",
        r"恶心|干呕|呕吐",
        r"肠鸣|咕噜",
        "2598887-68",
        "嘔而腸鳴，心下痞者，半夏瀉心湯主之。",
        "《金匮要略》以半夏泻心汤说明呕、肠鸣与胃脘痞满同见时怎样调和中焦。胃脘有无痞满、是否属寒热错杂，是能否采用这一治法的分别。",
    ),
)

# Drug names come from fixed passages, with display excerpts that omit instructions for use.
LOW_BACK = (
    r"(?:腰(?:部|背|肌|椎|那块)?|下背部?)"
    r"(?:这几天|这两天|最近|一直|偶尔|有些|有点|有时|发|隐隐|老是|会){0,4}(?:酸|疼|痛)"
)
HERB_REFERENCES = (
    (
        None,
        (LOW_BACK,),
        "杜仲",
        "2666804-27",
        "腰膝痛，補中，益精氣，堅筋骨",
        "古籍记载与腰膝酸痛相关",
    ),
    (
        None,
        (
            LOW_BACK,
            r"(?:腰|下背|起床|早上|起身|弯腰|翻身)[^，。；]{0,8}(?:僵硬|僵直|发紧|紧绷)",
        ),
        "狗脊",
        "2688469-163",
        "腰背強，關機緩急",
        "古籍还提到腰背发僵这一类表现",
    ),
    (
        "insomnia",
        (),
        "酸枣仁",
        "2598887-31",
        "虛勞虛煩不得眠，酸棗仁湯主之。",
        "古籍记载的适用线索是虚烦难眠，还要分辨是否伴有心烦",
    ),
    (
        "constipation",
        (r"干硬|干结|大便干|又干又硬",),
        "火麻仁（麻子仁）",
        "2607901-92",
        "大便則鞕，其脾為約，麻子仁丸主之。",
        "古籍以麻子仁丸说明部分大便干硬的润肠思路",
    ),
    (
        None,
        (r"胃胀|腹胀|肚子胀|胃里.{0,4}堵", r"嗳气|打嗝|排气.*缓解"),
        "陈皮",
        "1491486-68",
        "橘皮寬膈降氣，消痰飲",
        "可用来了解胀满伴嗳气时的理气思路",
    ),
    (
        "drymouth",
        (r"口干|嘴巴.{0,4}干|舌头.{0,3}干",),
        "麦冬（麦门冬）",
        "2610123-40",
        "口乾，燥渴",
        "古籍把它和口干、燥渴一并记载",
    ),
    (
        "cough",
        (r"咳痰|咳嗽.{0,5}有痰|咳.{0,4}白痰",),
        "桔梗",
        "2688469-81",
        "消積聚痰涎",
        "可用来了解古籍中咳嗽有痰时的用药思路",
    ),
    (
        "rhinitis",
        (r"流鼻涕|鼻涕多|清鼻涕",),
        "辛夷",
        "2692639-66",
        "通鼻塞涕出",
        "古籍记载与鼻塞、流涕相关",
    ),
    (
        "nauseaandvomiting",
        (r"恶心|想吐|作呕|干呕",),
        "生姜",
        "2636043-113",
        "止嘔吐，去痰下氣",
        "古籍以它解释部分恶心、呕吐的和胃思路",
    ),
)

MEDICATION_CAUTION = (
    r"黑便|便血|咳血|怀孕|妊娠|孕期|哺乳|儿童|宝宝|婴儿|孩子|小朋友|未成年|"
    r"抗凝药|华法林|肝肾功能不全|肾衰|药物过敏|中药过敏|高烧|发高烧|"
    r"摔伤|车祸|会阴麻木|腿麻|腿无力|下肢无力|大小便失禁|大小便失控"
)


def latest_clue(pattern, patient):
    # A later explicit correction overrides an earlier report of the same clue.
    matches = list(re.finditer(pattern, patient))
    if not matches:
        return False
    last = matches[-1]
    before = patient[max(0, last.start() - 8) : last.start()]
    after = patient[last.end() : last.end() + 10]
    if (
        NEG.search(before)
        or before.endswith("不是")
        or re.search(r"不|没|无", last.group())
    ):
        return False
    return not re.match(r"(?:的说法|这个说法|这个描述)?(?:不准确|说错了|不对)", after)


def verified_reference(lib, pid, quote, label):
    for row in lib.read(pid):
        if row["id"] == pid and quote in row["text"]:
            return {"claim": label, "quote": quote, "evidence": row}
    return None


def formula_reference(lib, topics, patient):
    for topic, clue, companion, pid, quote, explanation in FORMULAS:
        if topic not in topics or not all(
            latest_clue(x, patient) for x in (clue, companion)
        ):
            continue
        claim = verified_reference(lib, pid, quote, "经典方义")
        if claim:
            return claim, explanation
    return None


def herb_references(lib, topics, patient, claims):
    notes = []
    for topic, cues, name, pid, quote, explanation in HERB_REFERENCES:
        if (topic and topic not in topics) or not all(
            latest_clue(cue, patient) for cue in cues
        ):
            continue
        claim = verified_reference(lib, pid, quote, f"药材出处 · {name}")
        if not claim:
            continue
        citation = next(
            (
                i
                for i, item in enumerate(claims, 1)
                if item["evidence"].get("id") == pid and item["quote"] == quote
            ),
            None,
        )
        if citation is None:
            claims.append(claim)
            citation = len(claims)
        notes.append(f"{name}（{explanation}） [L{citation}]")
        if len(notes) == 2:
            break
    return notes


def excerpt(rows, terms, *, semantic=False):
    for row in rows:
        raw = row["text"]
        normalized = norm(raw)
        for term in terms.split():
            pos = normalized.find(term)
            if pos < 0:
                continue
            # Recheck after conversion in case a normalization changed the offsets.
            quote = raw[max(0, pos - 30) : pos + len(term) + 65].strip()
            if term in norm(quote):
                return {"claim": "文献摘录", "quote": quote, "evidence": row}
    if semantic and rows:
        row = rows[0]
        return {
            "claim": "检索候选",
            "quote": row["text"].strip(),
            "evidence": row,
        }
    return None


def consult(
    lib,
    text,
    emit,
    stop,
    online=True,
    extended=False,
    fetch=None,
    personalize=False,
    model=None,
    history=(),
    finalize=False,
):
    start = time.monotonic()

    def event(tool, detail):
        if stop.is_set():
            raise InterruptedError
        emit(
            {
                "type": "tool",
                "tool": tool,
                "detail": detail,
                "seconds": round(time.monotonic() - start, 2),
            }
        )

    # Evaluate each turn separately before retrieval or any outbound connection.
    legacy_replies = 0
    if not history and "\n补充：" in text:
        *previous, text = text.split("\n补充：")
        legacy_replies = len(previous)
        history = [
            {"patient": v, "summary": "", "followup": "", "phase": "ask"}
            for v in previous
        ]
    # The last conclusion closes its own budget without discarding the history.
    boundary = next(
        (
            i
            for i in range(len(history) - 1, -1, -1)
            if history[i].get("phase") in ("assessment", "urgent")
        ),
        -1,
    )
    cycle = history[boundary + 1 :]
    reopened = bool(history and not cycle and history[-1].get("phase") == "assessment")
    answered = legacy_replies or sum(bool(t["followup"]) for t in cycle)
    finish = answered >= QUESTION_COUNT
    q = norm("；".join([t["patient"] for t in history] + [text]))
    # Never scan assistant questions as if the patient had endorsed their symptoms.

    event("triage", "检查明确提到的危险信号")
    prior = norm(history[-1]["followup"]) if history else ""
    yes = bool(re.fullmatch(r"(?:是|有|有的|是的|对|会)[。！! ]*", norm(text).strip()))
    reported = triage_context(history, text)
    chest_urgent, swallow_chest = chest_triage(reported)
    prior_chest_urgent, prior_swallow_chest = chest_triage(
        prior.replace("有没有", "有")
    )
    positive_reply = (
        yes
        and (prior_chest_urgent or bool(URGENT.search(prior)))
        and not re.search(r"还是|或|(?<!有)没有|不伴", prior)
    )
    abrupt_headache = (
        "头痛" in prior
        and "最痛" in prior
        and bool(re.search(r"瞬间|一瞬|立刻|突然|几秒|一秒", text))
    )
    if chest_urgent or affirmed(URGENT, reported) or positive_reply or abrupt_headache:
        return {
            "status": "consult",
            "urgency": "urgent",
            "phase": "urgent",
            "summary": (
                "胸痛或明显气促可能涉及心脏、肺部急症。"
                if re.search(r"胸痛|胸口|气促|喘不过气|呼吸困难", q)
                else "这些表现首先需要排查急症。"
            )
            + "若症状正在发生、刚发生或反复出现，请立即联系当地急救（中国大陆拨 120），不要独自驾车，也不要等待在线辨证。",
            "followup": "",
            "claims": [],
            "web": [],
            "web_status": "已跳过检索，优先求助。",
        }
    matched = [t for t in TOPICS if affirmed(t[0], q)]
    question_history = history
    if boundary >= 0:
        focus = norm("；".join([t["patient"] for t in cycle] + [text]))
        matched.sort(key=lambda t: not affirmed(t[0], focus))
        earlier = norm("；".join(t["patient"] for t in history[: boundary + 1]))
        if matched and not affirmed(matched[0][0], earlier):
            # An answer about an earlier symptom may not apply to the new one.
            question_history = cycle
    matched = matched[:2]
    claims, web = [], []
    plans = [(t[1], t[2]) for t in matched] or [(q[:240], "talkingwithyourdoctor")]
    for terms, topic in plans:
        passages = lib.search(terms, 6, dense_query=q)
        event("search", f"核心馆藏 BM25 + 中文 BGE / {len(passages)} 个候选段落")
        claim = excerpt(passages, terms)
        if claim:
            claims.append(claim)
        if extended:
            hits = lib.extended_search(terms, 6, dense_query=q)
            claim = excerpt(hits[:1], terms, semantic=True)
            if claim:
                claims.append(claim)
            event(
                "extended",
                f"TCMOC / ModelScope 扩展馆藏 BM25 + 中文 BGE / {len(hits)} 个候选段落"
                if lib.extended_index is not None
                else "扩展馆藏的混合索引尚未就绪，仅使用核心馆藏",
            )
        if online:
            try:
                ref = (fetch or web_topic)(topic)
            except (requests.RequestException, ET.ParseError):
                ref = None
            if ref:
                web.append(ref)
            event(
                "web",
                "MedlinePlus / "
                + (topic if matched else "通用问诊沟通资料")
                + (" / 已读取" if ref else " / 未获得可用页面"),
            )
    phase, summary, plan = local(matched, history, text, finish, question_history)
    current = norm(text)
    current_swallow_chest = chest_triage(current)[1]
    uncertain_location = (combines_pain_sites(current) and current_swallow_chest) or (
        yes and prior_swallow_chest and combines_pain_sites(prior)
    )
    confirmed_swallow_chest = any(
        chest_triage(reply)[1] and not combines_pain_sites(reply)
        for reply in reported.split("；")
    )
    only_with_swallowing = confirmed_swallow_chest and bool(
        (
            current_swallow_chest
            and re.search(r"(?:只|仅)(?:有|在)?(?:吞咽|咽东西|咽下去)", current)
        )
        or (
            prior == CHEST_TIMING_QUESTION
            and re.fullmatch(r"(?:没有|不会|不疼|不会疼)[。！ ]*", current)
        )
    )
    finish = finish or only_with_swallowing
    swallowing_difficulty = affirmed(r"吞咽困难|咽不下|吞不下|食物.{0,8}卡", reported)
    swallowing = (
        uncertain_location
        or swallow_chest
        or affirmed(
            SWALLOW_ONLY_PAIN.pattern
            + r"|吞咽(?:时)?(?:有点|有些|明显)?(?:困难|不适|疼痛)|食物.{0,5}卡",
            reported,
        )
    )
    used_questions = {turn["followup"] for turn in history}
    priority_question = ""
    if not finish:
        if uncertain_location and PAIN_LOCATION_QUESTION not in used_questions:
            priority_question = PAIN_LOCATION_QUESTION
        elif CHEST_TIMING_QUESTION not in used_questions and (
            (
                confirmed_swallow_chest
                and not uncertain_location
                and not re.search(r"只在吞咽|只有吞咽|仅在吞咽", current)
            )
            or (prior == PAIN_LOCATION_QUESTION and affirmed(CHEST_SITE, current))
        ):
            priority_question = CHEST_TIMING_QUESTION
    unclear_swallowing = (
        swallowing
        and not swallow_chest
        and not swallowing_difficulty
        and not re.search(THROAT_SITE, q)
    )
    swallowing_warning = (
        confirmed_swallow_chest or swallowing_difficulty or unclear_swallowing
    )
    if swallowing:
        if only_with_swallowing:
            summary = "你说只有吞咽时胸口疼。若反复出现或越来越疼，尽快安排面诊，把这条线索告诉医生，看看是否需要检查食管。"
        elif confirmed_swallow_chest and not uncertain_location:
            summary = "你说胸口疼跟吞咽有关系。要是这几天反复出现，或者越来越难咽，尽快安排面诊查清楚。"
        if priority_question:
            summary = (
                "咽下去会疼，我们先把位置弄清楚。"
                if priority_question == PAIN_LOCATION_QUESTION
                else "胸口的痛和吞咽有没有关系，会影响接下来怎么处理。"
            )
            plan.insert(0, priority_question)
        elif (
            unclear_swallowing
            and not finish
            and SWALLOW_FLOW_QUESTION not in used_questions
        ):
            plan.insert(0, SWALLOW_FLOW_QUESTION)
        if not priority_question and swallowing_warning:
            summary += "\n\n吞咽时若觉得食物卡住、越来越难下咽，请尽快看消化科；若水或口水也咽不下，请立即急诊。"
    if reopened and not finish and not plan:
        plan = [REVIEW_QUESTION]
    plan = plan[: QUESTION_COUNT - answered] if not finish else []
    if not plan:
        phase, finish = "assessment", True
    followup = plan[0] if plan else ""
    result = {
        "status": "consult",
        "urgency": "prompt"
        if only_with_swallowing
        else ("undetermined" if matched else "uncertain"),
        "phase": phase,
        "summary": summary,
        "followup": followup,
        "claims": claims,
        "web": web,
        "web_status": (
            "未匹配到具体症状主题，联网来源仅用于整理问诊线索。"
            if web and not matched
            else "已读取公开健康资料，供了解相关症状。"
            if web and len(web) == len(matched)
            else "部分健康资料未取回；请勿将来源缺失理解为风险较低。"
            if web
            else "未获得可用的联网资料，当前仅提供本地信息。"
            if online
            else "本次未联网。"
        ),
    }

    if not finish:
        result.update(
            followup_number=answered + 1,
            followup_total=QUESTION_COUNT,
            options=local_options(followup),
            plan=plan,
        )

    guidance = ""
    if personalize and not priority_question and not only_with_swallowing:
        from .patient_model import synthesize

        event("model", "整理主诉、追问及本次可用资料")
        try:
            obj = synthesize(
                text,
                result,
                stop,
                history=history,
                finish=finish,
                reopened=reopened,
                unclear_swallowing=unclear_swallowing,
                swallow_chest=swallow_chest,
                **({"call": model} if model else {}),
            )
        except (ValueError, requests.RequestException, TypeError, IndexError, KeyError):
            result["model_status"] = "模型未返回可用结果，以下仅为本地提示。"
        else:
            if obj["urgency"] == "emergency":
                result.update(
                    phase="urgent",
                    urgency="urgent",
                    summary="请立即联系当地急救（中国大陆拨 120），不要独自驾车。\n\n"
                    + obj["impression"]
                    + " "
                    + obj["basis"],
                    followup="",
                    claims=[],
                    web=[],
                )
            else:
                guidance = obj.get("formula_guidance", "").strip()
                phase = obj["phase"]
                prefix = "建议尽快面诊。" if obj["urgency"] == "prompt" else ""
                parts = [obj["impression"]]
                if phase == "ask" and (obj["urgency"] == "prompt" or swallowing):
                    parts.append(obj["next_step"])
                if phase == "assessment":
                    parts.extend(
                        [
                            obj["basis"],
                            obj["principle"],
                            (
                                prefix
                                if prefix
                                and not re.search(
                                    "面诊|就医|就诊|急诊|门诊", obj["next_step"]
                                )
                                else ""
                            )
                            + obj["next_step"],
                        ]
                    )
                if swallowing_warning and not re.search(
                    "吞咽|下咽|咽不下|卡住", obj["next_step"]
                ):
                    parts.append(
                        "吞咽时若有食物卡住感，请尽快看消化科；连水或唾液都咽不下时立即急诊。"
                    )
                result.update(
                    phase=phase,
                    urgency=obj["urgency"],
                    summary="\n\n".join(parts),
                    followup=obj["question"].strip() if phase == "ask" else "",
                    options=obj["options"],
                    plan=obj["plan"],
                )
    if result["phase"] != "ask":
        for key in ("followup_number", "followup_total", "options", "plan"):
            result.pop(key, None)
    if result["phase"] != "assessment":
        return result

    can_show_references = (
        result["urgency"] in ("uncertain", "undetermined")
        and not swallowing
        and not affirmed(MEDICATION_CAUTION, q)
    )
    topics = {t[2] for t in matched}
    ref = formula_reference(lib, topics, q) if can_show_references else None
    if ref:
        claim, explanation = ref
        claims.append(claim)
        advice = f"{explanation} [L{len(claims)}]"
    elif not can_show_references:
        advice = "这时候先把不舒服的原因弄清楚。手头有药的话，先别自己加，去看诊时把平时吃的药一并带上。"
    else:
        advice = guidance

    herbs = herb_references(lib, topics, q, claims) if can_show_references else []
    if herbs:
        reference = (
            "古籍药材参考包括"
            + "，另有".join(herbs)
            + "。是否适合这次情况，还要结合面诊和现用药物判断。"
        )
        advice = " ".join(filter(None, (advice, reference)))
    if not advice:
        advice = "选方还得看几处细节。要是想用中药，可以把今天说的这些和平时吃的药记下来，面诊时一并说给中医师听。"
    result["summary"] += f"\n\n方药建议：{advice}"
    return result
