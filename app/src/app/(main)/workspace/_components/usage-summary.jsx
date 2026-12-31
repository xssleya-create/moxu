import { BarChart3, ChevronDown, Coins, DatabaseZap, GitCompareArrows } from "lucide-react";
import { num, safe } from "@/lib/format";

function money(value) {
  const n = Number(value || 0);
  return `¥${n.toFixed(n >= 1 ? 4 : 6)}`;
}

function percent(part, whole) {
  return whole > 0 ? `${((part / whole) * 100).toFixed(1)}%` : "0%";
}

export function UsageSummary({ x, tasks = [] }) {
  const online = x.settings?.mode === "在线";
  const summary = x.usageSummary;
  const receipts = tasks.map((t) => safe(t.usage)).filter((u) => u.total_tokens);
  const total =
    summary?.total ||
    receipts.reduce(
      (r, u) => ({
        calls: r.calls + 1,
        prompt_tokens: r.prompt_tokens + (u.prompt_tokens || 0),
        cached_tokens: r.cached_tokens + (u.prompt_cache_hit_tokens || 0),
        uncached_prompt_tokens:
          r.uncached_prompt_tokens +
          Math.max(
            0,
            (u.prompt_tokens || 0) - (u.prompt_cache_hit_tokens || 0),
          ),
        completion_tokens: r.completion_tokens + (u.completion_tokens || 0),
        reasoning_tokens: r.reasoning_tokens + (u.reasoning_tokens || 0),
        total_tokens: r.total_tokens + (u.total_tokens || 0),
        peak_cny: r.peak_cny + (u.peak_cny || 0),
      }),
      {
        calls: 0,
        prompt_tokens: 0,
        cached_tokens: 0,
        uncached_prompt_tokens: 0,
        completion_tokens: 0,
        reasoning_tokens: 0,
        total_tokens: 0,
        peak_cny: 0,
      },
    );
  const effective = summary?.effective || { ...total };
  const abandoned = summary?.abandoned || {
    calls: 0,
    total_tokens: 0,
    peak_cny: 0,
  };
  const cached = total.cached_tokens || 0;
  const prompt = total.prompt_tokens || 0;
  const done = x.done || 0;

  return (
    <details className="usage-card" open>
      <summary>
        <span>
          <BarChart3 />
          用量与费用
        </span>
        <b>{online ? `估算 ${money(total.peak_cny)}` : "本地演示 · 不计费"}</b>
        <em>
          {num(total.calls)} 次调用 · {num(total.total_tokens)} tokens
          {online && done > 0 && ` · 均章 ${money(total.peak_cny / done)}`}
        </em>
        <ChevronDown />
      </summary>
      {online ? (
        <>
          <div className="usage-metrics">
            <article>
              <Coins />
              <small>估算总费用</small>
              <b>{money(total.peak_cny)}</b>
              <em>高峰未缓存价</em>
            </article>
            <article>
              <DatabaseZap />
              <small>Tokens 总量</small>
              <b>{num(total.total_tokens)}</b>
              <em>
                输入 {num(prompt)} · 输出 {num(total.completion_tokens)}
              </em>
            </article>
            <article>
              <DatabaseZap />
              <small>缓存命中</small>
              <b>{percent(cached, prompt)}</b>
              <em>
                {num(cached)} / {num(prompt)} 输入 tokens
              </em>
            </article>
            <article>
              <GitCompareArrows />
              <small>有效 / 废弃</small>
              <b>
                {num(effective.calls)} / {num(abandoned.calls)}
              </b>
              <em>
                {money(effective.peak_cny)} / {money(abandoned.peak_cny)}
              </em>
            </article>
          </div>
          <div className="usage-foot">
            <span>
              有效路径：{num(effective.total_tokens)} tokens ·{" "}
              {money(effective.peak_cny)}
            </span>
            <span>
              废弃路径：{num(abandoned.total_tokens)} tokens ·{" "}
              {money(abandoned.peak_cny)}
            </span>
            <span>
              调用额度：{num(total.calls)} / {num(x.settings?.limit || 0)}
            </span>
            <small>
              费用为程序按高峰未缓存价格估算，缓存与实际账单以服务商为准。
            </small>
          </div>
        </>
      ) : (
        <div className="usage-offline">
          离线演示不调用模型、不计 token 费用；仍保留任务与作品流程记录。
        </div>
      )}
    </details>
  );
}
