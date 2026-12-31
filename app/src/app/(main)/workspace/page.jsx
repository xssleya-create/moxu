import { safe } from "@/lib/format";
import { useState, useRef, useEffect } from "react";
import {
  BookOpen,
  BookMarked,
  X,
  Activity,
  Network,
  ArrowRight,
  Radio,
  UsersRound,
} from "lucide-react";
import { useBook, useChapter } from "@/hooks/use-book";
import { Output } from "@/components/ui/output";
import { roleIndex } from "@/components/ui/agent";
import { Graph } from "@/components/exploration-graph";
import { Transcript } from "@/components/transcript";
import { TaskHeader } from "./_components/task-header";
import { Reader } from "./_components/reader";
import { SessionList } from "./_components/session-list";
import { StateLedger } from "./_components/state-ledger";
import { UsageSummary } from "./_components/usage-summary";
import { CharacterProfiles } from "./_components/character-profiles";
export function Workspace({ id, syncStatus }) {
  const { x, err, reload } = useBook(id);
  useEffect(() => {
    if (x?.status) syncStatus(id, x.status);
  }, [x?.status, id, syncStatus]);
  const [field,highlight]=useState(null)
  const [layout, display] = useState("split");
  const [tab, change] = useState(0),
    [chosen, pick] = useState(0),
    [n, chapter] = useState(null),
    [story, map] = useState(false),
    [role, filter] = useState(""),
    [show, setShow] = useState(false),
    [history, setHistory] = useState(false);
  const pane = useRef(null),
    left = useRef(null),
    follow = useRef(true);
  const allTs = x?.tasks || [],
    visibleIds = x?.visibleTaskIds ? new Set(x.visibleTaskIds) : null,
    ts =
      history || !visibleIds
        ? allTs
        : allTs.filter((v) => visibleIds.has(v.id)),
    last = ts.at(-1),
    cn = n ?? last?.n ?? 0;
  const group = ts.filter((t) => t.n === cn),
    t =
      group.find((v) => v.id === chosen && (!role || v.role === role)) ||
      (role ? group.findLast((v) => v.role === role) : group.at(-1));
  const entry = x?.chapters.find((c) => c.n === cn);
  const writer = group.filter((t) => t.role === "主笔作家").at(-1);
  const hiddenCount = visibleIds
    ? allTs.filter((v) => !visibleIds.has(v.id)).length
    : 0;
  const chapterAttempts = (x?.attempts || []).filter((a) => a.n === cn);
  const currentAttempt =
    chapterAttempts.find((a) => a.selected) || chapterAttempts.at(-1);
  const page = useChapter(id, cn, entry);
  useEffect(() => {
    if (n === null)
      left.current
        ?.querySelector(".selected")
        ?.scrollIntoView({ block: "nearest" });
  }, [t?.id, tab]);
  useEffect(() => {
    if (pane.current && follow.current && n === null && t?.state === "运行中")
      pane.current.scrollTop = pane.current.scrollHeight;
  }, [t?.output]);
  useEffect(() => {
    if (pane.current) {
      pane.current.scrollTop =
        tab === 2 ? Number(localStorage[id + "-" + cn] || 0) : 0;
      follow.current = true;
    }
  }, [cn, tab, chosen, field, !!page]);
  const select = (r,key=null) => {
    highlight(key);
    if (role && r.role !== role) filter("");
    pick(r.id);
    chapter(r.n);
  };
  const goto = (k) => {
    highlight(null);chapter(k);
    pick(0);
    filter("");
  };
  const switchTab = (i) => {
    display(i===1?"map":"split");
    highlight(null);filter("");
    change(i);
    if(i===1)map(false);if (i === 2 && !cn && x.done) goto(x.done);
  };
  if (!x) return <p className="create">{err || "正在读取任务…"}</p>;
  const meta = ts.filter((t) => !t.n && t.state === "完成"),
    units = x.chapters.slice(),
    current = last?.n;
  if (current > x.done)
    units.push({
      n: current,
      title: "生成中",
      volume: units.at(-1)?.volume || "",
    });
  const mem = safe(page?.memory),
    body = page?.body || writer?.output;
  const scroll = (e) => {
    let el = e.target;
    follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 55;
    if (tab === 2 && page) localStorage[id + "-" + cn] = el.scrollTop;
  };
  return (
    <div className="work">
      <TaskHeader {...{ x, ts, id, setShow, err }} />{" "}
      <UsageSummary x={x} tasks={x.tasks} />
      <div className="tabs flex">
        {["执行会话", "编排图谱", "小说正文", "状态与伏笔", "人物档案"].map(
          (v, i) => {
          let Icon = [Activity, Network, BookOpen, BookMarked, UsersRound][i];
          return (
            <button
              className={tab === i ? "active" : ""}
              key={v}
              onClick={() => switchTab(i)}
            >
              <Icon />
              {v}
            </button>
          );
        })}

        {tab === 1 && (
          <div className="modes" aria-label="展示方式">
            {[
              ["map", "图谱"],
              ["split", "分屏"],
              ["detail", "详情"],
            ].map(([value, label]) => (
              <button
                key={value}
                aria-pressed={layout === value}
                onClick={() => display(value)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {tab !== 4 && (
          <button className="link right" onClick={() => goto(null)}>
            <Radio />
            {n === null ? "跟随最新" : "回到最新"}
          </button>
        )}
      </div>
      {tab === 4 ? (
        <CharacterProfiles x={x} reload={reload} />
      ) : tab === 3 ? (
        <StateLedger x={x} />
      ) : (
      <div className="columns" data-layout={layout}>
        <div className={"list " + (tab === 1 ? "maplist" : "")}>
          <div className="toolbar flex">
            {tab === 2 ? (
              <b>章节目录</b>
            ) : (
              <select
                aria-label="当前章节"
                value={cn}
                onChange={(e) => goto(+e.target.value)}
              >
                <option value="0">全书规划</option>
                {units.map((u) => (
                  <option key={u.n} value={u.n}>
                    第 {u.n} 章
                  </option>
                ))}
              </select>
            )}
            {tab === 0 && (
              <select
                aria-label="筛选角色"
                className="right"
                value={role}
                onChange={(e) => filter(e.target.value)}
              >
                <option value="">全部角色</option>
                {roleIndex.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            )}
            {(tab === 0 || tab === 1) && visibleIds && (
              <button
                className={"link attempt-toggle " + (history ? "active" : "")}
                aria-pressed={history}
                onClick={() => setHistory(!history)}
                title="显示或隐藏失败、退回和旧版章节尝试"
              >
                {history ? "只看有效路径" : "历史尝试"}
                {history ? " 全部" : ` ${hiddenCount}`}
              </button>
            )}
            {currentAttempt && (tab === 0 || tab === 1) && (
              <small className="attempt-tag" data-state={currentAttempt.state}>
                尝试 {currentAttempt.ordinal}
              </small>
            )}
            {tab === 1 && (
              <button className="link right" onClick={() => map(!story)}>
                {story ? "协作流程" : "故事关系"}
                <ArrowRight />
              </button>
            )}
            {tab === 2 && (
              <button className="link right" onClick={() => goto(0)}>
                大纲与人物
              </button>
            )}
          </div>
          {tab === 1 ? (
            <Graph
              ts={ts} layout={layout} list={group}
              t={t}
              select={(r,key) => {
                select(r,key);
                if (layout === "map") display("split");
              }}
              story={story ? mem.edges || [] : null}
              read={() => switchTab(2)}
            />
          ) : (
            <div className="rows" ref={left}>
              {tab === 0 ? (
                <SessionList
                  group={group.filter((r) => !role || r.role === role)}
                  select={select}
                  t={t}
                />
              ) : (
                <>
                  {Object.entries(
                    Object.groupBy(units, (r) => r.volume || "正文"),
                  ).map(([k, rows]) => (
                    <details
                      key={k}
                      open={!!rows.find((r) => r.n === cn) || !cn}
                    >
                      <summary>
                        {k} · {rows.length} 章
                      </summary>
                      {rows.map((r) => (
                        <button
                          key={r.n}
                          onClick={() => goto(r.n)}
                          className={
                            "chapter " + (cn === r.n ? "selected" : "")
                          }
                        >
                          第{r.n}章　{r.title}
                        </button>
                      ))}
                    </details>
                  ))}
                  {!units.length && <p>正在准备第一章</p>}
                </>
              )}
            </div>
          )}
        </div>
        <article>
          {tab === 2 || (tab === 1 && story) ? (
            <Reader
              {...{ cn, entry, writer, body, pane, scroll, page, mem, meta }}
            />
          ) : t ? (
            <Transcript key={t.id} {...{ t, x, ts, pane, scroll, select,field }} />
          ) : (
            <p>{role ? "该角色在本章还没有执行记录" : "正在准备任务…"}</p>
          )}
        </article>
      </div>
      )}
      {show && (
        <div className="modal">
          <div className="card">
            <h3>
              创作设定
              <button className="right" onClick={() => setShow(false)}>
                <X />
              </button>
            </h3>
            <Output v={x.settings} />
          </div>
        </div>
      )}
    </div>
  );
}
