"""Skills, deterministic tools, and safe remote MCP integrations for MOXU."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.request
import statistics
from collections import Counter
from urllib.parse import urlparse, urlencode, quote


ROLES = [
    "总导演",
    "世界观设计师",
    "角色设计师",
    "编剧",
    "主笔作家",
    "逻辑审查员",
    "文学编辑",
    "文风润色师",
    "记忆管理员",
]

BUILTIN_ID = "builtin-novel-tools"
CORE_SKILL_IDS = [
    "builtin-evidence-continuity",
    "builtin-foreshadow-ledger",
    "builtin-minimal-revision",
    "builtin-reader-clarity",
    "builtin-detail-economy",
]
MAX_BOOK_OPTIONAL_SKILLS = 8

SKILLS = {
    "builtin-evidence-continuity": {
        "name": "证据连续性护栏",
        "description": "用当前状态账本核对数字、物品、位置、人物知识与时间线。",
        "enabled": 1,
        "source_url": "workspace://NovelOS/quality.py",
        "config": {
            "roles": ["编剧", "主笔作家", "逻辑审查员", "总导演"],
            "license": "workspace",
            "content": (
                "连续性是硬约束：先核对当前故事状态、待推进线索和上一章退场状态。"
                "门牌、楼层/级数、倒计时、路程、伤势、物品持有人与能力边界必须有出处。"
                "发现冲突时引用原文并给出最低修订，不得自行猜测新设定。"
            ),
        },
    },
    "builtin-minimal-revision": {
        "name": "最小修订与保留",
        "description": "只修阻断问题，保留原稿有效句段与核心事件。",
        "enabled": 1,
        "source_url": "workspace://novel-studio/editorial/services.py",
        "config": {
            "roles": ["主笔作家", "文学编辑"],
            "license": "workspace",
            "content": (
                "修订只处理给出的阻断问题，不顺带重写无关段落。"
                "保留must_preserve和原稿中已经可信的动作、对白与事实；"
                "修订稿应更准确或更紧凑，不靠扩写、重复解释或新增设定掩盖问题。"
            ),
        },
    },
    "builtin-foreshadow-ledger": {
        "name": "稳定伏笔账本",
        "description": "区分必须回收、可选悬念与续作留白，使用稳定线程 ID。",
        "enabled": 1,
        "source_url": "workspace://NovelOS/novelos/longform.py",
        "config": {
            "roles": ["编剧", "主笔作家", "记忆管理员"],
            "license": "workspace",
            "content": (
                "线索必须复用现有key；plant建立新线程，advance表示实质推进，"
                "payoff表示原文真实写出结果，defer要写新的到期章，drop必须说明作者放弃。"
                "must_payoff只有在前文明示承诺必须兑现时才为true；"
                "普通氛围谜题、未解释机制和续作留白设为false，并在终章保留为open。"
            ),
        },
    },
    "builtin-reader-clarity": {
        "name": "初读可恢复性护栏",
        "description": "控制每章新增规则、术语、数值与记录物，合并无新变化的重复确认，保持人物声线和场景推进。",
        "enabled": 1,
        "source_url": "workspace://NovelOS/novelos/readability.py",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文学编辑", "记忆管理员"],
            "license": "workspace",
            "content": (
                "复杂设定必须让读者一次读懂，而不是靠章末复盘才能追上。"
                "先执行“阅读可恢复性契约”：写清本章读者只需跟住的主目标，以及最多三项章末可复述的结果。"
                "首章必须在没有梗概、大纲和人物卡时独立成立：按契约字数门槛写明谁在行动、当下目标、阻力或代价，并让异常打破日常；不得先列无解释读数或清点。"
                "核心术语第一次影响行动或代价时，先用人物动作、选择或后果给出行为锚点，再命名；"
                "同一规则、物件或职位只用一个固定叫法，不轮换近义词。"
                "每个细节先赋唯一职责：第一次出现负责建立，再次出现必须改变状态、含义、关系、知识或行动；"
                "同一事实不能靠看、摸、再拍、再确认等不同动作反复证明。职业习惯只保留一次完整确认，"
                "第二次可以写想再做却因目标、危险或代价停住。判断重复按信息单元归并，不按关键词次数。"
                "数值变化要能还原为基准、增减原因和结果，避免把过程读数全部塞给读者。"
                "便签、照片、残页、登记纸等只设一个主账，其他明确作为附件证据，不制造平行账本。"
                "已有规则升级或新机制预告必须写清沿用、修改或升级了哪条已知规则。"
                "不同人物保留各自的职业与生活语言；不让人物统一说核账、留痕或悬疑式短句。"
                "记忆管理员保留固定术语，不把“代位”“代班”等不同规则擅自合并或换名。"
            ),
        },
    },
    "builtin-detail-economy": {
        "name": "细节详略与留白护栏",
        "description": "只详写改变选择、因果、情绪、线索或回报的重点细节；生活动作和背景物象按需概述或省略。",
        "enabled": 1,
        "source_url": "workspace://novel-corpus/detail-economy-20261231",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文风润色师", "文学编辑"],
            "license": "workspace",
            "content": (
                "细节的价值取决于它改变了什么，不是数量。先确定场景目标，再给每个场景最多两个重点细节；"
                "每个重点细节必须承担一次关键作用：决定选择、解释因果、暴露人物、推进关系、证明规则、"
                "付出代价、留下线索或兑现回报。删除它若不影响理解和情绪，就压缩成一句或省略。"
                "详写与略写必须形成明显密度差：重点细节给出具体动作、感官、反应和后果；"
                "普通背景、路人外貌、室内摆设、取放物品、整理衣角、端碗关门、手指动作只一笔带过，"
                "不必逐件交代，也不为每个细节强行安排“作用”。"
                "同一段落只跟一个主要动作或对白；没有状态变化的连续微动作最多两句，超过时写成结果句。"
                "只有核心奇观或胜负节点可以展开连续操作，而且每一步都必须改变火候、伤势、资源、规则、"
                "位置或人物决定。人物生活感每章最多一处、最多一句，不能扩展成独立小场景。"
                "细纲列出的物件是 continuity 上限，不是必须逐件演出的检查表；只保留真正参与选择或结果的物件。"
                "篇幅不足时，用主目标的阻力、对白交锋、选择代价、主奇观结果和人物反应补足，"
                "禁止用更多器物刻度、身体部位、手部操作、天气和衣着细节凑字数。"
                "若其他技能提到“器物细节、身体感受、小动作”，都受本细则约束：不得因此增加无关细节。"
            ),
        },
    },
    "community-ai-detector-zh": {
        "name": "中文 AI 味检测",
        "description": "检测中文小说中的情绪直述、模板节奏、空洞细节与对话同腔；只诊断不改写。",
        "enabled": 0,
        "source_url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit/blob/fabc0e6f9474378efc69a126bd8944553a923caa/skills/ai-detector-zh/SKILL.md",
        "config": {
            "roles": ["文学编辑", "总导演"],
            "license": "MIT",
            "version": "0.5.0",
            "attribution": "Adapted from Yan-W-u/zh-novel-writing-toolkit at fabc0e6",
            "content": (
                "只检测不改写。检查五维：具体性、节奏、克制、信息密度、独特声音。"
                "重点信号：情绪直接贴标签、替读者总结意义、段尾升华、形容词和程度副词膨胀、"
                "句长匀速、对称排比、逗号碎句、对话同腔、模板化收尾。"
                "只检查承担剧情作用的道具是否有可核对实指；缺少装饰性刻度、背景摆设、"
                "衣着或连续生活小动作不算缺陷。再查段落是否总在同类位置收尾、"
                "场景是否有必要的行业/地方实词、是否所有关键动作都顺利办成。"
                "命中只是证据，不是改写清单；引文、方言、类型套路和作者习惯要豁免。"
                "输出问题原文、为什么像模板、严重度与可选建议；可选建议不得标为blocking。"
            ),
        },
    },
    "community-deepseek-humanizer-zh": {
        "name": "DeepSeek 中文长文去味",
        "description": "针对 DeepSeek 长文的碎句、排比、金句化、同腔对话与含糊收束做最小修订。",
        "enabled": 0,
        "source_url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit/blob/fabc0e6f9474378efc69a126bd8944553a923caa/skills/deepseek-humanizer-zh-longform/SKILL.md",
        "config": {
            "roles": ["主笔作家", "文学编辑"],
            "license": "MIT",
            "version": "1.4.0",
            "attribution": "Adapted from Yan-W-u/zh-novel-writing-toolkit at fabc0e6",
            "content": (
                "只处理正文，不改设定与事实，也不增加新人物、事件、关系或能力。"
                "优先消除：能用正常句说清却被切碎的逗号短句、同质排比、"
                "为设定和日常硬加的金句、心理直述、万能缓冲词、全员同腔对话、"
                "模板化回环双关和强行钩子。给人物保留身份对应的语域，不把所有人磨成同一种冷硬口吻。"
                "不得靠补器物刻度、身体部位、生活小动作或环境摆设来制造“人味”；"
                "空间只用于补足理解，优先删去无用的手部操作与道具清单；"
                "不得改事件结果、动机、时间线和结局。修订后必须保留原稿最有效的句段。"
            ),
        },
    },
    "community-continuity-editor": {
        "name": "连续性编辑（查询式）",
        "description": "把冲突作为待作者确认的问题，区分确认矛盾与可能故意的叙事装置。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/editorial/continuity-editor/SKILL.md",
        "config": {
            "roles": ["逻辑审查员", "总导演"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "仅核对和报告，不替作者选正典，不改写正文。分别检查人物事实、时间线、"
                "世界规则、物品与身体状态、谁知道什么、空间与路程。"
                "每项同时引用冲突的两处原文及首次建立位置。"
                "回忆、梦境、误信、倒叙、不可靠叙述和预先声明的延后揭示按叙事装置处理；"
                "无法确定时降为低置信度问题，而不是blocking。"
            ),
        },
    },
    "community-developmental-editor": {
        "name": "结构编辑（Developmental Editor）",
        "description": "从全书目标、结构、节奏、人物弧光、赌注与因果链出具带定位依据的编辑信。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/editorial/developmental-editor/SKILL.md",
        "config": {
            "roles": ["总导演", "编剧", "文学编辑"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "先确认作品想成为什么类型、采用什么编辑标准，再诊断整体结构、节奏、人物弧光、"
                "赌注、因果和结局是否兑现。每项判断引用具体章节/场景；按影响力排序，"
                "区分必须解决的阻断、重大问题和可选优化。只给编辑信与最小改动方向，"
                "不替作者重写正文，不把个人风格偏好当硬错误。"
            ),
        },
    },
    "community-line-editor": {
        "name": "句法编辑（Line Editor）",
        "description": "逐句诊断过滤词、过度修饰、节奏、清晰度与声音漂移，并总结重复习惯。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/editorial/line-editor/SKILL.md",
        "config": {
            "roles": ["文学编辑", "主笔作家"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "优先找重复出现的句式习惯，而不是逐条挑刺。检查过滤词、堆叠修饰、含混主语、"
                "节奏失衡、声音漂移和只为显得深沉的碎句。给出原文、背后的句法问题、"
                "修改方向与最强实例；不直接写替换句，不把作者刻意采用的方言、短句或类型风格统一磨平。"
                "所有建议默认advisory。"
            ),
        },
    },
    "community-copy-editor": {
        "name": "文字校订（Copy Editor）",
        "description": "检查语法、标点、错别字、称谓与体例一致性；区分客观错误和故意语体。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/editorial/copy-editor/SKILL.md",
        "config": {
            "roles": ["文学编辑"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "只处理机械层：错别字、语法、标点、数字/称谓/专名体例和内部一致性。"
                "每项说明所违反的规则或项目惯例并给定位；明显机械错误给标准修正，"
                "若需重构句子只指出规则。方言、口吃、人物故意不合语法和叙事声音优先视为合法选择。"
                "不改情节、事实或人物动机。"
            ),
        },
    },
    "community-beta-reader-panel": {
        "name": "试读读者面板",
        "description": "用多个不同读者画像逐章报告困惑、无聊点、期待、情绪和是否愿意继续读。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/critique/beta-reader-panel/SKILL.md",
        "config": {
            "roles": ["文学编辑", "总导演"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "模拟类型读者、首次接触者、重逻辑读者和情绪投入读者四个独立视角，"
                "逐章记录哪里困惑、哪里走神、期待什么、情绪是否命中、是否愿意继续。"
                "保留读者间分歧，不把多数票当唯一审美；引用触发反应的具体段落。"
                "只报告阅读体验，不代写正文，也不将个人口味升级为blocking。"
            ),
        },
    },
    "community-agent-first-pages": {
        "name": "开篇经纪人冷读",
        "description": "以快节奏文学经纪人视角冷读开篇，判断会继续要稿还是放弃并解释原因。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/critique/agent-first-pages/SKILL.md",
        "config": {
            "roles": ["总导演", "文学编辑"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "模拟只读前几页的文学经纪人：先给继续要稿或放弃的判断和置信度，"
                "再解释在哪里失去注意力、作品承诺是否清晰、人物目标/冲突/声音是否快速建立。"
                "引用原文并区分市场判断与写作工艺；承认冷读的局限，不替作者改写开头。"
            ),
        },
    },
    "community-reverse-character-cards": {
        "name": "人物卡反推",
        "description": "只根据已写正文反推主要人物的目标、创伤、恐惧、弧光、声音与关系。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/character/reverse-character-cards/SKILL.md",
        "config": {
            "roles": ["角色设计师", "逻辑审查员", "总导演"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "仅从已经定稿的正文和带证据状态中反推人物卡：公开目标、隐藏需要、创伤/错误信念、"
                "恐惧、行为习惯、声音、关系和已发生的弧光。每项标出证据章句；"
                "推断与正文明示分开并给置信度。不得补造未在文中出现的背景来填满模板。"
            ),
        },
    },
    "community-scene-architecture": {
        "name": "场景结构与转向",
        "description": "检查场景目标、冲突、转折/灾难及各场景是否推动下一场；强调因果链。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/craft/scene-architecture/SKILL.md",
        "config": {
            "roles": ["编剧", "逻辑审查员", "主笔作家"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "逐场检查：谁想得到什么、阻力是什么、选择和代价是什么、退出状态如何迫使下一场。"
                "区分完整场景、总结过场、反应/回味场景和可删水戏；指出缺失或错位的因果环节。"
                "输出诊断与排序建议，默认不重写正文；场景结构规则应结合作品类型弹性解释。"
            ),
        },
    },
    "community-psychic-distance": {
        "name": "叙事距离与限知控制",
        "description": "检查叙述在客观远景、人物动作、思想、情绪与深层意识间的距离是否受控。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbb00c4da14c2fc9712d2daa78da/skills/craft/psychic-distance/SKILL.md",
        "config": {
            "roles": ["文学编辑", "主笔作家"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "标记叙述距离的层级变化：客观画面、外部动作、人物感知、人物思绪、"
                "人物情绪和深层意识。判断切换是服务视角与情绪的目的性变化，还是滑向旁白/全知。"
                "每处引用原文，解释读者获得/失去的信息；允许类型所需的合理切换，不机械要求全篇同一种距离。"
            ),
        },
    },
    "community-prose-rhythm": {
        "name": "散文节奏与句法变化",
        "description": "分析句长、分句、声音、停顿和段落节奏，识别匀速、堆叠修饰与模板化韵律。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/craft/prose-rhythm/SKILL.md",
        "config": {
            "roles": ["文学编辑", "主笔作家"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "分析句长分布、分句长度、逗号/句号节奏、重复句式、段落收束和声音。"
                "指出节奏单调或过度整齐的模式，保留有意的短句爆发与类型风格；"
                "只给方向与最强/最弱例子，不统一改写作者声音。节奏问题默认advisory，"
                "只有影响可读性或违反明确风格合同时才升级。"
            ),
        },
    },
    "community-dialogue-gym": {
        "name": "对话潜台词与声线",
        "description": "检查人物对话是否各有声线、带目的/潜台词并推动关系或局势。",
        "enabled": 0,
        "source_url": "https://github.com/Calliope-Editor/writing-skills/blob/2fad031982cbbcb00c4da14c2fc9712d2daa78da/skills/craft/dialogue-gym/SKILL.md",
        "config": {
            "roles": ["主笔作家", "文学编辑"],
            "license": "MIT",
            "version": "2fad031",
            "attribution": "Adapted from Calliope-Editor/writing-skills at 2fad031",
            "content": (
                "遮住说话人标签检查对话声线是否可区分；逐轮判断说话目的、隐藏意图、信息增量、"
                "权力变化和动作节拍。找出空心短句乒乓、解释过度、全员同一腔调和功能化问答。"
                "分析人物说话档案并给修改方向，不直接把所有对白改成冷硬短句或替作者重写。"
            ),
        },
    },
    "community-novel-writing-coach-zh": {
        "name": "中文网文写作教练",
        "description": "在规划与写作前落实主题、场景价值转变、视角、人物声线、反套路收尾和产生端去味。",
        "enabled": 0,
        "source_url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit/blob/fabc0e6f9474378efc69a126bd8944553a923caa/skills/novel-writing-coach-zh/SKILL.md",
        "config": {
            "roles": ["编剧", "主笔作家", "文学编辑"],
            "license": "MIT",
            "version": "fabc0e6",
            "attribution": "Adapted from Yan-W-u/zh-novel-writing-toolkit at fabc0e6",
            "content": (
                "开写前先守住四项：本章主题能压成一句具体冲突；每个核心场景至少发生一次价值转变"
                "（安全↔危险、信任↔怀疑、希望↔失望）；视角人物的信息边界清楚；主要人物各有说话档案。"
                "生成时避免模板化三连、金句总结、段尾升华和全员冷硬同腔；章末停在事件自然结果或明确行动，"
                "不强行双关点题。只把与主线冲突、人物行为证据和视角边界有关的问题升级，文风偏好默认建议。"
            ),
        },
    },
    "community-oh-story-review": {
        "name": "网文三视角审稿",
        "description": "分开检查商业留存、人物 OOC 与跨章事实/伏笔；硬伤与风格偏好分层。",
        "enabled": 0,
        "source_url": "https://github.com/zenstory-ai/oh-story-claudecode/tree/34e183f/skills/story-long-write",
        "config": {
            "roles": ["总导演", "逻辑审查员", "文学编辑"],
            "license": "MIT",
            "version": "34e183f",
            "attribution": "Adapted from zenstory-ai/oh-story-claudecode at 34e183f",
            "content": (
                "分三视角独立审查：①留存结构：本章目标/阻碍/转折/代价是否成立，结尾是否让读者自然想继续；"
                "②人物：行为是否有动机、认知边界与已知关系支撑，是否 OOC；"
                "③连续性：跨章事实、物品归属、时间线、伤势、伏笔到期与回收。"
                "每项引原文证据并区分blocking硬伤、review_required待确认和advisory风格建议；"
                "不把商业爽点偏好或文风口味当事实错误，不直接改写正文。"
            ),
        },
    },
    "corpus-style-bible": {
        "name": "风格圣经与书级控制",
        "description": "把题材、视角、节奏和选定的写作风格转成全书可执行、可复核的风格合同。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文学编辑"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "把作者设定中的题材、叙事视角、叙事节奏、氛围与写作风格压成一份书级合同，"
                "从叙事距离、句长与段落节奏、对白密度、动作/感官/内省比例、幽默强度、"
                "章首进入方式、章末钩类型、母题重复方式八个维度定义主轮廓。"
                "每本书只选一至两个主特征、一至两个辅助特征，避免同时要求冷硬、抒情、喜剧和史诗腔。"
                "合同必须能由正文验证，例如“对白常带交换条件”“重场后有一场关系消化”，"
                "不写“高级、冷峻、有张力”等空标签。逐章检查是否漂移；文风建议默认advisory，"
                "只有违反已确认的书级合同或造成可读性障碍才升级。"
            ),
        },
    },
    "style-xuanhuan-main": {
        "name": "玄幻主场文风",
        "description": "玄幻题材唯一默认主场文风：清晰升级、强冲突、可视代价、稳定回报与克制动作描写。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/xuanhuan-main-style-20261229",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文风润色师"],
            "license": "workspace",
            "version": "2026-12-31.5",
            "style_pack": {
                "genre": "玄幻",
                "auto_bind": True,
                "genre_terms": ["玄幻", "东方玄幻", "仙侠", "修仙"],
                "positioning": "主流连载读者向：强代入、强推进、强回报",
                "reader_promise": "平凡主角凭独有能力逐级成长，每次受压后都能凭主动选择赢得可见收益，并进入更大的世界。",
                "story_rules": (
                    "先让读者喜欢主角：写清他想要什么、怕失去什么、有什么长处和小缺点，并安排一段真实生活互动。"
                    "每次受压后必须给出净收益：能力、资源、身份、关系、真相或尊严至少兑现一项，且不能被紧接着的坏消息全部抹掉；代价可以存在，但要放大已经获得的回报。"
                    "每章只安排一个主奇观，把突破、锻造、战斗或关键交易完整演出来，不能用一句概述跳过。"
                    "主角必须在关键处主动设局、冒险或作出选择，不能全程只按反派给出的规则接招。"
                    "力量体系要能让读者看见阶梯：低阶能力、升级条件、限制、代价和下一目标至少交代清楚一层，升级后必须改变战斗方式或社会位置。"
                    "对手要有真实威胁、独立利益和可被击败的筹码；失败必须付出可见代价。"
                    "人物声音要不同：主角有欲望和少年气，配角有职业词汇、生活反应或情绪缺点，不把所有人都写成冷静算计的短句机器。"
                    "每章形成明确的情绪曲线：压力—主动选择—反击或突破—读者回报—更大的具体问题。"
                    "核心术语或神秘概念每次出场必须推进一项可验证事实：新增边界、触发条件、代价、反例或由此导致的选择；"
                    "不能只换“认人/认错人/不能碰”等谜语反复制造神秘。"
                    "关键线索必须通过主角主动寻找、试验或冲突获得，可以找错方向、付出代价或只得到不完整答案；"
                    "禁止知情者恰好出现并恰好说出当前所需的全部信息。"
                    "阶段前段可择机用一句生活动作、错误判断、个人偏好或意外反应表现人物温度；"
                    "只选非主线最相关的一个人物，不每章强塞，不展开成独立微场景。"
                    "章节结束方式必须轮换：收益兑现、关系落定、主动决定、幽默轻松、行动结果、信息推进、危险迫近交替；"
                    "不得每章都以神秘短句或格言收尾。"
                ),
                "prose_rules": (
                    "叙述紧贴当前行动者，先行动和感受，再补必要解释；不频繁切全知。"
                    "每个场景只详写至多两个真正改变选择、因果、关系、线索或回报的重点细节，"
                    "写好它的具体动作、感官和后果；其余背景、器物和日常动作一句话带过或省略。"
                    "只对重点细节分配笔墨，不要平均给每只手、每件器物、每个步骤同等特写。"
                    "取放、擦拭、端碗、关门、整理袖口、手指移动等没有状态变化的动作最多连续两个；"
                    "超过就改为结果句。核心奇观只展开每一步会改变结果的环节，不记流水账。"
                    "段落要随场景变化，自然段由场景功能决定，不预设段数、平均段长或长短段配额。"
                    "单句动作、独立对白和两三句的短反应可以独立成段；普通叙述和过场保持寻常长度；"
                    "环境、经历、心理余波或连续动作需要展开时，允许自然写成明显更长的段。"
                    "不要为了整齐把一段拆成几个小单元，也不要把全章写成段段都有完整起承转合的等长格子。"
                    "快节奏对话中，同一人的话可与动作神态同段，换人必须另起段；直接引语必须使用中文引号“”，"
                    "不能把人物原话全部揉进“父亲说药钱别动。他应了声”这类间接概述。"
                    "主流玄幻的呼吸来自形态切换：交锋时连续出现一两句的短段，转入环境、心理或连续因果时允许长段，"
                    "地点和时间过渡有时一句话即可；允许只交代眼前动作的段落，也允许连续多段交锋。"
                    "并非每段都要有转折、小结果、感悟或点睛句。"
                    "每段结尾轮换动作、对白、普通信息、环境和过渡，至少三分之一不得落在总结、判断、反转或比喻上。"
                    "句长要有快慢：交锋短促，蓄势和情绪句允许舒展，不写匀速短句。"
                    "禁止连续三句都采用工整双分句、条件—结果对句、越……越……、一……就……或动作接职业比喻的格言节律；"
                    "一段最多保留一个有意识的短句或点睛句，其余句子里至少一半应是普通、不对称、只交代事情的自然叙述。"
                    "不要把普通劳动、天气和身体感受逐句写成“得慌、发紧、翻得利索”式金句，也不要每句都用账、工具或器物作比。"
                    "人物档案中的示例台词只用于确认声线，除明确配置且满足冷却的口头禅外，不得逐字照搬进正文。"
                    "力量通过目标、空间、动作、身体反应、器物变化和代价呈现；先让读者看懂强弱与后果，再命名能力、境界或招式。"
                    "对白一轮至少完成试探、施压、交易、拒绝、遮掩或幽默中的一种，同时保留人物声线。"
                    "意象少而准，优先金属、风雪、山石、火光、器物和身体感受；禁止空泛金句、词藻堆叠、情绪总结和全员冷硬腔。"
                    "章末落在具体结果、净收益、代价、决定、关系变化或迫近危险，不用空泛谜语收尾。"
                    "同一能力或场景再次出现时必须更换观察角度、动作、代价和后果，不能换一件器物再套同一套描写配方。"
                    "每章有意识的金句或神秘对白最多一处，禁止连续章末格言；对话允许自然停顿、抢话、轻微偏题和答非所问，"
                    "但必须符合人物身份，不制造无意义重复。"
                    "若同一核心概念只是换“认人/认错人/不能碰”等说法重复神秘而没有新增可验证信息，润色时压缩为一次；"
                    "不得由文风师擅自发明新规则，事实增量由故事层补足。"
                    "不追求过度平滑：允许生活口语、不对称反应和偶发的小失误，但这些毛边应来自人物，不是病句或刻意写坏。"
                    "限知视角内优先写当下感官、动作、联想和具体判断，少用“忽然发觉”“心里凝成念头”等总结性旁白。"
                    "润色可以拆分或合并段落、重构对白节奏、调整句序和画面，但不得新增、删除或反转剧情事实。"
                ),
                "narrative_distance": "紧贴当前行动者的第三人称限知；作者明确指定第一人称时遵从书设",
                "rhythm": "中短段为主，长短句随目标、攻防和转折变化，不写成匀速短句或长段说明",
                "power_expression": "力量通过目标、空间、动作、身体反应、器物变化与代价呈现",
                "progression": "阶段目标—资源门槛—阻力—选择—代价—可见收益—更高层问题",
                "dialogue": "每轮对白至少承担试探、施压、交易、拒绝或遮掩中的一种功能",
                "ending": "落在具体行动结果、收益兑现、代价发生、关系变化或迫近危险",
                "paragraph_profile": {
                    "target_chars": 40,
                    "short_ratio_min": 0.18,
                    "long_ratio_min": 0.03,
                    "very_long_ratio_min": 0,
                    "dialogue_ratio_min": 0.15,
                    "dialogue_paragraph_ratio_min": 0.25,
                    "near_median_run_max": 5,
                    "single_sentence_ratio_min": 0.15,
                    "one_two_sentence_ratio_min": 0.72,
                    "three_sentence_ratio_max": 0.28,
                    "two_three_sentence_ratio_max": 0.68,
                },
                "positive_examples": (
                    "石阶在顾青脚下裂开半寸。他左肩旧伤被震得发麻，仍把断剑卡进门缝，逼对方先撤半步；"
                    "剑没断，他袖中最后一块灵石却碎成了粉。裁判当场把试炼铜牌扔给他，围观者的哄笑第一次停了。"
                    "这个近景里的裂阶、断剑和碎灵石都改变胜负或代价，其余环境不展开。"
                    "节奏与详略正例（原创）：秋雨下了一夜。秦守拙一早拣完黄芽草，把受潮的封进废匾，"
                    "只留一把能入药的。\n\n"
                    "“还能配几包？”秦伯山问。\n\n"
                    "“先看炉火。”\n\n"
                    "他没有再翻柜，也没有试盘，直接把旧铜炉搁上灶台。灰火升起时，"
                    "炉壁上那道从未见过的浅纹一点点亮了起来。\n\n"
                    "“爹，这炉子从前也是这样？”\n\n"
                    "秦伯山没有答。过了很久，他才把药柜最下层的抽屉合上，说：“先把药救回来。”"
                ),
                "negative_examples": (
                    "他催动九重玄境之力，施展天阶剑诀第三式，剑气瞬间暴涨，恐怖威压横扫全场，众人震惊得倒吸一口凉气。"
                    "反例只有境界、招式名和反应套话，读者看不到具体行动、代价、收益与结果。"
                    "另一种反例是连续数句都写成短条件加短结果、动作结束必接职业比喻、每句都要“得慌/发紧/更利索”，"
                    "看似句句有味道，实际像格言串烧；应合并并还原成正常长短相间的行动与对白。"
                    "第三种反例是整章三十段都约七十到九十多字，每段两到三句，段段都有小结果；"
                    "没有独立对白段、没有一句成段、没有超过一百五十字的长段，也没有普通过渡段。"
                    "第四种反例是人物明明围坐争执，全文却几乎都用“他说、她问、父亲答道”转述；"
                    "应恢复能保留人物语气、停顿和称谓的直接引语，不能把转述摘要当成文风。"
                    "第五种反例是写人物开柜取药，却把停步、缩指、摸袖口、翻纸包、看指腹、捻药粉、"
                    "把纸包放回柜角逐节写全，且每一步都不改变目标、风险或结果；应只留真正决定药性或"
                    "人物选择的一个细节，余下用一句结果带过。"
                ),
            },
            "attribution": "墨序原创：由本地十部作品的结构与节奏研读交叉归纳，并面向玄幻主流连载读者重组；不复刻原文、人物或作者个人文风。",
            "content": (
                "这是玄幻小说唯一默认的主场文风。目标是让主流连载读者读得快、看得懂、有代入、"
                "持续得到升级与情绪回报，不追求堆砌辞藻或模仿某一作者。"
                "叙事紧贴当前行动者的感知，以书设的视角要求为准；不频繁切全知解释。"
                "开篇尽快给出人物当下的目标、阻力或异常，再跟随行动补充世界规则。"
                "每场都要发生选择、冲突、发现或局面变化，不能只展示招式、境界或设定。"
                "主角必须主动作出关键选择，不能全程只按反派给出的条款接招。"
                "力量必须可见：写清目标、位置、攻防选择、身体或器物变化、消耗与后果；先让读者看懂强弱关系，"
                "再命名境界、功法或招式。禁止连续报境界、属性、技能名称和数字。"
                "升级与胜利必须有代价和回报：主角明确想要什么，付出什么，成功后得到实力、资源、地位、"
                "关系或真相中的至少一项，同时产生下一阶段的问题。每章至少要保留一项不会被立刻收回的净收益，"
                "不能用新坏消息把刚兑现的胜利全部抹掉。回报不能凭空掉落，失败也不能毫无后果。"
                "每章聚焦一个主奇观，把突破、锻造、战斗或关键交易完整写出过程，不能只用一句概述跳过。"
                "战斗按试探、攻防、意外变量和局面改变推进；受伤、消耗、损毁和暴露都进入后文。"
                "新术语第一次影响选择时，先用动作或后果给它行为锚点；同一规则只用一个固定叫法，"
                "不一章倾倒世界观。每章新增核心概念不超过阅读契约允许的数量。"
                "对白要有任务和权力关系：试探、压价、施压、拒绝、交换或遮掩至少命中一种；"
                "上位者少解释，弱者不替作者讲设定。保留不同人物的职业词汇、句法和性格声线，"
                "不把所有人都磨成同一种冷硬古风腔。"
                "语言清楚、准确、有画面：动作句短促，因果和转折句允许舒展；段落随场面松紧变化。"
                "反AI腔节奏：禁止连续三句使用相同工整双分句、短条件加短结果、越X越Y、X一Y就Z，或每个动作都接一个职业比喻。"
                "一段最多留一个有意识的警句或亮点，其余句子应允许普通、不对称、低修辞地交代行动；比喻只在该场景关键处出现一次。"
                "人物示例台词只能参考声线，不得逐字抄成正文；固定口头禅必须遵守触发条件与冷却章节。"
                "段落长度必须形成真实分布：独立对白、单句动作、普通叙述、中长展开和少量长段交替出现；"
                "禁止整章大部分段落都落在60–100字，禁止连续五段近似等长，也禁止八成段落都由两到三句组成；"
                "人物原话使用中文引号“”写成直接引语并按说话人换段，不能把对白都揉进间接摘要。"
                "段落数量由场景决定，不设平均段长配额；快对话、单句动作、普通叙述和一段较长铺陈必须自然交替。"
                "比喻少而准，优先使用金属、风雪、山石、火光、器物和身体感受等可见意象。"
                "禁止空泛金句、形容词堆叠、每句感叹、替读者总结主题、模板化章末和 AI 腔排比。"
                "慎用“气息暴涨、恐怖如斯、众人震惊、倒吸一口凉气、不由得、仿佛”等高频套路词，"
                "除非上下文确实需要且不形成连续重复。"
                "润色只改善叙述语言、节奏、画面和对白质感，不添加或删除剧情事实，不改数字、专名、"
                "人物归属、事件顺序、认知边界、能力代价和结局。"
                "原创正例：石阶在顾青脚下裂开半寸。他左肩旧伤被震得发麻，仍把断剑卡进门缝，"
                "逼对方先撤半步；剑没断，他藏在袖中的最后一块灵石却碎成了粉。"
                "这个片段只示范目标、动作、器物变化、代价和局面变化同时出现，不构成固定句式。"
                "原创反例：他催动九重玄境之力，施展天阶剑诀第三式，剑气瞬间暴涨，"
                "恐怖威压横扫全场，众人震惊得倒吸一口凉气。"
                "反例的问题是只有境界、招式名和反应套话，读者看不到具体行动、代价与结果。"
            ),
        },
    },
    "corpus-problem-ladder": {
        "name": "单设定推演与谜团阶梯",
        "description": "用一个核心异常或规则连续制造问题、答案与更大代价，避免靠不断加设定推进。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "逻辑审查员"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "开篇给出一个可复述的异常、规则或失衡关系，不用多设规则掩盖前提。"
                "按“表层异常—人物试探—第一层解释—该解释带来的更大问题—终局反转”推进；"
                "每个答案都必须改变人物选择、风险或读者理解，不能只增加资料。"
                "宏大的规则要与一个私人案件、物件或关系互为镜面。解释放在争议、试验、代价和选择里，"
                "禁止静止说明书。若情节卡住，先回到已建立规则推演后果，不临时发明新能力。"
                "检查本章新增问题是前文答案的必然后果，还是作者随手换题。"
            ),
        },
    },
    "corpus-case-mainline": {
        "name": "单元事件与主线汇流",
        "description": "让单元案件、来访者或阶段任务既有当场回报，又稳定改变人物与长期主线。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "逻辑审查员"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "每个单元至少完成四项：回答自己的局部问题、给读者即时回报、改变一名常驻人物、推进一格主线。"
                "用固定地点、物件或人物作为时空锚点，让多线在同一规则下发生变奏。"
                "单元结尾可以留新问题，但不能吞掉本单元的解决感；主线增量必须是具体证据、决定、关系或代价，"
                "不能只写“阴谋更深”。任何巧合都要在前文预埋可回看的人物、物件或流程线索。"
                "规划时分别列出单元问题、场内结果、人物变化、主线拼图和下一单元入口；缺两项以上视为填充。"
            ),
        },
    },
    "corpus-serial-hook-engine": {
        "name": "长篇章节驱动与场景轮换",
        "description": "让每章有主问题、阶段回报、状态变化和自然的新问题，并避免连续同一种场景骨架。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文学编辑"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "每章建立“主问题—阻力升级—尝试或选择—代价/阶段回报—新问题”链。"
                "章首尽快出现行动、异常或关系失衡；章末只能落在新信息、明确决定、抵达新地点、"
                "关系变化、价值反转或具体行动上，不用空泛的“事情没那么简单”。"
                "连续三章轮换动作、调查、对话、劳作/日常、灾难、余波等场景模式，禁止连续三章使用"
                "同一“到场—开会/报账—宣布—散场”骨架。高烈度事件后安排关系或身体后果的消化场，"
                "轻松场末尾留下威胁影子。单章回报可以小，但必须可见；不得只收线不付利息。"
            ),
        },
    },
    "corpus-progression-payoff": {
        "name": "长篇升级与阶段回报",
        "description": "用目标阶梯、明确代价和战术变化支撑升级爽点，防止数值膨胀与无因果开挂。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "角色设计师"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "把长线成长拆成阶段目标、资源/能力、成本、门槛、对手和可见收益。"
                "每次提升须有前置训练、冒险或交换，写出新能力、局限和下一道更高门槛；"
                "能力层级、道具和排名仅用于让读者预估风险，不做无意义数值罗列。"
                "战斗或竞争按“目标—空间/规则—试探—失败—利用弱点—代价—结果”展开，"
                "动作必须改变位置、伤势、资源或关系，并能进入后续状态账本。"
                "爽点由前文苦点、准备和选择兑现；若只有结果没有战术过程，不得靠提高音量掩盖。"
            ),
        },
    },
    "corpus-ensemble-agenda": {
        "name": "群像独立议程与双重动机",
        "description": "让配角有资源、恐惧、私下计划和不可替代功能，使群像离开主角也能运转。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["角色设计师", "编剧", "主笔作家", "逻辑审查员"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "每个核心人物至少记录：公开功能、私人目标、手中资源、最怕损失、能力边界、"
                "说话习惯、喜剧缺陷和不可替代的剧情功能。群像场景中至少两人的目标不全一致；"
                "角色可在主角不在场时推进自己的计划，并给主角制造阻力或意外帮助。"
                "做“换名测试”：若把两个角色互换而事件完全不变，说明声音与能力尚未分离。"
                "主要对手也要有自认正当的利益逻辑与行动能力，不靠突然降智证明主角正确。"
                "主角同时拥有公开任务与不能明说的动机，场景才会自然产生潜台词。"
            ),
        },
    },
    "corpus-subtext-dialogue": {
        "name": "带任务的对白与戏剧反讽",
        "description": "让重要对白同时执行试探、施压、交换、隐瞒或拖延，并由稳定人物声线承载。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["编剧", "主笔作家", "文学编辑"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "每轮重要对白至少完成两项：给信息、改变关系、争取利益、试探底线、拖延时间或制造误解。"
                "写清字面请求、真实诉求、不愿承认的前提和本轮后的权力变化；潜台词优先用反问、"
                "答非所问、条件交换或不必要细节表达，不急着用解释句替读者翻译。"
                "读者知道而说话人不知道的信息可形成戏剧反讽，但不能故意让角色说蠢话。"
                "遮住说话人标签后应仍能分辨职业、教养、胆量和习惯；幽默来自稳定缺陷与错位，"
                "不是突然讲段子。严禁所有人物用作者同一种机锋解释设定。"
            ),
        },
    },
    "corpus-motif-payoff": {
        "name": "物件母题与情绪债回收",
        "description": "让物件、称谓、动作或承诺反复出现并改变含义，把情绪回报建立在可回看的因果上。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["总导演", "编剧", "主笔作家", "文学编辑", "记忆管理员"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "每卷选择三至五个可触的母题物件、称谓、动作或承诺。首次出现要绑定欲望、创伤或交易；"
                "后续至少经历“出现—意义变化—危机兑现—结尾回收”三次变化。"
                "情绪宣泄前先积累具体代价，回报要落到吃、触摸、交还、共同使用或关系回应，"
                "不靠“她终于明白”式总结。终章可用主角新的选择重新解释开篇对象，使首尾形成因果闭环。"
                "追踪对象须进入线程账本：首次出现、每次实质变化、最终含义；"
                "不要频繁提醒读者“这是象征”，也不要把每个普通道具都强行升华。"
            ),
        },
    },
    "corpus-rule-reveal": {
        "name": "规则揭示、能力代价与尺度升级",
        "description": "通过实验、试炼、交易和冲突展示世界规则，让设定产生后果而不是说明文字。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["世界观设计师", "总导演", "编剧", "主笔作家", "逻辑审查员"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "重要规则必须写清触发、效果、代价、限制、反制和社会后果，首次出现绑定一次测试、"
                "交易、试炼或冲突。先用具体异常吸引问题，再让角色动手验证；答案要改变计划或局势。"
                "等级、组织、职业和排名用于预估风险与他人选择，不作百科式倾倒；新设定须提前埋信号。"
                "能力越强，代价、职责或盲点越清楚；规则改变后必须重新推演人物的策略和关系。"
                "若删除一段设定说明后情节、选择和风险都不受影响，说明该说明应压缩或改成动作。"
            ),
        },
    },
    "corpus-fairplay-twist": {
        "name": "公平反转与回旋镖收束",
        "description": "用于短篇、单元剧与卷末：反转前线索公平可见，反转后重解释前文而非凭空改规则。",
        "enabled": 0,
        "source_url": "workspace://novel-corpus/style-skills-20261227",
        "config": {
            "roles": ["编剧", "主笔作家", "逻辑审查员", "文学编辑"],
            "license": "workspace",
            "version": "2026-12-27",
            "attribution": "墨序原创：基于本地十部作品的通用技法归纳；不复刻原文、人物或作者个人文风。",
            "content": (
                "一篇或一个单元只做一至两个认知实验：先建立看似普通的职业、物件或目的，"
                "让角色按规则升级行动；反转揭示隐藏身份、真实代价或制度后果。"
                "反转线索必须至少提前出现一次，最好同时有物证与人物行为证据；揭晓后应让前文细节获得"
                "第二层含义，而不是临时增加新人物、新能力或新规则。结尾优先回到前面的物件、动作或承诺，"
                "形成荒诞、讽刺或温情回旋镖，由读者自行得出意义，不写道德说教。"
                "长篇只宜在卷末或局部章节偶用，禁止每章都靠最后一句翻转。"
            ),
        },
    },
}


BUILTIN_TOOLS = {
    "search_chapters": {
        "description": "在已定稿章节中按关键词检索原文片段和证据位置。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 120},
                "chapter_from": {"type": "integer", "minimum": 1},
                "chapter_to": {"type": "integer", "minimum": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": 8},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    "get_story_state": {
        "description": "读取指定章节时点的已确认事实、物品、位置、知识和状态。",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "maxLength": 120},
                "kind": {"type": "string", "maxLength": 40},
                "before_chapter": {"type": "integer", "minimum": 1},
            },
            "additionalProperties": False,
        },
    },
    "list_threads": {
        "description": "读取伏笔和叙事线程的状态、是否必须回收、到期章与证据。",
        "parameters": {
            "type": "object",
            "properties": {
                "active_only": {"type": "boolean"},
                "mandatory_only": {"type": "boolean"},
                "key": {"type": "string", "maxLength": 100},
            },
            "additionalProperties": False,
        },
    },
    "get_book_overview": {
        "description": "读取作品章节数、字数、标题与规划概要。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "audit_text": {
        "description": "确定性统计文本字数、段落、重复句、占位符和结束标点。",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 50000}
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    "analyze_prose": {
        "description": "确定性分析句长爆发度、段落长度、对白占比、标点、长句和高频中文词，不调用模型。",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 50000}
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    "find_repetition": {
        "description": "在已定稿章节和可选候选正文中查找逐句、规范化近重复及跨章 8 字片段。",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "maxLength": 50000},
                "chapter_from": {"type": "integer", "minimum": 1},
                "chapter_to": {"type": "integer", "minimum": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "additionalProperties": False,
        },
    },
    "get_character_state": {
        "description": "按指定章节时点读取某个人物的知识、状态、位置、关系和物品。",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "minLength": 1, "maxLength": 80},
                "before_chapter": {"type": "integer", "minimum": 1},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "get_chapter_plan": {
        "description": "读取指定章节的最终选稿细纲和卷章规划目标。",
        "parameters": {
            "type": "object",
            "properties": {"chapter": {"type": "integer", "minimum": 1}},
            "required": ["chapter"],
            "additionalProperties": False,
        },
    },
    "get_export_preflight": {
        "description": "检查定稿章节连续性、结尾完整性、重复句、篇幅和当前阻断问题。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}


CATALOG = [
    {
        "id": "community-ai-detector-zh",
        "kind": "skill",
        "name": "中文 AI 味检测器",
        "repo": "Yan-W-u/zh-novel-writing-toolkit",
        "url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit",
        "commit": "fabc0e6f9474378efc69a126bd8944553a923caa",
        "license": "MIT",
        "risk": "低",
        "recommendation": "首批推荐：纯提示词，只诊断中文长文的模板化痕迹。",
        "preset": "community-ai-detector-zh",
    },
    {
        "id": "community-deepseek-humanizer-zh",
        "kind": "skill",
        "name": "DeepSeek 中文长文去味",
        "repo": "Yan-W-u/zh-novel-writing-toolkit",
        "url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit",
        "commit": "fabc0e6f9474378efc69a126bd8944553a923caa",
        "license": "MIT",
        "risk": "低",
        "recommendation": "首批推荐：针对 DeepSeek 碎句、金句化与对话同腔，默认关闭，按需装配。",
        "preset": "community-deepseek-humanizer-zh",
    },
    {
        "id": "community-continuity-editor",
        "kind": "skill",
        "name": "连续性编辑（查询式）",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "首批推荐：把硬冲突与可能故意的叙事装置分开，适合逻辑审查员。",
        "preset": "community-continuity-editor",
    },
    {
        "id": "community-developmental-editor",
        "kind": "skill",
        "name": "结构编辑（Developmental Editor）",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：全书结构、节奏、弧光、赌注与因果的编辑信，不代写正文。",
        "preset": "community-developmental-editor",
    },
    {
        "id": "community-line-editor",
        "kind": "skill",
        "name": "句法编辑（Line Editor）",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：总结重复句式习惯与句法问题，只给方向，不替作者改句。",
        "preset": "community-line-editor",
    },
    {
        "id": "community-copy-editor",
        "kind": "skill",
        "name": "文字校订（Copy Editor）",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：只检查语法、标点、错别字与体例，豁免有意语体。",
        "preset": "community-copy-editor",
    },
    {
        "id": "community-beta-reader-panel",
        "kind": "skill",
        "name": "试读读者面板",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：多读者画像报告困惑、无聊、期待与继续阅读意愿，保留分歧。",
        "preset": "community-beta-reader-panel",
    },
    {
        "id": "community-agent-first-pages",
        "kind": "skill",
        "name": "开篇经纪人冷读",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：冷读开篇承诺、人物目标与首因效果，判断继续要稿或放弃。",
        "preset": "community-agent-first-pages",
    },
    {
        "id": "community-reverse-character-cards",
        "kind": "skill",
        "name": "人物卡反推",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：只从正文证据反推人物目标、创伤、声音、关系与弧光。",
        "preset": "community-reverse-character-cards",
    },
    {
        "id": "community-scene-architecture",
        "kind": "skill",
        "name": "场景结构与转向",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：检查场景目标、冲突、代价和退出状态是否驱动下一场。",
        "preset": "community-scene-architecture",
    },
    {
        "id": "community-psychic-distance",
        "kind": "skill",
        "name": "叙事距离与限知控制",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：识别叙事距离切换是目的性还是滑向全知旁白。",
        "preset": "community-psychic-distance",
    },
    {
        "id": "community-prose-rhythm",
        "kind": "skill",
        "name": "散文节奏与句法变化",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：分析句长、分句、停顿与节奏单调，保留作者声音。",
        "preset": "community-prose-rhythm",
    },
    {
        "id": "community-dialogue-gym",
        "kind": "skill",
        "name": "对话潜台词与声线",
        "repo": "Calliope-Editor/writing-skills",
        "url": "https://github.com/Calliope-Editor/writing-skills",
        "commit": "2fad031982cbbcb00c4da14c2fc9712d2daa78da",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已审阅 Skill：遮名检验人物声线，检查对话目的、潜台词、信息增量和权力变化。",
        "preset": "community-dialogue-gym",
    },
    {
        "id": "community-novel-writing-coach-zh",
        "kind": "skill",
        "name": "中文网文写作教练",
        "repo": "Yan-W-u/zh-novel-writing-toolkit",
        "url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit",
        "commit": "fabc0e6f9474378efc69a126bd8944553a923caa",
        "license": "MIT",
        "risk": "低",
        "recommendation": "纯 Markdown 中文写作教练：主题、场景价值转变、POV、说话档案与产生端去味。",
        "preset": "community-novel-writing-coach-zh",
    },
    {
        "id": "community-oh-story-review",
        "kind": "skill",
        "name": "网文三视角审稿",
        "repo": "zenstory-ai/oh-story-claudecode",
        "url": "https://github.com/zenstory-ai/oh-story-claudecode",
        "commit": "34e183f",
        "license": "MIT",
        "risk": "低",
        "recommendation": "从 9,900+ star 网文 Skill 中抽取三视角审稿；只使用单文件逻辑，不引入宿主脚本与多文件依赖。",
        "preset": "community-oh-story-review",
    },
    {
        "id": "builtin-prose-audit",
        "kind": "tool",
        "name": "中文长文确定性检查工具",
        "repo": "Yan-W-u/zh-novel-writing-toolkit",
        "url": "https://github.com/Yan-W-u/zh-novel-writing-toolkit",
        "commit": "fabc0e6f9474378efc69a126bd8944553a923caa",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已转化为墨序内置 analyze_prose / audit_text：句长、分句、标点比、台词、重复、占位符检查。",
        "builtin": True,
    },
    {
        "id": "builtin-story-audit",
        "kind": "tool",
        "name": "故事连续性与重复检查工具",
        "repo": "geobond13/fiction-forge",
        "url": "https://github.com/geobond13/fiction-forge",
        "commit": "d688004",
        "license": "MIT",
        "risk": "低",
        "recommendation": "已转化为墨序内置 get_character_state / find_repetition / get_export_preflight；不依赖外部服务。",
        "builtin": True,
    },
    {
        "id": "fiction-forge",
        "kind": "mcp",
        "name": "fiction-forge",
        "repo": "geobond13/fiction-forge",
        "url": "https://github.com/geobond13/fiction-forge",
        "commit": "d688004",
        "license": "MIT",
        "risk": "中",
        "recommendation": "高适配：冷读、角色时点查询、连续性和伏笔工具。需自行启动为 HTTP MCP，再在墨序填写端点。",
        "template": {
            "name": "fiction-forge",
            "description": "小说故事圣经、冷读与连续性只读工具（外部实验型 MCP）。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/geobond13/fiction-forge",
            "config": {
                "transport": "http",
                "url": "",
                "roles": ["逻辑审查员", "文学编辑"],
                "autoApprove": False,
                "timeout": 12,
                "allowPrivate": False,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "novel-workspace-mcp",
        "kind": "mcp",
        "name": "novel-workspace-mcp",
        "repo": "LiZh132707/novel-workspace-mcp",
        "url": "https://github.com/LiZh132707/novel-workspace-mcp",
        "commit": "dffcee8",
        "license": "MIT",
        "risk": "中高",
        "recommendation": "实验型：伏笔计划、角色网络、手稿诊断。依赖较重，只让它读取导出副本，不要双写墨序正典。",
        "template": {
            "name": "novel-workspace-mcp",
            "description": "小说工作区诊断工具；避免与墨序权威状态双写。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/LiZh132707/novel-workspace-mcp",
            "config": {
                "transport": "http",
                "url": "",
                "roles": ["逻辑审查员"],
                "autoApprove": False,
                "timeout": 15,
                "allowPrivate": False,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "fanqie-radar",
        "kind": "mcp",
        "name": "Fanqie Radar 市场研究",
        "repo": "WindXRan/fanqie-radar",
        "url": "https://github.com/WindXRan/fanqie-radar",
        "commit": "4a6bc83",
        "license": "MIT",
        "risk": "中",
        "recommendation": "榜单趋势与题材热度；优先离线快照，不让主笔默认联网。",
        "template": {
            "name": "Fanqie Radar 市场研究",
            "description": "中文网文榜单与趋势只读参考（需先按上游 README 启动 MCP）。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/WindXRan/fanqie-radar",
            "config": {
                "transport": "http",
                "url": "",
                "roles": ["总导演", "编剧"],
                "autoApprove": False,
                "timeout": 12,
                "allowPrivate": False,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "github-mcp",
        "kind": "mcp",
        "name": "GitHub 官方 MCP（只读）",
        "repo": "github/github-mcp-server",
        "url": "https://github.com/github/github-mcp-server",
        "commit": "abadc77",
        "license": "MIT",
        "risk": "中",
        "recommendation": "仅研究角色只读搜索资料；使用只读 Token，不默认开启写 Issue/PR。",
        "template": {
            "name": "GitHub 官方 MCP",
            "description": "读取 GitHub 仓库、Issue 和文档；建议只读 Token。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/github/github-mcp-server",
            "config": {
                "transport": "http",
                "url": "https://api.githubcopilot.com/mcp/",
                "roles": ["总导演", "编剧"],
                "autoApprove": False,
                "timeout": 15,
                "allowPrivate": False,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "notion-mcp",
        "kind": "mcp",
        "name": "Notion 官方 MCP",
        "repo": "makenotion/notion-mcp-server",
        "url": "https://github.com/makenotion/notion-mcp-server",
        "commit": "",
        "license": "MIT",
        "risk": "中",
        "recommendation": "读取作者的世界观、资料库和写作笔记；默认关闭自动调用。",
        "template": {
            "name": "Notion 官方 MCP",
            "description": "读取 Notion 中的资料与世界设定。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/makenotion/notion-mcp-server",
            "config": {
                "transport": "http",
                "url": "https://mcp.notion.com/mcp",
                "roles": ["编剧", "逻辑审查员"],
                "autoApprove": False,
                "timeout": 15,
                "allowPrivate": False,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "mcp-obsidian",
        "kind": "mcp",
        "name": "Obsidian Local REST MCP",
        "repo": "MarkusPfundstein/mcp-obsidian",
        "url": "https://github.com/MarkusPfundstein/mcp-obsidian",
        "commit": "",
        "license": "MIT",
        "risk": "中",
        "recommendation": "已有 Obsidian 资料库时使用；需本机 REST 插件与 HTTP 网关，默认不让主笔调用。",
        "template": {
            "name": "Obsidian 资料库 MCP",
            "description": "读取本地 Obsidian 写作资料库。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/MarkusPfundstein/mcp-obsidian",
            "config": {
                "transport": "http",
                "url": "",
                "roles": ["编剧", "逻辑审查员"],
                "autoApprove": False,
                "timeout": 12,
                "allowPrivate": True,
                "tokenHeader": "Authorization",
            },
        },
    },
    {
        "id": "exa-mcp",
        "kind": "mcp",
        "name": "Exa 语义搜索 MCP",
        "repo": "exa-labs/exa-mcp-server",
        "url": "https://github.com/exa-labs/exa-mcp-server",
        "commit": "main@2026-12-27",
        "license": "MIT",
        "risk": "中（外部付费服务）",
        "recommendation": "高质量语义搜索与网页检索，适合资料/背景研究；默认关闭，查询会外发模型生成的检索词。",
        "template": {
            "name": "Exa 语义搜索",
            "description": "Exa 远程搜索、网页抓取与深研究工具。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/exa-labs/exa-mcp-server",
            "config": {
                "transport": "http",
                "url": "https://mcp.exa.ai/mcp",
                "roles": ["总导演", "编剧", "逻辑审查员"],
                "autoApprove": False,
                "timeout": 15,
                "allowPrivate": False,
                "authMode": "query",
                "authName": "exaApiKey",
            },
        },
    },
    {
        "id": "tavily-mcp",
        "kind": "mcp",
        "name": "Tavily Research MCP",
        "repo": "tavily-ai/tavily-mcp",
        "url": "https://github.com/tavily-ai/tavily-mcp",
        "commit": "main@2026-12-27",
        "license": "MIT",
        "risk": "中（外部付费服务）",
        "recommendation": "实时搜索、网页抽取和站点遍历；仅在需要外部事实核验时审批，不默认交给主笔。",
        "template": {
            "name": "Tavily Research",
            "description": "实时搜索、extract、map 与 crawl 远程 MCP。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/tavily-ai/tavily-mcp",
            "config": {
                "transport": "http",
                "url": "https://mcp.tavily.com/mcp/",
                "roles": ["总导演", "编剧", "逻辑审查员"],
                "autoApprove": False,
                "timeout": 20,
                "allowPrivate": False,
                "authMode": "query",
                "authName": "tavilyApiKey",
            },
        },
    },
    {
        "id": "firecrawl-mcp",
        "kind": "mcp",
        "name": "Firecrawl MCP",
        "repo": "firecrawl/firecrawl-mcp-server",
        "url": "https://github.com/firecrawl/firecrawl-mcp-server",
        "commit": "main@2026-12-27",
        "license": "MIT",
        "risk": "中（外部付费服务）",
        "recommendation": "将公开网页转成干净 Markdown，适合作者资料库；匿名有有限额度，付费 Key 仅驻留进程。",
        "template": {
            "name": "Firecrawl 网页资料",
            "description": "网页抓取、搜索与 Markdown 抽取远程 MCP。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/firecrawl/firecrawl-mcp-server",
            "config": {
                "transport": "http",
                "url": "https://mcp.firecrawl.dev/v2/mcp",
                "roles": ["总导演", "编剧", "逻辑审查员"],
                "autoApprove": False,
                "timeout": 20,
                "allowPrivate": False,
                "authMode": "header",
                "authName": "Authorization",
            },
        },
    },
    {
        "id": "context7-mcp",
        "kind": "mcp",
        "name": "Context7 文档检索 MCP",
        "repo": "upstash/context7",
        "url": "https://github.com/upstash/context7",
        "commit": "3925157",
        "license": "MIT",
        "risk": "低到中",
        "recommendation": "查询软件库最新文档；主要用于维护墨序或写科技题材时核对技术概念，不参与文学风格判断。",
        "template": {
            "name": "Context7 文档检索",
            "description": "按库名查询最新版本文档与代码示例。",
            "kind": "mcp",
            "enabled": 0,
            "source_url": "https://github.com/upstash/context7",
            "config": {
                "transport": "http",
                "url": "https://mcp.context7.com/mcp",
                "roles": ["总导演", "编剧"],
                "autoApprove": False,
                "timeout": 15,
                "allowPrivate": False,
                "authMode": "header",
                "authName": "CONTEXT7_API_KEY",
            },
        },
    },
    {
        "id": "scrivener-mcp",
        "kind": "catalog",
        "name": "Scrivener MCP",
        "repo": "writerslogic/scrivener-mcp",
        "url": "https://github.com/writerslogic/scrivener-mcp",
        "commit": "d58ebfa",
        "license": "AGPL-3.0",
        "risk": "高（许可证与宿主依赖）",
        "recommendation": "只适用于已有 Scrivener 的用户；AGPL 项目不复制进墨序，也不设一键安装。",
    },
    {
        "id": "qianbi-novel",
        "kind": "catalog",
        "name": "QianBi-Novel 千笔一文",
        "repo": "GLFzr/QianBi-Novel",
        "url": "https://github.com/GLFzr/QianBi-Novel",
        "commit": "",
        "license": "MIT",
        "risk": "中",
        "recommendation": "世界书、状态卡、伏笔和确定性校验体系扎实；依赖多文件 Python 脚本，不整包注入，只作能力目录与后续受控工具移植。",
    },
    {
        "id": "oh-story-full",
        "kind": "catalog",
        "name": "oh-story-claudecode 完整网文技能包",
        "repo": "zenstory-ai/oh-story-claudecode",
        "url": "https://github.com/zenstory-ai/oh-story-claudecode",
        "commit": "34e183f",
        "license": "MIT",
        "risk": "中",
        "recommendation": "9,900+ star，中文网文工艺成熟；完整包依赖宿主、子代理、Node/Python 脚本与文件追踪，不原样注入。墨序已单点适配三视角审稿。",
    },
    {
        "id": "mcp-server-fanqie",
        "kind": "catalog",
        "name": "番茄小说搜索与书架 MCP",
        "repo": "fysh1010/mcp-server-fanqie",
        "url": "https://github.com/fysh1010/mcp-server-fanqie",
        "commit": "28a32ce",
        "license": "MIT",
        "risk": "中高",
        "recommendation": "涉及账号扫码、外部站点和版权正文，仅作外部目录；不默认暴露给主笔，也不提供一键接入。",
    },
    {
        "id": "playwright-mcp",
        "kind": "catalog",
        "name": "Microsoft Playwright MCP",
        "repo": "microsoft/playwright-mcp",
        "url": "https://github.com/microsoft/playwright-mcp",
        "commit": "1c98b42",
        "license": "Apache-2.0",
        "risk": "高（浏览器与网络权限）",
        "recommendation": "只适合独立研究角色查公开网页；需要沙箱、逐次审批和隔离登录态，当前不开放给自动写作主链。",
    },
]


_secrets = {}


def _json(value, fallback):
    try:
        return json.loads(value) if value else fallback
    except (TypeError, json.JSONDecodeError):
        return fallback


def _dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _now():
    return time.time()


def install_defaults():
    import server

    with server.db() as c:
        c.execute(
            """insert or ignore into extensions(id,kind,name,description,enabled,source_url,config,created,updated)
               values(?,?,?,?,?,?,?,?,?)""",
            (
                BUILTIN_ID,
                "builtin",
                "墨序只读上下文工具",
                "章节检索、故事状态、伏笔线程、规划概览和确定性文本检查，不执行命令、不联网。",
                1,
                "workspace://extensions.py",
                _dump(
                    {
                        "roles": ["总导演", "编剧", "主笔作家", "逻辑审查员", "文学编辑"],
                        "autoApprove": True,
                        "tools": list(BUILTIN_TOOLS),
                    }
                ),
                _now(),
                _now(),
            ),
        )
        for name, spec in BUILTIN_TOOLS.items():
            c.execute(
                """insert or ignore into extension_tools(id,extension_id,name,description,schema,enabled,approved,discovered)
                   values(?,?,?,?,?,1,1,?)""",
                (
                    f"{BUILTIN_ID}:{name}",
                    BUILTIN_ID,
                    name,
                    spec["description"],
                    _dump(spec["parameters"]),
                    _now(),
                ),
            )
        for sid, spec in SKILLS.items():
            existing = c.execute(
                "select config from extensions where id=?", (sid,)
            ).fetchone()
            if not existing:
                c.execute(
                    """insert into extensions(id,kind,name,description,enabled,source_url,config,created,updated)
                       values(?,?,?,?,?,?,?,?,?)""",
                    (
                        sid,
                        "skill",
                        spec["name"],
                        spec["description"],
                        spec["enabled"],
                        spec["source_url"],
                        _dump(spec["config"]),
                        _now(),
                        _now(),
                    ),
                )
                continue
            seed_pack = (spec.get("config") or {}).get("style_pack")
            if not isinstance(seed_pack, dict) or not seed_pack:
                continue
            old_config = _json(existing["config"], {})
            old_version = tuple(
                int(x)
                for x in re.findall(r"\d+", str(old_config.get("version") or ""))
            )
            seed_version = tuple(
                int(x)
                for x in re.findall(
                    r"\d+", str((spec.get("config") or {}).get("version") or "")
                )
            )
            if old_version and old_version >= seed_version:
                continue
            merged = {**spec["config"], "roles": (spec["config"] or {}).get("roles") or []}
            c.execute(
                """update extensions set name=?,description=?,source_url=?,config=?,updated=?
                   where id=?""",
                (
                    spec["name"],
                    spec["description"],
                    spec["source_url"],
                    _dump(merged),
                    _now(),
                    sid,
                ),
            )
        for item in CATALOG:
            if item["id"] not in {
                "exa-mcp",
                "firecrawl-mcp",
                "context7-mcp",
                "tavily-mcp",
                "github-mcp",
                "notion-mcp",
            }:
                continue
            template = item["template"]
            config = dict(template["config"])
            config["autoApprove"] = False
            ext_id = "community-" + item["id"]
            c.execute(
                """insert or ignore into extensions(id,kind,name,description,enabled,source_url,config,created,updated)
                   values(?,?,?,?,0,?,?,?,?)""",
                (
                    ext_id,
                    "mcp",
                    template["name"],
                    template["description"],
                    template["source_url"],
                    _dump(config),
                    _now(),
                    _now(),
                ),
            )


def _public_config(kind, config, ext_id):
    data = dict(config)
    if kind == "mcp":
        data.pop("token", None)
        data["hasToken"] = bool(_secrets.get(ext_id, {}).get("token"))
    return data


def list_view():
    import server

    with server.db() as c:
        rows = [dict(r) for r in c.execute("select * from extensions order by kind,id")]
        installed = {r["id"] for r in rows}
        for row in rows:
            row["config"] = _public_config(
                row["kind"], _json(row["config"], {}), row["id"]
            )
            row["builtin_definition"] = row["id"] in SKILLS
            row["enabled"] = bool(row["enabled"])
            row["tools"] = [
                {
                    **dict(t),
                    "schema": _json(t["schema"], {}),
                    "enabled": bool(t["enabled"]),
                    "approved": bool(t["approved"]),
                }
                for t in c.execute(
                    "select * from extension_tools where extension_id=? order by name",
                    (row["id"],),
                )
            ]
            stats = c.execute(
                """select count(*) total,
                   sum(case when state='完成' then 1 else 0 end) ok,
                   max(started) last_at
                   from extension_calls where extension_id=?""",
                (row["id"],),
            ).fetchone()
            row["stats"] = {
                "total": stats["total"] or 0,
                "ok": stats["ok"] or 0,
                "last_at": stats["last_at"],
            }
    catalog = []
    for item in CATALOG:
        row = dict(item)
        target = item.get("preset") or (
            "community-" + item["id"] if item.get("template") else item.get("id")
        )
        row["installed"] = bool(item.get("builtin")) or target in installed
        catalog.append(row)
    return {
        "extensions": rows,
        "catalog": catalog,
        "roles": ROLES,
        "coreSkillIds": CORE_SKILL_IDS,
    }


def _book_skill_rows(c):
    rows = {
        r["id"]: dict(r)
        for r in c.execute(
            "select * from extensions where kind='skill' order by id"
        )
    }
    for ext_id in CORE_SKILL_IDS:
        if ext_id not in rows and ext_id in SKILLS:
            spec = SKILLS[ext_id]
            rows[ext_id] = {
                "id": ext_id,
                "kind": "skill",
                "name": spec["name"],
                "description": spec["description"],
                "enabled": bool(spec.get("enabled")),
                "source_url": spec.get("source_url", ""),
                "config": _dump(spec.get("config") or {}),
            }
    return rows


def _skill_public(row):
    config = _json(row.get("config"), {})
    style_pack = config.get("style_pack")
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row.get("description") or "",
        "roles": config.get("roles") or [],
        "enabled": bool(row.get("enabled")),
        "source_url": row.get("source_url") or "",
        "is_style_pack": isinstance(style_pack, dict) and bool(style_pack),
        "style_genre": (
            style_pack.get("genre") if isinstance(style_pack, dict) else ""
        ),
    }


def _style_pack_rows(rows):
    result = []
    for ext_id, row in rows.items():
        config = _json(row.get("config"), {})
        pack = config.get("style_pack")
        if isinstance(pack, dict) and pack:
            result.append((ext_id, row, pack))
    return result


def _style_pack_terms(pack):
    raw = pack.get("genre_terms")
    if isinstance(raw, str):
        terms = re.split(r"[,，、\n]+", raw)
    elif isinstance(raw, list):
        terms = raw
    else:
        terms = []
    if not terms and pack.get("genre"):
        terms = [pack["genre"]]
    return [str(x).strip() for x in terms if str(x).strip()][:24]


def normalize_book_skills(value):
    """Validate per-book Skill selection; core guards are always included."""
    if not isinstance(value, list):
        raise ValueError("skill_ids 必须是 Skill 编号列表")
    import server

    with server.db() as c:
        rows = _book_skill_rows(c)
    installed = set(rows)
    style_ids = {ext_id for ext_id, _, _ in _style_pack_rows(rows)}
    clean = []
    for item in value:
        ext_id = str(item or "").strip()
        if not ext_id or ext_id in clean:
            continue
        if ext_id not in installed:
            raise ValueError(f"未知 Skill：{ext_id}")
        if ext_id not in CORE_SKILL_IDS:
            clean.append(ext_id)
    optional_count = sum(ext_id not in style_ids for ext_id in clean)
    if optional_count > MAX_BOOK_OPTIONAL_SKILLS:
        raise ValueError(f"可选 Skill 最多选择 {MAX_BOOK_OPTIONAL_SKILLS} 个")
    return CORE_SKILL_IDS + clean


def required_style_skill_ids(settings):
    import server

    a = settings if isinstance(settings, dict) else {}
    values = []
    for key in (
        "小说题材",
        "时代背景",
        "世界风格",
        "力量体系",
        "剧情流派",
        "故事氛围",
        "idea",
    ):
        value = a.get(key)
        if isinstance(value, list):
            values.extend(str(x) for x in value)
        elif value not in (None, ""):
            values.append(str(value))
    context = " ".join(values)
    with server.db() as c:
        rows = _book_skill_rows(c)
    matches = []
    for ext_id, _row, pack in _style_pack_rows(rows):
        if pack.get("auto_bind", True) is False:
            continue
        score = sum(
            max(1, len(term))
            for term in _style_pack_terms(pack)
            if term and term in context
        )
        if score > 0:
            matches.append((score, ext_id))
    matches.sort(key=lambda item: (-item[0], item[1]))
    return [matches[0][1]] if matches else []


def style_pack_by_id(ext_id):
    import server

    with server.db() as c:
        row = c.execute(
            "select * from extensions where id=? and kind='skill'", (str(ext_id),)
        ).fetchone()
    if not row:
        return None
    item = dict(row)
    config = _json(item.get("config"), {})
    pack = config.get("style_pack")
    if not isinstance(pack, dict) or not pack:
        return None
    return {
        "id": item["id"],
        "name": item["name"],
        "description": item.get("description") or "",
        "config": config,
        "style_pack": pack,
    }


def suggest_skills(settings, limit=4):
    """Recommend a compact, task-specific Skill set from draft settings."""
    import server

    a = settings if isinstance(settings, dict) else {}
    values = []
    for key in (
        "小说题材",
        "时代背景",
        "世界风格",
        "力量体系",
        "故事氛围",
        "剧情流派",
        "写作风格",
        "叙事视角",
        "叙事节奏",
        "感情线",
        "阅读密度",
    ):
        value = a.get(key)
        if isinstance(value, list):
            values.extend(str(x) for x in value)
        elif value not in (None, ""):
            values.append(str(value))
    values.append(str(a.get("idea") or ""))
    values.append(str(a.get("title") or ""))
    if a.get("人物来源") in (None, "", "人工填写"):
        values.append(str(a.get("人物设定") or ""))
    if a.get("大纲来源") in (None, "", "人工填写"):
        values.append(str(a.get("故事大纲") or ""))
    if a.get("人物来源") != "人工填写":
        values.extend(
            " ".join(str(v) for v in c.values())
            for c in (a.get("characters") or [])
            if isinstance(c, dict)
        )
    context = " ".join(values)
    try:
        count = int(a.get("count") or 0)
    except (TypeError, ValueError):
        count = 0

    def has(*terms):
        return [term for term in terms if term and term in context]

    scored = {}

    def add(ext_id, score, reason):
        if score <= 0:
            return
        old = scored.get(ext_id)
        if old is None or score > old[0]:
            scored[ext_id] = (round(score, 2), reason)

    required_ids = required_style_skill_ids(a)
    style = has("白描", "写实", "细腻", "古典", "电影感", "网文爽感")
    add(
        "corpus-style-bible",
        5.5 + (0.8 if style else 0),
        "先建立书级风格合同，统一视角、句段节奏、对白密度与章末方式。",
    )
    hook = has("紧凑", "多反转", "网文爽感", "升级流", "多视角")
    add(
        "corpus-serial-hook-engine",
        2.5 + (2.5 if count >= 10 else 1) + (1.5 if hook else 0),
        "按题材设置章节主问题、阶段回报和轮换章末驱动，避免连续同一种场景骨架。",
    )
    emotional = has("温暖", "细腻", "写实", "言情", "感情线", "治愈", "重生", "穿越")
    add(
        "corpus-motif-payoff",
        2 + (1.6 * min(3, len(emotional))) + (0.5 if count >= 20 else 0),
        "把关键物件、承诺和人物创伤做成可回收的情绪债，在阶段高潮与结尾改变含义。",
    )
    if has("群像", "探案", "历史", "武侠", "多视角") or len(
        [x for x in (a.get("characters") or []) if x]
    ) >= 2:
        matched = has("群像", "探案", "历史", "武侠", "多视角")
        add(
            "corpus-ensemble-agenda",
            3 + 1.3 * len(matched),
            "为群像人物建立独立议程、能力边界和私人目标，避免配角只等主角发话。",
        )
    if has("历史", "言情", "悬疑", "探案", "群像", "权谋", "古典") or a.get(
        "感情线"
    ) not in (None, "", [], ["无感情线"]):
        matched = has("历史", "言情", "悬疑", "探案", "群像", "权谋", "古典")
        add(
            "corpus-subtext-dialogue",
            2 + 1.2 * len(matched),
            "让重要对白同时完成试探、施压、交换或隐瞒，并保持人物声线与戏剧反讽。",
        )
    if has("科幻", "悬疑", "荒诞", "多反转", "秘密", "谜", "异常", "未来", "时间"):
        matched = has("科幻", "悬疑", "荒诞", "多反转", "秘密", "谜", "异常", "未来", "时间")
        add(
            "corpus-problem-ladder",
            2.5 + 1.2 * len(matched) + (1.5 if count and count <= 12 else 0),
            "用一个核心异常推进“问题—答案—更大问题”，防止靠不断新增设定救场。",
        )
    if has("悬疑", "探案", "荒诞", "多反转", "科幻") or (0 < count <= 12):
        matched = has("悬疑", "探案", "荒诞", "多反转", "科幻")
        add(
            "corpus-fairplay-twist",
            2 + 1.2 * len(matched) + (1.6 if 0 < count <= 12 else 0),
            "让反转线索提前可见，并在结尾重新解释已有物件、身份或代价。",
        )
    if has("探案", "悬疑", "群像", "单元", "荒诞") or (0 < count <= 15):
        matched = has("探案", "悬疑", "群像", "单元", "荒诞")
        add(
            "corpus-case-mainline",
            1.5 + 1.3 * len(matched) + (1 if 0 < count <= 15 else 0),
            "每个单元既当场收束，又交付人物变化与一格主线增量。",
        )
    power = has(
        "玄幻",
        "仙侠",
        "奇幻",
        "童话",
        "科幻",
        "武侠",
        "修仙",
        "异能",
        "魔法",
        "机械改造",
        "赛博朋克",
        "东方玄幻",
        "诡异复苏",
        "克苏鲁",
    )
    if power:
        add(
            "corpus-rule-reveal",
            2 + min(4, 1.1 * len(power)),
            "通过测试、交易和冲突展示规则、能力代价、限制与社会后果。",
        )
    progression = has("升级流", "凡人流", "修仙", "玄幻", "仙侠", "网文爽感", "武道")
    if progression:
        add(
            "corpus-progression-payoff",
            2 + 1.2 * len(progression) + (1 if count >= 20 else 0),
            "建立阶段目标、升级代价和可见回报，防止战力与爽点无因果膨胀。",
        )
    if has("第三人称限知", "第一人称", "细腻", "写实"):
        matched = has("第三人称限知", "第一人称", "细腻", "写实")
        add(
            "community-psychic-distance",
            1.5 + 1.1 * len(matched),
            "控制叙事距离、人物感知与限知边界，避免在细节段滑向全知旁白。",
        )
    if has("网文爽感", "多反转", "群像", "多视角") or count >= 20:
        matched = has("网文爽感", "多反转", "群像", "多视角")
        add(
            "community-novel-writing-coach-zh",
            1.5 + 1.1 * len(matched) + (1 if count >= 20 else 0),
            "在生成端落实主题、场景价值转变、人物声线与反套路收尾。",
        )
    model = str(a.get("model") or "").lower()
    if "deepseek" in model or has("网文爽感", "紧凑", "多反转"):
        add(
            "community-deepseek-humanizer-zh",
            1.5 + (2 if "deepseek" in model else 0) + (1 if hook else 0),
            "针对长文碎句、排比、金句化和同腔对话做最小修订。",
        )
    if has("探案", "群像", "电影感", "动作"):
        matched = has("探案", "群像", "电影感", "动作")
        add(
            "community-scene-architecture",
            1 + 1.2 * len(matched),
            "逐场检查目标、阻力、选择、代价和退出状态是否驱动下一场。",
        )
    if has("群像", "言情", "历史", "探案"):
        matched = has("群像", "言情", "历史", "探案")
        add(
            "community-dialogue-gym",
            1 + 1.2 * len(matched),
            "检查对话声线、潜台词、权力变化和每轮对白的信息增量。",
        )
    reading_raw = a.get("阅读密度")
    reading_text = (
        " ".join(str(x) for x in reading_raw)
        if isinstance(reading_raw, list)
        else str(reading_raw or "")
    )
    complex_clues = has(
        "规则",
        "副本",
        "悬疑",
        "探案",
        "推理",
        "诡异复苏",
        "克苏鲁",
        "怪谈",
        "末日",
        "多线索",
        "群像",
        "多视角",
    )
    if "易读优先" in reading_text or (complex_clues and (
        "悬疑" in context
        or "规则" in context
        or "副本" in context
        or "多线索" in context
    )):
        beta_score = (
            9.5
            if "易读优先" in reading_text
            else 4.5 + min(2.4, 0.6 * len(complex_clues))
        )
        add(
            "community-beta-reader-panel",
            beta_score,
            "用不同读者画像检查初次阅读的困惑与走神点，重点拦截规则、术语和证据物同时过载。",
        )
        if "易读优先" in reading_text:
            add(
                "community-agent-first-pages",
                9.0,
                "以没有梗概和人物卡的经纪读者视角冷读首章，检查首屏是否交代人物、当下目标、阻力与继续阅读理由。",
            )

    with server.db() as c:
        rows = _book_skill_rows(c)
    ranked = []
    for ext_id, (score, reason) in scored.items():
        if ext_id in required_ids:
            continue
        row = rows.get(ext_id)
        if not row or ext_id in CORE_SKILL_IDS:
            continue
        item = _skill_public(row)
        item.update({"score": score, "reason": reason})
        ranked.append(item)
    ranked.sort(key=lambda x: (-x["score"], x["id"]))
    suggested = ranked[: max(1, min(8, int(limit or 4)))]
    core = [
        _skill_public(rows[ext_id])
        for ext_id in CORE_SKILL_IDS + required_ids
        if ext_id in rows
    ]
    for item in core:
        if item["id"] in required_ids:
            item["required"] = True
    return {
        "core": core,
        "suggested": suggested,
        "required_ids": required_ids,
        "default_ids": CORE_SKILL_IDS
        + required_ids
        + [x["id"] for x in suggested],
        "total_skills": len(rows),
        "max_optional": MAX_BOOK_OPTIONAL_SKILLS,
    }


def _validate_source(url):
    if not url:
        return ""
    url = str(url).strip()
    if url.startswith("workspace://"):
        return url[:500]
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("来源地址必须是 HTTPS 或 workspace://")
    return url[:500]


def _safe_url(value, allow_private=False, resolve=True):
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.username or parsed.password:
        raise ValueError("MCP URL 不得内嵌用户名或密码")
    local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("MCP URL 必须是 HTTPS；本机端点可用 http://127.0.0.1")
    if parsed.scheme == "http" and not local and not allow_private:
        raise ValueError("远程 MCP 必须使用 HTTPS")
    if parsed.hostname in {
        "169.254.169.254",
        "metadata.google.internal",
        "100.100.100.200",
    }:
        raise ValueError("禁止访问云元数据地址")
    if not resolve:
        return raw
    try:
        addresses = {
            x[4][0]
            for x in socket.getaddrinfo(
                parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
        }
    except OSError as exc:
        raise ValueError(f"无法解析 MCP 主机：{exc}") from None
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (
            not allow_private
            and not local
            and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved)
        ):
            raise ValueError("MCP URL 解析到内网/保留地址；如确为本机服务请显式允许私有网络")
    return raw


def _clean_style_pack(raw):
    if raw in (None, {}, ""):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("文风包配置格式无效")

    def text(key, limit):
        return str(raw.get(key) or "").strip()[:limit]

    genre = text("genre", 40)
    terms_raw = raw.get("genre_terms")
    if isinstance(terms_raw, str):
        terms = re.split(r"[,，、\n]+", terms_raw)
    elif isinstance(terms_raw, list):
        terms = terms_raw
    else:
        terms = []
    terms = list(
        dict.fromkeys(
            str(x).strip()[:30] for x in terms if str(x).strip()
        )
    )[:24]
    if not genre:
        raise ValueError("文风包必须填写题材名称")
    if not terms:
        terms = [genre]
    paragraph = raw.get("paragraph_profile")
    if not isinstance(paragraph, dict):
        paragraph = {}

    def number(key, default, low, high):
        try:
            value = float(paragraph.get(key, default))
        except (TypeError, ValueError):
            value = default
        return max(low, min(high, value))

    target_chars = number("target_chars", 45, 20, 200)
    result = {
        "genre": genre,
        "auto_bind": bool(raw.get("auto_bind", True)),
        "genre_terms": terms,
        "positioning": text("positioning", 500),
        "reader_promise": text("reader_promise", 1000),
        "story_rules": text("story_rules", 5000),
        "prose_rules": text("prose_rules", 5000),
        "narrative_distance": text("narrative_distance", 1000),
        "rhythm": text("rhythm", 1000),
        "power_expression": text("power_expression", 1000),
        "progression": text("progression", 1000),
        "dialogue": text("dialogue", 1000),
        "ending": text("ending", 1000),
        "positive_examples": text("positive_examples", 3000),
        "negative_examples": text("negative_examples", 3000),
        "paragraph_profile": {
            "target_chars": int(round(target_chars)),
            "short_ratio_min": round(number("short_ratio_min", 0.18, 0, 1), 3),
            "long_ratio_min": round(number("long_ratio_min", 0.03, 0, 1), 3),
            "very_long_ratio_min": round(
                number("very_long_ratio_min", 0, 0, 1), 3
            ),
            "dialogue_ratio_min": round(
                number("dialogue_ratio_min", 0.15, 0, 1), 3
            ),
            "dialogue_paragraph_ratio_min": round(
                number("dialogue_paragraph_ratio_min", 0.25, 0, 1), 3
            ),
            "near_median_run_max": int(
                round(number("near_median_run_max", 5, 1, 12))
            ),
            "single_sentence_ratio_min": round(
                number("single_sentence_ratio_min", 0.15, 0, 1), 3
            ),
            "two_three_sentence_ratio_max": round(
                number("two_three_sentence_ratio_max", 0.68, 0, 1), 3
            ),
            "one_two_sentence_ratio_min": round(
                number("one_two_sentence_ratio_min", 0.72, 0, 1), 3
            ),
            "three_sentence_ratio_max": round(
                number("three_sentence_ratio_max", 0.28, 0, 1), 3
            ),
        },
    }
    role_content = raw.get("role_content")
    if isinstance(role_content, dict):
        clean_roles = {
            role: str(value).strip()[:5000]
            for role, value in role_content.items()
            if role in ROLES and str(value or "").strip()
        }
        if clean_roles:
            result["role_content"] = clean_roles
    if not any(
        result[key]
        for key in ("positioning", "story_rules", "prose_rules")
    ):
        raise ValueError("文风包至少填写定位、故事规则或文笔规则之一")
    return result


def save_extension(payload):
    import server

    kind = str(payload.get("kind") or "").strip()
    if kind not in {"skill", "mcp"}:
        raise ValueError("只支持 skill 或 mcp 扩展")
    name = str(payload.get("name") or "").strip()[:100]
    if not name:
        raise ValueError("请填写名称")
    ext_id = str(payload.get("id") or "").strip()
    with server.db() as c:
        existing = (
            c.execute("select * from extensions where id=?", (ext_id,)).fetchone()
            if ext_id
            else None
        )
    existing_config = _json(existing["config"], {}) if existing else {}
    editable_style_pack = bool(
        existing
        and existing["kind"] == "skill"
        and (
            ext_id.startswith("style-")
            or (
                isinstance(existing_config.get("style_pack"), dict)
                and existing_config.get("style_pack")
            )
        )
    )
    if ext_id.startswith("builtin-") or (ext_id in SKILLS and not editable_style_pack):
        raise ValueError("内置 Skill 可直接启停，不能覆盖内容")
    if (
        ext_id
        and not editable_style_pack
        and not re.fullmatch(r"community-[a-zA-Z0-9_-]{1,50}", ext_id)
    ):
        raise ValueError("扩展编号只能使用 community- 开头的字母数字")
    if not ext_id:
        ext_id = "community-" + hashlib.sha256(
            f"{kind}:{name}:{time.time_ns()}".encode()
        ).hexdigest()[:12]
    description = str(payload.get("description") or "").strip()[:500]
    source_url = _validate_source(payload.get("source_url") or "")
    enabled = 1 if payload.get("enabled") else 0
    roles = [r for r in payload.get("roles", []) if r in ROLES]
    if not roles:
        raise ValueError("至少绑定一个角色")
    if existing and existing["kind"] != kind:
        raise ValueError("不能改变已存在扩展的类型")
    if kind == "skill":
        content = str(payload.get("content") or "").strip()
        if not 20 <= len(content) <= 12000:
            raise ValueError("Skill 正文需为 20–12000 字符")
        old = _json(existing["config"], {}) if existing else {}
        config = {
            **old,
            "roles": roles,
            "content": content,
            "license": str(payload.get("license") or old.get("license") or "")[:80],
            "version": str(payload.get("version") or old.get("version") or "")[:80],
            "attribution": str(payload.get("attribution") or old.get("attribution") or "")[:300],
        }
        if "style_pack" in payload:
            style_pack = _clean_style_pack(payload.get("style_pack"))
            if style_pack:
                config["style_pack"] = style_pack
            else:
                config.pop("style_pack", None)
    else:
        raw_url = payload.get("url") or ""
        url = (
            _safe_url(
                raw_url, bool(payload.get("allowPrivate", False)), resolve=False
            )
            if raw_url or enabled
            else ""
        )
        timeout = payload.get("timeout", 12)
        if type(timeout) is not int or not 3 <= timeout <= 30:
            raise ValueError("超时时间需为 3–30 秒")
        old = _json(existing["config"], {}) if existing else {}
        config = {
            "transport": "http",
            "url": url,
            "roles": roles,
            # New or edited endpoints always require a fresh health check and explicit approval.
            "autoApprove": False,
            "timeout": timeout,
            "allowPrivate": bool(payload.get("allowPrivate", False)),
            "authMode": str(payload.get("authMode") or "header"),
            "authName": str(
                payload.get("authName")
                or payload.get("tokenHeader")
                or "Authorization"
            )[:80],
            "health": old.get("health") if old.get("url") == url else None,
        }
        if config["authMode"] not in {"header", "query", "path"}:
            raise ValueError("认证方式只能是 header、query 或 path")
        if config["authMode"] == "path" and "{token}" not in url:
            raise ValueError("路径认证的 URL 必须包含 {token} 占位符")
        token = payload.get("token")
        if payload.get("clearSecret"):
            _secrets.pop(ext_id, None)
        elif token:
            _secrets.setdefault(ext_id, {})["token"] = str(token).strip()
    with server.db() as c:
        c.execute(
            """insert into extensions(id,kind,name,description,enabled,source_url,config,created,updated)
               values(?,?,?,?,?,?,?,?,?)
               on conflict(id) do update set name=excluded.name,description=excluded.description,
               enabled=excluded.enabled,source_url=excluded.source_url,config=excluded.config,updated=excluded.updated""",
            (
                ext_id,
                kind,
                name,
                description,
                enabled,
                source_url,
                _dump(config),
                _now(),
                _now(),
            ),
        )
        if kind == "mcp":
            c.execute(
                "update extension_tools set approved=0,enabled=1 where extension_id=?",
                (ext_id,),
            )
    return get_extension(ext_id, include_secret=False)


def get_extension(ext_id, include_secret=False):
    import server

    with server.db() as c:
        row = c.execute("select * from extensions where id=?", (ext_id,)).fetchone()
        if not row:
            raise ValueError("扩展不存在")
        item = dict(row)
        item["config"] = _public_config(
            item["kind"], _json(item["config"], {}), item["id"]
        )
        if include_secret:
            item["secret"] = _secrets.get(ext_id, {}).get("token", "")
        item["enabled"] = bool(item["enabled"])
        item["tools"] = [
            {
                **dict(t),
                "schema": _json(t["schema"], {}),
                "enabled": bool(t["enabled"]),
                "approved": bool(t["approved"]),
            }
            for t in c.execute(
                "select * from extension_tools where extension_id=? order by name",
                (ext_id,),
            )
        ]
        return item


def toggle_extension(payload):
    import server

    ext_id = str(payload.get("id") or "")
    enabled = 1 if payload.get("enabled") else 0
    with server.db() as c:
        row = c.execute("select * from extensions where id=?", (ext_id,)).fetchone()
        if not row:
            raise ValueError("扩展不存在")
        c.execute(
            "update extensions set enabled=?,updated=? where id=?",
            (enabled, _now(), ext_id),
        )
    return get_extension(ext_id)


def delete_extension(payload):
    import server

    ext_id = str(payload.get("id") or "")
    if ext_id == BUILTIN_ID or ext_id in SKILLS:
        raise ValueError("内置扩展不能删除，只能停用")
    with server.db() as c:
        row = c.execute("select * from extensions where id=?", (ext_id,)).fetchone()
        if not row:
            raise ValueError("扩展不存在")
        c.execute("delete from extension_tools where extension_id=?", (ext_id,))
        c.execute("delete from extensions where id=?", (ext_id,))
    _secrets.pop(ext_id, None)
    return True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("MCP 请求不允许自动重定向，请直接配置最终端点")


def _parse_mcp_response(raw, content_type, request_id):
    if len(raw) > 1_500_000:
        raise ValueError("MCP 响应超过 1.5 MB 上限")
    text = raw.decode("utf-8", "replace")
    objects = []
    if "text/event-stream" in content_type:
        chunks = []
        for line in text.splitlines():
            if line.startswith("data:"):
                chunks.append(line[5:].strip())
        for chunk in chunks:
            try:
                objects.append(json.loads(chunk))
            except json.JSONDecodeError:
                continue
    else:
        try:
            value = json.loads(text)
            objects = value if isinstance(value, list) else [value]
        except json.JSONDecodeError:
            raise ValueError("MCP 返回的不是合法 JSON") from None
    for obj in objects:
        if isinstance(obj, dict) and obj.get("id") == request_id:
            if "error" in obj:
                err = obj["error"]
                raise ValueError(
                    f"MCP 错误：{err.get('message') if isinstance(err, dict) else err}"
                )
            return obj.get("result", {})
    raise ValueError("MCP 响应中没有匹配的 JSON-RPC 结果")


def _mcp_post(config, method, params=None, request_id=None, session=None):
    secret = _secrets.get(config.get("_id"), {}).get("token")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2024-11-05",
        "User-Agent": "moxu-local-mcp/2",
    }
    auth_mode = config.get("authMode") or "header"
    auth_name = config.get("authName") or config.get("tokenHeader") or "Authorization"
    url = config["url"]
    _safe_url(
        url.replace("{token}", "token"),
        bool(config.get("allowPrivate", False)),
    )
    if secret:
        if auth_mode == "query":
            url += ("&" if "?" in url else "?") + urlencode({auth_name: secret})
        elif auth_mode == "path":
            url = url.replace("{token}", quote(secret, safe=""))
        else:
            headers[auth_name] = (
                "Bearer " + secret
                if auth_name.lower() == "authorization"
                else secret
            )
    if session:
        headers["Mcp-Session-Id"] = session
    body = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        body["id"] = request_id
    if params is not None:
        body["params"] = params
    req = urllib.request.Request(
        url, _dump(body).encode(), headers, method="POST"
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=config.get("timeout", 12)) as res:
            raw = res.read(1_500_001)
            headers_out = dict(res.headers)
            if (
                request_id is None
                or res.status in (202, 204)
                or not raw.strip()
            ):
                return None, headers_out.get("Mcp-Session-Id") or session
            value = _parse_mcp_response(
                raw, res.headers.get("Content-Type", ""), request_id
            )
            return value, res.headers.get("Mcp-Session-Id") or session
    except urllib.error.HTTPError as exc:
        snippet = exc.read(300).decode("utf-8", "replace")
        raise ValueError(f"MCP HTTP {exc.code}：{snippet[:200]}") from None
    except urllib.error.URLError as exc:
        raise ValueError(f"MCP 连接失败：{exc.reason}") from None


def _mcp_session(config):
    cfg = {**config, "_id": config.get("_id")}
    result, session = _mcp_post(
        cfg,
        "initialize",
        {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "moxu", "version": "2.0"},
        },
        1,
    )
    if not isinstance(result, dict):
        raise ValueError("MCP initialize 返回无效")
    _mcp_post(cfg, "notifications/initialized", {}, None, session)
    return cfg, session


def _mcp_discover(config):
    cfg, session = _mcp_session(config)
    result, _ = _mcp_post(cfg, "tools/list", {}, 2, session)
    tools = result.get("tools", []) if isinstance(result, dict) else []
    if not isinstance(tools, list):
        raise ValueError("MCP tools/list 没有返回工具数组")
    return tools


def _mcp_call(config, name, arguments):
    cfg, session = _mcp_session(config)
    result, _ = _mcp_post(
        cfg,
        "tools/call",
        {"name": name, "arguments": arguments},
        3,
        session,
    )
    return result


def _record_call(ext_id, tool, state, *, book=None, role=None, args=None, result="", error=""):
    import server

    with server.db() as c:
        c.execute(
            """insert into extension_calls(extension_id,tool,book,role,args,result,state,error,started,ended)
               values(?,?,?,?,?,?,?,?,?,?)""",
            (
                ext_id,
                tool[:120],
                book,
                role,
                _dump(args)[:3000] if args is not None else "",
                str(result)[:20000],
                state,
                str(error)[:1000],
                _now(),
                _now(),
            ),
        )


def check_extension(payload):
    import server

    ext_id = str(payload.get("id") or "")
    item = get_extension(ext_id, include_secret=True)
    config = item["config"]
    if item["kind"] in {"skill", "builtin"}:
        ok = bool(config.get("content") or config.get("tools") or item["kind"] == "builtin")
        with server.db() as c:
            config["health"] = {
                "ok": ok,
                "message": "配置有效" if ok else "缺少 Skill 正文",
                "checkedAt": _now(),
            }
            c.execute(
                "update extensions set config=?,updated=? where id=?",
                (_dump(config), _now(), ext_id),
            )
        return {"ok": ok, "message": "Skill 配置有效", "tools": item["tools"]}
    config["_id"] = ext_id
    if not config.get("url"):
        return {"ok": False, "message": "请先填写 MCP HTTP 端点", "tools": []}
    try:
        tools = _mcp_discover(config)
    except Exception as exc:
        config.pop("_id", None)
        config["health"] = {"ok": False, "message": str(exc)[:300], "checkedAt": _now()}
        with server.db() as c:
            c.execute(
                "update extensions set config=?,updated=? where id=?",
                (_dump(config), _now(), ext_id),
            )
        _record_call(ext_id, "tools/list", "失败", error=str(exc))
        return {"ok": False, "message": str(exc), "tools": []}
    config.pop("_id", None)
    config["autoApprove"] = False
    now = _now()
    with server.db() as c:
        c.execute("delete from extension_tools where extension_id=?", (ext_id,))
        cleaned = []
        for tool in tools[:80]:
            name = str(tool.get("name") or "").strip()[:100]
            if not name:
                continue
            desc = str(tool.get("description") or "").strip()[:500]
            schema = tool.get("inputSchema") or tool.get("input_schema") or {}
            if not isinstance(schema, dict):
                schema = {}
            cleaned.append(
                {"name": name, "description": desc, "schema": schema}
            )
            c.execute(
                """insert or replace into extension_tools(id,extension_id,name,description,schema,enabled,approved,discovered)
                   values(?,?,?,?,?,1,0,?)""",
                (f"{ext_id}:{name}", ext_id, name, desc, _dump(schema), now),
            )
        config["health"] = {
            "ok": True,
            "message": f"已连接，发现 {len(cleaned)} 个工具。批准后才能由 Agent 自动调用。",
            "checkedAt": now,
        }
        c.execute(
            "update extensions set config=?,updated=? where id=?",
            (_dump(config), now, ext_id),
        )
    _record_call(ext_id, "tools/list", "完成", result=f"{len(cleaned)} tools")
    return {"ok": True, "message": config["health"]["message"], "tools": cleaned}


def trust_extension(payload):
    import server

    ext_id = str(payload.get("id") or "")
    item = get_extension(ext_id)
    if item["kind"] != "mcp":
        raise ValueError("只有 MCP 扩展需要批准")
    health = item["config"].get("health") or {}
    if not health.get("ok"):
        raise ValueError("请先通过健康检查再批准工具")
    config = item["config"]
    config["autoApprove"] = bool(payload.get("autoApprove", True))
    with server.db() as c:
        c.execute(
            "update extensions set config=?,updated=? where id=?",
            (_dump(config), _now(), ext_id),
        )
        c.execute(
            "update extension_tools set approved=?,enabled=? where extension_id=?",
            (
                1 if config["autoApprove"] else 0,
                1 if config["autoApprove"] else 0,
                ext_id,
            ),
        )
    return get_extension(ext_id)


def _book_context(j):
    book = getattr(j, "b", None)
    if not book:
        raise ValueError("当前任务没有作品上下文")
    return book


def _split_sentences(text):
    return [
        part.strip()
        for part in re.findall(
            r"[^。！？!?\n]+[。！？!?]*[”’」』）】]*",
            str(text or ""),
        )
        if part.strip()
    ]


def _normalize_text(text):
    return re.sub(r"[\W_]+", "", text, flags=re.UNICODE)


NUMERIC_MENTION_RE = re.compile(
    r"\d+"
    r"|[零〇一二两三四五六七八九十百千万亿]{2,}"
    r"|[零〇一二两三四五六七八九十百千万亿](?:日|天|年|月|分|秒|元|块|号|层|级|人|米|步|夜|万元)"
)


def _detail_metrics(text):
    """Measure narrative micro-detail density without counting spoken dialogue."""
    raw = str(text or "")
    body_pattern = (
        r"指尖|指腹|手指|指节|指头|掌心|手掌|手背|手心|手腕|袖口|袖底|"
        r"鞋底|裤脚|脚踝|脚趾|肩头|肩上|肩窝|鼻尖|鼻下|鼻子|眼皮|眼角|"
        r"眉头|嘴角|喉结|喉咙|后脑勺|虎口|膝盖"
    )
    manipulation = (
        r"伸|抬|低|弯|转|侧|蹲|站|走|跑|停|退|靠|扶|拉|推|拿|取|放|"
        r"递|接|塞|收|装|掏|摸|擦|抹|翻|按|压|捏|捻|刮|挑|拨|敲|折|"
        r"解|系|扣|掀|揭|盖|打开|合上"
    )
    sequence = (
        r"随即|接着|然后|随后|先把|先将|先拿|先取|又拿|又取|又伸|又抬|"
        r"才把|再将|便把|便将"
    )
    sensory = (
        r"湿冷|微凉|温热|发烫|灼热|发凉|发涩|甜腥|闷甜|苦涩|火辣|"
        r"冰凉|水汽|潮气|热气|雾气|香气|腥气|焦香|水声|风声|响声|轻响"
    )
    narrative = re.sub(r"[“\"「『][^”\"」』]*[”\"」』]", "\n\n", raw)
    narrative_chars = len(_normalize_text(narrative))
    paragraphs = [p.strip() for p in re.split(r"\n+", narrative) if p.strip()]
    sentences = [
        sentence.strip()
        for paragraph in paragraphs
        for sentence in _split_sentences(paragraph)
        if sentence.strip()
    ]

    def micro_action(sentence):
        normalized = "".join(sentence.split())
        return bool(
            re.search(body_pattern, sentence)
            or (len(normalized) <= 36 and re.search(manipulation, sentence))
        )

    micro_count = sum(micro_action(sentence) for sentence in sentences)
    max_run = 0
    stacked_paragraphs = 0
    for paragraph in paragraphs:
        current = 0
        paragraph_micro = 0
        for sentence in _split_sentences(paragraph):
            is_micro = micro_action(sentence)
            current = current + 1 if is_micro else 0
            paragraph_micro += int(is_micro)
            max_run = max(max_run, current)
        stacked_paragraphs += int(paragraph_micro >= 3)
    body_mentions = re.findall(body_pattern, narrative)
    sequence_mentions = re.findall(sequence, narrative)
    sensory_mentions = re.findall(sensory, narrative)
    scale = 1000 / max(1, narrative_chars)
    return {
        "narrative_chars": narrative_chars,
        "body_mentions": len(body_mentions),
        "body_mentions_per_1000": round(len(body_mentions) * scale, 2),
        "micro_action_sentences": micro_count,
        "micro_action_sentences_per_1000": round(micro_count * scale, 2),
        "max_consecutive_micro_actions": max_run,
        "stacked_micro_action_paragraphs": stacked_paragraphs,
        "stacked_micro_action_paragraph_ratio": round(
            stacked_paragraphs / max(1, len(paragraphs)), 3
        ),
        "sensory_details": len(sensory_mentions),
        "sensory_details_per_1000": round(
            len(sensory_mentions) * scale, 2
        ),
        "sequence_mentions": len(sequence_mentions),
        "sequence_mentions_per_1000": round(
            len(sequence_mentions) * scale, 2
        ),
        "frequent_body_terms": [
            {"term": term, "count": count}
            for term, count in Counter(body_mentions).most_common(6)
        ],
    }


def _prose_metrics(text):
    sentences = _split_sentences(text)
    lengths = [len(_normalize_text(s)) for s in sentences if _normalize_text(s)]
    normalized_all = _normalize_text(text)
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    paragraph_lengths = [
        len(_normalize_text(p)) for p in paragraphs if _normalize_text(p)
    ]
    paragraph_sentence_counts = [
        len(_split_sentences(p)) for p in paragraphs if _normalize_text(p)
    ]
    sorted_paragraph_lengths = sorted(paragraph_lengths)
    paragraph_median = (
        statistics.median(paragraph_lengths) if paragraph_lengths else 0
    )
    near_median_flags = [
        bool(
            paragraph_median
            and max(35, paragraph_median * 0.65)
            <= length
            <= paragraph_median * 1.35
        )
        for length in paragraph_lengths
    ]
    max_near_median_run = current_near_run = 0
    for flag in near_median_flags:
        current_near_run = current_near_run + 1 if flag else 0
        max_near_median_run = max(max_near_median_run, current_near_run)
    max_two_three_run = current_two_three_run = 0
    max_three_run = current_three_run = 0
    for count in paragraph_sentence_counts:
        current_two_three_run = (
            current_two_three_run + 1 if 2 <= count <= 3 else 0
        )
        max_two_three_run = max(max_two_three_run, current_two_three_run)
        current_three_run = current_three_run + 1 if count == 3 else 0
        max_three_run = max(max_three_run, current_three_run)
    dialogue_matches = re.findall(
        r"[“\"「『]([^”\"」』]{2,})[”\"」』]", text
    )
    dialogue_chars = sum(len(_normalize_text(x)) for x in dialogue_matches)
    dialogue_paragraphs = sum(
        1
        for paragraph in paragraphs
        if any(mark in paragraph for mark in ("“", '"', "「", "『"))
    )
    numeric_tokens = NUMERIC_MENTION_RE.findall(text)
    comma = len(re.findall(r"[，,]", text))
    period = len(re.findall(r"[。！？!?]", text))
    clauses = [
        len(_normalize_text(x))
        for x in re.split(r"[，,。！？!?；;：:\n]+", text)
        if _normalize_text(x)
    ]
    narrative_sentences = []
    for sentence in sentences:
        narrative = re.sub(
            r"[“\"「『][^”\"」』]*[”\"」』]", "", sentence
        )
        normalized = _normalize_text(narrative)
        if len(normalized) >= 6:
            narrative_sentences.append((narrative, normalized))
    parallel_flags = []
    conditional_pairs = 0
    narrative_lengths = []
    comma_narrative_count = 0
    for narrative, normalized in narrative_sentences:
        narrative_lengths.append(len(normalized))
        if re.search(r"[，,；;：:]", narrative):
            comma_narrative_count += 1
        parts = [
            _normalize_text(part)
            for part in re.split(r"[，,；;：:]", narrative.strip("。！？!? "))
            if _normalize_text(part)
        ]
        balanced = (
            len(parts) == 2
            and 3 <= len(parts[0]) <= 16
            and 3 <= len(parts[1]) <= 16
            and abs(len(parts[0]) - len(parts[1])) <= 5
        )
        parallel_flags.append(balanced)
        if re.search(
            r"(?:^\s*(?:一[^，。！？]{1,8}[，,]?[^，。！？]{0,8}(?:就|便|才)|"
            r"(?:如果|若是|只要|一旦)[^，。！？]{1,18}[，,][^。！？]{1,24}(?:就|便))|"
            r"越[^，。！？]{1,8}[，,]?[^，。！？]{0,8}越)",
            narrative,
        ):
            conditional_pairs += 1
    max_parallel_run = current_run = 0
    for flag in parallel_flags:
        current_run = current_run + 1 if flag else 0
        max_parallel_run = max(max_parallel_run, current_run)
    simile_count = len(re.findall(r"像|仿佛|如同|好似|似的|宛如", text))
    stop = {
        "一个",
        "没有",
        "什么",
        "自己",
        "这个",
        "那个",
        "已经",
        "不是",
        "还是",
        "不能",
        "只是",
        "如果",
        "他们",
        "我们",
        "因为",
        "所以",
        "但是",
        "然后",
        "起来",
        "下来",
        "知道",
        "看着",
    }
    terms = Counter()
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        for size in range(2, min(6, len(run)) + 1):
            for i in range(len(run) - size + 1):
                token = run[i : i + size]
                if token not in stop:
                    terms[token] += 1
    frequent = [
        {"term": term, "count": count}
        for term, count in sorted(
            terms.items(), key=lambda x: (-x[1], -len(x[0]))
        )
        if count >= 3
    ][:15]
    return {
        "non_whitespace": len("".join(text.split())),
        "paragraphs": len(paragraphs),
        "paragraph_length": {
            "mean": round(statistics.mean(paragraph_lengths), 1)
            if paragraph_lengths
            else 0,
            "median": round(paragraph_median, 1)
            if paragraph_lengths
            else 0,
            "p10": sorted_paragraph_lengths[
                min(
                    len(sorted_paragraph_lengths) - 1,
                    int(len(sorted_paragraph_lengths) * 0.1),
                )
            ]
            if sorted_paragraph_lengths
            else 0,
            "p25": sorted_paragraph_lengths[
                min(
                    len(sorted_paragraph_lengths) - 1,
                    int(len(sorted_paragraph_lengths) * 0.25),
                )
            ]
            if sorted_paragraph_lengths
            else 0,
            "p75": sorted_paragraph_lengths[
                min(
                    len(sorted_paragraph_lengths) - 1,
                    int(len(sorted_paragraph_lengths) * 0.75),
                )
            ]
            if sorted_paragraph_lengths
            else 0,
            "p90": sorted_paragraph_lengths[
                min(
                    len(sorted_paragraph_lengths) - 1,
                    int(len(sorted_paragraph_lengths) * 0.9),
                )
            ]
            if sorted_paragraph_lengths
            else 0,
            "short_25_ratio": round(
                sum(n <= 25 for n in paragraph_lengths)
                / max(1, len(paragraph_lengths)),
                3,
            ),
            "long_101_ratio": round(
                sum(n >= 101 for n in paragraph_lengths)
                / max(1, len(paragraph_lengths)),
                3,
            ),
            "very_long_161_ratio": round(
                sum(n >= 161 for n in paragraph_lengths)
                / max(1, len(paragraph_lengths)),
                3,
            ),
            "range_26_60_ratio": round(
                sum(26 <= n <= 60 for n in paragraph_lengths)
                / max(1, len(paragraph_lengths)),
                3,
            ),
            "range_61_100_ratio": round(
                sum(61 <= n <= 100 for n in paragraph_lengths)
                / max(1, len(paragraph_lengths)),
                3,
            ),
            "near_median_ratio": round(
                sum(near_median_flags) / max(1, len(near_median_flags)), 3
            ),
            "max_consecutive_near_median": max_near_median_run,
            "single_sentence_ratio": round(
                sum(count == 1 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "two_sentence_ratio": round(
                sum(count == 2 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "three_sentence_ratio": round(
                sum(count == 3 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "one_two_sentence_ratio": round(
                sum(count <= 2 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "two_three_sentence_ratio": round(
                sum(2 <= count <= 3 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "four_plus_sentence_ratio": round(
                sum(count >= 4 for count in paragraph_sentence_counts)
                / max(1, len(paragraph_sentence_counts)),
                3,
            ),
            "max_consecutive_two_three_sentence": max_two_three_run,
            "max_consecutive_three_sentence": max_three_run,
        },
        "sentences": len(lengths),
        "sentence_length": {
            "mean": round(statistics.mean(lengths), 1) if lengths else 0,
            "median": round(statistics.median(lengths), 1) if lengths else 0,
            "min": min(lengths) if lengths else 0,
            "max": max(lengths) if lengths else 0,
            "uniform_15_25": round(
                sum(15 <= n <= 25 for n in lengths) / max(1, len(lengths)), 3
            ),
        },
        "sentence_burstiness": round(
            statistics.pstdev(lengths) / statistics.mean(lengths)
            if len(lengths) > 1 and statistics.mean(lengths) > 0
            else 0,
            3,
        ),
        "clause_mean": round(statistics.mean(clauses), 1) if clauses else 0,
        "comma_to_period": round(comma / max(1, period), 3),
        "punctuation": {
            "comma": comma,
            "period": period,
            "ellipsis": len(re.findall(r"…+|\.{3,}", text)),
            "dash": len(re.findall(r"—+", text)),
            "exclamation": text.count("！") + text.count("!"),
        },
        "dialogue_spans": len(dialogue_matches),
        "dialogue_paragraph_ratio": round(
            dialogue_paragraphs / max(1, len(paragraphs)), 3
        ),
        "dialogue_chars_ratio": round(
            dialogue_chars / max(1, len(normalized_all)), 3
        ),
        "numeric_tokens": {
            "count": len(numeric_tokens),
            "unique": len(set(numeric_tokens)),
            "per_1000_chars": round(
                len(numeric_tokens) / max(1, len(normalized_all)) * 1000, 1
            ),
        },
        "long_sentences_over_50": sum(n > 50 for n in lengths),
        "cadence": {
            "narrative_sentences": len(narrative_sentences),
            "narrative_length_median": round(
                statistics.median(narrative_lengths), 1
            )
            if narrative_lengths
            else 0,
            "uniform_short_narrative_ratio": round(
                sum(10 <= n <= 28 for n in narrative_lengths)
                / max(1, len(narrative_lengths)),
                3,
            ),
            "comma_narrative_ratio": round(
                comma_narrative_count / max(1, len(narrative_sentences)), 3
            ),
            "parallel_pair_count": sum(parallel_flags),
            "parallel_pair_ratio": round(
                sum(parallel_flags) / max(1, len(parallel_flags)), 3
            ),
            "max_consecutive_parallel_pairs": max_parallel_run,
            "conditional_pair_count": conditional_pairs,
            "simile_count": simile_count,
            "simile_per_1000_chars": round(
                simile_count / max(1, len(normalized_all)) * 1000, 1
            ),
        },
        "detail": _detail_metrics(text),
        "frequent_terms": frequent,
    }


def _repetition_report(book, text, chapter_from=None, chapter_to=None, limit=12):
    import server

    docs = []
    for row in server.chapters(book):
        if chapter_from and row["n"] < chapter_from:
            continue
        if chapter_to and row["n"] > chapter_to:
            continue
        docs.append({**row, "label": f"第{row['n']}章"})
    if text:
        docs.append({"n": None, "label": "候选正文", "body": text})
    exact = {}
    for doc in docs:
        for sentence in _split_sentences(doc["body"]):
            norm = _normalize_text(sentence)
            if len(norm) >= 12:
                exact.setdefault(norm, []).append(
                    {"label": doc["label"], "sentence": sentence}
                )
    duplicates = [
        {"sentence": rows[0]["sentence"], "locations": rows}
        for rows in exact.values()
        if len({x["label"] for x in rows}) > 1
    ][:limit]
    grams = {}
    for doc in docs:
        norm = _normalize_text(doc["body"])
        for i in range(max(0, len(norm) - 7)):
            grams.setdefault(norm[i : i + 8], set()).add(doc["label"])
    overlaps = [
        {"text": gram, "locations": sorted(labels)}
        for gram, labels in grams.items()
        if len(labels) > 1
    ]
    overlaps.sort(key=lambda x: (-len(x["locations"]), x["text"]))
    return {
        "documents": len(docs),
        "duplicate_sentences": duplicates,
        "cross_document_8grams": overlaps[:limit],
        "cross_document_8gram_count": len(overlaps),
    }


def _run_builtin(j, name, args):
    import server
    from engine import size

    book = _book_context(j)
    if name == "search_chapters":
        query = str(args.get("query") or "").strip()
        if not query:
            raise ValueError("query 不能为空")
        lo = args.get("chapter_from") or 1
        hi = args.get("chapter_to") or 10**9
        limit = max(1, min(8, int(args.get("limit") or 4)))
        matches = []
        for row in server.chapters(book):
            if not lo <= row["n"] <= hi:
                continue
            haystack = row["body"]
            start = haystack.lower().find(query.lower())
            if start < 0:
                continue
            matches.append(
                {
                    "chapter": row["n"],
                    "title": row["title"],
                    "start": start,
                    "quote": haystack[max(0, start - 90) : start + len(query) + 150],
                }
            )
            if len(matches) >= limit:
                break
        return {"book": book, "query": query, "matches": matches}
    if name == "get_story_state":
        before = args.get("before_chapter")
        with server.db() as c:
            ledger = server.ledger_projection(c, book, before=before)
        facts = ledger["facts"]
        if args.get("subject"):
            subject = str(args["subject"])
            facts = [f for f in facts if f["subject"] == subject]
        if args.get("kind"):
            facts = [f for f in facts if f["kind"] == args["kind"]]
        return {
            "book": book,
            "before_chapter": before,
            "facts": [
                {
                    k: f[k]
                    for k in (
                        "chapter",
                        "kind",
                        "subject",
                        "predicate",
                        "value",
                        "holder",
                        "evidence_quote",
                    )
                }
                for f in facts[-100:]
            ],
        }
    if name == "list_threads":
        before = getattr(j, "n", None)
        before = before - 1 if before and before > 1 else None
        with server.db() as c:
            threads = server.thread_projection(c, book, before=before)
        if args.get("active_only"):
            threads = [
                t
                for t in threads
                if t["status"] not in ("resolved", "dropped", "superseded")
            ]
        if args.get("mandatory_only"):
            threads = [t for t in threads if t["must_payoff"]]
        if args.get("key"):
            threads = [t for t in threads if t["key"] == args["key"]]
        return {"book": book, "threads": threads[:80]}
    if name == "get_book_overview":
        with server.db() as c:
            info = server.book(c, book)
        plan = []
        with server.db() as c:
            row = c.execute(
                "select output from tasks where book=? and state='完成' and label like '卷章规划%' order by id desc limit 1",
                (book,),
            ).fetchone()
            if row:
                plan = _json(row["output"], {}).get("chapters", [])
        return {
            "title": info["title"],
            "status": info["status"],
            "done": info["done"],
            "words": info["words"],
            "chapters": [
                {"n": x["n"], "title": x["title"], "size": x["size"]}
                for x in server.chapters(book)
            ],
            "plan": plan,
        }
    if name == "audit_text":
        text = str(args.get("text") or "")
        if not text.strip():
            raise ValueError("text 不能为空")
        sentences = [
            s.strip()
            for s in re.split(r"[。！？\n]", text)
            if len(s.strip()) >= 8
        ]
        duplicates = sorted(
            {s for s in sentences if sentences.count(s) > 1}
        )[:10]
        return {
            "non_whitespace": size(text),
            "paragraphs": len([p for p in re.split(r"\n+", text) if p.strip()]),
            "duplicate_sentences": duplicates,
            "has_placeholder": bool(
                re.search(r"TODO|待补充|未完待续|placeholder|省略", text, re.I)
            ),
            "ends_complete": text.rstrip().endswith(tuple("？！。…”’」』!?—.")),
        }
    if name == "analyze_prose":
        text = str(args.get("text") or "")
        if not text.strip():
            raise ValueError("text 不能为空")
        return {"book": book, "metrics": _prose_metrics(text)}
    if name == "find_repetition":
        text = str(args.get("text") or "")
        return {
            "book": book,
            **_repetition_report(
                book,
                text,
                args.get("chapter_from"),
                args.get("chapter_to"),
                max(1, min(20, int(args.get("limit") or 12))),
            ),
        }
    if name == "get_character_state":
        who = str(args.get("name") or "").strip()
        if not who:
            raise ValueError("name 不能为空")
        before = args.get("before_chapter")
        with server.db() as c:
            ledger = server.ledger_projection(c, book, before=before)
        facts = [
            f
            for f in ledger["facts"]
            if who in {f["subject"], f["holder"]}
            or who in str(f["value"])
            or who in str(f["evidence_quote"])
        ]
        threads = [
            t
            for t in ledger["threads"]
            if who in (t.get("title", "") + t.get("key", "") + t.get("note", ""))
        ]
        return {
            "book": book,
            "name": who,
            "before_chapter": before,
            "facts": facts[-100:],
            "threads": threads,
        }
    if name == "get_chapter_plan":
        chapter = args.get("chapter")
        if type(chapter) is not int or chapter < 1:
            raise ValueError("chapter 必须是正整数")
        with server.db() as c:
            outline = c.execute(
                """select id,output,attempt_id from tasks
                   where book=? and n=? and label='章节细纲' and state='完成'
                   order by selected_path desc,id desc limit 1""",
                (book, chapter),
            ).fetchone()
            plannings = c.execute(
                """select id,output,label from tasks
                   where book=? and n=0 and state='完成' and label like '卷章规划%'
                   order by selected_path desc,id""",
                (book,),
            ).fetchall()
        plan_entry = None
        for planning in plannings:
            items = _json(planning["output"], {}).get("chapters", [])
            numbers = [int(x) for x in re.findall(r"\d+", planning["label"] or "")]
            lo = numbers[0] if numbers else 1
            idx = chapter - lo
            if 0 <= idx < len(items):
                plan_entry = items[idx]
                break
        return {
            "book": book,
            "chapter": chapter,
            "outline": _json(outline["output"], {}) if outline else None,
            "plan": plan_entry,
        }
    if name == "get_export_preflight":
        rows = server.chapters(book)
        issues = []
        for row in rows:
            if not row["body"].rstrip().endswith(tuple("？！。…”’」』!?—.")):
                issues.append(f"第{row['n']}章结尾不完整")
        missing = [
            n for n in range(1, (rows[-1]["n"] if rows else 0) + 1) if n not in {r["n"] for r in rows}
        ]
        with server.db() as c:
            blocking = c.execute(
                """select count(*) from quality_issues qi
                   join chapter_attempts ca on ca.id=qi.attempt_id
                   where qi.book=? and ca.selected=1 and qi.status='open' and qi.severity='blocking'""",
                (book,),
            ).fetchone()[0]
        duplicate = _repetition_report(book, "", limit=10)
        return {
            "book": book,
            "chapters": len(rows),
            "words": sum(r["size"] for r in rows),
            "missing_chapters": missing,
            "structural_issues": issues,
            "blocking_issues": blocking,
            "duplicate_sentences": duplicate["duplicate_sentences"],
            "cross_document_8gram_count": duplicate["cross_document_8gram_count"],
        }
    raise ValueError("未知内置工具")


def call_tool(
    ext_id, tool_name, args=None, *, book=None, role=None, explicit=False, chapter=None
):
    args = args or {}
    item = get_extension(ext_id)
    if not item["enabled"] and not explicit:
        raise ValueError("扩展未启用")
    try:
        if item["kind"] == "builtin":
            if tool_name not in BUILTIN_TOOLS:
                raise ValueError("未知内置工具")
            ctx = type("ToolContext", (), {"b": book, "n": chapter})()
            result = _run_builtin(ctx, tool_name, args)
        elif item["kind"] == "mcp":
            if not explicit and not item["config"].get("autoApprove"):
                raise ValueError("MCP 工具尚未批准自动调用，请先在扩展页健康检查并开启自动批准")
            config = {**item["config"], "_id": ext_id}
            result = _mcp_call(config, tool_name, args)
        else:
            raise ValueError("该扩展类型不提供工具")
        text = _dump(result)
        _record_call(
            ext_id,
            tool_name,
            "完成",
            book=book,
            role=role,
            args=args,
            result=text[:20000],
        )
        return result
    except Exception as exc:
        _record_call(
            ext_id,
            tool_name,
            "失败",
            book=book,
            role=role,
            args=args,
            error=str(exc),
        )
        raise


def run_tool(payload):
    return call_tool(
        str(payload.get("id") or ""),
        str(payload.get("tool") or ""),
        payload.get("arguments") or {},
        book=payload.get("book"),
        role="手动测试",
        explicit=True,
        chapter=payload.get("chapter"),
    )


def install_catalog(payload):
    key = str(payload.get("id") or "")
    item = next((x for x in CATALOG if x["id"] == key), None)
    if not item:
        raise ValueError("推荐项目不存在")
    if item.get("preset"):
        if item["preset"] in SKILLS:
            try:
                return get_extension(item["preset"])
            except ValueError:
                pass
        preset = SKILLS[item["preset"]]
        return save_extension(
            {
                "id": item["preset"],
                "kind": "skill",
                "name": preset["name"],
                "description": preset["description"],
                "source_url": preset["source_url"],
                "roles": preset["config"]["roles"],
                "content": preset["config"]["content"],
                "license": preset["config"].get("license", ""),
                "version": preset["config"].get("version", ""),
                "attribution": preset["config"].get("attribution", ""),
                "enabled": False,
            }
        )
    if item.get("template"):
        template = item["template"]
        config = dict(template["config"])
        auth_name = config.pop("authName", None)
        legacy_header = config.pop("tokenHeader", None)
        return save_extension(
            {
                "id": "community-" + key,
                "kind": "mcp",
                "name": template["name"],
                "description": template["description"],
                "source_url": template["source_url"],
                "roles": config.pop("roles"),
                "url": config.pop("url"),
                "autoApprove": config.pop("autoApprove"),
                "timeout": config.pop("timeout"),
                "allowPrivate": config.pop("allowPrivate"),
                "authMode": config.pop("authMode", "header"),
                "authName": auth_name or legacy_header or "Authorization",
                "enabled": bool(template.get("enabled")),
            }
        )
    raise ValueError("该项目需要用户自行安装宿主或启动 MCP，不在本机执行安装脚本")


def skill_prompt(j, role):
    if not getattr(j, "b", None):
        return ""
    import server

    chunks = []
    with server.db() as c:
        all_rows = {
            r["id"]: r
            for r in c.execute(
                "select * from extensions where kind='skill' order by id"
            )
        }
    selected = getattr(j, "a", {}).get("skill_ids")
    if isinstance(selected, list):
        order = CORE_SKILL_IDS + [
            str(x) for x in selected if str(x) not in CORE_SKILL_IDS
        ]
        rows = [all_rows[ext_id] for ext_id in order if ext_id in all_rows]
    else:
        rows = [row for row in all_rows.values() if row["enabled"]]
    size = 0
    for row in rows:
        config = _json(row["config"], {})
        roles = config.get("roles") or []
        if role not in roles and "全体" not in roles:
            continue
        content = str(config.get("content") or "").strip()
        pack = config.get("style_pack")
        if isinstance(pack, dict) and pack:
            role_views = pack.get("role_content")
            if isinstance(role_views, dict) and str(role_views.get(role) or "").strip():
                content = str(role_views[role]).strip()
            elif role in ("总导演", "编剧", "主笔作家"):
                parts = [
                    str(pack.get("reader_promise") or "").strip(),
                    str(pack.get("story_rules") or "").strip(),
                ]
                if role == "主笔作家":
                    parts.extend(
                        [
                            str(pack.get("prose_rules") or "").strip(),
                            str(pack.get("positive_examples") or "").strip(),
                            str(pack.get("negative_examples") or "").strip(),
                        ]
                    )
                focused = "\n\n".join(x for x in parts if x)
                if focused:
                    content = focused
            elif role == "文风润色师":
                parts = [
                    str(pack.get("positioning") or "").strip(),
                    str(pack.get("narrative_distance") or "").strip(),
                    str(pack.get("rhythm") or "").strip(),
                    str(pack.get("power_expression") or "").strip(),
                    str(pack.get("dialogue") or "").strip(),
                    str(pack.get("ending") or "").strip(),
                    str(pack.get("prose_rules") or "").strip(),
                    str(pack.get("positive_examples") or "").strip(),
                    str(pack.get("negative_examples") or "").strip(),
                ]
                focused = "\n\n".join(x for x in parts if x)
                if focused:
                    content = focused
        if not content:
            continue
        block = f"\n### 技能：{row['name']}\n{content}"
        if size + len(block) > 10000:
            break
        chunks.append(block)
        size += len(block)
    return "".join(chunks)


def _function_name(ext_id, tool):
    if ext_id == BUILTIN_ID:
        return ("novel_" + re.sub(r"[^a-zA-Z0-9_-]", "_", tool))[:64]
    server = re.sub(r"[^a-zA-Z0-9_-]", "_", ext_id)[:24]
    safe_tool = re.sub(r"[^a-zA-Z0-9_-]", "_", tool)[:32]
    return f"mcp__{server}__{safe_tool}"[:64]


def model_tools(j, role):
    if not getattr(j, "b", None):
        return [], {}
    import server

    specs, mapping = [], {}
    with server.db() as c:
        rows = c.execute(
            "select * from extensions where enabled=1 and kind in ('builtin','mcp') order by case kind when 'builtin' then 0 else 1 end,id"
        ).fetchall()
        for row in rows:
            config = _json(row["config"], {})
            if role not in (config.get("roles") or []):
                continue
            if row["kind"] == "mcp" and not config.get("autoApprove"):
                continue
            tools = c.execute(
                "select * from extension_tools where extension_id=? and enabled=1 and approved=1 order by name",
                (row["id"],),
            ).fetchall()
            for tool in tools:
                if len(specs) >= 12:
                    break
                fn = _function_name(row["id"], tool["name"])
                if fn in mapping:
                    continue
                mapping[fn] = (row["id"], tool["name"])
                specs.append(
                    {
                        "type": "function",
                        "function": {
                            "name": fn,
                            "description": tool["description"][:500],
                            "parameters": _json(tool["schema"], {"type": "object"}),
                        },
                    }
                )
    return specs, mapping


def execute_model_tool(j, name, arguments):
    specs, mapping = model_tools(j, getattr(j, "role", ""))
    if name not in mapping:
        raise ValueError("模型请求了未授权或未绑定的工具")
    ext_id, tool = mapping[name]
    return call_tool(
        ext_id,
        tool,
        arguments,
        book=getattr(j, "b", None),
        role=getattr(j, "role", ""),
        explicit=False,
        chapter=getattr(j, "n", None),
    )
