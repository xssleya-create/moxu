import { safe, num } from "@/lib/format";
import { Output } from "@/components/ui/output";
export function Reader({
  cn,
  entry,
  writer,
  body,
  pane,
  scroll,
  page,
  mem,
  meta,
}) {
  return (
    <>
      <div className="toolbar flex">
        <b>
          {cn ? "第" + cn + "章　" + (entry?.title || "创作中") : "全书规划"}
        </b>
        {!!cn && (
          <small className="right">
            {entry
              ? "已定稿"
              : writer?.state === "完成"
                ? "审校中"
                : writer?.label || "准备中"}{" "}
            · {num(body?.replace(/\s/g, "").length || 0)} 字
          </small>
        )}
      </div>
      <div className="paper" ref={pane} onScroll={scroll}>
        {cn ? (
          <>
            <div className="prose">{body || "等待正文…"}</div>
            {page && (
              <details>
                <summary>本章记忆</summary>
                <Output v={mem} />
              </details>
            )}
          </>
        ) : (
          meta.map((r) => (
            <div key={r.id}>
              <h3>{r.label}</h3>
              <Output v={safe(r.output, r.output)} />
            </div>
          ))
        )}
      </div>
    </>
  );
}
