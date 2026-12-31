import {
  Workflow,
  Compass,
  Layers,
  Feather,
  ScanText,
  BookCheck,
} from "lucide-react";
import { num } from "@/lib/format";
export function CreationPlan({ draft }) {
  const planCount = Math.max(
    Number(draft.plan_count || draft.count || 0),
    Number(draft.count || 0),
  );
  const partial = planCount > Number(draft.count || 0);
  const charactersReady =
    draft.人物来源 === "人工填写" &&
    String(draft.人物设定 || "").trim();
  const outlineReady =
    draft.大纲来源 === "人工填写" &&
    String(draft.故事大纲 || "").trim();
  const stages = [
    outlineReady
      ? [
          Compass,
          "人工故事大纲",
          "锁定已确认的主线、关键事件与结局，跳过故事总导演构思",
        ]
      : [Compass, "故事构思", "总导演确定主线、结局与首屏进入方式"],
    [
      Layers,
      charactersReady ? "已确认人物与卷章" : "大纲与人物",
      [
        charactersReady
          ? "使用人工人物设定"
          : "生成人物小传",
        outlineReady ? "按已确认大纲拆分卷章" : "规划卷章",
      ].join("，"),
    ],
    [
      Feather,
      "逐章写作",
      partial
        ? `本次写前 ${draft.count} 章 · 全书规划 ${planCount} 章`
        : draft.count + " 章 · 每章 " + num(draft.words) + " 字",
    ],
    [ScanText, "审校与修订", "检查人物、时间线、因果与初读负担"],
    [BookCheck, "全书终审", "核对伏笔与结局，生成书稿"],
  ];
  return (
    <section className="plan">
      <h3>
        <Workflow />
        自动编排<small className="right">9 个角色</small>
      </h3>
      <ol>
        {stages.map(([Icon, label, detail]) => (
          <li key={label}>
            <i>
              <Icon />
            </i>
            <div>
              {label}
              <small>{detail}</small>
            </div>
          </li>
        ))}
      </ol>
      <div className="estimate">
        <small>{partial ? "本次预计字数" : "预计全书字数"}</small>
        <b>
          {num(draft.count * draft.words)} <small>字</small>
        </b>
        {partial && (
          <small>全书规划约 {num(planCount * draft.words)} 字</small>
        )}
      </div>
    </section>
  );
}
