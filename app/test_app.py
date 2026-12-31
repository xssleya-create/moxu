import unittest, tempfile
import server as s


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        s.init(self.temp.name)

    def test_T01_empty(self):
        self.assertEqual(s.list_books(), [])

    def test_usage_summary_reports_tokens_cache_and_estimated_cost(self):
        import json

        b = self.start(1)
        s.run(b)
        with s.db() as c:
            ids = [r[0] for r in c.execute("select id from tasks where book=? order by id", (b,))]
            c.execute(
                "update tasks set usage=? where id=?",
                (
                    json.dumps(
                        {
                            "prompt_tokens": 100,
                            "prompt_cache_hit_tokens": 60,
                            "completion_tokens": 10,
                            "total_tokens": 110,
                            "peak_cny": 0.01,
                        }
                    ),
                    ids[0],
                ),
            )
            c.execute(
                "update tasks set usage=? where id=?",
                (
                    json.dumps(
                        {
                            "prompt_tokens": 50,
                            "completion_tokens": 5,
                            "total_tokens": 55,
                            "peak_cny": 0.02,
                        }
                    ),
                    ids[1],
                ),
            )
        usage = s.snapshot(b, -1)["usageSummary"]
        self.assertEqual(usage["total"]["calls"], len(ids))
        self.assertEqual(usage["total"]["prompt_tokens"], 150)
        self.assertEqual(usage["total"]["cached_tokens"], 60)
        self.assertEqual(usage["total"]["uncached_prompt_tokens"], 90)
        self.assertEqual(usage["total"]["completion_tokens"], 15)
        self.assertEqual(usage["total"]["total_tokens"], 165)
        self.assertAlmostEqual(usage["total"]["peak_cny"], 0.03)
        self.assertEqual(
            usage["effective"]["total_tokens"] + usage["abandoned"]["total_tokens"],
            165,
        )

    def start(self, count=3, **kw):
        import os

        os.environ["MOXU_DEMO_DELAY"] = "0"
        book_id = kw.pop("id", "sample")
        a = dict(mode="离线演示", words=500, count=count)
        a.update(kw)
        return s.create(dict(id=book_id, settings=a))

    def test_T02_settings(self):
        for n in [0, -1, 1.5]:
            with self.assertRaises(ValueError):
                self.start(n)
        with self.assertRaises(ValueError):
            self.start(1, words=9)
        for i, labels in enumerate(["克苏鲁", "现代 科技 悬疑", "古代 科技 自设"]):
            p = dict(
                id="b" + str(i),
                settings=dict(
                    labels=labels,
                    characters=["温柔", "内向"],
                    count=2,
                    words=600,
                    mode="离线演示",
                ),
            )
            for _ in range(2):
                s.create(p)
            self.assertEqual(s.snapshot(p["id"], -1)["settings"]["labels"], labels)
        self.assertEqual(len(s.list_books()), 3)

    def test_T03_T04_T05_T06_T11_G01_story(self):
        b = self.start()
        s.run(b)
        v = s.snapshot(b, -1)
        self.assertEqual(v["status"], "已完结", v["reason"])
        ts = v["tasks"]
        self.assertEqual(len(set(t["role"] for t in ts)), 8)
        self.assertEqual(v["done"], 3)
        self.assertFalse(v["chapters"][0]["volume"])
        for t in ts:
            if t["label"] == "撰写正文":
                self.assertIn("细纲", t["inputs"])
        for fmt in [True, False]:
            txt = s.export(b, fmt)
            self.assertTrue(all(txt.count(r["body"]) == 1 for r in s.chapters(b)))
            self.assertNotIn("审校", txt)

    def test_reader_catalog_is_lightweight_and_metadata_only(self):
        b = self.start()
        s.run(b)
        catalog = s.reader_catalog(b)
        self.assertEqual(catalog["id"], b)
        self.assertEqual(catalog["done"], 3)
        self.assertEqual(
            set(catalog),
            {"id", "title", "status", "done", "synopsis", "cover", "chapters"},
        )
        self.assertTrue(catalog["synopsis"])
        self.assertIn(catalog["cover"]["motif"], s.COVER_MOTIFS)
        self.assertEqual([item["n"] for item in catalog["chapters"]], [1, 2, 3])
        for item in catalog["chapters"]:
            self.assertEqual(
                set(item),
                {"n", "title", "volume", "size", "version", "attempt_id"},
            )
            self.assertNotIn("body", item)
            self.assertNotIn("memory", item)
        self.assertNotIn("tasks", catalog)

    def test_book_cover_and_synopsis_sources(self):
        b = self.start()
        s.run(b)
        with s.db() as c:
            self.assertEqual(
                s.book_synopsis({"简介": "作者填写的作品简介。"}, c, b),
                "作者填写的作品简介。",
            )
            self.assertEqual(
                s.book_synopsis(
                    {"故事大纲": "书名：《试书》\n全书梗概：少年入山，见旧炉复苏。"},
                    c,
                    b,
                ),
                "少年入山，见旧炉复苏。",
            )
            self.assertEqual(
                s.book_synopsis({"idea": "一句话原始创意。"}, c, b),
                "一句话原始创意。",
            )
            self.assertEqual(
                s.book_synopsis(
                    {
                        "idea": "末日生存，副本无限流，女频，人性较量。"
                        "大概6章一个副本无需严格按照这个副本节奏要求。"
                    },
                    c,
                    b,
                ),
                "末日生存，副本无限流，女频，人性较量。",
            )
            opening = s.book_synopsis({}, c, b)
            self.assertTrue(opening)
            self.assertLessEqual(len(opening), 181)
        self.assertEqual(
            s.book_cover("听刃", {"小说题材": ["玄幻"], "世界风格": ["东方玄幻"]}),
            {"motif": "forge", "label": "玄幻 · 东方玄幻", "seed": s.book_cover("听刃", {})["seed"]},
        )
        self.assertEqual(
            s.book_cover("山海小农庄", {"小说题材": ["历史"]})["motif"],
            "field",
        )
        self.assertEqual(
            s.book_cover(
                "盐滩新苗·十章流程修复验证", {"小说题材": ["历史"]}
            )["motif"],
            "field",
        )
        self.assertEqual(
            s.book_cover("末日复苏", {"小说题材": ["都市"], "世界风格": ["诡异复苏"]})[
                "motif"
            ],
            "gate",
        )

    def test_character_profiles_live_edit_activity_and_context(self):
        import json

        cast = (
            "主角：顾青\n身份：铸剑师\n性格：谨慎、嘴硬\n"
            "常用词：火候、矿脉、裂纹\n语言禁区：天下苍生\n"
            "示例台词：「先看火，再说话。」\n\n"
            "陆沉\n身份：矿监\n性格：沉稳\n常用词：规矩、账册"
        )
        b = self.start(
            2,
            id="characters",
            人物来源="人工填写",
            人物设定=cast,
        )
        before = s.snapshot(b, -1)
        initial = {item["name"]: item for item in before["characterProfiles"]}
        self.assertEqual(set(initial), {"顾青", "陆沉"})
        self.assertEqual(initial["顾青"]["role_type"], "protagonist")
        self.assertEqual(
            initial["顾青"]["voice_summary"]["favorite_words"],
            ["火候", "矿脉", "裂纹"],
        )
        with s.db() as c:
            book_before = dict(c.execute("select * from books where id=?", (b,)).fetchone())

        saved = s.save_character_profile(
            {
                "book": b,
                "queue_next": True,
                "profile": {
                    "name": "苏晚",
                    "role_type": "core",
                    "identity": "药师",
                    "personality": "谨慎、嘴硬",
                    "aliases": ["晚娘"],
                    "attributes": {"occupation": "药师", "public_goal": "守住药铺"},
                    "speech": {
                        "register": "市井",
                        "sentence_style": "短句，先问药性再回答",
                        "favorite_words": ["药草", "脉象", "苦味"],
                        "forbidden_words": ["天下苍生"],
                        "sample_lines": ["药苦不苦，看火。"],
                        "catchphrases": [
                            {
                                "text": "账上没这笔",
                                "trigger": "拒绝赊账",
                                "cooldown_chapters": 2,
                            }
                        ],
                    },
                },
            }
        )
        profile = saved["profile"]
        self.assertEqual(profile["version"], 1)
        self.assertEqual(saved["effective_from_chapter"], 1)
        self.assertEqual(profile["directive_chapter"], 1)
        self.assertEqual(profile["speech"]["favorite_words"], ["药草", "脉象", "苦味"])
        with s.db() as c:
            book_after = dict(c.execute("select * from books where id=?", (b,)).fetchone())
        self.assertEqual(book_after["version"], book_before["version"])
        self.assertGreater(book_after["seq"], book_before["seq"])

        with self.assertRaises(ValueError):
            s.save_character_profile(
                {"book": b, "profile": {"name": "苏晚"}}
            )
        with self.assertRaises(ValueError):
            s.set_character_status(
                {
                    "book": b,
                    "character_id": profile["id"],
                    "activity_mode": "paused",
                    "base_version": 0,
                }
            )

        paused = s.set_character_status(
            {
                "book": b,
                "character_id": profile["id"],
                "activity_mode": "paused",
                "base_version": 1,
            }
        )["profile"]
        self.assertEqual(paused["activity_status"], "inactive")
        self.assertEqual(paused["activity_reason"], "作者暂停使用")
        pinned = s.set_character_status(
            {
                "book": b,
                "character_id": profile["id"],
                "activity_mode": "pinned",
                "base_version": 2,
            }
        )["profile"]
        self.assertEqual(pinned["activity_status"], "active")
        self.assertEqual(pinned["activity_reason"], "作者固定活跃")
        archived = s.set_character_status(
            {
                "book": b,
                "character_id": profile["id"],
                "is_archived": True,
                "base_version": 3,
            }
        )["profile"]
        self.assertEqual(archived["activity_status"], "archived")
        restored = s.set_character_status(
            {
                "book": b,
                "character_id": profile["id"],
                "is_archived": False,
                "activity_mode": "auto",
                "base_version": 4,
            }
        )["profile"]
        self.assertEqual(restored["activity_status"], "active")

        target = initial["陆沉"]
        related = s.save_character_relationship(
            {
                "book": b,
                "relationship": {
                    "from_character": profile["id"],
                    "to_character": target["id"],
                    "relation_type": "伙伴",
                    "public_attitude": "互相照应",
                    "private_attitude": "仍存戒心",
                    "address_term": "陆监",
                },
            }
        )
        self.assertEqual(related["relationships"][0]["target_name"], "陆沉")
        s.delete_character_relationship(
            {
                "book": b,
                "relationship_id": related["relationships"][0]["id"],
            }
        )

        with s.db() as c:
            context = s.character_context(c, b, 1, ["苏晚"])
        full = {item["姓名"]: item for item in context["本章出场人物"]}
        self.assertIn("苏晚", full)
        self.assertEqual(
            full["苏晚"]["说话档案"]["常用词"],
            ["药草", "脉象", "苦味"],
        )
        self.assertEqual(context["本章作者安排"][0]["姓名"], "苏晚")

        s.run(b)
        final = s.snapshot(b, -1)
        self.assertEqual(final["status"], "已完结")
        final_profiles = {item["name"]: item for item in final["characterProfiles"]}
        self.assertGreaterEqual(final_profiles["顾青"]["last_active_chapter"], 1)
        self.assertEqual(final_profiles["顾青"]["voice_summary"]["favorite_words"][0], "火候")
        writer = next(
            task for task in final["tasks"] if task["role"] == "主笔作家" and task["state"] == "完成"
        )
        writer_inputs = s.trace(b, writer["id"], 0)["inputs"]
        self.assertIn("人物档案", writer_inputs)
        self.assertIn("说话档案", json.dumps(writer_inputs, ensure_ascii=False))

    def test_character_changes_during_active_chapter_apply_to_next_chapter(self):
        b = self.start(2, id="active-character")
        s.start_attempt(b, 1)
        result = s.save_character_profile(
            {
                "book": b,
                "queue_next": True,
                "profile": {
                    "name": "苏晚",
                    "identity": "药师",
                    "speech": {"favorite_words": ["药草", "脉象"]},
                },
            }
        )
        self.assertEqual(result["effective_from_chapter"], 2)
        self.assertEqual(result["profile"]["directive_chapter"], 2)
        with s.db() as c:
            context1 = s.character_context(c, b, 1, [])
            context2 = s.character_context(c, b, 2, [])
        self.assertNotIn(
            "苏晚",
            [item["姓名"] for item in context1["本章出场人物"]],
        )
        self.assertIn(
            "苏晚",
            [item["姓名"] for item in context2["本章出场人物"]],
        )

    def test_character_archive_extraction_creates_draft_profile(self):
        b = self.start(1, id="extract-character")
        s.run(b)
        with s.db() as c:
            s.record_character_activity(
                c,
                b,
                1,
                "苏晚推门进来，说：“药已经煎好了。”",
                {},
                {
                    "character_activity": [
                        {
                            "name": "苏晚",
                            "present": True,
                            "speaks": True,
                            "evidence": "苏晚推门进来，说：“药已经煎好了。”",
                        }
                    ]
                },
                "test-attempt",
            )
        with s.db() as c:
            row = c.execute(
                "select * from character_profiles where book=? and name='苏晚'",
                (b,),
            ).fetchone()
            activities = [
                dict(item)
                for item in c.execute(
                    """select kind from character_activity
                       where book=? and character_id=? order by kind""",
                    (b, row["id"]),
                )
            ]
        self.assertEqual(row["record_state"], "draft")
        self.assertEqual(row["source"], "archive_extract")
        self.assertEqual({item["kind"] for item in activities}, {"present", "spoke"})

    def test_character_auto_inactive_and_reactivates_from_next_plan(self):
        b = self.start(
            1,
            id="activity-window",
            人物来源="人工填写",
            人物设定="主角：顾青\n身份：铸剑师",
        )
        with s.db() as c:
            profile = dict(
                c.execute(
                    "select * from character_profiles where book=? and name='顾青'",
                    (b,),
                ).fetchone()
            )
            for n in range(2, 6):
                c.execute(
                    """insert into chapters(book,n,title,volume,body,size,memory,version)
                       values(?,?,?,?,?,?,?,?)""",
                    (b, n, f"第{n}章", "", "测试正文", 4, "{}", 1),
                )
            c.execute("update books set status='已暂停' where id=?", (b,))
            c.execute(
                """insert into character_activity(book,character_id,chapter,kind,
                   source,evidence_quote,created) values(?,?,1,'spoke','test',?,?)""",
                (b, profile["id"], "第1章开口", __import__("time").time()),
            )
        inactive = s.character_profile_detail(b, profile["id"])
        self.assertEqual(inactive["activity_status"], "inactive")
        self.assertIn("未活跃", inactive["activity_reason"])
        plan = [{"title": f"第{i}章", "goal": "推进"} for i in range(1, 6)]
        plan.append(
            {
                "title": "第6章",
                "goal": "顾青重新出场",
                "characters": ["顾青"],
            }
        )
        with s.db() as c:
            s.sync_planned_characters(c, b, plan)
        active = s.character_profile_detail(b, profile["id"])
        self.assertEqual(active["activity_status"], "active")
        self.assertEqual(active["next_planned_chapter"], 6)
        self.assertIn("第 6 章计划出场", active["activity_reason"])

    def test_T07_T08_constraints(self):
        from engine import audit

        for x in [
            dict(start=1420, end=1400),
            dict(start=0, end=10, travel=180),
            dict(known=False),
            dict(alive=False),
            dict(injuryConflict=True),
            dict(stock=3, spent=10),
            dict(owns=False),
            dict(motive=False),
            dict(allowed=False),
            dict(basis=False),
            dict(unresolved=["钥匙"]),
        ]:
            with self.subTest(x=x):
                self.assertTrue(audit(x))
        for x in [
            dict(start=1420, end=1460),
            dict(start=None, end=None, stock=None, spent=None),
            dict(injury=True),
            dict(mode="回忆", alive=False),
            dict(mode="梦境", owns=False),
            dict(mode="误信", known=False),
            dict(mode="切换视角"),
            dict(start=1, end=200, travel=180),
        ]:
            self.assertFalse(audit(x))

    def test_T03_T06_T08_T10_G01_recovery(self):
        import json
        from unittest.mock import patch
        from engine import Interrupted

        b = self.start(30)
        old = s.Job.call

        def interrupt(j, *args):
            if j.n == 13:
                raise Interrupted()
            return old(j, *args)

        with patch.object(s.Job, "call", interrupt):
            s.run(b)
        before = s.chapters(b)
        self.assertEqual(len(before), 12)
        s.init(self.temp.name)
        s.run(b)
        rows = s.chapters(b)
        self.assertEqual(rows[:12], before)
        self.assertEqual(len(rows), 30)
        self.assertEqual(len(set(x["volume"] for x in rows)), 3)
        self.assertIn("state_changes", json.loads(rows[-1]["memory"]))
        with s.db() as c:
            threads = s.thread_projection(c, b)
        self.assertTrue(all(t["status"] == "resolved" for t in threads))
        self.assertEqual(s.list_books()[0]["status"], "已完结")

    def test_T04_T05_T06_T07_T08_revision(self):
        import engine
        from unittest.mock import patch

        b = self.start()
        old = engine.produce
        seen = []

        def record(j, role, goal, inputs, demo, *rest):
            if role in ("逻辑审查员", "文学编辑"):
                self.assertIn("世界观", inputs)
                self.assertIn("作者设定", inputs)
                seen.append((role, inputs["候选正文"]))
                if role == "逻辑审查员" and j.n == 1 and "违例" in inputs["候选正文"]:
                    demo = dict(
                        passed=False,
                        summary="发现无依据行为",
                        issues=[
                            dict(
                                type="continuity",
                                severity="blocking",
                                quote="违例",
                                claim="第一章角色行动缺少依据",
                                minimal_fix="删除无依据的违例行为",
                                must_preserve=[],
                                confidence="high",
                            )
                        ],
                    )
            if role == "主笔作家" and j.n == 1 and not inputs["修订意见"]:
                oldDemo = demo
                demo = lambda: "违例" + oldDemo()
            if j.n == 2 and role == "主笔作家":
                self.assertNotIn("违例", str(inputs))
                self.assertEqual(inputs["正式记忆"][0]["章"], 1)
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", record):
            s.run(b)
        self.assertEqual(len(seen), 8)
        self.assertEqual(seen[0][1], seen[1][1])
        self.assertNotIn("违例", s.export(b, False))
        self.assertEqual(s.list_books()[0]["done"], 3)

    def test_T07_T08_T10_bound(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce

        def bad_review(j, role, *args):
            if role == "逻辑审查员":
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "库存冲突",
                        "issues": [
                            {
                                "type": "inventory",
                                "severity": "blocking",
                                "quote": "潮汐",
                                "claim": "库存不足",
                                "minimal_fix": "补足库存依据",
                                "must_preserve": [],
                                "confidence": "high",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, *args)

        with patch.object(s, "produce", bad_review):
            s.run(b)
        x = s.snapshot(b, -1)
        self.assertEqual(x["status"], "待处理")
        self.assertEqual(x["done"], 0)
        self.assertEqual(sum(t["role"] == "主笔作家" for t in x["tasks"]), 3)
        self.assertEqual(x["attempts"][0]["state"], "blocked")
        self.assertTrue(x["issueSummary"]["blocking"] > 0)

    def test_v2_resume_reuses_completed_stages(self):
        from unittest.mock import patch

        b = self.start(1)
        old = s.Job.call
        failed = False

        def fail_writer(j, role, label, *args):
            nonlocal failed
            if role == "主笔作家" and not failed:
                failed = True
                raise ValueError("temporary failure")
            return old(j, role, label, *args)

        with patch.object(s.Job, "call", fail_writer):
            s.run(b)
        first = s.snapshot(b, -1)
        self.assertEqual(first["status"], "待处理")
        outline_id = next(t["id"] for t in first["tasks"] if t["label"] == "章节细纲")
        self.assertEqual(len(first["attempts"]), 1)
        self.assertEqual(first["attempts"][0]["state"], "active")
        s.control(b, "resume")
        s.run(b)
        final = s.snapshot(b, -1)
        self.assertEqual(final["status"], "已完结", final["reason"])
        outlines = [t for t in final["tasks"] if t["label"] == "章节细纲"]
        self.assertEqual([t["id"] for t in outlines], [outline_id])
        self.assertEqual(len(final["attempts"]), 1)
        self.assertEqual(final["attempts"][0]["state"], "committed")

    def test_v2_optional_thread_survives_final(self):
        import json
        from unittest.mock import patch

        b = self.start(2)
        old = s.produce

        def archive(j, role, goal, inputs, demo, *rest):
            if role != "记忆管理员":
                return old(j, role, goal, inputs, demo, *rest)
            quote = inputs["本章正文"].split("。", 1)[0] + "。"
            ops = (
                [
                    {
                        "key": "optional_mystery",
                        "action": "plant",
                        "title": "海雾里还有什么",
                        "kind": "mystery",
                        "must_payoff": False,
                        "due_from": None,
                        "due_to": None,
                        "evidence": quote,
                    }
                ]
                if j.n == 1
                else []
            )
            return json.dumps(
                {
                    "event": "继续追踪",
                    "time": f"第{j.n}天",
                    "facts": ["事实"],
                    "state_changes": [
                        {
                            "kind": "fact",
                            "subject": "沈砚",
                            "predicate": "状态",
                            "value": f"第{j.n}章",
                            "evidence": quote,
                        }
                    ],
                    "thread_ops": ops,
                },
                ensure_ascii=False,
            )

        with patch.object(s, "produce", archive):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        thread = next(t for t in snap["ledger"]["threads"] if t["key"] == "optional_mystery")
        self.assertFalse(thread["must_payoff"])
        self.assertEqual(thread["status"], "open")

    def test_v2_archive_retries_once_on_wrong_story(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce
        archive_calls = 0

        def wrong_then_right(j, role, goal, inputs, demo, *rest):
            nonlocal archive_calls
            if role != "记忆管理员":
                return old(j, role, goal, inputs, demo, *rest)
            archive_calls += 1
            if archive_calls == 1:
                return json.dumps(
                    {
                        "event": "模型误读了另一部故事",
                        "time": "错误时间",
                        "state_changes": [
                            {
                                "kind": "fact",
                                "subject": "错误人物",
                                "predicate": "位置",
                                "value": "C31",
                                "evidence": "这句话绝对不在当前正文中。",
                            }
                        ],
                        "thread_ops": [],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", wrong_then_right):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        memories = [t for t in snap["tasks"] if t["role"] == "记忆管理员"]
        self.assertEqual(
            [t["label"] for t in memories],
            ["提取定稿事实 · 终章", "提取定稿事实 · 终章 · 复核"],
        )
        self.assertEqual(len(snap["attempts"]), 1)
        self.assertEqual(snap["attempts"][0]["state"], "committed")
        self.assertEqual(snap["issueSummary"]["blocking"], 0)

    def test_v2_long_memory_summaries_entities_and_retrieval(self):
        import json
        import sqlite3
        import zlib

        b = self.start(12)
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        db = sqlite3.connect(s.path)
        summaries = list(
            db.execute(
                "select kind,from_chapter,to_chapter,content from memory_summaries where book=? order by id",
                (b,),
            )
        )
        self.assertIn(("arc", 1, 10), [x[:3] for x in summaries])
        self.assertIn(("arc", 11, 12), [x[:3] for x in summaries])
        self.assertIn(("volume", 1, 12), [x[:3] for x in summaries])
        arc = json.loads(next(x[3] for x in summaries if x[:3] == ("arc", 1, 10)))
        self.assertEqual(len(arc["主线进展"]), 10)
        self.assertTrue(arc["不可逆变化"])
        self.assertTrue(snap["memorySummaries"])
        entity = db.execute(
            "select name,first_chapter,last_chapter,state from memory_entities where book=? and name=?",
            (b, "沈砚"),
        ).fetchone()
        self.assertIsNotNone(entity)
        self.assertEqual(entity[:3], ("沈砚", 1, 12))
        self.assertTrue(json.loads(entity[3]))
        outline = next(
            t
            for t in snap["tasks"]
            if t["n"] == 12 and t["label"] == "章节细纲"
        )
        with s.db() as c:
            raw = c.execute(
                "select payload from trace_inputs where task=?", (outline["id"],)
            ).fetchone()[0]
        inputs = json.loads(zlib.decompress(raw))
        self.assertIn("长期记忆", inputs)
        self.assertIn("沈砚", inputs["长期记忆"]["召回"]["命中实体"])
        self.assertTrue(inputs["长期记忆"]["相关旧事实"])
        self.assertTrue(inputs["长期记忆"]["最近完成弧光"])
        self.assertTrue(
            any(x["kind"] == "volume" and x["to_chapter"] == 12 for x in snap["memorySummaries"])
        )
        self.assertLessEqual(len(inputs["当前故事状态"]), 50)

    def test_v2_compact_context_preserves_premise_and_mandatory_threads(self):
        import engine

        ctx = {
            "作者前提契约": {"根设定": ["不可变前提"]},
            "远期事件": [(i, "旧事件" * 100, "时间") for i in range(1, 30)],
            "正式记忆": [{"章": i, "事件": "最近事件" * 80} for i in range(1, 20)],
            "长期记忆": {
                "相关旧事实": [
                    {"chapter": i, "value": "旧事实" * 300} for i in range(60)
                ],
                "历史弧光索引": [{"起止章": [i, i + 9]} for i in range(6)],
                "最近卷摘要": {"卷": "第一卷"},
            },
            "当前故事状态": [{"id": 1}],
            "待推进线索": [
                {"key": f"must-{i}", "must_payoff": True} for i in range(5)
            ]
            + [{"key": f"opt-{i}", "must_payoff": False} for i in range(5)],
        }
        compact, dropped = engine.compact_context(ctx, 30000)
        self.assertEqual(compact["作者前提契约"], {"根设定": ["不可变前提"]})
        self.assertTrue(
            {f"must-{i}" for i in range(5)}
            <= {x["key"] for x in compact["待推进线索"]}
        )
        self.assertTrue(dropped)
        self.assertTrue(any("长期记忆.相关旧事实" in x for x in dropped))

    def test_v2_long_fact_retrieval_reaches_rare_old_entity(self):
        import engine

        b = self.start(1)
        with s.db() as c:
            c.execute(
                """insert into story_events(book,chapter,attempt_id,version_id,kind,subject,predicate,
                   value,holder,valid_from,valid_to,evidence_quote,evidence_start,evidence_end,created)
                   values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    b,
                    1,
                    None,
                    None,
                    "item",
                    "旧玉佩",
                    "holder",
                    "苏禾",
                    "苏禾",
                    1,
                    None,
                    "她从怀里摸出旧玉佩。",
                    0,
                    11,
                    1.0,
                ),
            )
            for chapter in range(800, 900):
                c.execute(
                    """insert into story_events(book,chapter,attempt_id,version_id,kind,subject,predicate,
                       value,holder,valid_from,valid_to,evidence_quote,evidence_start,evidence_end,created)
                       values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        b,
                        chapter,
                        None,
                        None,
                        "fact",
                        f"路人{chapter}",
                        "行动",
                        "赶路",
                        "",
                        chapter,
                        None,
                        "众人继续赶路。",
                        0,
                        7,
                        float(chapter),
                    ),
                )
            facts = engine._retrieve_long_facts(
                c,
                b,
                900,
                "请核对旧玉佩的持有人",
                [{"name": "旧玉佩", "matched_name": "旧玉佩"}],
                limit=12,
            )
        self.assertTrue(facts)
        self.assertEqual(facts[0]["chapter"], 1)
        self.assertEqual(facts[0]["subject"], "旧玉佩")

    def test_v2_cached_invalid_plan_is_rejected_and_replanned(self):
        import json

        b = self.start(3)
        bad = json.dumps(
            {
                "chapters": [
                    {"title": "错误的一章", "volume": "", "goal": "只有一章", "turn": False}
                ]
            },
            ensure_ascii=False,
        )
        with s.db() as c:
            seq = s.book(c, b)["seq"]
            c.execute(
                """insert into tasks(book,n,role,label,goal,inputs,deps,state,output,seq,
                   attempt_id,stage,selected_path) values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    b,
                    0,
                    "编剧",
                    "卷章规划 1–3",
                    "旧缓存",
                    "{}",
                    "[]",
                    "完成",
                    bad,
                    seq,
                    None,
                    "plan",
                    0,
                ),
            )
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        plans = [x for x in snap["tasks"] if x["label"] == "卷章规划 1–3"]
        self.assertEqual([x["state"] for x in plans], ["失败", "完成"])
        self.assertEqual(
            [x["title"] for x in snap["chapters"]],
            ["无人签收 · 1", "回音 · 2", "海雾来时 · 3"],
        )

    def test_v2_plan_validator_requires_exact_count_and_longform_volumes(self):
        import engine

        short = {
            "chapters": [
                {"title": "第一章", "volume": "", "goal": "试探规则", "turn": False}
            ]
        }
        with self.assertRaises(ValueError):
            engine.validate_chapter_plan(short, 30, 30)
        missing_volume = {
            "chapters": [
                {"title": f"第{i}章", "volume": "", "goal": "推进", "turn": False}
                for i in range(1, 31)
            ]
        }
        with self.assertRaises(ValueError):
            engine.validate_chapter_plan(missing_volume, 30, 30)
        missing_volume["chapters"] = [
            {**item, "volume": f"第{(i - 1) // 10 + 1}卷"}
            for i, item in enumerate(missing_volume["chapters"], 1)
        ]
        clean = engine.validate_chapter_plan(missing_volume, 30, 30)
        self.assertEqual(len(clean), 30)
        self.assertEqual(clean[-1]["volume"], "第3卷")
        reset = [
            {"title": f"第{i}章", "volume": "第三卷" if i == 30 else "第一卷", "goal": "推进", "turn": False}
            for i in range(1, 31)
        ]
        reset[30 - 1]["volume"] = "第二卷"
        reset.extend(
            {"title": f"后{i}章", "volume": "第一卷", "goal": "重新开始", "turn": False}
            for i in range(31, 51)
        )
        with self.assertRaises(ValueError):
            engine.validate_full_plan(reset, 50)
        ending = [
            {"title": f"第{i}章", "volume": f"第{(i - 1) // 10 + 1}卷", "goal": "推进", "turn": False}
            for i in range(1, 51)
        ]
        ending[29]["goal"] = "旧账合上，主角决定不再回来"
        with self.assertRaises(ValueError):
            engine.validate_full_plan(ending, 50)

    def test_v2_archive_failure_retry_reuses_approved_text_only(self):
        import engine
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = engine.produce
        failed_attempt = None

        def fail_both_archives(j, role, goal, inputs, demo, *rest):
            nonlocal failed_attempt
            if role != "记忆管理员":
                return old(j, role, goal, inputs, demo, *rest)
            if failed_attempt is None:
                failed_attempt = j.attempt_id
            if j.attempt_id == failed_attempt:
                return json.dumps(
                    {"event": "缺少可核对状态变化"},
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", fail_both_archives):
            s.run(b)
            first = s.snapshot(b, -1)
            self.assertEqual(first["status"], "待处理")
            self.assertIn("记忆归档复核仍未通过", first["reason"])
            self.assertEqual(first["attempts"][0]["state"], "blocked")

            s.control(b, "resume")
            s.run(b)
            done = s.snapshot(b, -1)
            self.assertEqual(done["status"], "已完结", done["reason"])
            self.assertEqual(
                [x["state"] for x in done["attempts"]],
                ["blocked", "committed"],
            )
            child_id = done["attempts"][1]["id"]
            child_tasks = [x for x in done["tasks"] if x["attempt_id"] == child_id]
            self.assertEqual(
                [x["role"] for x in child_tasks],
                ["记忆管理员"],
            )
            self.assertEqual(
                child_tasks[0]["inputs"].find("上次归档失败") >= 0,
                True,
            )
            self.assertEqual(
                len([x for x in done["tasks"] if x["label"] == "章节细纲"]), 1
            )
            self.assertEqual(
                len([x for x in done["tasks"] if x["label"] == "撰写正文"]), 1
            )

    def test_v2_mandatory_thread_blocks_final(self):
        import json
        from unittest.mock import patch

        b = self.start(2)
        old = s.produce

        def unpaid(j, role, goal, inputs, demo, *rest):
            if role != "记忆管理员":
                return old(j, role, goal, inputs, demo, *rest)
            quote = inputs["本章正文"].split("。", 1)[0] + "。"
            return json.dumps(
                {
                    "event": "继续追踪",
                    "time": f"第{j.n}天",
                    "state_changes": [
                        {
                            "kind": "fact",
                            "subject": "沈砚",
                            "predicate": "状态",
                            "value": f"第{j.n}章",
                            "evidence": quote,
                        }
                    ],
                    "thread_ops": [
                        {
                            "key": "owed",
                            "action": "plant",
                            "title": "必须交付的信",
                            "kind": "promise",
                            "must_payoff": True,
                            "due_to": 2,
                            "evidence": quote,
                        }
                    ]
                    if j.n == 1
                    else [],
                },
                ensure_ascii=False,
            )

        with patch.object(s, "produce", unpaid):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "待处理")
        self.assertEqual(snap["done"], 1)
        self.assertIn("必回收伏笔未结算", snap["reason"])
        self.assertEqual(snap["attempts"][-1]["state"], "blocked")

    def test_v2_partial_batch_keeps_future_payoff_thread_open(self):
        import json
        from unittest.mock import patch

        b = self.start(2, plan_count=500)
        old = s.produce

        def future_payoff(j, role, goal, inputs, demo, *rest):
            if role != "记忆管理员":
                return old(j, role, goal, inputs, demo, *rest)
            quote = inputs["本章正文"].split("。", 1)[0] + "。"
            return json.dumps(
                {
                    "event": "继续追踪",
                    "time": f"第{j.n}天",
                    "state_changes": [
                        {
                            "kind": "fact",
                            "subject": "沈砚",
                            "predicate": "状态",
                            "value": f"第{j.n}章",
                            "evidence": quote,
                        }
                    ],
                    "thread_ops": [
                        {
                            "key": "ten_chapter_tax",
                            "action": "plant",
                            "title": "第十章到期的潮税限期",
                            "kind": "promise",
                            "must_payoff": True,
                            "due_to": 10,
                            "evidence": quote,
                        }
                    ]
                    if j.n == 1
                    else [],
                },
                ensure_ascii=False,
            )

        with patch.object(s, "produce", future_payoff):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "本次完成")
        self.assertEqual(snap["done"], 2)
        thread = next(x for x in snap["ledger"]["threads"] if x["key"] == "ten_chapter_tax")
        self.assertNotIn(thread["status"], ("resolved", "dropped"))

    def test_manual_cast_contract_parses_attributes_and_speech_profile(self):
        from engine import manual_cast_contract

        cast = manual_cast_contract(
            "主角：秦渡\n身份：潮奴\n性格：嘴快心软\n"
            "恐惧：妹妹被黑潮卷走\n弱点：习惯自己扛\n底线：不用无辜者填潮\n"
            "语域：市井码头\n句法习惯：短句，先问条件\n"
            "常用词：不亏、三息、算清\n语言禁区：天下苍生\n"
            "口头禅：先算清，再做 | 准备冒险 | 2\n"
            "示例台词：三息，够了。",
            {},
        )["人物"][0]
        self.assertEqual(cast["姓名"], "秦渡")
        self.assertIn("妹妹", cast["附加属性"]["fear"])
        self.assertEqual(cast["附加属性"]["taboo"], "不用无辜者填潮")
        self.assertEqual(cast["说话档案"]["register"], "市井码头")
        self.assertIn("三息", cast["说话档案"]["favorite_words"])
        self.assertIn("先算清", cast["说话档案"]["catchphrases"])

    def test_v2_advisory_does_not_rewrite(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce

        def advisory(j, role, goal, inputs, demo, *rest):
            if role == "文学编辑":
                return json.dumps(
                    {
                        "passed": True,
                        "summary": "可润色",
                        "issues": [
                            {
                                "type": "rhythm",
                                "severity": "advisory",
                                "quote": "潮汐",
                                "claim": "可进一步压缩节奏",
                                "minimal_fix": "可选删减",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            if role == "逻辑审查员":
                return json.dumps(
                    {
                        "passed": True,
                        "summary": "无硬冲突",
                        "issues": [
                            {
                                "type": "continuity",
                                "severity": "blocking",
                                "quote": "引文根本不存在",
                                "claim": "模型臆造的冲突",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", advisory):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        self.assertEqual(sum(t["role"] == "主笔作家" for t in snap["tasks"]), 1)
        self.assertEqual(snap["issueSummary"]["advisory"], 1)
        self.assertEqual(snap["issueSummary"]["blocking"], 0)

    def test_v2_reviewer_word_count_cannot_override_gate(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce

        def stale_count(j, role, goal, inputs, demo, *rest):
            if role == "文学编辑":
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "沿用上一稿的计数",
                        "issues": [
                            {
                                "type": "篇幅",
                                "severity": "blocking",
                                "quote": "潮汐",
                                "claim": "本章正文约740字，低于800字下限",
                                "minimal_fix": "补足字数",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", stale_count):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        self.assertEqual(sum(t["role"] == "主笔作家" for t in snap["tasks"]), 1)
        self.assertEqual(snap["issueSummary"]["blocking"], 0)
        self.assertEqual(snap["issueSummary"]["advisory"], 1)

    def test_v2_manual_characters_and_outline_bypass_generation(self):
        import json
        import zlib

        cast_text = """
主角：顾青
身份：被逐出师门的铸剑师
性格：冷静护短
动机：追查师父失踪
关系：与陆沉有旧债

陆沉：旧友，现为矿监
""".strip()
        outline_text = """
书名：《炉雪记》
开篇：雪夜，顾青背着断剑回城。
卷中：旧友反目，矿案牵出师门旧账。
终局：顾青公开矿案，重铸山门。
""".strip()
        b = self.start(
            1,
            人物来源="人工填写",
            人物设定=cast_text,
            大纲来源="人工填写",
            故事大纲=outline_text,
            characters=[
                {
                    "name": "旧卡人物",
                    "identity": "切换来源后遗留的角色卡，不得覆盖人工原文",
                }
            ],
        )
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        labels = [task["label"] for task in snap["tasks"]]
        self.assertNotIn("故事构思", labels)
        self.assertNotIn("人物小传", labels)
        self.assertIn("世界规则", labels)
        self.assertIn("卷章规划 1–1", labels)
        self.assertEqual(
            next(item["title"] for item in s.list_books() if item["id"] == b),
            "炉雪记",
        )
        plan = next(
            task
            for task in snap["tasks"]
            if task["label"] == "卷章规划 1–1"
        )
        self.assertIn("人工人物设定", plan["inputs"])
        self.assertIn("人工故事大纲", plan["inputs"])
        with s.db() as c:
            raw = c.execute(
                "select payload from trace_inputs where task=?",
                (plan["id"],),
            ).fetchone()[0]
            plan_inputs = json.loads(zlib.decompress(raw))
            roots = plan_inputs["作者前提契约"]["根设定"]
            self.assertIn(
                {"类别": "作者人工人物设定", "内容": cast_text},
                roots,
            )
            self.assertIn(
                {"类别": "作者人工故事大纲", "内容": outline_text},
                roots,
            )
            self.assertNotIn(
                "旧卡人物",
                json.dumps(roots, ensure_ascii=False),
            )
            people = {
                row["name"]: row["identity"]
                for row in c.execute(
                    """select name,identity from memory_entities
                       where book=? and entity_type='人物'""",
                    (b,),
                )
            }
        self.assertEqual(people["顾青"], "被逐出师门的铸剑师")
        self.assertEqual(people["陆沉"], "旧友，现为矿监")
        self.assertNotIn("旧卡人物", people)

    def test_v2_manual_planning_sources_fallback_and_partial_modes(self):
        b = self.start(
            1,
            人物来源="人工填写",
            人物设定="  \n ",
            大纲来源="自动生成",
            故事大纲="自动模式下遗留的草稿不得进入流程",
        )
        s.run(b)
        first = s.snapshot(b, -1)
        self.assertEqual(first["status"], "已完结", first["reason"])
        self.assertEqual(first["settings"]["人物来源"], "自动生成")
        self.assertEqual(first["settings"]["人物设定"], "")
        self.assertEqual(first["settings"]["故事大纲"], "")
        labels = [task["label"] for task in first["tasks"]]
        self.assertIn("故事构思", labels)
        self.assertIn("人物小传", labels)

        both_blank = self.start(
            1,
            id="both-blank-manual",
            人物来源="人工填写",
            人物设定="",
            大纲来源="人工填写",
            故事大纲="",
        )
        s.run(both_blank)
        blank_snap = s.snapshot(both_blank, -1)
        self.assertEqual(blank_snap["status"], "已完结", blank_snap["reason"])
        self.assertEqual(blank_snap["settings"]["人物来源"], "自动生成")
        self.assertEqual(blank_snap["settings"]["大纲来源"], "自动生成")
        blank_labels = [task["label"] for task in blank_snap["tasks"]]
        self.assertIn("故事构思", blank_labels)
        self.assertIn("人物小传", blank_labels)

        outline_only = self.start(
            1,
            id="outline-only",
            大纲来源="人工填写",
            故事大纲="卷一：顾青回城查矿案。\n终局：矿案公开，旧师门重开。",
        )
        s.run(outline_only)
        snap = s.snapshot(outline_only, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        labels = [task["label"] for task in snap["tasks"]]
        self.assertNotIn("故事构思", labels)
        self.assertIn("人物小传", labels)
        self.assertEqual(
            next(item["title"] for item in s.list_books() if item["id"] == outline_only),
            "人工大纲新作",
        )

        characters_only = self.start(
            1,
            id="characters-only",
            人物来源="人工填写",
            人物设定="主角顾青，被逐出师门的铸剑师。\n\n女主叶青禾，药师。",
        )
        s.run(characters_only)
        snap = s.snapshot(characters_only, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        labels = [task["label"] for task in snap["tasks"]]
        self.assertIn("故事构思", labels)
        self.assertNotIn("人物小传", labels)


    def test_manual_planning_parser_and_input_validation(self):
        import engine
        import json

        self.assertEqual(
            engine.manual_author_text(
                {
                    "人物来源": "自动生成",
                    "人物设定": "这段残留文本不得生效",
                },
                "人物来源",
                "人物设定",
            ),
            "",
        )
        for text, expected in (
            ("主角：顾青\n身份：铸剑师", ["顾青"]),
            ("主角顾青，被逐出师门的铸剑师", ["顾青"]),
            ("- 顾青：冷静护短\n- 陆沉：矿监", ["顾青", "陆沉"]),
            ("【艾琳·莫顿】机械师\n男主：陆沉，旧友", ["艾琳·莫顿", "陆沉"]),
            ("主要人物关系：彼此敌对\n人物：顾青", ["顾青"]),
        ):
            with self.subTest(text=text):
                people = engine.manual_cast_contract(text, {})["人物"]
                self.assertEqual([item["姓名"] for item in people], expected)

        maximum_cast = "主角：顾青\n身份：" + ("铸" * 9985)
        maximum_outline = "终局：" + ("纲" * 5996)
        maximum_settings = {
            "idea": "灵" * 4000,
            "人物来源": "人工填写",
            "人物设定": maximum_cast,
            "大纲来源": "人工填写",
            "故事大纲": maximum_outline,
        }
        protected = {
            "作者前提契约": engine.author_premise_contract(maximum_settings),
            "作者设定": {},
            "全书方向": {"ending": "按人工大纲终局"},
            "人物": engine._manual_cast_prompt(
                engine.manual_cast_contract(maximum_cast, maximum_settings)
            ),
        }
        compacted, dropped = engine.compact_context(protected)
        self.assertLessEqual(
            len(json.dumps(compacted, ensure_ascii=False).encode()), 100000
        )
        self.assertEqual(dropped, [])

        with self.assertRaisesRegex(ValueError, "来源无效"):
            self.start(
                1,
                人物来源="模型随便发挥",
                人物设定="主角：顾青",
            )
        with self.assertRaisesRegex(ValueError, "最多填写 10000"):
            self.start(
                1,
                人物来源="人工填写",
                人物设定="甲" * 10001,
            )
        with self.assertRaisesRegex(ValueError, "最多填写 16000"):
            self.start(
                1,
                大纲来源="人工填写",
                故事大纲="甲" * 16001,
            )
        with self.assertRaisesRegex(ValueError, "合计最多填写 16000"):
            self.start(
                1,
                人物来源="人工填写",
                人物设定="甲" * 6000,
                大纲来源="人工填写",
                故事大纲="乙" * 10001,
            )
    def test_v2_xuanhuan_style_polishes_approved_chapter(self):
        import extensions
        import json
        from types import SimpleNamespace
        from unittest.mock import patch

        b = self.start(
            1,
            小说题材=["玄幻"],
            skill_ids=["style-xuanhuan-main"],
        )
        old = s.produce
        seen_style_inputs = []
        writer_goals = []

        def polished(j, role, goal, inputs, demo, structured, write, *rest):
            if role == "主笔作家":
                writer_goals.append(goal)
            if role != "文风润色师":
                return old(j, role, goal, inputs, demo, structured, write, *rest)
            seen_style_inputs.append(inputs)
            original = inputs["故事原稿"]
            self.assertIn("收到了", original)
            self.assertIn("玄幻主场文风", goal)
            result = (
                original.replace("收到了", "接到了", 1)
                .replace("请一个人来", "请独自前来", 1)
                .replace("巡夜的来了。", "巡夜的来了。他盯这里不是一天两天了。", 1)
            )
            write(result)
            return result

        with patch.object(s, "produce", polished):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        styles = [t for t in snap["tasks"] if t["role"] == "文风润色师"]
        self.assertEqual(len(styles), 1)
        self.assertEqual(styles[0]["label"], "文风润色 · 1")
        self.assertEqual(styles[0]["state"], "完成")
        self.assertIn("接到了", styles[0]["output"])
        self.assertIn(styles[0]["id"], snap["selectedTaskIds"])
        self.assertIn("接到了", s.chapters(b)[0]["body"])
        writer = next(t for t in snap["tasks"] if t["role"] == "主笔作家")
        outline = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "章节细纲"
        )
        self.assertIn("常规章节只安排2至4个", outline["goal"])
        self.assertIn('"关键物件":[{"物件"', outline["goal"])
        self.assertIn("最多列两个“重点细节”", outline["goal"])
        self.assertIn("收到了", writer["output"])
        self.assertTrue(
            any("段落形态必须由场景驱动" in goal for goal in writer_goals),
            writer_goals,
        )
        self.assertTrue(
            any("每个场景只选1至2个" in goal for goal in writer_goals),
            writer_goals,
        )
        self.assertTrue(
            all(
                "110–130" not in goal and "平均每段约70字" not in goal
                for goal in writer_goals
            )
        )
        self.assertEqual(seen_style_inputs[0]["主场文风"], "玄幻主场文风")
        memory = next(t for t in snap["tasks"] if t["role"] == "记忆管理员")
        self.assertIn("接到了", memory["output"])
        trace = s.trace(b, styles[0]["id"])
        self.assertIn("style", [event["kind"] for event in trace["events"]])
        prompt = extensions.skill_prompt(
            SimpleNamespace(b=b, a=snap["settings"]),
            "文风润色师",
        )
        self.assertIn("玄幻主场文风", prompt)
        self.assertIn("细节详略与留白护栏", prompt)
        self.assertIn("段落要随场景变化", prompt)
        self.assertIn("禁止空泛金句", prompt)
        self.assertIn("认人/认错人/不能碰", prompt)
        self.assertIn("同一能力或场景再次出现", prompt)
        director_prompt = extensions.skill_prompt(
            SimpleNamespace(b=b, a=snap["settings"]),
            "总导演",
        )
        writer_prompt = extensions.skill_prompt(
            SimpleNamespace(b=b, a=snap["settings"]),
            "主笔作家",
        )
        self.assertIn("净收益", director_prompt)
        self.assertIn("每章只安排一个主奇观", writer_prompt)
        self.assertIn("段落要随场景变化", writer_prompt)

    def test_xuanhuan_rhythm_gate_repairs_uniform_paragraphs_and_indirect_dialogue(self):
        import json
        import engine

        settings = {
            "count": 2,
            "words": 1500,
            "skill_ids": ["style-xuanhuan-main"],
            "阅读密度": ["易读优先"],
            "mode": "离线演示",
        }
        unit = (
            "秋后的潮气刚从瓦檐退下去，秦守拙把一筐黄芽草摊在竹匾上，"
            "父亲站在旁边低声说药钱先别动。他应了一声，弯下腰把发黑的叶背挑出来，"
            "又用指腹压了压发潮的叶梗，手没有停。院子里的风还没起，"
            "药柜上留着半碗凉汤，父子俩都等着天放晴。"
        )
        uniform = "\n\n".join([unit] * 15)
        long_paragraphs = [
            "秋雨后的青石镇总是潮得很慢，屋檐下晾着的药材看着已经收干，叶梗里却还藏着隔夜的雨水。"
            "秦守拙从清晨起便守在药铺门口，先翻竹匾，再检查药柜底层的油纸，连捆药的麻绳都换成了新晒的。"
            "他知道今天若不能把这批黄芽草挑净，父亲治旧伤的药便要再拖几天，而铺里已经没有余钱去买新药材，"
            "镇上能收的鲜草也被阴雨泡坏了。",
            "父亲坐在柜台后面，一边把药方摊平，一边听他说药性。老人的右腿始终没有伸直，旧伤发作时连起身都慢，"
            "可听见儿子提到受潮的根须，还是把笔搁下来，问他是从叶脉、气味还是断面看出来的。"
            "秦守拙没有急着回答，只挑了三片成色不同的叶子摆在柜面，让父亲从光下依次看过去，再把发黑的那片掰开。",
            "他们说话的声音都不高，屋里只有药匙碰过瓷碗的轻响。秦守拙把能用的叶子归在一处，发霉的归在另一处，"
            "心里却一直想着青冥宗三日后的报名。两枚下品灵石还压在木匣底部，不够买一套完整的聚气药，"
            "更不够替父亲换一枚养脉丹。这个念头不能跟父亲明说，他只好先低下头，把眼前这筐药处理干净。",
            "过了午后，巷子里的积水退了一截，泥地上留下几道细长的车辙。秦守拙把拣净的药材重新铺开，"
            "又用指腹压了压每一片叶梗，确认里面不再藏水，才让父亲过来复查。老人看得比平时慢，"
            "遇到一根断口发黑的根须便让他自己说明理由；他说错了两次，便重新拿一片来试，"
            "直到能一眼分出受潮、虫蛀和天生的灰斑。这样的检查耗去了半个时辰，却比把药方背得再熟更有用。",
            "赵大脚来取前日订的清毒散时，顺手把门边被风吹倒的竹篓扶了起来。他问今天能不能多留两包，"
            "说坡上近来赤目鼠多，村里几户人家都备着才安心。秦守拙去柜里看了看，算上刚才拣出的药材也只够做出三包，"
            "便没有一口答应，先问哪家的孩子伤势最重、什么时候需要的药。赵大脚听他说得细，脸色反倒缓下来，"
            "坐在门槛上把几名伤者的情况挨个讲了一遍。",
            "送走赵大脚以后，天边才透出一点亮。秦守拙把竹匾搬回檐下，桌上的药方还摊着，墨迹被手肘蹭开了一角。"
            "他本来只想把剩下的黄芽草扎好，手却停在旧铜炉的系绳上。母亲留下的东西一向由父亲收着，"
            "今天不知为何没有锁进药柜，炉耳边还沾着新近擦过的灰。他想起昨夜父亲走进后屋时看过那只木匣，"
            "心里沉了沉，终究没有当场追问。",
        ]
        short_paragraphs = [
            "“今天不能晒。”秦守拙说。",
            "“为什么？”父亲问。",
            "“叶背已经返潮了，再晒下去只会更坏。”他抽出一片叶子，放到父亲手边。",
            "父亲没有立刻回答。",
            "“那就先挑出来。”",
            "秦守拙点头，把匾里发乌的叶子一一拣到竹篮里。",
            "院子外面传来车轮压过石板的声音，很快又远了。",
            "“药还在柜上吗？”",
            "“在，我方才数过，只剩这一筐能动。”",
            "父亲把手按在柜门上，过了一会儿才松开。",
            "“爹，您先喝药。”",
            "父亲接过碗，皱眉闻了闻。",
            "“这味道比昨天重。”",
            "“我多放了一钱甘草，压一压苦味。”",
            "老人没再说什么，仰头把药喝了。",
            "秦守拙收起碗，把剩下的药渣倒进竹篓。",
            "门口的风忽然大了些，半边门板磕在墙上。",
            "“我去关。”",
            "他跑过去扶住门板，顺手把门槛上的水痕擦干。",
            "“赵大哥，坡上的伤者都在哪几家？他们的伤口是咬伤还是抓伤，现在有没有发热？”秦守拙把药柜重新合好，转身问道。",
            "“东头猎户与河边的两户都伤着，一个孩子已经烧起来，另一个老人连水都咽不下去，最迟今晚都得送药。”赵大脚说得很快。",
            "“先把最重的两包送去，剩下的我配好药再叫人捎过去，你路上别让药包沾了泥水。”",
            "“药材钱我回头一定补齐，你先报个数，我今天只带了这些，剩下的明早送来。”赵大脚连忙站起来，从怀里摸出几枚铜钱放在柜面。",
        ]
        varied = "\n\n".join(long_paragraphs + short_paragraphs)
        profile = engine.selected_style_skill(settings)[2]["paragraph_profile"]
        self.assertTrue(engine._rhythm_needs_repair(uniform, profile)["需要修复"])
        two_three_heavy = "\n\n".join(
            [
                (
                    "秦守拙把受潮的黄芽草铺在竹匾上，先挑出叶背发黑的碎叶。"
                    "父亲站在药柜旁看着他的手，低声说今天的日头撑不到傍晚。"
                    "他把发黑的叶梗折成两截，又抬头看了一眼渐渐沉下去的日头。"
                )
            ]
            * 18
            + [
                (
                    "院外的车轮声从东街一路碾到药铺门前，秦守拙听见车夫勒住缰绳，"
                    "却没有回头，只把最后一片带泥的叶梗放进废料竹篮，又伸手把匾角压稳。"
                ),
                (
                    "秦伯山把药柜最下一层拉开，从油纸包下面取出旧账本，翻到记着"
                    "青冥宗报名费的那一页，用指节逐行压过去，又抬眼看儿子沾满药汁的手。"
                ),
                (
                    "门口的风把晒药竹匾吹得响了一声，赵大脚抱紧怀里的孩子，"
                    "盯着药柜里剩下的几包散剂，等秦守拙给出一个准话。"
                ),
                (
                    "秦守拙把铜炉袋重新系在腰间，先看炉壁旧痕，再看案上那撮受潮黄芽草，"
                    "心里已经决定开炉，只是还没想好怎样向父亲解释这一炉缺主药的药。"
                ),
            ]
        )
        self.assertGreaterEqual(
            engine._rhythm_needs_repair(two_three_heavy, profile)["指标"][
                "paragraph_length"
            ]["three_sentence_ratio"],
            0.75,
        )
        self.assertTrue(
            engine._rhythm_needs_repair(two_three_heavy, profile)["需要修复"]
        )
        self.assertFalse(engine._rhythm_needs_repair(varied, profile)["需要修复"])
        self.assertEqual(
            engine.style_guard_issues(
                uniform,
                varied,
                [],
                settings,
                1,
                {},
                {},
                "stop",
                json.dumps({"作者前提契约": {}}, ensure_ascii=False),
            ),
            [],
        )

        class FakeJob:
            online = True
            b = "rhythm-test"
            a = settings

            def __init__(self):
                self.deps = []
                self.calls = []
                self.events = []

            def call(self, role, label, goal, inputs, demo, structured):
                self.calls.append((role, label, goal, inputs))
                with s.db() as c:
                    cur = c.execute(
                        """insert into tasks(
                               book,n,role,label,goal,inputs,state,output,usage
                           ) values(?,?,?,?,?,?,?,?,?)""",
                        (
                            self.b,
                            1,
                            role,
                            label,
                            goal,
                            "[]",
                            "完成",
                            demo,
                            json.dumps({"finish": "stop"}),
                        ),
                    )
                    self.deps = [cur.lastrowid]
                return uniform if len(self.calls) == 1 else varied

            def record(self, kind, data, ids=None):
                self.events.append((kind, data, ids))

        job = FakeJob()
        result = engine.polish_chapter(
            job,
            1,
            0,
            uniform,
            999,
            {},
            [],
            settings,
            {},
            {},
        )
        self.assertEqual(result["text"], varied)
        self.assertFalse(result["rhythm_unresolved"])
        self.assertEqual(
            [call[1] for call in job.calls],
            ["文风润色 · 1", "文风节奏重构 · 1"],
        )
        retry_goal = job.calls[1][2]
        self.assertIn("本次是段落结构重写", retry_goal)
        self.assertIn("实测：共", retry_goal)
        self.assertEqual(job.calls[1][3]["待润色正文"], uniform)
        self.assertIn("style_rhythm", [event[0] for event in job.events])

    def test_detail_economy_gate_trims_body_and_procedural_micro_actions(self):
        import json
        import engine
        from unittest.mock import patch

        settings = {
            "count": 3,
            "words": 1500,
            "skill_ids": ["style-xuanhuan-main"],
            "阅读密度": ["易读优先"],
            "mode": "离线演示",
        }
        detail_heavy = "\n\n".join(
            [
                (
                    "秦守拙抬起右手，把指腹贴在药包封口上。他用指尖挑起纸角，"
                    "掌心托住药包，袖口随之滑到手腕。他先把药包放到柜面，又拿起来擦去灰，"
                    "再把纸角按平，随后整理袖口。他低头看了一眼掌心，眉头皱起，"
                    "将药包收进怀里，又伸手摸了一下腰间炉袋。"
                )
            ]
            * 18
        )
        detail_lean = "\n\n".join(
            [
                (
                    "“药性已坏，救不了？”秦伯山沉着脸。\n\n"
                    "“能救，但炉火要分回压稳，水毒才退。”秦守拙答得干脆，神情没有松动。\n\n"
                    "门外的孩子哭声越来越弱，屋里弥漫着受潮草药的闷味。"
                    "炉火发青时，秦守拙决定冒着经脉灼伤的危险开炉，把最后的机会押在这一炉上。"
                )
            ]
            * 14
        )
        self.assertTrue(
            engine._detail_economy_profile(detail_heavy)["需要修复"]
        )
        self.assertFalse(
            engine._detail_economy_profile(detail_lean)["需要修复"]
        )

        class FakeJob:
            online = True
            b = "detail-test"
            a = settings

            def __init__(self):
                self.deps = []
                self.calls = []
                self.events = []

            def call(self, role, label, goal, inputs, demo, structured):
                self.calls.append((role, label, goal, inputs))
                with s.db() as c:
                    cur = c.execute(
                        """insert into tasks(
                               book,n,role,label,goal,inputs,state,output,usage
                           ) values(?,?,?,?,?,?,?,?,?)""",
                        (
                            self.b,
                            2,
                            role,
                            label,
                            goal,
                            "[]",
                            "完成",
                            detail_lean,
                            json.dumps({"finish": "stop"}),
                        ),
                    )
                    self.deps = [cur.lastrowid]
                return detail_lean

            def record(self, kind, data, ids=None):
                self.events.append((kind, data, ids))

        job = FakeJob()
        base = {
            "used": True,
            "text": detail_heavy,
            "task_id": 999,
            "failed_task_ids": [],
            "issues": [],
            "metrics": {"润色前": {}, "润色后": {}},
            "reason": "",
        }
        no_rhythm = {
            "指标": {},
            "问题": [],
            "严重问题": [],
            "需要修复": False,
        }
        with patch.object(
            engine, "_polish_chapter_rhythm", return_value=base
        ), patch.object(
            engine, "_rhythm_needs_repair", return_value=no_rhythm
        ):
            result = engine.polish_chapter(
                job,
                2,
                0,
                detail_heavy,
                998,
                {},
                [{"n": 1, "body": "旧章。", "size": 3}],
                settings,
                {},
                {},
            )
        self.assertEqual(result["text"], detail_lean)
        self.assertFalse(result["detail_unresolved"])
        self.assertEqual([call[1] for call in job.calls], ["文风细节剪裁 · 1"])
        goal = job.calls[0][2]
        self.assertIn("本次是细节详略重构", goal)
        self.assertIn("最多两个真正改变", goal)
        self.assertLess(
            result["detail_diagnosis"]["指标"]["body_mentions_per_1000"],
            engine._detail_economy_profile(detail_heavy)["指标"][
                "body_mentions_per_1000"
            ],
        )
        self.assertIn("style_detail", [event[0] for event in job.events])

    def test_chapter_plan_anti_template_fields_and_expression_avoidance(self):
        import engine

        raw = {
            "chapters": [
                {
                    "title": "旧锤初鸣",
                    "volume": "",
                    "goal": "陆昭在修锅时发现器纹会随冷热转向。",
                    "ending_mode": "信息推进",
                    "concept_progress": {
                        "概念": "器纹",
                        "新增可验证规则": "冷热变化会让旧纹改道，但只能维持半息。",
                    },
                    "character_beat": {
                        "人物": "阿萤",
                        "非功能行为": "误把给熟客留的麦芽糖算进货价，懊恼得不肯承认。",
                    },
                    "clue_path": {
                        "目标": "查旧锅为何反复开裂",
                        "尝试": "先按常规补铜，失败一次后再听纹。",
                        "结果": "得到部分规则，仍不知道器纹来源。",
                    },
                },
                {
                    "title": "第二次试纹",
                    "volume": "",
                    "goal": "陆昭主动试验器纹边界。",
                    "ending_mode": "收益兑现",
                },
                {
                    "title": "第三次试纹",
                    "volume": "",
                    "goal": "新的代价出现。",
                    "ending_mode": "行动结果",
                },
            ]
        }
        clean = engine.validate_chapter_plan(raw, 3, 3)
        self.assertEqual(clean[0]["ending_mode"], "信息推进")
        rules = engine.chapter_plan_field_rules(clean[0])
        self.assertIn("器纹", rules)
        self.assertIn("半息", rules)
        self.assertIn("麦芽糖", rules)
        self.assertIn("主动获得", rules)
        engine.validate_full_plan(clean, 3)

        repeated = {
            "chapters": [
                {**clean[0], "ending_mode": "危险迫近"},
                {**clean[1], "ending_mode": "危险迫近"},
                {**clean[2], "ending_mode": "危险迫近"},
            ]
        }
        repeated_clean = engine.validate_chapter_plan(repeated, 3, 3)
        with self.assertRaisesRegex(ValueError, "连续使用同一种章末类型"):
            engine.validate_full_plan(repeated_clean, 3)

        patterns = engine._repeated_expression_patterns(
            [
                {"n": 1, "body": "铁里传来一声极轻的鸣响，陆昭退开半步。"},
                {"n": 2, "body": "锅底也传来一声极轻的鸣响，他再次退开半步。"},
            ],
            {"人物": {"人物": [{"姓名": "陆昭"}]}},
        )
        self.assertIn("极轻的鸣响", patterns)

    def test_v2_xuanhuan_style_guard_falls_back_without_fact_drift(self):
        from unittest.mock import patch

        b = self.start(
            1,
            小说题材=["玄幻"],
            skill_ids=["style-xuanhuan-main"],
        )
        old = s.produce

        def drift(j, role, goal, inputs, demo, structured, write, *rest):
            if role != "文风润色师":
                return old(j, role, goal, inputs, demo, structured, write, *rest)
            result = inputs["故事原稿"].replace("七年", "八年", 1)
            write(result)
            return result

        with patch.object(s, "produce", drift):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        styles = [t for t in snap["tasks"] if t["role"] == "文风润色师"]
        self.assertEqual(
            [t["label"] for t in styles],
            ["文风润色 · 1", "文风保真修正 · 1"],
        )
        self.assertTrue(all(t["state"] == "失败" for t in styles))
        self.assertTrue(
            all(t["id"] not in snap["selectedTaskIds"] for t in styles)
        )
        body = s.chapters(b)[0]["body"]
        self.assertIn("七年", body)
        self.assertNotIn("八年", body)
        self.assertGreaterEqual(snap["usageSummary"]["abandoned"]["calls"], 2)
        for task in styles:
            trace = s.trace(b, task["id"])
            kinds = [event["kind"] for event in trace["events"]]
            self.assertIn("style_guard", kinds)
            self.assertIn("style_fallback", kinds)

    def test_v2_xuanhuan_style_archive_retry_reuses_polished_text(self):
        import json
        from unittest.mock import patch

        b = self.start(
            1,
            小说题材=["玄幻"],
            skill_ids=["style-xuanhuan-main"],
        )
        old = s.produce
        failed_attempt = None
        style_calls = 0

        def retry_archive(j, role, goal, inputs, demo, structured, write, *rest):
            nonlocal failed_attempt, style_calls
            if role == "文风润色师":
                style_calls += 1
                result = inputs["故事原稿"].replace("收到了", "接到了", 1)
                write(result)
                return result
            if role == "记忆管理员":
                if failed_attempt is None:
                    failed_attempt = j.attempt_id
                if j.attempt_id == failed_attempt:
                    return json.dumps({"event": "缺少可核对状态变化"}, ensure_ascii=False)
            return old(j, role, goal, inputs, demo, structured, write, *rest)

        with patch.object(s, "produce", retry_archive):
            s.run(b)
            first = s.snapshot(b, -1)
            self.assertIn("记忆归档复核仍未通过", first["reason"])
            s.control(b, "resume")
            s.run(b)
        done = s.snapshot(b, -1)
        self.assertEqual(done["status"], "已完结", done["reason"])
        self.assertEqual(style_calls, 1)
        self.assertEqual(
            len([t for t in done["tasks"] if t["role"] == "文风润色师"]), 1
        )
        child_id = done["attempts"][1]["id"]
        child_roles = [
            t["role"] for t in done["tasks"] if t["attempt_id"] == child_id
        ]
        self.assertEqual(child_roles, ["记忆管理员"])
        self.assertIn("接到了", s.chapters(b)[0]["body"])

    def test_configurable_theme_style_pack_auto_binding_and_editing(self):
        import engine
        import extensions
        import json
        from types import SimpleNamespace

        core = "末日生存主场文风。先写生存压力，再写主角主动选择、资源净收益和现实代价。"
        saved = extensions.save_extension(
            {
                "id": "community-apocalypse-main",
                "kind": "skill",
                "name": "末日生存主场文风",
                "description": "末日题材唯一默认文风",
                "roles": ["总导演", "编剧", "主笔作家", "文风润色师"],
                "content": core,
                "license": "workspace",
                "version": "1.0",
                "style_pack": {
                    "genre": "末日",
                    "auto_bind": True,
                    "genre_terms": "末日、丧尸、废土、灾难生存",
                    "positioning": "高压生存、务实行动、资源回报",
                    "reader_promise": "主角每章都要在危险中争到一项可利用的资源。",
                    "story_rules": "每场写清时间、资源、危险来源和主角主动选择；胜利后保留实际物资。",
                    "prose_rules": "动作段短促，环境细节服务危险，对白务实克制，不写全员热血脉动。",
                    "paragraph_profile": {
                        "target_chars": 80,
                        "short_ratio_min": 0.2,
                        "dialogue_ratio_min": 0.18,
                    },
                    "positive_examples": "他关掉手电，用最后半瓶水换到了地图。",
                    "negative_examples": "他瞬间觉醒王者之力，众人震惊。",
                },
            }
        )
        self.assertEqual(saved["config"]["style_pack"]["genre"], "末日")
        suggestion = extensions.suggest_skills(
            {
                "count": 12,
                "小说题材": ["末日"],
                "力量体系": ["生存"],
                "剧情流派": ["多反转"],
            }
        )
        self.assertEqual(
            suggestion["required_ids"], ["community-apocalypse-main"]
        )
        self.assertIn(
            "community-apocalypse-main",
            [item["id"] for item in suggestion["core"]],
        )
        history = extensions.suggest_skills(
            {"count": 12, "小说题材": ["历史"], "剧情流派": ["经营"]}
        )
        self.assertNotIn(
            "community-apocalypse-main", history["required_ids"]
        )

        b = self.start(
            1,
            id="apocalypse-config-book",
            小说题材=["末日"],
            力量体系=["生存"],
            skill_ids=[],
        )
        settings = s.snapshot(b, -1)["settings"]
        self.assertIn("community-apocalypse-main", settings["skill_ids"])
        style_id, style_name, profile = engine.selected_style_skill(settings)
        self.assertEqual(style_id, "community-apocalypse-main")
        self.assertEqual(style_name, "末日生存主场文风")
        self.assertEqual(profile["paragraph_profile"]["target_chars"], 80)
        context = SimpleNamespace(b=b, a=settings)
        self.assertIn(
            "保留实际物资",
            extensions.skill_prompt(context, "编剧"),
        )
        self.assertIn(
            "动作段短促",
            extensions.skill_prompt(context, "文风润色师"),
        )

        existing = extensions.style_pack_by_id("community-apocalypse-main")
        changed = dict(existing["config"]["style_pack"])
        changed["story_rules"] = "每个危机都必须给出可带走的物资或信息收益。"
        changed["paragraph_profile"] = {
            "target_chars": 95,
            "short_ratio_min": 0.1,
            "dialogue_ratio_min": 0.2,
        }
        extensions.save_extension(
            {
                "id": existing["id"],
                "kind": "skill",
                "name": existing["name"],
                "description": existing["description"],
                "roles": existing["config"]["roles"],
                "content": existing["config"]["content"],
                "license": existing["config"].get("license", ""),
                "version": "1.1",
                "style_pack": changed,
            }
        )
        updated = extensions.style_pack_by_id("community-apocalypse-main")
        self.assertEqual(
            updated["config"]["style_pack"]["paragraph_profile"]["target_chars"],
            95,
        )
        self.assertIn(
            "可带走的物资",
            updated["config"]["style_pack"]["story_rules"],
        )

        old_style = extensions.style_pack_by_id("style-xuanhuan-main")["config"]
        old_style["version"] = "2026-12-29.1"
        old_style["roles"] = ["文风润色师"]
        old_style["style_pack"] = {
            "genre": "玄幻",
            "positioning": "旧版",
        }
        with s.db() as c:
            c.execute(
                "update extensions set config=? where id='style-xuanhuan-main'",
                (json.dumps(old_style, ensure_ascii=False),),
            )
        extensions.install_defaults()
        migrated = extensions.style_pack_by_id("style-xuanhuan-main")
        self.assertEqual(migrated["config"]["version"], "2026-12-31.5")
        self.assertIn("主笔作家", migrated["config"]["roles"])
        self.assertIn(
            "净收益",
            migrated["config"]["style_pack"]["story_rules"],
        )
        self.assertIn(
            "禁止连续三句",
            migrated["config"]["style_pack"]["prose_rules"],
        )
        cadence_ai = engine._cadence_profile(
            "砂篓在背后坠得慌。天亮前刮不满，药铺的账又得多赊一天。"
            "张伯没接话，刮子往砂窝里又送了一寸。潮水退一截，砂窝就薄一分。"
            "晚一炷香，好砂也只值半篓的价。左眉旧伤被风吹得发紧，铁刮子刨得飞快。"
            "心里的账翻得比刮子还利索。天亮后还要去码头，砂价又跌了一分。"
            "秦渡低头继续刮，张伯在旁边咳了两声。"
        )
        self.assertTrue(cadence_ai["问题"])
        cadence_human = engine._cadence_profile(
            "潮水退到膝盖时，秦渡已经在水里站了大半个时辰。砂篓勒在肩上，"
            "他每弯一次腰，篓底都要往下坠一坠。他把刮子插进沙里，又抬头看了眼天色。\n\n"
            "“张伯，您慢些。”秦渡直起腰，朝旁边那个瘦削的老头喊了一声。"
            "老人没有答话，手里的刮子贴着沙面往前推。秦渡学着他的样子压住刮柄，"
            "风从眉骨的旧伤上刮过去，有点麻。他低下头继续干活。"
        )
        self.assertFalse(cadence_human["问题"])
        ordinary_jiushi = extensions._prose_metrics(
            "秦守拙把药柜合上，这就是他今天唯一能做的事。"
            "父亲在里屋翻身，就是不肯先开口。"
            "院门被风吹响，那声音就是木闩碰了一下。"
        )
        self.assertEqual(
            ordinary_jiushi["cadence"]["conditional_pair_count"], 0
        )
        uniform_paragraph_text = "\n\n".join(
            f"秦守拙把第{i}筐受潮的黄芽草摊在竹匾上，仔细挑出叶背发黑的碎叶。"
            f"父亲说药钱先别动，他低头应了一声，又继续翻晒药草。"
            for i in range(1, 16)
        )
        uniform_profile = engine._cadence_profile(uniform_paragraph_text)
        self.assertTrue(
            any("段落匀速" in item for item in uniform_profile["问题"])
        )
        self.assertTrue(
            any("对话被压成概述" in item for item in uniform_profile["问题"])
        )

        xuanhuan = extensions.style_pack_by_id("style-xuanhuan-main")
        pack = dict(xuanhuan["config"]["style_pack"])
        pack["positioning"] = "来自配置界面的新定位"
        pack["paragraph_profile"] = {
            **(pack.get("paragraph_profile") or {}),
            "target_chars": 65,
        }
        extensions.save_extension(
            {
                "id": "style-xuanhuan-main",
                "kind": "skill",
                "name": xuanhuan["name"],
                "description": xuanhuan["description"],
                "roles": xuanhuan["config"]["roles"],
                "content": xuanhuan["config"]["content"],
                "license": xuanhuan["config"].get("license", ""),
                "version": xuanhuan["config"].get("version", ""),
                "attribution": xuanhuan["config"].get("attribution", ""),
                "style_pack": pack,
            }
        )
        edited = extensions.style_pack_by_id("style-xuanhuan-main")
        self.assertEqual(
            edited["config"]["style_pack"]["positioning"],
            "来自配置界面的新定位",
        )
        self.assertEqual(
            edited["config"]["style_pack"]["paragraph_profile"]["target_chars"],
            65,
        )

    def test_v2_author_premise_contract_reaches_every_stage(self):
        import json
        import zlib

        premise = {
            "idea": "现代农学研究生苏禾穿成逃荒村女，带着一袋耐盐稻种和一本残缺的农书。",
            "characters": [
                {
                    "name": "苏禾",
                    "identity": "现代农学研究生，穿越后成为逃荒村女",
                    "traits": "谨慎务实",
                    "motivation": "让盐碱荒村活下来",
                }
            ],
        }
        b = self.start(2, **premise)
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        outline = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "章节细纲"
        )
        writer = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "撰写正文"
        )
        logic = next(
            t
            for t in snap["tasks"]
            if t["n"] == 1 and t["label"] == "一致性检查 · 1"
        )
        director = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "阶段复盘 · 1"
        )
        for task in (outline, writer, logic, director):
            self.assertIn("作者前提契约", task["inputs"])
            with s.db() as c:
                raw = c.execute(
                    "select payload from trace_inputs where task=?", (task["id"],)
                ).fetchone()[0]
            actual = json.loads(zlib.decompress(raw))
            self.assertIn("作者前提契约", actual)
            self.assertIn(
                "现代农学研究生苏禾",
                json.dumps(actual["作者前提契约"], ensure_ascii=False),
            )
            self.assertTrue(actual["作者前提契约"]["首章明示义务"])
        self.assertIn("不可变的根设定", outline["goal"])
        self.assertIn("作者前提契约", writer["goal"])
        self.assertIn("作者前提契约", logic["goal"])
        self.assertIn("首章必须逐项核对", director["goal"])

    def test_v2_reader_clarity_contract_planning_and_review_gate(self):
        import json
        import zlib
        import engine
        import extensions

        b = self.start(
            2,
            idea="规则怪谈：七名租客被困在零点单元，每天必须按编号对账。",
            阅读密度="易读优先",
        )
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        outline = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "章节细纲"
        )
        writer = next(
            t for t in snap["tasks"] if t["n"] == 1 and t["label"] == "撰写正文"
        )
        editor = next(
            t
            for t in snap["tasks"]
            if t["n"] == 1 and t["label"] == "文学审校 · 1"
        )
        director = next(
            t
            for t in snap["tasks"]
            if t["n"] == 1 and t["label"] == "阶段复盘 · 1"
        )
        for task in (outline, writer, editor, director):
            with s.db() as c:
                raw = c.execute(
                    "select payload from trace_inputs where task=?", (task["id"],)
                ).fetchone()[0]
            contract = json.loads(zlib.decompress(raw))["作者前提契约"][
                "阅读可恢复性契约"
            ]
            self.assertEqual(contract["档位"], "易读优先")
            self.assertEqual(contract["单章预算"]["新增核心规则"], 2)
            self.assertEqual(contract["单章预算"]["关键数字变化"], 1)
            self.assertEqual(
                contract["首屏冷启动"]["人物与当下目标"],
                "前300个非空白字符",
            )
            self.assertEqual(
                contract["首屏冷启动"]["打破日常的异常或任务触发"],
                "前500个非空白字符",
            )
            self.assertIn(
                "同一信息",
                contract["细节唯一职责"]["上限"],
            )
            self.assertIn("信息单元", contract["细节唯一职责"]["归并口径"])
            self.assertIn("照片", contract["细节唯一职责"]["归并口径"])
        self.assertIn("阅读可恢复性契约", outline["goal"])
        self.assertIn("读者坐标", outline["goal"])
        self.assertIn("首屏冷启动", outline["goal"])
        self.assertIn("回声细节", outline["goal"])
        self.assertIn("章节戏剧合同", outline["goal"])
        self.assertIn("事件预算", outline["goal"])
        self.assertIn("阅读可恢复性契约", writer["goal"])
        self.assertIn("首屏冷启动", writer["goal"])
        self.assertIn("回声细节", writer["goal"])
        self.assertIn("章节戏剧合同", writer["goal"])
        self.assertIn("初读阻断", editor["goal"])
        self.assertIn("重复确认", editor["goal"])
        self.assertIn("初读阻断", director["goal"])
        self.assertIn("冷启动阻断", director["goal"])
        self.assertIn("细节唯一职责", director["goal"])

        raw = {
            "issues": [
                {
                    "type": "初读阻断：核心术语无行为锚点",
                    "severity": "blocking",
                    "quote": "系统立刻收走她的编号",
                    "claim": "核心后果先于锚点，首次阅读无法理解编号被收走的规则。",
                    "minimal_fix": "先写出她递出的凭据如何被登记，再写编号被收走。",
                    "must_preserve": ["编号被收走"],
                    "confidence": "high",
                }
            ]
        }
        body = "她把那张纸塞进门缝，系统立刻收走她的编号。"
        strict = {"阅读可恢复性契约": {"档位": "易读优先"}}
        issues, _ = engine.normalize_review(raw, body, "literary", premise=strict)
        self.assertEqual(issues[0]["severity"], "blocking")
        relaxed, warnings = engine.normalize_review(
            raw,
            body,
            "literary",
            premise={"阅读可恢复性契约": {"档位": "标准"}},
        )
        self.assertEqual(relaxed[0]["severity"], "review_required")
        self.assertTrue(any("易读优先" in x for x in warnings))
        raw["issues"][0]["confidence"] = "medium"
        uncertain, warnings = engine.normalize_review(
            raw, body, "literary", premise=strict
        )
        self.assertEqual(uncertain[0]["severity"], "review_required")
        self.assertTrue(any("高置信度" in x for x in warnings))
        cold, _ = engine.normalize_review(
            {
                "issues": [
                    {
                        "type": "冷启动阻断：首屏目标缺失",
                        "severity": "blocking",
                        "quote": "系统立刻收走她的编号",
                        "claim": "读者不知道主角当前要完成什么，也不知道失败代价。",
                        "minimal_fix": "先写清催缴任务和扣钱代价，再引入编号异常。",
                        "confidence": "high",
                    }
                ]
            },
            body,
            "literary",
            premise=strict,
        )
        self.assertEqual(cold[0]["severity"], "blocking")
        repeated, _ = engine.normalize_review(
            {
                "issues": [
                    {
                        "type": "初读阻断：重复确认",
                        "severity": "blocking",
                        "quote": "系统立刻收走她的编号",
                        "claim": "红字绑定状态通过看证、拍照和再确认连续重复三次，没有新信息。",
                        "minimal_fix": "保留绑定出现和一次差点再查，删除其余确认动作。",
                        "confidence": "high",
                    }
                ]
            },
            body,
            "literary",
            premise=strict,
        )
        self.assertEqual(repeated[0]["severity"], "blocking")

        opaque = (
            "零点差五分，我把水表箱玻璃盖掀开，依次抄下0226、0231、0231、0231。"
            "公司催着编号对账。零点整，门缝里推进一张纸，门牌从2-07变成2-01。"
        )
        opening = engine.opening_orientation_issues(
            opaque,
            {"人物": [{"姓名": "林晚", "身份": "会计"}]},
            {"阅读密度": "易读优先"},
            1,
        )
        self.assertEqual(
            {x["type"] for x in opening},
            {"首屏冷启动：主角未具名", "首屏冷启动：数字读数过载"},
        )
        clear = (
            "零点前五分钟，林晚蹲在二楼水表箱前抄下最后一个读数。"
            "收尸公司催她天亮前交齐对账凭证，少一个编号，这周的工钱就得自己垫。"
            "她刚要封好便签，门缝里突然推进一张写着编号07的租赁条款。"
        )
        self.assertEqual(
            engine.opening_orientation_issues(
                clear,
                {"人物": [{"姓名": "林晚", "身份": "会计"}]},
                {"阅读密度": "易读优先"},
                1,
            ),
            [],
        )
        self.assertEqual(
            engine.opening_orientation_issues(
                opaque,
                {"人物": [{"姓名": "林晚", "身份": "会计"}]},
                {"阅读密度": "标准"},
                1,
            ),
            [],
        )

        self.assertIn(
            "builtin-reader-clarity", extensions.CORE_SKILL_IDS
        )
        self.assertIn(
            "builtin-detail-economy", extensions.CORE_SKILL_IDS
        )
        suggestion = extensions.suggest_skills(
            {
                "count": 10,
                "小说题材": ["科幻", "悬疑"],
                "世界风格": ["诡异复苏"],
                "剧情流派": ["多反转"],
                "阅读密度": ["易读优先"],
            }
        )
        self.assertIn(
            "community-beta-reader-panel",
            [x["id"] for x in suggestion["suggested"]],
        )
        self.assertIn(
            "community-agent-first-pages",
            [x["id"] for x in suggestion["suggested"]],
        )
        self.assertEqual(
            engine.numeric_mentions("十一点四十七分，三百块药费，规矩是七日"),
            ["十一", "四十七", "三百", "七日"],
        )
        self.assertEqual(
            engine.numeric_mentions("一点风都没有，他只看了一眼"),
            [],
        )
        self.assertTrue(
            engine.apply_span_patches(
                "林砚站在门外。门后有人写下了他的名字。",
                {"patches": [{"old": "林砚站在门外。", "new": "林砚攥紧检修单，站在门外。"}]},
            ).startswith("林砚攥紧检修单")
        )
        with self.assertRaises(ValueError):
            engine.apply_span_patches(
                "相同。相同。", {"patches": [{"old": "相同。", "new": "不同。"}]}
            )

    def test_v2_premise_review_supports_missing_and_blocks_false_claims(self):
        import engine

        premise = {
            "根设定": [
                {
                    "类别": "角色根设定",
                    "姓名": "苏禾",
                    "身份与来历": "现代农学研究生，穿越后成为逃荒村女",
                }
            ]
        }
        raw = {
            "issues": [
                {
                    "type": "作者前提缺失：身份来历",
                    "severity": "blocking",
                    "premise_missing": True,
                    "author_quote": "现代农学研究生，穿越后成为逃荒村女",
                    "claim": "首章完全没有现代身份或穿越线索",
                    "minimal_fix": "用一句前世记忆补入身份来源",
                }
            ]
        }
        issues, warnings = engine.normalize_review(
            raw, "逃荒第七日，苏禾跟着队伍走到盐滩。", "continuity", premise=premise
        )
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["severity"], "blocking")
        self.assertTrue(issues[0]["type"].startswith("作者前提缺失"))
        self.assertIn("现代农学研究生", issues[0]["claim"])
        self.assertTrue(
            any("现代农学研究生" in x for x in issues[0]["must_preserve"])
        )
        self.assertTrue(any("作者前提原文" in x for x in warnings))

        raw["issues"][0]["author_quote"] = "系统奖励随身空间"
        issues, warnings = engine.normalize_review(
            raw, "逃荒第七日，苏禾跟着队伍走到盐滩。", "continuity", premise=premise
        )
        self.assertEqual(issues, [])
        self.assertTrue(any("引文无法" in x for x in warnings))

        literary, warnings = engine.normalize_review(
            {
                "issues": [
                    {
                        "type": "人物指认缺失",
                        "severity": "blocking",
                        "quote": "柳氏站在旁边",
                        "claim": "未另作身份介绍",
                    },
                    {
                        "type": "视角越界",
                        "claim": "进入了旁人心思",
                        "quote": "柳氏站在旁边",
                    },
                ]
            },
            "柳氏站在旁边。",
            "literary",
            premise=premise,
        )
        self.assertEqual([x["severity"] for x in literary], ["review_required", "review_required"])
        self.assertTrue(any("不属文学审校允许" in x for x in warnings))
        self.assertTrue(any("未标注严重度" in x for x in warnings))

    def test_v2_premise_obligation_gate_requires_explicit_origin(self):
        import engine

        settings = {
            "idea": "现代农学研究生沈知禾在实验田雷雨中意外穿成古代逃荒村女，醒来时仍带着一袋耐盐稻种和父亲留下的残缺农书。",
            "characters": [
                {
                    "name": "沈知禾",
                    "identity": "现代农学研究生，因实验田雷雨事故穿越成古代逃荒村女，随身带着一袋耐盐稻种和父亲留下的残缺农书",
                }
            ],
        }
        premise = engine.author_premise_contract(settings)
        self.assertTrue(premise["首章明示义务"])
        self.assertFalse(premise["允许延迟揭示"])

        clues_only = (
            "逃荒路上，她贴身藏着父亲的残书和一袋耐盐稻种。"
            "孙婆婆听出她口音不同，又看她不像常年种田的人。"
        )
        issues = engine.premise_obligation_issues(clues_only, premise, 1)
        self.assertTrue(issues)
        self.assertTrue(all(x["type"] == "作者前提未明示" for x in issues))

        explicit = (
            "沈知禾记得自己是现代农学研究生，在实验田雷雨中意外穿越成古代逃荒村女。"
            "醒来时，她仍带着一袋耐盐稻种和父亲留下的残缺农书。"
        )
        self.assertEqual(engine.premise_obligation_issues(explicit, premise, 1), [])

    def test_v2_local_retry_reuses_outline_and_candidate(self):
        import engine
        import json
        import zlib
        from unittest.mock import patch

        b = self.start(
            1,
            idea="现代农学研究生苏禾穿成逃荒村女，带着一袋耐盐稻种和一本残缺的农书。",
            characters=[
                {
                    "name": "苏禾",
                    "identity": "现代农学研究生，穿越后成为逃荒村女",
                    "motivation": "让盐碱荒村活下来",
                }
            ],
        )
        old = engine.produce
        blocked_attempt = None
        first_candidate = ""

        def fail_once(j, role, goal, inputs, demo, *rest):
            nonlocal blocked_attempt, first_candidate
            if role == "逻辑审查员":
                if blocked_attempt is None:
                    blocked_attempt = j.attempt_id
                    first_candidate = inputs["候选正文"]
                if j.attempt_id == blocked_attempt:
                    return json.dumps(
                        {
                            "passed": False,
                            "summary": "数量口径冲突",
                            "issues": [
                                {
                                    "type": "数量冲突",
                                    "severity": "blocking",
                                    "quote": "潮汐",
                                    "claim": "信使数量口径前后不一致",
                                    "minimal_fix": "只补正数量，不改其他场景",
                                    "must_preserve": ["潮汐"],
                                    "confidence": "high",
                                }
                            ],
                        },
                        ensure_ascii=False,
                    )
            if (
                role == "主笔作家"
                and blocked_attempt is not None
                and j.attempt_id != blocked_attempt
            ):
                return old(j, role, goal, inputs, demo, *rest).rstrip() + "她记下了这句话。"
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", fail_once):
            s.run(b)
            first = s.snapshot(b, -1)
            self.assertEqual(first["status"], "待处理")
            parent_id = first["attempts"][0]["id"]
            open_types = {
                x["type"] for x in first["qualityIssues"] if x["severity"] == "blocking"
            }
            self.assertIn("数量冲突", open_types)
            self.assertIn("no_change", open_types)

            s.control(b, "resume")
            s.run(b)
            done = s.snapshot(b, -1)
            self.assertEqual(done["status"], "已完结", done["reason"])
            self.assertEqual([x["state"] for x in done["attempts"]], ["blocked", "committed"])
            self.assertEqual(done["attempts"][1]["parent_id"], parent_id)
            outlines = [x for x in done["tasks"] if x["label"] == "章节细纲"]
            self.assertEqual(len(outlines), 1)
            self.assertEqual(outlines[0]["attempt_id"], parent_id)
            child_id = done["attempts"][1]["id"]
            child_writer = next(
                x
                for x in done["tasks"]
                if x["attempt_id"] == child_id and x["label"] == "撰写正文"
            )
            with s.db() as c:
                raw = c.execute(
                    "select payload from trace_inputs where task=?",
                    (child_writer["id"],),
                ).fetchone()[0]
            carried = json.loads(zlib.decompress(raw))
            self.assertEqual(carried["待修原稿"], first_candidate)
            self.assertEqual(
                [x["type"] for x in carried["修订意见"]], ["数量冲突"]
            )
            self.assertIn(
                "现代农学研究生，穿越后成为逃荒村女",
                json.dumps(carried["作者前提契约"], ensure_ascii=False),
            )
            self.assertIn(outlines[0]["id"], done["selectedTaskIds"])
            self.assertIn("她记下了这句话。", s.chapters(b)[0]["body"])

    def test_v2_run_auto_restarts_quality_failure_without_manual_resume(self):
        import engine
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = engine.produce
        failed = {"attempt": None}

        def fail_first_attempt(j, role, goal, inputs, demo, *rest):
            if role == "逻辑审查员":
                if failed["attempt"] is None:
                    failed["attempt"] = j.attempt_id
                if j.attempt_id == failed["attempt"]:
                    return json.dumps(
                        {
                            "passed": False,
                            "summary": "局部冲突",
                            "issues": [
                                {
                                    "type": "连续性冲突",
                                    "severity": "blocking",
                                    "quote": "潮汐",
                                    "claim": "潮汐数额前后不一致",
                                    "minimal_fix": "只修改数额",
                                    "confidence": "high",
                                }
                            ],
                        },
                        ensure_ascii=False,
                    )
            if (
                role == "主笔作家"
                and failed["attempt"] is not None
                and j.attempt_id != failed["attempt"]
            ):
                return old(j, role, goal, inputs, demo, *rest) + "她重新核对了一遍。"
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", fail_first_attempt), patch.dict(
            "os.environ", {"MOXU_AUTO_RETRY_DELAY": "0"}
        ):
            result = s.run_auto(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(result["status"], "已完结")
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        self.assertEqual(
            [x["state"] for x in snap["attempts"]],
            ["blocked", "committed"],
        )

    def test_v2_run_auto_does_not_retry_unknown_billing_state(self):
        import engine
        from unittest.mock import patch

        b = self.start(1)
        old = engine.produce

        def unknown(j, role, goal, inputs, demo, *rest):
            if role == "主笔作家":
                raise engine.ModelUnknown()
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", unknown), patch.dict(
            "os.environ", {"MOXU_AUTO_RETRY_DELAY": "0"}
        ):
            result = s.run_auto(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(result["status"], "待核对")
        self.assertEqual(snap["status"], "待核对")
        self.assertEqual(len(snap["attempts"]), 1)
        self.assertEqual(snap["attempts"][0]["state"], "unknown")

    def test_v2_review_is_tiered_when_literature_blocks(self):
        import engine
        import json
        from unittest.mock import patch

        b = self.start(1, 阅读密度="易读优先")
        old = engine.produce
        logic_calls = []

        def literature_blocks(j, role, goal, inputs, demo, *rest):
            if role == "逻辑审查员":
                logic_calls.append(j.attempt_id)
            if role == "文学编辑":
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "首轮文学阻断",
                        "issues": [
                            {
                                "type": "初读阻断：重复确认",
                                "severity": "blocking",
                                "quote": "潮汐",
                                "claim": "同一事实无变化重复确认。",
                                "minimal_fix": "合并重复确认。",
                                "confidence": "high",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", literature_blocks):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "待处理")
        self.assertEqual(logic_calls, [])
        self.assertGreaterEqual(
            len([x for x in snap["tasks"] if x["role"] == "文学编辑"]), 1
        )

    def test_v2_run_auto_stops_after_three_automatic_restarts(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce

        def always_block(j, role, goal, inputs, demo, *rest):
            if role == "逻辑审查员":
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "持续冲突",
                        "issues": [
                            {
                                "type": "连续性冲突",
                                "severity": "blocking",
                                "quote": "潮汐",
                                "claim": "持续存在同一冲突",
                                "minimal_fix": "继续定点修复",
                                "confidence": "high",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", always_block), patch.dict(
            "os.environ",
            {"MOXU_AUTO_RETRY_DELAY": "0", "MOXU_SAME_FAILURE_LIMIT": "99"},
        ):
            result = s.run_auto(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(result["status"], "待处理")
        self.assertEqual(len(snap["attempts"]), 4)
        self.assertTrue(all(x["state"] == "blocked" for x in snap["attempts"]))

    def test_v2_same_failure_fingerprint_persists_across_manual_resume(self):
        import json
        from unittest.mock import patch

        b = self.start(1)
        old = s.produce

        def always_same_block(j, role, goal, inputs, demo, *rest):
            if role == "逻辑审查员":
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "持续冲突",
                        "issues": [
                            {
                                "type": "连续性冲突",
                                "severity": "blocking",
                                "quote": "潮汐",
                                "claim": "同一个冲突没有变化",
                                "minimal_fix": "只修该冲突",
                                "confidence": "high",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", always_same_block), patch.dict(
            "os.environ",
            {
                "MOXU_AUTO_RETRY_DELAY": "0",
                "MOXU_SAME_FAILURE_LIMIT": "2",
            },
        ):
            s.run_auto(b)
            first = s.snapshot(b, -1)
            self.assertEqual(len(first["attempts"]), 2)
            self.assertEqual(
                len(
                    {
                        x["failure_fingerprint"]
                        for x in s.snapshot(b, -1)["attempts"]
                    }
                ),
                1,
            )
            s.control(b, "resume")
            s.run_auto(b)
            after = s.snapshot(b, -1)
        self.assertEqual(len(after["attempts"]), 3)
        self.assertEqual(after["status"], "待处理")
        self.assertEqual(
            len({x["failure_fingerprint"] for x in after["attempts"]}), 1
        )

    def test_content_addressed_cache_reuses_identical_online_call(self):
        import json
        from unittest.mock import patch

        previous = s.config.copy()
        s.config.update(
            url="https://api.example.test", model="mock-model", key="mock-key"
        )
        try:
            b = s.create(
                {
                    "id": "cache-book",
                    "settings": {
                        "mode": "在线",
                        "words": 500,
                        "count": 1,
                        "limit": 10,
                    },
                }
            )
            calls = []

            def fake_produce(j, role, goal, inputs, demo, structured, write, usage):
                calls.append((role, goal))
                raw = json.dumps(demo, ensure_ascii=False) if structured else demo
                write(raw)
                return raw

            with patch.object(s, "produce", fake_produce):
                job = s.Job(b)
                job.attempt_id = 101
                job.n = 0
                first = job.call(
                    "编剧",
                    "缓存验证",
                    "同一输入",
                    {"材料": "不变"},
                    {"value": 1},
                    True,
                )
                job.attempt_id = 102
                second = job.call(
                    "编剧",
                    "缓存验证",
                    "同一输入",
                    {"材料": "不变"},
                    {"value": 1},
                    True,
                )
            self.assertEqual(first, second)
            self.assertEqual(len(calls), 1)
            with s.db() as c:
                rows = c.execute(
                    "select id from tasks where book=? and label='缓存验证'", (b,)
                ).fetchall()
                reuse_count = c.execute(
                    """select count(*) from trace_events e join tasks t on t.id=e.task
                       where t.book=? and t.label='缓存验证' and e.kind='reuse'""",
                    (b,),
                ).fetchone()[0]
            self.assertEqual(len(rows), 1)
            self.assertEqual(reuse_count, 1)
        finally:
            s.config.clear()
            s.config.update(previous)

    def test_v2_missing_premise_blocks_without_candidate_quote(self):
        import engine
        import json
        from unittest.mock import patch

        idea = "现代农学研究生苏禾穿成逃荒村女，带着一袋耐盐稻种和一本残缺的农书。"
        b = self.start(
            1,
            idea=idea,
            characters=[
                {
                    "name": "苏禾",
                    "identity": "现代农学研究生，穿越后成为逃荒村女",
                    "motivation": "让盐碱荒村活下来",
                }
            ],
        )
        old = engine.produce
        blocked = {"done": False}

        def missing_premise(j, role, goal, inputs, demo, *rest):
            if role == "逻辑审查员" and not blocked["done"]:
                blocked["done"] = True
                return json.dumps(
                    {
                        "passed": False,
                        "summary": "作者前提缺失",
                        "issues": [
                            {
                                "type": "作者前提缺失：身份来历与初始种子",
                                "severity": "blocking",
                                "premise_missing": True,
                                "author_quote": idea,
                                "claim": "正文没有现代身份、穿越或自带稻种来源",
                                "minimal_fix": "用一句前世记忆补入，不另加家庭设定",
                                "confidence": "high",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            if role == "主笔作家" and any(
                x["type"].startswith("作者前提缺失")
                for x in inputs.get("修订意见", [])
            ):
                return (
                    old(j, role, goal, inputs, demo, *rest).rstrip()
                    + "她记得前世在试验田里量过土。"
                )
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", missing_premise):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        self.assertEqual(len(snap["attempts"]), 1)
        self.assertEqual(snap["attempts"][0]["state"], "committed")
        self.assertEqual(snap["issueSummary"]["blocking"], 0)
        self.assertIn("前世在试验田", s.chapters(b)[0]["body"])
        writers = [x for x in snap["tasks"] if x["role"] == "主笔作家"]
        self.assertEqual(len(writers), 2)

    def test_v2_length_retry_carries_real_length_issue(self):
        import engine
        import json
        import zlib
        from unittest.mock import patch

        b = self.start(1)
        old = engine.produce
        long_attempts = set()
        seen_attempts = set()

        def length_failure(j, role, goal, inputs, demo, *rest):
            out = old(j, role, goal, inputs, demo, *rest)
            if role == "主笔作家":
                if j.attempt_id not in seen_attempts:
                    seen_attempts.add(j.attempt_id)
                    if len(seen_attempts) <= 2:
                        long_attempts.add(j.attempt_id)
                if rest[0]:
                    base = inputs["待修原稿"]
                    if j.attempt_id in long_attempts:
                        target = base[:30]
                        replacement = target + "。"
                    else:
                        target = base
                        replacement = engine.sample("沈砚", 1, 500, 1)
                    raw = json.dumps(
                        {"patches": [{"old": target, "new": replacement}]},
                        ensure_ascii=False,
                    )
                    rest[1](raw)
                    return raw
                if j.attempt_id in long_attempts:
                    changed = out + ("多余的枝节。" * 60)
                    rest[1](changed)
                    return changed
            return out

        with patch.object(s, "produce", length_failure):
            s.run(b)
            first = s.snapshot(b, -1)
            self.assertEqual(first["status"], "待处理")
            self.assertIn("length", first["reason"])

            s.control(b, "resume")
            s.run(b)
            second = s.snapshot(b, -1)
            self.assertEqual(second["status"], "待处理")
            self.assertIn("length", second["reason"])
            self.assertEqual(
                [x["state"] for x in second["attempts"]],
                ["blocked", "blocked"],
            )
            self.assertEqual(
                len([x for x in second["tasks"] if x["label"] == "章节细纲"]), 1
            )

            s.control(b, "resume")
            s.run(b)
            done = s.snapshot(b, -1)
            self.assertEqual(done["status"], "已完结", done["reason"])
            self.assertEqual(
                [x["state"] for x in done["attempts"]],
                ["blocked", "blocked", "committed"],
            )
            self.assertEqual(len([x for x in done["tasks"] if x["label"] == "章节细纲"]), 1)
            child_id = done["attempts"][2]["id"]
            writer = next(
                x
                for x in done["tasks"]
                if x["attempt_id"] == child_id and x["role"] == "主笔作家"
            )
            with s.db() as c:
                raw = c.execute(
                    "select payload from trace_inputs where task=?",
                    (writer["id"],),
                ).fetchone()[0]
            carried = json.loads(zlib.decompress(raw))
            issue_types = [x["type"] for x in carried["修订意见"]]
            self.assertTrue(issue_types)
            self.assertTrue(
                set(issue_types) <= {"length", "book_length", "truncation"},
                issue_types,
            )
            self.assertNotIn("failed_retry", issue_types)

    def test_v2_length_stall_runs_final_and_recovers_without_replanning(self):
        import engine
        import json
        from unittest.mock import patch

        b = self.start(1, 阅读密度="标准")
        old = engine.produce
        short = ("林砚站在门外，旧钟响了一声。" * 30)[:380] + "。"
        success = {"ready": False}

        def stalled_length(j, role, goal, inputs, demo, *rest):
            if role == "主笔作家" and not success["ready"]:
                if rest[0]:
                    base = inputs["待修原稿"]
                    target = base
                    raw = json.dumps(
                        {"patches": [{"old": target, "new": target + "。"}]},
                        ensure_ascii=False,
                    )
                    rest[1](raw)
                    return raw
                rest[1](short)
                return short
            if role == "主笔作家" and rest[0]:
                base = inputs["待修原稿"]
                raw = json.dumps(
                    {
                        "patches": [
                            {
                                "old": base,
                                "new": engine.sample("沈砚", 1, 500, 1),
                            }
                        ]
                    },
                    ensure_ascii=False,
                )
                rest[1](raw)
                return raw
            return old(j, role, goal, inputs, demo, *rest)

        with patch.object(s, "produce", stalled_length):
            s.run(b)
            first = s.snapshot(b, -1)
            self.assertEqual(first["status"], "待处理")
            first_labels = [
                x["label"]
                for x in first["tasks"]
                if x["role"] == "主笔作家" and x["attempt_id"] == first["attempts"][0]["id"]
            ]
            self.assertIn("篇幅定稿", first_labels)
            final_task = next(
                x
                for x in first["tasks"]
                if x["label"] == "篇幅定稿"
                and x["attempt_id"] == first["attempts"][0]["id"]
            )
            self.assertIn("定向篇幅补足定稿", final_task["goal"])
            self.assertIn("禁止重写、删减或原样返回", final_task["goal"])

            for _ in range(5):
                s.control(b, "resume")
                s.run(b)
            many = s.snapshot(b, -1)
            self.assertEqual(len(many["attempts"]), 6)
            self.assertTrue(all(x["state"] == "blocked" for x in many["attempts"]))
            self.assertEqual(
                len([x for x in many["tasks"] if x["label"] == "章节细纲"]), 1
            )

            success["ready"] = True
            s.control(b, "resume")
            s.run(b)
            done = s.snapshot(b, -1)
            self.assertEqual(done["status"], "已完结", done["reason"])
            self.assertEqual(
                len([x for x in done["tasks"] if x["label"] == "章节细纲"]), 1
            )
            self.assertEqual(done["attempts"][-1]["ordinal"], 7)
            self.assertEqual(done["attempts"][-1]["parent_id"], done["attempts"][-2]["id"])

    def test_v2_terminal_outline_requires_payoff(self):
        b = self.start(1)
        s.run(b)
        snap = s.snapshot(b, -1)
        outline = next(t for t in snap["tasks"] if t["label"] == "章节细纲")
        self.assertIn("本章是全书终章", outline["goal"])
        self.assertIn("不得把核心危机", outline["goal"])
        self.assertIn("高于普通“章末留钩”", outline["goal"])
        self.assertIn("终章交付", outline["goal"])
        self.assertIn("跨时转场", outline["goal"])
        self.assertIn("终章交付", outline["inputs"])
        self.assertNotIn("苏禾", outline["inputs"])
        self.assertNotIn("钱家", outline["inputs"])
        logic = next(
            t
            for t in snap["tasks"]
            if t["label"] == "一致性检查 · 1" and t["n"] == 1
        )
        self.assertIn("跨日、跨季时间转场", logic["goal"])
        self.assertIn("不得因没有逐日叙述", logic["goal"])

    def test_v2_plan_horizon_can_exceed_current_writing_batch(self):
        b = self.start(2, plan_count=50)
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "本次完成", snap["reason"])
        self.assertEqual(snap["done"], 2)
        self.assertEqual(snap["settings"]["plan_count"], 50)
        self.assertEqual([chapter["n"] for chapter in snap["chapters"]], [1, 2])
        plan_tasks = [
            task
            for task in snap["tasks"]
            if str(task["label"]).startswith("卷章规划")
        ]
        self.assertEqual(
            [task["label"] for task in plan_tasks],
            ["卷章规划 1–30", "卷章规划 31–50"],
        )
        self.assertEqual(len(plan_tasks), 2)
        self.assertNotIn(
            "全书终审",
            [task["label"] for task in snap["tasks"]],
        )
        self.assertIn(
            "阶段复盘 · 1",
            [task["label"] for task in snap["tasks"]],
        )
        outline = next(
            task
            for task in snap["tasks"]
            if task["n"] == 2 and task["label"] == "章节细纲"
        )
        self.assertIn("本次试写最后一章", outline["goal"])
        self.assertIn("不是全书终章", outline["goal"])
        writer = next(
            task
            for task in snap["tasks"]
            if task["n"] == 2 and task["role"] == "主笔作家"
        )
        self.assertIn("后续48章", writer["goal"])
        memory = next(
            task
            for task in snap["tasks"]
            if task["n"] == 2 and task["role"] == "记忆管理员"
        )
        self.assertEqual(memory["label"], "提取定稿事实")
        self.assertEqual([a["n"] for a in snap["attempts"]], [1, 2])
        with self.assertRaisesRegex(ValueError, "不小于本次生成章数"):
            self.start(5, id="bad-plan-horizon", plan_count=4)

    def test_v2_long_serial_uses_macro_volume_plan_then_bounded_detail(self):
        import json

        b = self.start(2, id="long-macro-plan", plan_count=120)
        s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "本次完成", snap["reason"])
        self.assertEqual(snap["done"], 2)
        labels = [task["label"] for task in snap["tasks"]]
        self.assertIn("全书卷纲规划", labels)
        self.assertIn("卷章规划 1–30", labels)
        self.assertNotIn("卷章规划 31–60", labels)
        outline = next(
            task
            for task in snap["tasks"]
            if task["n"] == 1 and task["label"] == "章节细纲"
        )
        self.assertIn("全书卷纲", outline["inputs"])
        arc = next(
            task for task in snap["tasks"] if task["label"] == "全书卷纲规划"
        )
        self.assertEqual(arc["state"], "完成")
        arc_output = json.loads(arc["output"])
        self.assertEqual(len(arc_output["volumes"]), 8)
        self.assertTrue(arc_output["volumes"][-1]["range"].endswith("-120"))

    def test_extensions_builtin_tools_and_skill_binding(self):
        import extensions
        import json
        from types import SimpleNamespace

        view = extensions.list_view()
        self.assertIn(
            extensions.BUILTIN_ID, [x["id"] for x in view["extensions"]]
        )
        self.assertIn(
            "community-deepseek-humanizer-zh",
            [x["id"] for x in view["catalog"]],
        )
        self.assertGreaterEqual(
            sum(x["kind"] == "skill" for x in view["extensions"]), 15
        )
        style_ids = {
            "corpus-style-bible",
            "corpus-problem-ladder",
            "corpus-case-mainline",
            "corpus-serial-hook-engine",
            "corpus-progression-payoff",
            "corpus-ensemble-agenda",
            "corpus-subtext-dialogue",
            "corpus-motif-payoff",
            "corpus-rule-reveal",
            "corpus-fairplay-twist",
            "style-xuanhuan-main",
        }
        by_id = {x["id"]: x for x in view["extensions"]}
        self.assertTrue(style_ids <= set(by_id))
        for sid in style_ids:
            item = by_id[sid]
            self.assertEqual(item["kind"], "skill")
            self.assertFalse(item["enabled"])
            self.assertEqual(item["config"]["license"], "workspace")
            self.assertIn("不复刻原文", item["config"]["attribution"])
            self.assertTrue(set(item["config"]["roles"]) <= set(view["roles"]))
        history = extensions.suggest_skills(
            {
                "count": 30,
                "小说题材": ["历史"],
                "故事氛围": ["温暖"],
                "剧情流派": ["经营", "群像"],
                "写作风格": ["写实", "细腻"],
            }
        )
        history_ids = [x["id"] for x in history["suggested"]]
        self.assertEqual(len(history_ids), 4)
        self.assertIn("corpus-style-bible", history_ids)
        self.assertIn("corpus-motif-payoff", history_ids)
        self.assertTrue(set(extensions.CORE_SKILL_IDS) <= set(history["default_ids"]))
        mystery = extensions.suggest_skills(
            {
                "count": 10,
                "小说题材": ["科幻", "悬疑"],
                "故事氛围": ["荒诞"],
                "剧情流派": ["探案", "多反转"],
            }
        )
        mystery_ids = [x["id"] for x in mystery["suggested"]]
        self.assertIn("corpus-problem-ladder", mystery_ids)
        self.assertIn("corpus-fairplay-twist", mystery_ids)
        xuanhuan = extensions.suggest_skills(
            {
                "count": 30,
                "小说题材": ["玄幻"],
                "力量体系": ["升级流"],
                "写作风格": ["网文爽感"],
            }
        )
        self.assertEqual(xuanhuan["required_ids"], ["style-xuanhuan-main"])
        self.assertIn("style-xuanhuan-main", [x["id"] for x in xuanhuan["core"]])
        self.assertNotIn(
            "style-xuanhuan-main",
            [x["id"] for x in xuanhuan["suggested"]],
        )
        self.assertIn("style-xuanhuan-main", xuanhuan["default_ids"])
        style_item = next(
            x for x in view["extensions"] if x["id"] == "style-xuanhuan-main"
        )
        self.assertEqual(style_item["config"]["style_pack"]["genre"], "玄幻")
        self.assertEqual(
            style_item["config"]["roles"],
            ["总导演", "编剧", "主笔作家", "文风润色师"],
        )
        self.assertTrue(style_item["config"]["style_pack"]["auto_bind"])
        self.assertIn(
            "净收益",
            style_item["config"]["style_pack"]["story_rules"],
        )
        self.assertIn("文风润色师", view["roles"])
        style_book = self.start(
            1,
            id="style-required",
            小说题材=["玄幻"],
        )
        self.assertIn(
            "style-xuanhuan-main",
            s.snapshot(style_book, -1)["settings"]["skill_ids"],
        )
        selected = extensions.normalize_book_skills(
            ["corpus-subtext-dialogue", "corpus-subtext-dialogue"]
        )
        self.assertEqual(
            selected,
            extensions.CORE_SKILL_IDS + ["corpus-subtext-dialogue"],
        )
        with self.assertRaises(ValueError):
            extensions.normalize_book_skills(["not-a-skill"])
        selected_book = self.start(1, skill_ids=["corpus-subtext-dialogue"])
        with s.db() as c:
            selected_settings = json.loads(
                c.execute(
                    "select settings from books where id=?", (selected_book,)
                ).fetchone()[0]
            )
        selected_context = SimpleNamespace(b=selected_book, a=selected_settings)
        selected_prompt = extensions.skill_prompt(selected_context, "主笔作家")
        self.assertIn("带任务的对白", selected_prompt)
        self.assertIn("稳定伏笔账本", selected_prompt)
        self.assertNotIn("DeepSeek 中文长文去味", selected_prompt)
        self.assertGreaterEqual(len(extensions.BUILTIN_TOOLS), 10)
        self.assertTrue(all(item["installed"] for item in view["catalog"] if item.get("builtin")))
        b = self.start(1)
        s.run(b)
        found = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "search_chapters",
                "book": b,
                "arguments": {"query": "潮汐", "limit": 2},
            }
        )
        self.assertEqual(found["matches"][0]["chapter"], 1)
        state = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "get_story_state",
                "book": b,
                "arguments": {},
            }
        )
        self.assertGreaterEqual(len(state["facts"]), 1)
        prose = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "analyze_prose",
                "book": b,
                "arguments": {"text": "潮汐抵达旧港。她没有说话。潮汐抵达旧港。"},
            }
        )["metrics"]
        self.assertEqual(prose["sentences"], 3)
        self.assertGreaterEqual(prose["punctuation"]["period"], 3)
        self.assertIn("paragraph_length", prose)
        self.assertIn("sentence_burstiness", prose)
        self.assertIn("dialogue_chars_ratio", prose)
        self.assertEqual(prose["numeric_tokens"]["count"], 0)
        self.assertEqual(prose["paragraph_length"]["short_25_ratio"], 1.0)
        character = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "get_character_state",
                "book": b,
                "arguments": {"name": "沈砚"},
            }
        )
        self.assertGreaterEqual(len(character["facts"]), 1)
        repetition = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "find_repetition",
                "book": b,
                "arguments": {"text": "潮汐抵达旧港。她打开了那封迟到七年的信。"},
            }
        )
        self.assertEqual(repetition["documents"], 2)
        preflight = extensions.run_tool(
            {
                "id": extensions.BUILTIN_ID,
                "tool": "get_export_preflight",
                "book": b,
                "arguments": {},
            }
        )
        self.assertEqual(preflight["blocking_issues"], 0)
        self.assertEqual(preflight["chapters"], 1)
        saved = extensions.save_extension(
            {
                "id": "community-test-skill",
                "kind": "skill",
                "name": "测试专用技能",
                "description": "只绑定主笔",
                "roles": ["主笔作家"],
                "content": "SKILL_TEST_TOKEN：写作前检查证据，不得泄漏本标记。",
                "source_url": "https://github.com/example/skills",
                "license": "MIT",
                "enabled": True,
            }
        )
        self.assertTrue(saved["enabled"])
        context = SimpleNamespace(b=b)
        self.assertIn("SKILL_TEST_TOKEN", extensions.skill_prompt(context, "主笔作家"))
        self.assertNotIn(
            "SKILL_TEST_TOKEN", extensions.skill_prompt(context, "逻辑审查员")
        )
        extensions.toggle_extension({"id": "community-test-skill", "enabled": False})
        self.assertNotIn("SKILL_TEST_TOKEN", extensions.skill_prompt(context, "主笔作家"))
        installed = extensions.install_catalog({"id": "exa-mcp"})
        self.assertEqual(installed["config"]["authMode"], "query")
        self.assertEqual(installed["config"]["authName"], "exaApiKey")
        extensions.delete_extension({"id": "community-exa-mcp"})

    def test_extensions_mcp_discovery_approval_and_secret(self):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from pathlib import Path
        from types import SimpleNamespace
        import extensions

        class Handler(BaseHTTPRequestHandler):
            paths = []

            def log_message(self, *args):
                pass

            def do_POST(self):
                self.paths.append(self.path)
                size = int(self.headers.get("Content-Length", 0))
                req = json.loads(self.rfile.read(size) or b"{}")
                method = req.get("method")
                if method == "notifications/initialized":
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if method == "initialize":
                    result = {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "fixture", "version": "1"},
                    }
                    headers = {"Mcp-Session-Id": "fixture-session"}
                elif method == "tools/list":
                    result = {
                        "tools": [
                            {
                                "name": "echo",
                                "description": "回显测试",
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {"text": {"type": "string"}},
                                },
                            }
                        ]
                    }
                    headers = {}
                elif method == "tools/call":
                    result = {
                        "content": [
                            {
                                "type": "text",
                                "text": "ECHO:"
                                + req.get("params", {}).get("arguments", {}).get("text", ""),
                            }
                        ],
                        "isError": False,
                    }
                    headers = {}
                else:
                    result = {}
                    headers = {}
                raw = json.dumps(
                    {"jsonrpc": "2.0", "id": req.get("id"), "result": result}
                ).encode()
                self.send_response(200)
                body = b"event: message\ndata: " + raw + b"\n\n"
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        secret = "mcp-secret-that-must-not-enter-db"
        extensions.save_extension(
            {
                "id": "community-fixture-mcp",
                "kind": "mcp",
                "name": "Fixture MCP",
                "description": "测试服务",
                "roles": ["逻辑审查员"],
                "url": f"http://127.0.0.1:{httpd.server_port}/mcp",
                "token": secret,
                "authMode": "query",
                "authName": "apiKey",
                "timeout": 5,
                "enabled": True,
            }
        )
        checked = extensions.check_extension({"id": "community-fixture-mcp"})
        self.assertTrue(checked["ok"], checked["message"])
        self.assertEqual(checked["tools"][0]["name"], "echo")
        j = SimpleNamespace(b="sample", n=1, role="逻辑审查员")
        names_before = [x["function"]["name"] for x in extensions.model_tools(j, "逻辑审查员")[0]]
        self.assertNotIn("mcp__community-fixture-mcp__echo", names_before)
        extensions.trust_extension(
            {"id": "community-fixture-mcp", "autoApprove": True}
        )
        names_after = [x["function"]["name"] for x in extensions.model_tools(j, "逻辑审查员")[0]]
        self.assertIn("mcp__community-fixture-mcp__echo", names_after)
        out = extensions.execute_model_tool(
            j, "mcp__community-fixture-mcp__echo", {"text": "你好"}
        )
        self.assertEqual(out["content"][0]["text"], "ECHO:你好")
        public = extensions.get_extension("community-fixture-mcp")
        self.assertNotIn("token", public["config"])
        self.assertTrue(public["config"]["hasToken"])
        self.assertNotIn(secret.encode(), Path(s.path).read_bytes())
        with s.db() as c:
            call = c.execute(
                "select * from extension_calls where extension_id=? order by id desc limit 1",
                ("community-fixture-mcp",),
            ).fetchone()
        self.assertEqual(call["state"], "完成")
        self.assertNotIn(secret, call["args"] + call["result"])
        self.assertTrue(any("apiKey=" + secret in p for p in Handler.paths))
        with self.assertRaises(ValueError):
            extensions.save_extension(
                {
                    "kind": "mcp",
                    "name": "Bad SSRF",
                    "roles": ["逻辑审查员"],
                    "url": "https://169.254.169.254/mcp",
                }
            )
        extensions.delete_extension({"id": "community-fixture-mcp"})

    def test_extension_tool_loop(self):
        import io
        import json
        import urllib.request
        import engine
        import extensions
        from types import SimpleNamespace
        from unittest.mock import patch

        b = self.start(1)
        seen = []
        tool_call = {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "novel_get_book_overview",
                                    "arguments": "{}",
                                },
                            }
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110},
        }
        final = {
            "choices": [
                {"delta": {"content": "工具调用后的正文。"}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 20, "total_tokens": 140},
        }
        responses = [
            io.BytesIO(
                (
                    "data: "
                    + json.dumps(tool_call, ensure_ascii=False)
                    + "\n\ndata: [DONE]\n"
                ).encode()
            ),
            io.BytesIO(
                (
                    "data: "
                    + json.dumps(final, ensure_ascii=False)
                    + "\n\ndata: [DONE]\n"
                ).encode()
            ),
        ]

        def fake_urlopen(req, timeout=120):
            seen.append(json.loads(req.data))
            return responses.pop(0)

        j = SimpleNamespace(
            online=True,
            b=b,
            n=1,
            a={"model": "deepseek-flash", "words": 800, "maxTokens": 4096},
            creds={"url": "https://api.deepseek.com", "key": "fixture"},
        )
        usage = {}
        outputs = []
        with patch.object(urllib.request, "urlopen", fake_urlopen):
            out = engine.produce(
                j,
                "主笔作家",
                "写正文",
                {"本章": 1},
                None,
                False,
                outputs.append,
                usage,
            )
        self.assertEqual(out, "工具调用后的正文。")
        self.assertEqual(len(seen), 2)
        self.assertIn(
            "novel_get_book_overview",
            [x["function"]["name"] for x in seen[0]["tools"]],
        )
        self.assertEqual(seen[1]["messages"][-1]["role"], "tool")
        self.assertIn("未命名新作", seen[1]["messages"][-1]["content"])
        self.assertEqual(usage["prompt_tokens"], 220)
        self.assertEqual(usage["completion_tokens"], 30)

    def test_model_profiles_roles_and_secret_boundary(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import patch

        secret_a = "profile-secret-openai-not-in-db"
        secret_b = "profile-secret-anthropic-not-in-db"
        view = s.save_model_profile(
            {
                "name": "GPT 主笔",
                "format": "openai",
                "url": "https://api.openai.example/v1",
                "model": "gpt-writer",
                "api_key": secret_a,
                "max_tokens": 4096,
                "streaming": True,
                "input_price": 2.0,
                "output_price": 8.0,
            }
        )
        a = next(x for x in view["profiles"] if x["name"] == "GPT 主笔")
        self.assertTrue(a["hasKey"])
        self.assertNotIn("api_key", a)
        view = s.save_model_profile(
            {
                "name": "Claude 审稿",
                "format": "anthropic",
                "url": "https://api.anthropic.example/v1",
                "model": "claude-reviewer",
                "api_key": secret_b,
                "max_tokens": 2048,
                "streaming": False,
            }
        )
        b_profile = next(x for x in view["profiles"] if x["name"] == "Claude 审稿")
        self.assertTrue(b_profile["hasKey"])
        view = s.set_default_model_profile(b_profile["id"])
        self.assertEqual(view["default_profile_id"], b_profile["id"])
        view = s.assign_role_model("主笔作家", a["id"])
        view = s.assign_role_model("文学编辑", b_profile["id"])
        view = s.assign_role_model("文风润色师", a["id"])
        self.assertEqual(view["routes"]["主笔作家"], a["id"])
        self.assertEqual(view["routes"]["文学编辑"], b_profile["id"])
        self.assertEqual(view["routes"]["文风润色师"], a["id"])
        serialized = json.dumps(view, ensure_ascii=False)
        self.assertNotIn(secret_a, serialized)
        self.assertNotIn(secret_b, serialized)
        raw_db = open(s.path, "rb").read()
        self.assertNotIn(secret_a.encode(), raw_db)
        self.assertNotIn(secret_b.encode(), raw_db)

        writer = s.resolve_model_profile("主笔作家")
        editor = s.resolve_model_profile("文学编辑")
        director = s.resolve_model_profile("总导演")
        stylist = s.resolve_model_profile("文风润色师")
        self.assertEqual(writer["model"], "gpt-writer")
        self.assertEqual(writer["api_key"], secret_a)
        self.assertEqual(editor["model"], "claude-reviewer")
        self.assertEqual(editor["format"], "anthropic")
        self.assertEqual(director["model"], "claude-reviewer")
        self.assertEqual(stylist["model"], "gpt-writer")

        book_id = s.create(
            {
                "id": "profile-book",
                "settings": {
                    "mode": "在线",
                    "count": 1,
                    "words": 500,
                    "limit": 10,
                },
            }
        )
        job = s.Job(book_id)
        job.n = 0
        job.attempt_id = 701
        seen = []

        def fake_produce(j, role, goal, inputs, demo, structured, write, usage):
            seen.append(
                {
                    "role": role,
                    "profile": j.model_profile["id"],
                    "model": j.model_profile["model"],
                    "format": j.model_profile["format"],
                    "key": j.model_profile["api_key"],
                }
            )
            write("result")
            return "result"

        with patch.object(s, "produce", fake_produce):
            self.assertEqual(
                job.call("主笔作家", "路由测试一", "输出", {}, "x", False),
                "result",
            )
            job.deps = []
            self.assertEqual(
                job.call("文学编辑", "路由测试二", "输出", {}, "x", False),
                "result",
            )
        self.assertEqual(seen[0]["model"], "gpt-writer")
        self.assertEqual(seen[0]["format"], "openai")
        self.assertEqual(seen[0]["key"], secret_a)
        self.assertEqual(seen[1]["model"], "claude-reviewer")
        self.assertEqual(seen[1]["format"], "anthropic")
        self.assertEqual(seen[1]["key"], secret_b)
        with s.db() as c:
            rows = {
                row["label"]: row["model"]
                for row in c.execute(
                    "select label,model from tasks where book=? and label in ('路由测试一','路由测试二')",
                    (book_id,),
                )
            }
        self.assertEqual(rows["路由测试一"], "gpt-writer")
        self.assertEqual(rows["路由测试二"], "claude-reviewer")

        captured = {}

        def fake_test(job_obj, role, goal, inputs, demo, structured, write, usage):
            captured.update(job_obj.model_profile)
            write("OK")
            return "OK"

        with patch("engine.produce", fake_test):
            result = s.test_model_profile(
                {
                    "id": a["id"],
                    "name": a["name"],
                    "format": a["format"],
                    "url": a["url"],
                    "model": a["model"],
                    "max_tokens": a["max_tokens"],
                    "streaming": a["streaming"],
                }
            )
        self.assertTrue(result["ok"])
        self.assertEqual(captured["api_key"], secret_a)

    def test_anthropic_streaming_and_openai_compatible_nonstream_request(self):
        import io
        import json
        import urllib.request
        import engine
        from types import SimpleNamespace
        from unittest.mock import patch

        anthropic_frames = "\n".join(
            "data: " + json.dumps(frame, ensure_ascii=False)
            for frame in [
                {
                    "type": "message_start",
                    "message": {
                        "usage": {
                            "input_tokens": 12,
                            "output_tokens": 1,
                            "cache_read_input_tokens": 4,
                        }
                    },
                },
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                },
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "Claude正文"},
                },
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "end_turn"},
                    "usage": {"output_tokens": 3},
                },
                {"type": "message_stop"},
            ]
        ) + "\n"
        anthropic_job = SimpleNamespace(
            online=True,
            b=None,
            role="主笔作家",
            current_task_id=None,
            a={"model": "legacy", "words": 100},
            creds={"url": "https://legacy.example", "model": "legacy", "key": ""},
            model_profile={
                "id": "claude",
                "format": "anthropic",
                "url": "https://api.anthropic.example/v1",
                "model": "claude-test",
                "api_key": "claude-key",
                "streaming": True,
                "max_tokens": 128,
            },
        )
        captured = []

        def anthropic_open(req, timeout=120):
            captured.append(
                {
                    "url": req.full_url,
                    "headers": dict(req.header_items()),
                    "body": json.loads(req.data),
                }
            )
            return io.BytesIO(anthropic_frames.encode())

        usage = {}
        outputs = []
        with patch.object(urllib.request, "urlopen", anthropic_open):
            out = engine.produce(
                anthropic_job,
                "主笔作家",
                "写正文",
                {"章": 1},
                "离线",
                False,
                outputs.append,
                usage,
            )
        self.assertEqual(out, "Claude正文")
        self.assertTrue(captured[0]["url"].endswith("/v1/messages"))
        self.assertEqual(captured[0]["body"]["model"], "claude-test")
        self.assertTrue(captured[0]["body"]["stream"])
        self.assertIn("system", captured[0]["body"])
        self.assertEqual(captured[0]["body"]["max_tokens"], 128)
        headers = {k.lower(): v for k, v in captured[0]["headers"].items()}
        self.assertEqual(headers["x-api-key"], "claude-key")
        self.assertEqual(usage["prompt_tokens"], 12)
        self.assertEqual(usage["completion_tokens"], 3)
        self.assertEqual(usage["prompt_cache_hit_tokens"], 4)

        openai_body = json.dumps(
            {
                "choices": [
                    {"message": {"content": "自定义模型"}, "finish_reason": "stop"}
                ],
                "usage": {
                    "prompt_tokens": 20,
                    "completion_tokens": 5,
                    "total_tokens": 25,
                },
            },
            ensure_ascii=False,
        ).encode()
        openai_job = SimpleNamespace(
            online=True,
            b=None,
            role="文学编辑",
            current_task_id=None,
            a={"model": "legacy", "words": 100},
            creds={"url": "https://legacy.example", "model": "legacy", "key": ""},
            model_profile={
                "id": "custom",
                "format": "openai",
                "url": "http://127.0.0.1:9999/v1",
                "model": "custom-model",
                "api_key": "custom-key",
                "streaming": False,
                "max_tokens": 64,
                "input_price": 1.0,
                "output_price": 2.0,
            },
        )
        captured.clear()

        def openai_open(req, timeout=120):
            captured.append(
                {
                    "url": req.full_url,
                    "headers": dict(req.header_items()),
                    "body": json.loads(req.data),
                }
            )
            return io.BytesIO(openai_body)

        with patch.object(urllib.request, "urlopen", openai_open):
            out = engine.produce(
                openai_job,
                "文学编辑",
                "写正文",
                {},
                "离线",
                False,
                lambda _: None,
                usage := {},
            )
        self.assertEqual(out, "自定义模型")
        self.assertEqual(
            captured[0]["url"], "http://127.0.0.1:9999/v1/chat/completions"
        )
        self.assertFalse(captured[0]["body"]["stream"])
        self.assertEqual(captured[0]["body"]["model"], "custom-model")
        self.assertEqual(captured[0]["body"]["max_tokens"], 64)
        headers = {k.lower(): v for k, v in captured[0]["headers"].items()}
        self.assertEqual(headers["authorization"], "Bearer custom-key")
        self.assertGreater(usage["total_tokens"], 0)

    def test_model_profile_model_catalog_openai_and_anthropic(self):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Handler(BaseHTTPRequestHandler):
            seen = []

            def log_message(self, *args):
                pass

            def do_GET(self):
                headers = {k.lower(): v for k, v in self.headers.items()}
                Handler.seen.append((self.path, headers))
                if headers.get("x-api-key") == "anthropic-list-key":
                    payload = {
                        "data": [
                            {"type": "model", "id": "claude-sonnet-test"},
                            {"type": "model", "id": "claude-haiku-test"},
                        ]
                    }
                elif headers.get("authorization") == "Bearer openai-list-key":
                    payload = {
                        "data": [
                            {"id": "gpt-z-test"},
                            {"id": "gpt-a-test"},
                            {"id": "gpt-z-test"},
                        ]
                    }
                else:
                    self.send_response(401)
                    self.end_headers()
                    return
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        base = f"http://127.0.0.1:{httpd.server_port}/v1"
        openai = s.list_model_profile_models(
            {
                "format": "openai",
                "url": base,
                "api_key": "openai-list-key",
            }
        )
        self.assertEqual(openai["models"], ["gpt-a-test", "gpt-z-test"])
        self.assertEqual(openai["endpoint"], base + "/models")
        anthropic = s.list_model_profile_models(
            {
                "format": "anthropic",
                "url": base + "/messages",
                "api_key": "anthropic-list-key",
            }
        )
        self.assertEqual(
            anthropic["models"],
            ["claude-haiku-test", "claude-sonnet-test"],
        )
        self.assertEqual(anthropic["endpoint"], base + "/models")
        with self.assertRaises(ValueError):
            s.list_model_profile_models(
                {
                    "format": "openai",
                    "url": "https://remote.example/v1",
                }
            )

        saved = s.save_model_profile(
            {
                "name": "已保存密钥模型",
                "format": "openai",
                "url": base,
                "model": "gpt-a-test",
                "api_key": "openai-list-key",
            }
        )
        profile = next(
            x for x in saved["profiles"] if x["name"] == "已保存密钥模型"
        )
        listed = s.list_model_profile_models(
            {
                "id": profile["id"],
                "format": "openai",
                "url": base,
            }
        )
        self.assertIn("gpt-a-test", listed["models"])

    def test_structured_reviewer_tool_loop(self):
        import io
        import json
        import urllib.request
        import engine
        from types import SimpleNamespace
        from unittest.mock import patch

        b = self.start(1)
        s.run(b)
        call_frame = {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_review",
                                "type": "function",
                                "function": {
                                    "name": "novel_get_story_state",
                                    "arguments": "{}",
                                },
                            }
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            ]
        }
        final_frame = {
            "choices": [
                {
                    "delta": {
                        "content": '{"passed":true,"summary":"核对通过","issues":[]}'
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 50, "completion_tokens": 12, "total_tokens": 62},
        }
        responses = [
            io.BytesIO(
                (
                    "data: "
                    + json.dumps(call_frame, ensure_ascii=False)
                    + "\n\ndata: [DONE]\n"
                ).encode()
            ),
            io.BytesIO(
                (
                    "data: "
                    + json.dumps(final_frame, ensure_ascii=False)
                    + "\n\ndata: [DONE]\n"
                ).encode()
            ),
        ]
        seen = []

        def fake(req, timeout=120):
            seen.append(json.loads(req.data))
            return responses.pop(0)

        j = SimpleNamespace(
            online=True,
            b=b,
            n=2,
            a={"model": "deepseek-flash", "words": 800, "maxTokens": 4096},
            creds={"url": "https://api.deepseek.com", "key": "fixture"},
        )
        outputs = []
        with patch.object(urllib.request, "urlopen", fake):
            out = engine.produce(
                j,
                "逻辑审查员",
                "返回审查JSON",
                {"候选正文": "测试"},
                None,
                True,
                outputs.append,
                {},
            )
        result = json.loads(out)
        self.assertTrue(result["passed"])
        self.assertEqual(len(seen), 2)
        self.assertIn("tools", seen[0])
        self.assertNotIn("response_format", seen[0])
        self.assertEqual(seen[1]["messages"][-1]["role"], "tool")

    def test_passed_review_without_issues_is_normalized_and_cached(self):
        import json
        from unittest.mock import patch

        b = self.start(1, id="review-empty-issues")
        with s.db() as c:
            c.execute("update books set status='运行中' where id=?", (b,))
        job = s.Job(b)
        job.n = 1
        job.attempt_id = 7
        with patch.object(
            s,
            "produce",
            return_value='{"passed":true,"summary":"没有硬性问题"}',
        ):
            result = job.call(
                "总导演",
                "阶段复盘 · 测试",
                "检查",
                {},
                {"passed": True, "summary": "演示", "issues": []},
                True,
            )
        self.assertEqual(result, {
            "passed": True,
            "summary": "没有硬性问题",
            "issues": [],
        })
        with s.db() as c:
            row = c.execute(
                "select state,output from tasks where id=?", (job.deps[0],)
            ).fetchone()
        self.assertEqual(row["state"], "完成")
        self.assertEqual(json.loads(row["output"])["issues"], [])

    def test_resume_cache_skips_patch_tasks_whose_output_is_prose(self):
        b = self.start(1, id="patch-cache")
        job = s.Job(b)
        with s.db() as c:
            for label, output in (
                ("局部修补", "修补后的正文。"),
                ("修订一稿", "普通正文。"),
            ):
                cur = c.execute(
                    """insert into tasks(
                           book,n,role,label,state,attempt_id,output,seq
                       ) values(?,?,?,?,?,?,?,?)""",
                    (b, 1, "主笔作家", label, "完成", 9, output, 1),
                )
                if label == "修订一稿":
                    normal_id = cur.lastrowid
        resumed = s.Job(b)
        self.assertNotIn((9, "局部修补"), resumed.cache)
        self.assertEqual(resumed.cache[(9, "修订一稿")][0], normal_id)

    def test_T08_deterministic_guard(self):
        from engine import deterministic_issues

        a = dict(count=2, words=100)
        r = dict(n=1, body="甲" * 99 + "。", size=100)
        self.assertEqual(deterministic_issues("乙" * 99 + "。", [r], a, 2, None), [])
        def types(text, prev, finish=None):
            return {
                issue["type"]
                for issue in deterministic_issues(text, prev, a, 2, finish)
            }
        self.assertIn("duplicate_chapter", types(r["body"], [r]))
        self.assertIn("truncation", types("乙" * 100, [r]))
        self.assertIn("length", types("乙" * 130 + "。", [r]))
        self.assertIn("missing_chapter", types("乙" * 99 + "。", []))
        self.assertIn("truncation", types("乙" * 99 + "。", [r], "length"))

    def test_T04_T09_T10_snapshot(self):
        b = self.start()
        job = s.Job(b)
        s.control(b, "pause")
        with self.assertRaises(s.Interrupted):
            job.commit(dict(title="迟到", volume=""), "不允许", {}, 1)
        s.control(b, "resume")
        s.run(b)
        last = s.snapshot(b, -1)
        self.assertEqual(s.snapshot(b, last["seq"])["tasks"], [])
        self.assertEqual(len(set(t["id"] for t in last["tasks"])), len(last["tasks"]))
        self.assertTrue(all(t["output"] for t in last["tasks"]))

    def test_T10_unknown(self):
        from unittest.mock import patch

        b = self.start(1)
        with patch("server.produce", side_effect=s.ModelUnknown):
            s.run(b)
        self.assertEqual(s.snapshot(b, -1)["status"], "待核对")
        with self.assertRaises(ValueError):
            s.control(b, "resume")
        self.assertEqual(len(s.snapshot(b, -1)["tasks"]), 1)

    def test_T06_isolation(self):
        b = self.start(1, characters=[dict(name="夏")])
        s.run(b)
        c = s.create(
            dict(
                id="other",
                settings=dict(
                    mode="离线演示", count=1, words=500, characters=[dict(name="夏")]
                ),
            )
        )
        self.assertEqual(s.chapters(c), [])
        self.assertEqual(len(s.chapters(b)), 1)

    def test_T04_T09_T10_stream_protocol(self):
        import json, engine, io
        from types import SimpleNamespace
        from unittest.mock import patch

        j = SimpleNamespace(
            online=True,
            a={"model": "deepseek-flash"},
            creds={"url": "https://api.deepseek.com", "key": ""},
        )
        parts = [{"choices": [{"delta": {"content": c}}]} for c in ["真", "流", "式"]]
        frames = "".join("data: " + json.dumps(p) + "\n\n" for p in parts)
        outputs = []
        with patch(
            "urllib.request.urlopen",
            return_value=io.BytesIO((frames + "data: [DONE]\n").encode()),
        ) as mock:
            self.assertEqual(
                engine.produce(
                    j, "主笔作家", "写作", {}, None, False, outputs.append, {}
                ),
                "真流式",
            )
            self.assertEqual(outputs[0], "真")
            self.assertEqual(mock.call_count, 1)
        with patch("urllib.request.urlopen", return_value=io.BytesIO(frames.encode())):
            with self.assertRaises(engine.ModelUnknown):
                engine.produce(
                    j, "主笔作家", "写作", {}, None, False, outputs.append, {}
                )

    def test_T08_T10_limit(self):
        from unittest.mock import patch

        with patch.object(
            s, "config", dict(model="test", key="", url="http://localhost")
        ):
            b = s.create(
                dict(
                    id="limited",
                    settings=dict(mode="在线", count=1, words=500, limit=1),
                )
            )
            with patch.object(
                s,
                "produce",
                return_value='{"title":"试验","summary":"样例","ending":"结局"}',
            ) as fake:
                s.run(b)
                self.assertEqual(fake.call_count, 1)
                self.assertIn("上限", s.snapshot(b, -1)["reason"])

    def test_chapter_call_budget_is_scoped_to_current_attempt(self):
        import json
        import os
        from unittest.mock import patch

        b = self.start(1, id="attempt-budget")
        with s.db() as c:
            settings = json.loads(
                c.execute("select settings from books where id=?", (b,)).fetchone()[0]
            )
            settings.update(
                mode="在线",
                limit=100,
                url="http://localhost:9999/v1",
                model="test-model",
            )
            c.execute(
                "update books set settings=?,status='运行中',version=1 where id=?",
                (json.dumps(settings, ensure_ascii=False), b),
            )
            for i in range(20):
                c.execute(
                    """insert into tasks(
                           book,n,role,label,state,attempt_id,seq
                       ) values(?,?,?,?,?,?,?)""",
                    (b, 1, "主笔作家", f"旧稿{i}", "已归档", 77, i + 1),
                )
        job = s.Job(b)
        job.n = 1
        job.attempt_id = 88
        job.creds = {
            "url": "http://localhost:9999/v1",
            "model": "test-model",
            "key": "",
        }
        with patch.dict(os.environ, {"MOXU_CHAPTER_CALL_LIMIT": "2"}), patch.object(
            s, "resolve_model_profile", return_value={"legacy": True}
        ), patch.object(s, "produce", return_value="正文"):
            self.assertEqual(
                job.call("主笔作家", "正文一", "写作", {}, "", False), "正文"
            )
            self.assertEqual(
                job.call("主笔作家", "正文二", "写作", {}, "", False), "正文"
            )
            with self.assertRaisesRegex(ValueError, "本章模型调用"):
                job.call("主笔作家", "正文三", "写作", {}, "", False)
        with s.db() as c:
            self.assertEqual(
                c.execute(
                    """select count(*) from tasks
                       where book=? and n=1 and attempt_id=88""",
                    (b,),
                ).fetchone()[0],
                2,
            )

    def test_T10_json_retry(self):
        from unittest.mock import patch

        b = self.start(1)
        original = s.produce
        attempts = 0

        def flaky(*args):
            nonlocal attempts
            attempts += 1
            return "{broken" if attempts == 1 else original(*args)

        with patch.object(s, "produce", flaky):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        first = [t for t in snap["tasks"] if t["label"] == "故事构思"]
        self.assertEqual([t["state"] for t in first], ["失败", "完成"])

    def test_T10_empty_structured_retry(self):
        from unittest.mock import patch

        b = self.start(1)
        original = s.produce
        attempts = 0

        def empty_once(*args):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ValueError("模型未返回内容")
            return original(*args)

        with patch.object(s, "produce", empty_once):
            s.run(b)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已完结", snap["reason"])
        first = [t for t in snap["tasks"] if t["label"] == "故事构思"]
        self.assertEqual([t["state"] for t in first], ["失败", "完成"])

    def test_T09_trace(self):
        import json

        b = self.start(2)
        s.run(b)
        tasks = s.snapshot(b, -1)["tasks"]
        for t in tasks:
            detail = s.trace(b, t["id"])
            events = detail["events"]
            self.assertEqual(events[0]["kind"], "start")
            self.assertEqual(s.trace(b, t["id"], events[-1]["id"]), {"events": []})
            self.assertEqual(
                "".join(e["data"] for e in events if e["kind"] == "delta"), t["output"]
            )
            if t["role"] == "主笔作家":
                self.assertIn("guard", [e["kind"] for e in events])
                self.assertIn("细纲", detail["inputs"])
            if t["role"] == "记忆管理员":
                self.assertEqual(events[-1]["kind"], "commit")
            if t["role"] == "逻辑审查员":
                self.assertIn("gate", [e["kind"] for e in events])
                self.assertIn("世界观", detail["inputs"])
            self.assertNotIn("Authorization", json.dumps(detail))
        with self.assertRaises(ValueError):
            s.trace("other", tasks[0]["id"])

    def test_delete_book_requires_confirmation_and_removes_all_derived_rows(self):
        b = self.start(1)
        with self.assertRaises(ValueError):
            s.delete_book(b, "sample", True)
        s.run(b)
        title = next(x for x in s.list_books() if x["id"] == b)["title"]
        with self.assertRaises(ValueError):
            s.delete_book(b, title, False)
        with self.assertRaises(ValueError):
            s.delete_book(b, "错误书名", True)
        with s.db() as c:
            c.execute(
                """insert into extension_calls(extension_id,tool,book,role,args,result,state,error,started,ended)
                   values(?,?,?,?,?,?,?,?,?,?)""",
                (
                    "builtin-novel-tools",
                    "search_chapters",
                    b,
                    "主笔作家",
                    "{}",
                    "{}",
                    "完成",
                    "",
                    1.0,
                    2.0,
                ),
            )
            task_ids = [
                row["id"]
                for row in c.execute("select id from tasks where book=?", (b,))
            ]
        result = s.delete_book(b, title, True)
        self.assertEqual(result["deleted"], b)
        self.assertEqual(result["title"], title)
        self.assertGreater(result["tasks"], 0)
        self.assertEqual(s.list_books(), [])
        with s.db() as c:
            for table in (
                "books",
                "tasks",
                "chapters",
                "chapter_attempts",
                "chapter_versions",
                "quality_issues",
                "story_events",
                "thread_events",
                "memory_summaries",
                "memory_entities",
                "character_profiles",
                "character_relationships",
                "character_activity",
                "character_profile_revisions",
            ):
                column = (
                    "id"
                    if table
                    in {
                        "books",
                        "character_profiles",
                        "character_relationships",
                    }
                    else "book"
                )
                self.assertEqual(
                    c.execute(
                        f"select count(*) from {table} where {column}=?", (b,)
                    ).fetchone()[0],
                    0,
                    table,
                )
            marks = ",".join("?" for _ in task_ids)
            self.assertEqual(
                c.execute(
                    f"select count(*) from trace_inputs where task in ({marks})",
                    task_ids,
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                c.execute(
                    f"select count(*) from trace_events where task in ({marks})",
                    task_ids,
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                c.execute(
                    "select count(*) from extension_calls where book=?", (b,)
                ).fetchone()[0],
                0,
            )

    def test_rewrite_from_scratch_archives_one_book_and_keeps_plan_and_manual_cast(self):
        b = self.start(
            2,
            id="rewrite-book",
            人物来源="人工填写",
            人物设定=(
                "秦守拙\n身份：药铺学徒，十五岁\n性格：谨慎踏实\n动机：挣钱救父\n"
                "秦伯山\n身份：秦守拙父亲\n性格：温和谨慎"
            ),
        )
        other = self.start(1, id="untouched-book")
        s.run(b)
        s.run(other)
        with self.assertRaises(ValueError):
            s.rewrite_book_from_scratch(b, False)
        result = s.rewrite_book_from_scratch(b, True)
        self.assertEqual(result["rewritten"], b)
        self.assertEqual(result["archivedChapters"], 2)
        self.assertGreater(result["archivedTasks"], 0)
        self.assertGreater(result["retainedPlanning"], 0)
        self.assertEqual(result["retainedCharacters"], 2)
        snap = s.snapshot(b, -1)
        self.assertEqual(snap["status"], "已暂停")
        self.assertEqual(snap["stage"], "等待重写")
        self.assertEqual(snap["done"], 0)
        self.assertEqual(snap["chapters"], [])
        self.assertEqual(snap["attempts"], [])
        self.assertEqual(len(s.chapters(other)), 1)
        with s.db() as c:
            planning = c.execute(
                "select count(*) from tasks where book=? and n=0 and state='完成'",
                (b,),
            ).fetchone()[0]
            self.assertGreater(planning, 0)
            archived = c.execute(
                """select count(*) from tasks
                   where book=? and n>=1 and state='已归档' and selected_path=0
                     and attempt_id is null""",
                (b,),
            ).fetchone()[0]
            self.assertEqual(archived, result["archivedTasks"])
            for table in (
                "chapters",
                "chapter_attempts",
                "chapter_versions",
                "quality_issues",
                "story_events",
                "thread_events",
                "memory_summaries",
                "memory_entities",
                "character_activity",
            ):
                self.assertEqual(
                    c.execute(
                        f"select count(*) from {table} where book=?", (b,)
                    ).fetchone()[0],
                    0,
                    table,
                )
            profiles = [
                dict(row)
                for row in c.execute(
                    """select name,source,record_state,last_active_chapter,
                              activity_reason from character_profiles where book=?""",
                    (b,),
                )
            ]
            self.assertEqual(
                {row["name"] for row in profiles}, {"秦守拙", "秦伯山"}
            )
            self.assertTrue(
                all(row["source"] == "migration_manual" for row in profiles)
            )
            self.assertTrue(
                all(
                    row["last_active_chapter"] is None
                    and row["activity_reason"] == "等待重写安排"
                    for row in profiles
                )
            )
            usages = c.execute(
                "select count(*),coalesce(sum(length(usage)),0) from tasks where book=?",
                (b,),
            ).fetchone()
            self.assertGreater(usages[0], planning)
            self.assertGreater(usages[1], 0)
        s.control(b, "resume")
        s.run(b)
        self.assertEqual(len(s.chapters(b)), 2)
        self.assertEqual(s.snapshot(b, -1)["status"], "已完结")
