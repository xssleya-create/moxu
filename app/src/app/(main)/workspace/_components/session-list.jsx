import { Avatar, Status } from "@/components/ui/agent";
export function SessionList({ group, select, t }) {
  const time = (v) =>
    new Date(v * 1000).toLocaleTimeString("zh-CN", { hour12: false });
  const taskRow = (r) => (
    <button
      onClick={() => select(r)}
      key={r.id}
      className={"task " + (r.id === t?.id ? "selected" : "")}
    >
      <Avatar role={r.role} />
      <div>
        <b>{r.label}</b>
        <small>
          {r.role} · {time(r.started)}
        </small>
      </div>
      <Status t={r} />
    </button>
  );
  return group.length ? (
    group.map(taskRow)
  ) : (
    <p className="empty">当前没有匹配的会话</p>
  );
}
