import { useState } from "react";
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  CircleAlert,
  Database,
  GitBranch,
  Info,
  Network,
} from "lucide-react";

const severity = {
  blocking: ["阻断", AlertTriangle],
  review_required: ["待确认", CircleAlert],
  advisory: ["建议", Info],
};

const threadStatus = {
  open: "已埋设",
  advanced: "已推进",
  deferred: "已延后",
  resolved: "已回收",
  dropped: "已放弃",
  superseded: "已替换",
};

function Empty({ children }) {
  return <p className="ledger-empty">{children}</p>;
}

function Evidence({ value }) {
  return value ? <blockquote>{value}</blockquote> : null;
}

function MemorySummary({ item }) {
  const data = item.content || {};
  const progress = (data.主线进展 || []).slice(-5);
  const changes = (data.不可逆变化 || data.结束时状态 || []).slice(-4);
  return (
    <article className="memory-summary" data-kind={item.kind}>
      <header>
        <span>{item.kind === "volume" ? "卷摘要" : "弧光摘要"}</span>
        <b>{data.卷 || data.标题 || "全书"}</b>
        <em>
          第 {item.from_chapter}–{item.to_chapter} 章 · v{item.version}
        </em>
      </header>
      {progress.map((entry, i) => (
        <p key={`p${i}`}>
          <small>第 {entry.章 || "—"} 章</small>
          {entry.事件 || entry.目标 || ""}
        </p>
      ))}
      {changes.slice(0, 3).map((entry, i) => (
        <q key={`c${i}`}>
          {entry.主体 || "状态"}：{entry.值 || entry.字段 || ""}
        </q>
      ))}
    </article>
  );
}

export function StateLedger({ x }) {
  const [filter, setFilter] = useState("active");
  const ledger = x.ledger || { facts: [], threads: [] };
  const issues = x.qualityIssues || [];
  const activeThreads = ledger.threads.filter(
    (t) => !["resolved", "dropped", "superseded"].includes(t.status),
  );
  const remainingMandatory = activeThreads.filter((t) => t.must_payoff);
  const memorySummaries = x.memorySummaries || [];
  const memoryEntities = x.memoryEntities || [];
  const shownThreads =
    filter === "all"
      ? ledger.threads
      : filter === "mandatory"
        ? ledger.threads.filter((t) => t.must_payoff)
        : activeThreads;

  return (
    <div className="ledger-view">
      <div className="ledger-title">
        <div>
          <h3>状态与伏笔</h3>
          <small>
            v2 作品只把带原文证据的状态写入正典；可选悬念不会阻断终章。
          </small>
        </div>
        <div className="ledger-stats">
          <span>
            <Network />
            长线记忆{" "}
            <b>
              {memorySummaries.length}
              {x.memoryEntityCount ? ` · ${x.memoryEntityCount} 实体` : ""}
            </b>
          </span>
          <span>
            <Database />
            当前事实 <b>{ledger.facts.length}</b>
          </span>
          <span>
            <GitBranch />
            活跃线程 <b>{activeThreads.length}</b>
          </span>
          <span data-warn={remainingMandatory.length > 0}>
            <BookMarked />
            必回收未结 <b>{remainingMandatory.length}</b>
          </span>
          <span data-warn={x.issueSummary?.blocking > 0}>
            <CheckCircle2 />
            质量债 <b>{issues.length}</b>
          </span>
        </div>
      </div>

      <section className="ledger-section">
        <div className="ledger-head">
          <h4>长线记忆</h4>
          <small>
            每 10 章生成弧光摘要，每卷生成卷摘要；下一章自动按实体与细纲召回旧事实。
          </small>
        </div>
        {memorySummaries.length ? (
          <div className="memory-summary-grid">
            {memorySummaries.slice(0, 4).map((item, i) => (
              <MemorySummary
                key={`${item.kind}-${item.from_chapter}-${i}`}
                item={item}
              />
            ))}
          </div>
        ) : (
          <Empty>
            完成首个 10 章弧光或卷边界后，将自动生成结构化摘要。
          </Empty>
        )}
        {memoryEntities.length > 0 && (
          <div className="memory-entities">
            <small>实体索引</small>
            {memoryEntities.slice(0, 14).map((entity) => (
              <span key={entity.entity_key} title={entity.identity}>
                {entity.name}
                <em>{entity.entity_type}</em>
              </span>
            ))}
          </div>
        )}
      </section>

      <section className="ledger-section">
        <div className="ledger-head">
          <h4>审稿与质量债</h4>
          <small>
            阻断 {x.issueSummary?.blocking || 0} · 待确认{" "}
            {x.issueSummary?.review_required || 0} · 建议{" "}
            {x.issueSummary?.advisory || 0}
          </small>
        </div>
        {issues.length ? (
          <div className="issue-grid">
            {issues.map((issue) => {
              const [label, Icon] = severity[issue.severity] || severity.advisory;
              return (
                <article key={issue.id} data-severity={issue.severity}>
                  <header>
                    <span>
                      <Icon />
                      {label}
                    </span>
                    <small>{issue.type}</small>
                    <em>{issue.source || issue.confidence}</em>
                  </header>
                  <b>{issue.claim}</b>
                  <Evidence value={issue.quote} />
                  {issue.minimal_fix && <p>最小修复：{issue.minimal_fix}</p>}
                  {!!issue.must_preserve?.length && (
                    <small>必须保留：{issue.must_preserve.join("；")}</small>
                  )}
                </article>
              );
            })}
          </div>
        ) : (
          <Empty>当前选稿没有遗留审稿问题。</Empty>
        )}
      </section>

      <section className="ledger-section">
        <div className="ledger-head">
          <h4>伏笔与叙事线程</h4>
          <div className="ledger-filter">
            {[
              ["active", "活跃"],
              ["mandatory", "必须回收"],
              ["all", "全部"],
            ].map(([value, label]) => (
              <button
                key={value}
                className={filter === value ? "active" : ""}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {shownThreads.length ? (
          <div className="thread-list">
            {shownThreads.map((thread) => (
              <article key={thread.key} data-status={thread.status}>
                <header>
                  <b>{thread.title || thread.key}</b>
                  {thread.must_payoff && <span className="must">必须回收</span>}
                  <em>{threadStatus[thread.status] || thread.status}</em>
                </header>
                <div className="thread-meta">
                  <small>{thread.key}</small>
                  <small>类型：{thread.kind}</small>
                  <small>
                    到期：{thread.due_to ? `第 ${thread.due_to} 章` : "未定"}
                  </small>
                  <small>最近推进：第 {thread.last_chapter || "—"} 章</small>
                </div>
                <Evidence value={thread.evidence_quote} />
                {thread.note && <p>{thread.note}</p>}
              </article>
            ))}
          </div>
        ) : (
          <Empty>当前筛选下没有线程。</Empty>
        )}
      </section>

      <section className="ledger-section">
        <div className="ledger-head">
          <h4>当前故事状态</h4>
          <small>由已定稿章节的原文证据投影，失败草稿和未来计划不会进入。</small>
        </div>
        {ledger.facts.length ? (
          <div className="fact-table">
            <div className="fact-row fact-head">
              <span>类型</span>
              <span>实体 / 字段</span>
              <span>当前值</span>
              <span>证据</span>
            </div>
            {ledger.facts.map((fact) => (
              <div className="fact-row" key={fact.id}>
                <span>{fact.kind}</span>
                <span>
                  <b>{fact.subject}</b>
                  <small>{fact.predicate}</small>
                </span>
                <span>{String(fact.value)}</span>
                <span>
                  <small>第 {fact.chapter} 章</small>
                  <q>{fact.evidence_quote}</q>
                </span>
              </div>
            ))}
          </div>
        ) : (
          <Empty>尚无已提交的状态事实。</Empty>
        )}
      </section>
    </div>
  );
}
