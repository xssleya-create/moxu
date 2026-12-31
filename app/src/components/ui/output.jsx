const titles = {
  title: "书名",
  summary: "故事梗概",
  style: "写作风格",
  ending: "结局",
  volume: "分卷",
  chapters: "章节安排",
  goal: "剧情目标",
  event: "剧情事件",
  time: "故事时点",
  facts: "事实依据",
  knowledge: "人物认知",
  reader: "读者已知",
  hooks: "待回收伏笔",
  state_changes: "状态变化",
  thread_ops: "伏笔操作",
  must_payoff: "必须回收",
  due_from: "起始到期章",
  due_to: "最晚回收章",
  evidence: "原文证据",
  minimal_fix: "最小修复",
  edges: "关联",
  issues: "需修订",
  checks: "核验",
  note: "审查结论",
  name: "姓名",
  identity: "身份",
  traits: "性格",
  motivation: "动机",
  turn: "重大抉择",
  mode: "创作方式",
  model: "创作模型",
  count: "章数",
  words: "章字数",
  idea: "灵感",
  characters: "主要人物",
  limit: "调用上限",
};
export function Output({ v }) {
  if (Array.isArray(v))
    return v.length ? (
      <div>
        {v.map((x, i) => (
          <div className="entry" key={i}>
            {Array.isArray(x) ? x.join(" → ") : <Output v={x} />}
          </div>
        ))}
      </div>
    ) : (
      <small>无</small>
    );
  if (v && typeof v === "object")
    return (
      <dl>
        {Object.entries(v)
          .filter(
            ([, t]) =>
              t !== "" &&
              t != null &&
              t !== false &&
              (!Array.isArray(t) || t.length),
          )
          .map(([k, t]) => (
            <div key={k}>
              <dt>{titles[k] || k}</dt>
              <dd>
                <Output v={t} />
              </dd>
            </div>
          ))}
      </dl>
    );
  return <>{String(v === true ? "是" : v)}</>;
}
