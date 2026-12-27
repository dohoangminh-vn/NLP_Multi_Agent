/* Pure inline SVG charts (zero external CDN dependency) */

const BLOOM_ORDER = ['Nhớ', 'Hiểu', 'Vận dụng', 'Phân tích', 'Đánh giá', 'Sáng tạo'];

export function renderDonutSVG(basic, standard, advanced, size = 104) {
  const r = 38;
  const c = 2 * Math.PI * r;
  const sum = basic + standard + advanced || 1;
  const segs = [
    { val: basic / sum, color: 'var(--tier-basic)' },
    { val: standard / sum, color: 'var(--tier-standard)' },
    { val: advanced / sum, color: 'var(--tier-advanced)' },
  ];
  let offset = 0;
  const circles = segs
    .map((s) => {
      const dash = s.val * c;
      const html = `<circle cx="50" cy="50" r="${r}" fill="none" stroke="${s.color}" stroke-width="13" stroke-dasharray="${dash.toFixed(2)} ${c.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 50 50)" />`;
      offset += dash;
      return html;
    })
    .join('');
  return `
    <svg viewBox="0 0 100 100" width="${size}" height="${size}" aria-label="Biểu đồ tỉ lệ phân hóa lớp">
      <circle cx="50" cy="50" r="${r}" fill="none" stroke="var(--surface-muted)" stroke-width="13" />
      ${circles}
      <text x="50" y="48" text-anchor="middle" font-size="13" font-weight="700" fill="var(--text)">100%</text>
      <text x="50" y="61" text-anchor="middle" font-size="8.5" fill="var(--text-3)">3 nhóm</text>
    </svg>
  `;
}

export function renderBloomGroupedBarSVG(targetDist = {}, actualDist = {}) {
  const w = 620;
  const h = 230;
  const padL = 42;
  const padB = 38;
  const padT = 22;
  const plotW = w - padL - 20;
  const plotH = h - padT - padB;
  const maxVal = Math.max(
    0.45,
    ...BLOOM_ORDER.map((k) => Math.max(Number(targetDist[k] || 0), Number(actualDist[k] || 0))),
  );
  const yMax = Math.ceil(maxVal * 10) / 10;
  const groupW = plotW / BLOOM_ORDER.length;
  const barW = Math.min(26, groupW * 0.34);

  const ticks = [0, 0.25, 0.5, 0.75, 1]
    .map((f) => {
      const val = yMax * f;
      const y = padT + plotH - f * plotH;
      return `
        <line x1="${padL}" y1="${y}" x2="${w - 16}" y2="${y}" stroke="var(--border)" stroke-dasharray="${f === 0 ? '' : '3,3'}" />
        <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--text-3)">${Math.round(val * 100)}%</text>
      `;
    })
    .join('');

  const bars = BLOOM_ORDER.map((lvl, i) => {
    const tVal = Number(targetDist[lvl] || 0);
    const aVal = Number(actualDist[lvl] || 0);
    const gx = padL + i * groupW + groupW / 2;
    const tH = (tVal / yMax) * plotH;
    const aH = (aVal / yMax) * plotH;
    return `
      <rect x="${gx - barW - 2}" y="${padT + plotH - tH}" width="${barW}" height="${Math.max(0, tH)}" rx="4" fill="#93c5fd">
        <title>Mục tiêu ${lvl}: ${(tVal * 100).toFixed(1)}%</title>
      </rect>
      <text x="${gx - barW / 2 - 2}" y="${padT + plotH - tH - 5}" text-anchor="middle" font-size="10" fill="var(--text-2)">${Math.round(tVal * 100)}%</text>
      <rect x="${gx + 2}" y="${padT + plotH - aH}" width="${barW}" height="${Math.max(0, aH)}" rx="4" fill="#4f46e5">
        <title>Thực tế ${lvl}: ${(aVal * 100).toFixed(1)}%</title>
      </rect>
      <text x="${gx + barW / 2 + 2}" y="${padT + plotH - aH - 5}" text-anchor="middle" font-size="10" font-weight="600" fill="var(--ai)">${Math.round(aVal * 100)}%</text>
      <text x="${gx}" y="${h - 14}" text-anchor="middle" font-size="11.5" font-weight="500" fill="var(--text)">${lvl}</text>
    `;
  }).join('');

  return `
    <div style="overflow-x:auto">
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;max-width:${w}px;height:auto" role="img" aria-label="Biểu đồ so sánh phân bố Bloom mục tiêu và thực tế">
        ${ticks}
        ${bars}
      </svg>
      <div style="display:flex;gap:16px;font-size:12px;color:var(--text-2);margin-top:4px">
        <span><span class="dot" style="background:#93c5fd"></span>Mục tiêu theo hồ sơ lớp</span>
        <span><span class="dot" style="background:#4f46e5"></span>Thực tế kế hoạch bài dạy</span>
      </div>
    </div>
  `;
}

function toRoundedPercents(dist = {}) {
  const vals = BLOOM_ORDER.map((lvl) => Math.max(0, Number(dist[lvl] || 0) * 100));
  const total = vals.reduce((a, b) => a + b, 0);
  if (total <= 0) return BLOOM_ORDER.map(() => 0);
  const scaled = vals.map((v) => (v / total) * 100);
  const floors = scaled.map((v) => Math.floor(v));
  let rem = 100 - floors.reduce((a, b) => a + b, 0);
  const order = scaled
    .map((v, i) => ({ i, frac: v - floors[i] }))
    .sort((a, b) => b.frac - a.frac);
  for (let k = 0; k < rem && k < order.length; k += 1) floors[order[k].i] += 1;
  return floors;
}

export function renderSingleBloomBarSVG(targetDist = {}) {
  const pcts = toRoundedPercents(targetDist);
  const rows = BLOOM_ORDER.map((lvl, i) => {
    const pct = pcts[i];
    return `
      <div style="display:grid;grid-template-columns:72px 1fr 38px;align-items:center;gap:8px;font-size:12px;margin-bottom:5px">
        <span style="color:var(--text-2)">${lvl}</span>
        <div style="height:8px;background:var(--surface-muted);border-radius:999px;overflow:hidden">
          <div style="height:100%;width:${Math.min(100, pct * 1.6)}%;background:var(--ai);border-radius:999px"></div>
        </div>
        <span style="text-align:right;font-weight:600;color:var(--text)">${pct}%</span>
      </div>
    `;
  }).join('');
  return `<div>${rows}</div>`;
}
