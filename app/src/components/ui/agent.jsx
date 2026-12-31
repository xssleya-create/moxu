import {
  Feather,
  BookOpen,
  LibraryBig,
  PenLine,
  UserRound,
  Activity,
  Waypoints,
  Compass,
  CircleCheck,
  Layers,
  LoaderCircle,
  Sparkles,
} from "lucide-react";
export const roleIndex = [
  "总导演",
  "编剧",
  "世界观设计师",
  "角色设计师",
  "主笔作家",
  "逻辑审查员",
  "文学编辑",
  "文风润色师",
  "记忆管理员",
];
export function Avatar({ role }) {
  const i = roleIndex.indexOf(role),
    Icon =
      [
        Compass,
        PenLine,
        Layers,
        UserRound,
        Feather,
        Waypoints,
        BookOpen,
        Sparkles,
        LibraryBig,
      ][i] || Activity;
  return (
    <i className={"avatar c" + i}>
      <Icon />
    </i>
  );
}
export function Status({ t }) {
  return t.state === "运行中" ? (
    <LoaderCircle className="spin" />
  ) : t.state === "完成" ? (
    <CircleCheck className="ok" />
  ) : (
    <span className="warn">{t.state}</span>
  );
}
