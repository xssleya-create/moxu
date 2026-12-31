// One branch per directed fact. Grouping by subject avoids overlapping labels on dense chapters.
export function StoryGraph({ story, read }) {
  const edges = Array.isArray(story)
    ? story.filter(
        (e) =>
          Array.isArray(e) &&
          e.length === 3 &&
          e.every((item) => typeof item === "string"),
      )
    : [];
  const groups = Object.groupBy(edges, (edge) => edge[0]);
  return (
    <div className="graph relations">
      {!edges.length && <p>本章暂无已定稿的人物或物品关系。</p>}
      {Object.entries(groups).map(([subject, links]) => (
        <section key={subject} className="cluster">
          <button className="subject" onClick={read}>
            {subject}
          </button>
          <svg
            viewBox={"0 0 100 " + links.length * 80}
            preserveAspectRatio="none"
            aria-hidden
          >
            {links.map((_, i) => (
              <path
                key={i}
                vectorEffect="non-scaling-stroke"
                d={
                  "M0 " +
                  links.length * 40 +
                  " C32 " +
                  links.length * 40 +
                  " 18 " +
                  (i * 80 + 40) +
                  " 82 " +
                  (i * 80 + 40) +
                  " H100"
                }
                fill="none"
                stroke="#9383d3"
                strokeWidth="1.4"
              />
            ))}
          </svg>
          {links.map(([, verb, target], i) => (
            <button
              key={i}
              className="edge"
              onClick={read}
              title={subject + " · " + verb + " · " + target + "，查看来源章节"}
            >
              <span>{verb} →</span>
              <b>{target}</b>
            </button>
          ))}
        </section>
      ))}
    </div>
  );
}
