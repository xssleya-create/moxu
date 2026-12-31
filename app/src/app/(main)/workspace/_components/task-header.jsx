import { api } from "@/lib/api";
import { safe, num } from "@/lib/format";
import { Pause, Play, Download, SlidersHorizontal } from "lucide-react";
export function TaskHeader({ x, ts, id, setShow, err }) {
  const receipts = ts.map((v) => safe(v.usage)).filter((v) => v.total_tokens);
  const usage = x.usageSummary;
  const live = x.status === "运行中",
    total = x.settings.count,
    planCount = Math.max(x.settings.plan_count || total, total);
  const control = async () => {
    try {
      let limit;
      if (x.reason.includes("调用已达到")) {
        let v = prompt(
          "当前上限 " +
            x.settings.limit +
            " 次。继续会产生费用，请输入新的总调用上限，取消则不再调用。",
        );
        if (!v) return;
        limit = Number(v);
      }
      if (
        x.status === "待核对" &&
        !confirm("已核实旧请求及费用，允许重新发起未完成的请求？")
      )
        return;
      await api(
        live ? "pause" : x.status === "待核对" ? "reconciled" : "resume",
        { id, limit },
      );
    } catch (e) {
      alert(e.message);
    }
  };
  return (
    <>
      {" "}
      <div className="head flex">
        <div className="grow">
          <h2>
            {x.title}
            <em data-status={x.status}>{x.status}</em>
          </h2>
          <div className="flex info">
            <small>{x.settings.mode}</small>
            {x.settings.mode === "在线" && (
              <small>
                {usage ? usage.total.calls : ts.length}/{x.settings.limit} 次 ·{" "}
                {num(
                  usage
                    ? usage.total.total_tokens
                    : receipts.reduce((r, v) => r + v.total_tokens, 0),
                )}{" "}
                已回执 tokens
                {usage &&
                  ` · 有效 ${usage.effective.calls} / 废弃 ${usage.abandoned.calls}`}
              </small>
            )}
            <small>
              {x.done} / {total} 章
              {planCount > total ? ` · 全书规划 ${planCount} 章` : ""}
            </small>
            <small>{num(x.words)} 字</small>
            <small>{x.stage}</small>
            {!!x.issueSummary?.total && (
              <small className="issue-debt">
                质量债 {x.issueSummary.total}
                {x.issueSummary.blocking
                  ? ` · 阻断 ${x.issueSummary.blocking}`
                  : ""}
                {x.issueSummary.review_required
                  ? ` · 待确认 ${x.issueSummary.review_required}`
                  : ""}
                {x.issueSummary.advisory
                  ? ` · 建议 ${x.issueSummary.advisory}`
                  : ""}
              </small>
            )}
          </div>
        </div>
        <button className="outline" onClick={() => setShow(true)}>
          <SlidersHorizontal />
          设定
        </button>
        {!["已完结", "本次完成"].includes(x.status) && (
          <button className="outline" onClick={control}>
            {live ? <Pause /> : <Play />}
            {live ? "暂停" : x.status === "待核对" ? "核对后重试" : "继续"}
          </button>
        )}
        {x.done > 0 && (
          <details className="export">
            <summary>
              <Download />
              导出
            </summary>
            {["txt", "md"].map((f) => (
              <a onClick={e=>{e.currentTarget.closest("details").open=false}} key={f} href={"/api/export?id=" + id + "&format=" + f}>
                {f.toUpperCase()}
              </a>
            ))}
          </details>
        )}
      </div>
      <progress max={total} value={x.done} />
      {(err || x.reason) && <div className="problem">{err || x.reason}</div>}
    </>
  );
}
