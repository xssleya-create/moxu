import { api } from "@/lib/api";
import { safe, num } from "@/lib/format";
import { useEffect, useState } from "react";
import {
  Plus,
  Dices,
  ChevronDown,
  Sparkles,
  SlidersHorizontal,
  Lightbulb,
  BookOpenCheck,
  CheckCircle2,
  FilePenLine,
  Users,
} from "lucide-react";
import { options, ideas } from "@/config/creation";
import { CreationPlan } from "./_components/creation-plan";
export function Create({ data, go, settings, active }) {
  const [initial] = useState(() => {
    const draft = safe(sessionStorage.draft, {
      count: 30,
      plan_count: 30,
      words: 3000,
      characters: [],
      limit: 15,
      阅读密度: ["标准"],
      人物来源: "人工填写",
      大纲来源: "人工填写",
    });
    draft["人物来源"] = "人工填写";
    draft["大纲来源"] = "人工填写";
    if (
      !Number.isInteger(draft.plan_count) ||
      draft.plan_count < draft.count
    ) {
      draft.plan_count = draft.count;
    }
    delete draft.preplanning_usage;
    return draft;
  }),
    [a, set] = useState(initial),
    [busy, wait] = useState(false),
    [more, expand] = useState(false),
    [pickedSkills, pickSkills] = useState(() =>
      Array.isArray(initial.skill_ids) ? initial.skill_ids : null,
    ),
    [skillCatalog, setSkillCatalog] = useState([]),
    [coreSkillIds, setCoreSkillIds] = useState([]),
    [skillInfo, setSkillInfo] = useState({
      core: [],
      suggested: [],
      required_ids: [],
      default_ids: [],
      total_skills: 0,
      max_optional: 8,
    }),
    [allSkills, showAllSkills] = useState(false);
  const patch = (o) => {
    const v = { ...a, ...o };
    set(v);
    sessionStorage.draft = JSON.stringify(v);
  };
  const [online, mode] = useState(false);
  const requiredIds = skillInfo.required_ids || [];
  const selectedSkills = [
    ...new Set([
      ...requiredIds,
      ...(pickedSkills ??
        (skillInfo.default_ids?.length
          ? skillInfo.default_ids
          : coreSkillIds)),
    ]),
  ];
  const coreIds = new Set([
    ...coreSkillIds,
    ...requiredIds,
    ...(skillInfo.core || []).map((x) => x.id),
  ]);
  const optionalSelected = selectedSkills.filter((x) => !coreIds.has(x));
  const recommendedIds = new Set(
    (skillInfo.suggested || []).map((x) => x.id),
  );
  const manualCharacters = a["人物设定"] || "";
  const manualOutline = a["故事大纲"] || "";
  const manualTotal = manualCharacters.length + manualOutline.length;
  const manualTooLong =
    manualCharacters.length > 10000 ||
    manualOutline.length > 16000 ||
    manualTotal > 16000;
  const suggestionKey = JSON.stringify({
    count: a.count,
    plan_count: a.plan_count || a.count,
    words: a.words,
    idea: a.idea || "",
    title: a.title || "",
    characters: a.characters,
    planningSource: ["人工填写", "人工填写"],
    manualCharacters,
    manualOutline,
    options: Object.keys(options).map((k) => a[k]),
    online,
    model: online ? data.model || "" : "",
  });
  useEffect(() => {
    let live = true;
    api("extensions")
      .then((view) => {
        if (!live) return;
        setSkillCatalog(
          (view.extensions || []).filter((x) => x.kind === "skill"),
        );
        setCoreSkillIds(view.coreSkillIds || []);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api("skill-suggestions", {
        settings: {
          ...a,
          model: online ? data.model || "" : "",
          mode: online ? "在线" : "离线演示",
        },
      })
        .then((result) => {
          if (live) setSkillInfo(result);
        })
        .catch(() => {});
    }, 220);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [suggestionKey]);
  function toggleSkill(id, checked) {
    if (coreIds.has(id)) return;
    const base = [...new Set([...coreIds, ...selectedSkills])];
    const next = checked
      ? [...new Set([...base, id])]
      : base.filter((x) => x !== id);
    const optional = next.filter((x) => !coreIds.has(x));
    if (optional.length > (skillInfo.max_optional || 8)) {
      alert(`可选 Skill 最多选择 ${skillInfo.max_optional || 8} 个`);
      return;
    }
    pickSkills(next);
    patch({ skill_ids: next });
  }
  const coreSkills = skillInfo.core?.length
    ? skillInfo.core
    : skillCatalog.filter((x) => coreIds.has(x.id));
  const selectableSkills = skillCatalog
    .filter((x) => !coreIds.has(x.id))
    .sort(
      (x, y) =>
        Number(recommendedIds.has(y.id)) - Number(recommendedIds.has(x.id)) ||
        x.name.localeCompare(y.name, "zh-CN"),
    );
  const minimum =
    4 +
    Math.ceil((a.plan_count || a.count) / 30) +
    5 * a.count +
    Math.ceil(a.count / 10) +
    (requiredIds.length ? a.count : 0);
  const row = (k, i) => {
    let vals = a[k] || [],
      multi = i !== 1 && i < 7;
    function pick(t) {
      patch({
        [k]: !t
          ? []
          : vals.includes(t)
            ? vals.filter((v) => v !== t)
            : multi
              ? [...vals, t]
              : [t],
      });
    }
    return (
      <div className="row" key={k}>
        <b>{k}</b>
        <div className="tags">
          <button
            type="button"
            className={!vals.length ? "chosen" : ""}
            onClick={() => pick()}
          >
            自动
          </button>
          {[...new Set([...options[k].split(" "), ...vals])].map((t) => (
            <button
              type="button"
              key={t}
              className={vals.includes(t) ? "chosen" : ""}
              onClick={() => pick(t)}
            >
              {t}
            </button>
          ))}
          <button
            className="add"
            type="button"
            title={"自定义" + k}
            onClick={() => {
              let t = prompt("自定义" + k)?.trim();
              if (t && !vals.includes(t)) pick(t);
            }}
          >
            <Plus size={15} />
          </button>
        </div>
      </div>
    );
  };
  async function start(e) {
    e.preventDefault();
    if (busy) return;
    if (manualTooLong) {
      alert(
        "人物设定与故事大纲过长：单项分别不超过 1 万和 1.6 万字符，合计不超过 1.6 万字符。请精简后再创建。",
      );
      return;
    }
    if (
      online &&
      !confirm(
        `将向 ${data.url} 发送本书资料，使用 ${data.model}，最多 ${a.limit} 次模型请求。实际费用按服务商计费。确认启动？`,
      )
    )
      return;
    wait(true);
    try {
      let id = (sessionStorage.requestId ||= crypto.randomUUID());
      await api("start", {
        id,
        settings: {
          ...a,
          人物来源: "人工填写",
          大纲来源: "人工填写",
          skill_ids: selectedSkills,
          mode: online ? "在线" : "离线演示",
        },
      });
      delete sessionStorage.requestId;
      delete sessionStorage.draft;
      go(id);
    } catch (e) {
      alert(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <form className="composer" hidden={!active} onSubmit={start}>
      <div className="create compose">
        <header className="hero">
          <h1>创作新书</h1>
          <span>先手动填写人物与故事大纲，未指定的世界规则由创作团队补全。</span>
        </header>
        <section className="card editor">
          <h3>
            <Lightbulb />
            故事灵感 <small>选填</small>
            <button
              type="button"
              className="link right"
              onClick={() =>
                patch({
                  idea: ideas[(ideas.indexOf(a.idea) + 1) % ideas.length],
                })
              }
            >
              <Dices />
              随机灵感
            </button>
          </h3>
          <textarea
            placeholder="写下一句话、一个场景，或留空由 AI 自由构思…"
            value={a.idea || ""}
            onChange={(e) => patch({ idea: e.target.value })}
          />
          <hr />
          <h3>
            <SlidersHorizontal />
            创作设定
          </h3>
          {Object.keys(options).slice(0, 3).map(row)}
          <section className="planning-materials">
            <div className="planning-materials-head">
              <div>
                <FilePenLine />
                <b>第一步：人物与故事大纲</b>
                <small>
                  可以填写其中一项或两项；留空的内容会在启动任务后由原来的
                  AI 流程自动生成
                </small>
                <em
                  className={
                    "manual-total " + (manualTooLong ? "warning" : "")
                  }
                >
                  手动填写 {manualTotal.toLocaleString()} / 16,000 字符
                </em>
              </div>
            </div>
            <div className="planning-material-grid">
              <article className="planning-material-card manual">
                <div className="planning-material-title">
                  <span>
                    <Users />
                    <b>人物设定</b>
                  </span>
                </div>
                <textarea
                  aria-label="人物设定"
                  maxLength={10000}
                  placeholder={
                    "选填。可写：\n姓名：顾青\n身份：被逐出师门的铸剑师\n性格：冷静、护短\n动机：查清师父失踪真相\n关系：与陆沉有旧债，与叶青禾互相怀疑\n\n留空则由角色设计师自动生成。"
                  }
                  value={a["人物设定"] || ""}
                  onChange={(e) => patch({ 人物设定: e.target.value })}
                />
                <small className="manual-fallback-note">
                  留空时会沿用原来的 AI 自动生成逻辑；填写后则锁定为后续创作依据。
                  {" "}
                  {(a["人物设定"] || "").length.toLocaleString()} / 10,000
                </small>
              </article>
              <article className="planning-material-card manual">
                <div className="planning-material-title">
                  <span>
                    <FilePenLine />
                    <b>故事大纲</b>
                  </span>
                </div>
                <textarea
                  aria-label="故事大纲"
                  maxLength={16000}
                  placeholder={
                    "选填。可写主线、阶段推进、关键反转与结局，例如：\n卷一：……\n卷二：……\n终局：……\n\n留空则由总导演自动构思，再拆成逐章规划。"
                  }
                  value={a["故事大纲"] || ""}
                  onChange={(e) => patch({ 故事大纲: e.target.value })}
                />
                <small className="manual-fallback-note">
                  留空时会沿用原来的 AI 自动生成逻辑；填写后只拆解卷章，不替换主线、关键事件或结局。
                  {" "}
                  {(a["故事大纲"] || "").length.toLocaleString()} / 16,000
                </small>
              </article>
            </div>
          </section>
          <div className="row">
            <b>篇幅规划</b>
            <div className="flex lengths">
              <label>
                本次写
                <input
                  type="number"
                  min="1"
                  max={a.plan_count || a.count}
                  step="1"
                  required={active}
                  value={a.count}
                  onChange={(e) => {
                    const count =
                      e.target.value === "" ? "" : Number(e.target.value);
                    const wasLinked =
                      (a.plan_count || a.count) === a.count;
                    patch({
                      count,
                      plan_count:
                        count === ""
                          ? a.plan_count || 30
                          : wasLinked
                            ? count
                            : Math.max(a.plan_count || count, count),
                    });
                  }}
                />
                章
              </label>
              <label>
                全书规划
                <input
                  type="number"
                  min={a.count || 1}
                  max="2000"
                  step="1"
                  required={active}
                  value={a.plan_count || a.count}
                  onChange={(e) => {
                    const plan_count =
                      e.target.value === "" ? "" : Number(e.target.value);
                    patch({
                      plan_count,
                      count:
                        plan_count === ""
                          ? a.count
                          : Math.min(a.count, plan_count),
                    });
                  }}
                />
                章
              </label>
              <label>
                每章
                <input
                  type="number"
                  min="100"
                  step="1"
                  required={active}
                  value={a.words}
                  onChange={(e) =>
                    patch({
                      words:
                        e.target.value === "" ? "" : Number(e.target.value),
                    })
                  }
                />
                字
              </label>
              <small>
                本次预计 {num(a.count * a.words)} 字
                {a.plan_count > a.count
                  ? ` · 全书规划约 ${num(a.plan_count * a.words)} 字`
                  : ""}
              </small>
            </div>
          </div>
          <div className="row">
            <b>阅读密度</b>
            <div className="tags">
              <button
                type="button"
                className={!a["阅读密度"]?.length ? "chosen" : ""}
                onClick={() => patch({ 阅读密度: [] })}
              >
                自动
              </button>
              {options["阅读密度"].split(" ").map((item) => (
                <button
                  type="button"
                  key={item}
                  className={
                    a["阅读密度"]?.includes(item) ? "chosen" : ""
                  }
                  onClick={() => patch({ 阅读密度: [item] })}
                >
                  {item}
                </button>
              ))}
              <small>
                规则怪谈、群像与多线设定建议选“易读优先”
              </small>
            </div>
          </div>
          <button type="button" className="more" onClick={() => expand(!more)}>
            {more ? "收起" : "更多创作设置"}
            <ChevronDown
              size={15}
              style={{ transform: more ? "rotate(180deg)" : "" }}
            />
          </button>
          {more && (
            <>
              <div className="row">
                <b>书名</b>
                <input
                  placeholder="自动拟定"
                  value={a.title || ""}
                  onChange={(e) => patch({ title: e.target.value })}
                />
              </div>
              {Object.keys(options)
                .slice(3, -1)
                .map((k, i) => row(k, i + 3))}
            </>
          )}
          <section className="skill-guide">
            <div className="skill-guide-head">
              <div>
                <h3>
                  <BookOpenCheck />
                  适合这本书的 Skill
                  <small>建议勾选 2–4 个</small>
                </h3>
                <p>
                  根据题材、背景、流派、氛围和篇幅动态推荐；只对本书生效，不影响其他作品。
                </p>
              </div>
              <button
                type="button"
                className="skill-all-toggle"
                onClick={() => showAllSkills(!allSkills)}
              >
                {allSkills
                  ? "收起全部"
                  : `查看全部 ${skillInfo.total_skills || skillCatalog.length} 个`}
                <ChevronDown
                  size={14}
                  style={{ transform: allSkills ? "rotate(180deg)" : "" }}
                />
              </button>
            </div>
            <div className="skill-core">
              <span>
                <CheckCircle2 />
                {requiredIds.length
                  ? "核心护栏与题材主场文风始终启用"
                  : "核心护栏始终启用"}
              </span>
              {coreSkills.map((x) => (
                <em key={x.id} title={x.description}>
                  {x.name}
                </em>
              ))}
            </div>
            <div className="skill-suggestions">
              {skillInfo.suggested.map((x) => (
                <label
                  key={x.id}
                  className={
                    "skill-option " +
                    (selectedSkills.includes(x.id) ? "picked" : "")
                  }
                >
                  <input
                    type="checkbox"
                    checked={selectedSkills.includes(x.id)}
                    onChange={(e) => toggleSkill(x.id, e.target.checked)}
                  />
                  <span>
                    <b>
                      {x.name}
                      <i>推荐</i>
                    </b>
                    <small>{x.reason}</small>
                    <em>适用：{(x.roles || []).join("、")}</em>
                  </span>
                </label>
              ))}
              {!skillInfo.suggested.length && (
                <small className="skill-loading">
                  正在根据当前创作设定匹配适合的 Skill…
                </small>
              )}
            </div>
            {allSkills && (
              <div className="skill-catalog">
                {selectableSkills.map((x) => (
                  <label
                    key={x.id}
                    className={
                      "skill-pick " +
                      (selectedSkills.includes(x.id) ? "picked" : "")
                    }
                  >
                    <input
                      type="checkbox"
                      checked={selectedSkills.includes(x.id)}
                      onChange={(e) => toggleSkill(x.id, e.target.checked)}
                    />
                    <span>
                      <b>
                        {x.name}
                        {recommendedIds.has(x.id) && <i>推荐</i>}
                      </b>
                      <small>{x.description}</small>
                    </span>
                  </label>
                ))}
              </div>
            )}
            <div
              className={
                "skill-selection-note " +
                (optionalSelected.length > 4 ? "warning" : "")
              }
            >
              已选 {optionalSelected.length} 个可选 Skill
              {optionalSelected.length === 0 &&
                "；当前只启用核心护栏，可按需勾选推荐项"}
              {optionalSelected.length > 4 &&
                "；选择过多可能增加上下文与规则冲突，建议控制在 2–4 个"}
            </div>
          </section>
        </section>
        <CreationPlan draft={a} />
      </div>
      <footer>
        {online && (
          <div className="cost">
            全书流程至少需要 {minimum} 次调用，修订与抉择另计。达到上限将自动停止。
          </div>
        )}
        <div className="flex">
          <select
            aria-label="运行模式"
            value={online ? "on" : "off"}
            onChange={(e) => {
              if (e.target.value === "on" && !data.model) {
                settings();
                return;
              }
              mode(e.target.value === "on");
            }}
          >
            <option value="off">离线演示</option>
            <option value="on">{data.model || "接入模型"}</option>
          </select>
          {online ? (
            <label>
              调用上限{" "}
              <input
                required={active}
                type="number"
                min="1"
                value={a.limit}
                onChange={(e) => patch({ limit: Number(e.target.value) })}
              />
            </label>
          ) : (
            <small>仅演示流程，不调用模型</small>
          )}
          <button
            className="primary right"
            disabled={
              busy ||
              manualTooLong ||
              (online && (!data.model || a.limit < minimum))
            }
          >
            <Sparkles />
            {online ? "开始自动创作" : "开始离线演示"}
          </button>
        </div>
      </footer>
    </form>
  );
}
