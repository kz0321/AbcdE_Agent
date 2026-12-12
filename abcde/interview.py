"""Low-specificity local assessments and a strict ceiling on clarification rounds."""

import re

QUESTION_COUNT = 5
PAIN_LOCATION_QUESTION = "吞咽时疼的位置，你能确定是在喉咙吗？"
CHEST_TIMING_QUESTION = "不吞咽的时候，胸口也会疼吗？"
SWALLOW_FLOW_QUESTION = "吞咽食物时，会觉得卡住吗？"
REVIEW_QUESTION = "这次你最想让我重新看看的是哪一点？"
THROAT_SITE = r"(?:喉咙|嗓子|咽喉|咽部)"
CHEST_SITE = r"(?:胸口|胸部|胸骨后|胸前|心口|胸痛)"


def combines_pain_sites(text):
    return bool(re.search(THROAT_SITE, text) and re.search(CHEST_SITE, text))


# Each entry distinguishes a reported symptom from an established cause.
GUIDE = {
    "insomnia": (
        "这阵子睡不踏实，中医把这类情况叫“不寐”",
        "是躺下后很难入睡，还是睡着后容易醒？",
        "这几天可以随手记一下几点睡着、夜里醒了几回，白天有没有受影响。要是拖了几周还这样，或者白天已经撑不住，可以约全科或睡眠门诊一起看看。",
    ),
    "gerd": (
        "反流样症状，中医可归入“吞酸”",
        "酸水上涌主要发生在饭后或躺下时吗？",
        "先记录发作与进餐、平卧的关系，餐后避免立即躺下。反复发作可看消化科；出现吞咽困难或黑便应尽快就医。",
    ),
    "constipation": (
        "排便困难，属于便秘症状",
        "是粪便干硬，还是大便不硬却很难排出？",
        "记录频率、便质和近期用药。若出现持续剧烈腹痛、呕吐或停止排气，请及时急诊。",
    ),
    "tinnitus": (
        "耳鸣症状",
        "听力有突然下降吗？",
        "如果听力突然下降，今天就去耳鼻喉科；反复或单侧持续耳鸣也值得安排听力检查。",
    ),
    "dizzinessandvertigo": (
        "头晕或眩晕症状",
        "是周围在转，还是站起来时眼前发黑？",
        "发作时先坐下，暂时避免开车；若突然走不稳、说话不清或一侧无力，立即急诊。",
    ),
    "cough": (
        "咳嗽症状",
        "咳嗽时有痰吗？",
        "记录病程和体温；若气促、咳血或明显加重，尽快就医。",
    ),
    "gas": (
        "腹胀或肠鸣",
        "排气后会缓解吗？",
        "记录和进餐、排便的关系；伴持续呕吐、剧痛或不能排气时及时就医。",
    ),
    "diarrhea": (
        "腹泻症状，中医常称“泄泻”",
        "今天大约排了几次稀便？",
        "关注饮水和尿量，若便血、尿量明显减少或无法饮水应尽快就医。",
    ),
    "nauseaandvomiting": (
        "恶心或呕吐症状",
        "现在能喝下水并留住吗？",
        "如果喝不进水、明显少尿或呕吐持续，请尽快就医。",
    ),
    "rhinitis": (
        "鼻塞症状",
        "是两边轮流堵，还是一直只有一侧堵？",
        "记录单侧或双侧、是否伴发热；持续单侧堵塞建议耳鼻喉科检查。",
    ),
    "headache": (
        "头痛症状",
        "这次头痛从开始到最痛用了多久？",
        "若突然出现从未有过的剧烈头痛或出现肢体无力，立即急诊；反复头痛可记录诱因并预约面诊。",
    ),
    "drymouth": (
        "口干症状",
        "口干在什么时候更明显？",
        "可以留意口干出现的时间和近期用药。若持续口干，可以把这些线索带去面诊。",
    ),
}


# Responses are patient statements so a selected answer remains meaningful in later turns.
LOCAL_OPTIONS = {
    PAIN_LOCATION_QUESTION: ("吞咽时喉咙疼", "吞咽时胸口疼", "两处都疼"),
    CHEST_TIMING_QUESTION: ("不吞咽时胸口也会疼", "胸口只在吞咽时疼"),
    GUIDE["insomnia"][1]: ("主要是入睡困难", "主要是睡着后容易醒", "两种情况都有"),
    GUIDE["gerd"][1]: (
        "主要是饭后反酸",
        "主要是躺下时反酸",
        "两种时候都有",
        "没有这种规律",
    ),
    GUIDE["constipation"][1]: ("大便干硬", "大便不硬，但很难排出", "两种情况都有过"),
    GUIDE["tinnitus"][1]: ("听力突然下降了", "听力没有突然下降"),
    GUIDE["dizzinessandvertigo"][1]: (
        "感觉周围在转",
        "主要是站起来眼前发黑",
        "两种感觉都不像",
    ),
    GUIDE["cough"][1]: ("干咳，没有痰", "咳嗽时有痰"),
    GUIDE["gas"][1]: ("排气后会舒服些", "排气后没有明显变化"),
    GUIDE["diarrhea"][1]: (
        "今天有1～2次稀便",
        "今天有3～5次稀便",
        "今天有6次或更多稀便",
    ),
    GUIDE["nauseaandvomiting"][1]: ("喝水后能留住", "喝下水也会吐出来"),
    GUIDE["rhinitis"][1]: ("两侧轮流鼻塞", "一直是同一侧鼻塞", "两侧都堵"),
    GUIDE["headache"][1]: (
        "突然开始，几秒就最痛",
        "几分钟内最痛",
        "慢慢加重，超过一小时",
    ),
    "你最早留意到这件事，大约是什么时候？": ("最近两天", "三天到两周", "超过两周"),
    "这种感觉最早是什么时候出现的？": ("最近两天", "三天到两周", "超过两周"),
    "发作时，做什么会让你觉得舒服一点？": (
        "休息后会缓解",
        "改变姿势后会缓解",
        "暂时没找到缓解办法",
    ),
    "为了缓解这种不适，你最近试过什么药吗？": (
        "还没试过药",
        "试过药，有所缓解",
        "试过药，没有明显变化",
    ),
    "这几天，它对你的日常生活影响最大的是哪一点？": (
        "主要影响吃饭",
        "主要影响睡眠",
        "主要影响白天活动",
        "影响很小",
    ),
    "现在最困扰你的是哪一种不舒服？": ("主要是疼痛", "主要是胃肠不适", "主要是睡不好"),
    "白天的精神或注意力受到了多大影响？": (
        "白天状态基本正常",
        "有些疲倦，还能做事",
        "白天很困，注意力明显受影响",
    ),
    SWALLOW_FLOW_QUESTION: ("食物能顺利下咽", "食物往下咽会卡住"),
    GUIDE["drymouth"][1]: ("醒来时更明显", "白天更明显", "白天和夜里都明显"),
    REVIEW_QUESTION: ("我有新的不适", "原来的不适有变化", "我想更正之前说的情况"),
    "这几天和刚开始相比，症状有什么变化？": (
        "比刚开始轻了",
        "变化不大",
        "比刚开始重了",
    ),
    "这种感觉是一直都有，还是一阵一阵的？": ("一直持续", "间歇发作"),
}


def local_options(question):
    return [*LOCAL_OPTIONS[question], "说不清"]


def next_questions(history, current, preferred):
    used = {turn["followup"].strip() for turn in history}
    patient = " ".join([t["patient"] for t in history] + [current])
    candidates = (
        (r"\d+天|[天周月年]了|两周|最近一周", "你最早留意到这件事，大约是什么时候？"),
        (r"变轻|变重|加重|越来越", "这几天和刚开始相比，症状有什么变化？"),
        (r"间歇|持续|阵发|一阵一阵", "这种感觉是一直都有，还是一阵一阵的？"),
        (r"缓解|好一些|舒服些", "发作时，做什么会让你觉得舒服一点？"),
        (r"改药|换药|在吃药|用药", "为了缓解这种不适，你最近试过什么药吗？"),
        (
            r"影响.{0,4}(?:工作|睡眠|吃饭)",
            "这几天，它对你的日常生活影响最大的是哪一点？",
        ),
    )
    questions = [preferred] if preferred and preferred not in used else []
    questions.extend(
        question
        for known, question in candidates
        if question not in used and not re.search(known, patient)
    )
    if not questions:
        questions.extend(question for _, question in candidates if question not in used)
    return questions


def local(matched, history, current, finish, question_history):
    if not matched:
        if finish:
            return (
                "assessment",
                "把你前后说的放在一起，目前还分不清具体病因和证型。可以把发作时间和最影响生活的表现记下来，面诊时用来进一步辨别。",
                [],
            )
        return (
            "ask",
            "我们先从你最有感觉的地方慢慢理清。",
            next_questions(question_history, current, "现在最困扰你的是哪一种不舒服？"),
        )
    _, terms, topic, _, _ = matched[0]
    label, question, plan = GUIDE.get(
        topic,
        (
            "与“" + terms.split()[0] + "”相关的症状",
            "这种感觉最早是什么时候出现的？",
            "记录发作时间和诱因；持续、加重或影响生活时安排全科面诊。",
        ),
    )
    patient = " ".join([t["patient"] for t in history] + [current])
    if topic == "insomnia":
        if re.search("夜醒|容易醒|易醒|醒来.*难|半夜醒", patient) or (
            history and "睡着后容易醒" in history[-1]["followup"] and "后者" in current
        ):
            label = "夜里睡不稳，容易醒"
        elif re.search("入睡难|很难入睡|很久.{0,4}睡着", patient) or (
            history and "睡着后容易醒" in history[-1]["followup"] and "前者" in current
        ):
            label = "晚上躺下以后，得等很久才睡得着"
        if label != GUIDE["insomnia"][0]:
            question = "白天的精神或注意力受到了多大影响？"
    if topic == "gerd" and re.search("饭后|餐后|躺下|平卧", patient):
        question = None
    if topic == "constipation" and re.search("干硬|干结|大便干|又干又硬|便软", patient):
        question = None
    relevant = next(
        (m.group(0) for m in [re.search(matched[0][0], patient)] if m), None
    )
    why = "你提到了“" + relevant + "”，" if relevant else "根据目前描述，"
    if finish:
        summary = f"听你说下来，像是{label}。\n\n{plan}"
        if re.search("越来越|明显加重", current):
            summary += " 症状正在加重，建议尽快安排面诊。"
        return "assessment", summary, []
    return (
        "ask",
        why + "我想顺着这点再问一句。",
        next_questions(question_history, current, question),
    )
