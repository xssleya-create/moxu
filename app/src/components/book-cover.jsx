import { useId } from "react";

function coverTitleLines(title) {
  const clean = String(title || "未命名作品")
    .replace(/^《/, "")
    .replace(/》$/, "")
    .trim();
  if (clean.length <= 7) return [clean];
  const parts = clean
    .split(/[·：:—\-]/)
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length > 1) {
    return parts.flatMap((part) => {
      if (part.length <= 8) return [part];
      const middle = Math.ceil(part.length / 2);
      return [part.slice(0, middle), part.slice(middle)];
    });
  }
  const middle = Math.ceil(clean.length / 2);
  return [clean.slice(0, middle), clean.slice(middle)];
}

function CoverArtwork({ motif }) {
  if (motif === "forge") {
    return (
      <>
        <path d="M-10 280L68 166L116 220L166 142L252 278" />
        <path d="M26 304L91 226L126 258L177 202L238 300" />
        <circle cx="176" cy="104" r="48" />
        <circle cx="176" cy="104" r="29" />
        <path d="M61 300L177 112L193 129L84 312" />
        <path d="M47 312L70 288" />
      </>
    );
  }
  if (motif === "field") {
    return (
      <>
        <circle cx="174" cy="91" r="39" />
        <path d="M-20 192C48 158 95 185 143 165C188 146 226 151 270 176" />
        <path d="M-20 226C50 194 104 219 151 198C198 177 235 184 268 205" />
        <path d="M-18 264C51 234 108 254 158 234C203 216 236 220 270 240" />
        <path d="M72 302C68 264 76 234 91 206" />
        <path d="M73 256C50 239 40 220 44 200C68 206 80 225 73 256Z" />
        <path d="M82 235C103 216 118 212 135 215C123 235 107 244 82 235Z" />
      </>
    );
  }
  if (motif === "gate") {
    return (
      <>
        <rect x="70" y="91" width="104" height="186" rx="4" />
        <rect x="87" y="108" width="70" height="169" rx="2" />
        <path d="M20 66L69 91M253 60L174 91M33 309L70 277M242 314L174 277" />
        <path d="M131 24L116 77L139 118L124 164L147 207L130 305" />
        <circle cx="111" cy="189" r="3" />
      </>
    );
  }
  if (motif === "orbit") {
    return (
      <>
        <circle cx="146" cy="157" r="82" />
        <ellipse cx="146" cy="157" rx="112" ry="38" />
        <ellipse cx="146" cy="157" rx="38" ry="112" />
        <circle cx="71" cy="95" r="7" />
        <circle cx="223" cy="222" r="5" />
        <circle cx="190" cy="67" r="3" />
        <path d="M25 269L91 220M162 292L224 246" />
      </>
    );
  }
  if (motif === "city") {
    return (
      <>
        <circle cx="183" cy="86" r="34" />
        <path d="M-6 304V214H33V174H69V238H99V148H139V212H166V184H205V130H247V305" />
        <path d="M20 193L42 167L66 190M113 165L132 130L154 166" />
        <path d="M111 253H130V291H111ZM178 219H197V291H178Z" />
      </>
    );
  }
  return (
    <>
      <path d="M-20 122C43 73 96 88 144 128C191 167 225 165 269 119" />
      <path d="M-15 170C48 119 103 137 146 176C190 216 228 211 267 174" />
      <path d="M-8 221C55 171 111 188 155 224C197 258 229 252 262 227" />
      <circle cx="180" cy="88" r="29" />
      <path d="M91 291L109 243L129 290" />
    </>
  );
}

export function BookCover({ book, variant = "thumb", className = "" }) {
  const id = useId().replace(/:/g, "");
  const cover = book?.cover || {};
  const motif = cover.motif || "ink";
  const label = cover.label || "长篇小说";
  const seed = Number(cover.seed || 0);
  const title = book?.title || "未命名作品";
  const lines = coverTitleLines(title);
  return (
    <div
      className={`book-cover cover-${variant} cover-motif-${motif} ${className}`}
      style={{
        "--cover-angle": `${132 + seed * 23}deg`,
        "--cover-shift": `${seed * 17}%`,
      }}
      role="img"
      aria-label={`《${title.replace(/^《|》$/g, "")}》封面`}
    >
      <svg
        className="cover-art"
        viewBox="0 0 240 340"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <defs>
          <radialGradient id={`${id}-glow`} cx="72%" cy="25%" r="70%">
            <stop offset="0" stopColor="currentColor" stopOpacity=".42" />
            <stop offset="1" stopColor="currentColor" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect
          x="0"
          y="0"
          width="240"
          height="340"
          fill={`url(#${id}-glow)`}
        />
        <g className="cover-lines">
          <CoverArtwork motif={motif} />
        </g>
      </svg>
      <span className="cover-grain" aria-hidden="true" />
      <span className="cover-frame" aria-hidden="true" />
      <span className="cover-copy">
        <small>{label}</small>
        <strong>
          {lines.map((line, index) => (
            <span key={`${line}-${index}`}>{line}</span>
          ))}
        </strong>
        <em>墨序 · 长篇</em>
      </span>
    </div>
  );
}
