// Reconnaissance de symboles mathématiques manuscrits en pur JavaScript ($P Point-Cloud Recognizer).
//
// Avantages :
//  - 0 dépendance, ~15 Ko, < 2 ms sur téléphone, 100 % hors-ligne.
//  - Insensible à l'ordre des traits, au sens du tracé, à la taille et à la position.
//  - Apprentissage personnel (localStorage "at.customSymbols") avec bonus de distance (* 0.85)
//    pour reconnaître facilement l'écriture maladroite ou personnelle de l'utilisateur.

const NUM_POINTS = 32;
const STORE_KEY = "at.customSymbols";
const CUSTOM_BONUS = 0.85;

// Helpers compacts pour décrire les gabarits sur une grille [0..100] × [0..100]
const L = (x1, y1, x2, y2) => [[x1, y1], [x2, y2]];
const P = (...pts) => pts.map(([x, y]) => [x, y]);
function A(cx, cy, rx, ry, a0Deg, a1Deg, steps = 12) {
  const pts = [];
  for (let i = 0; i <= steps; i++) {
    const t = ((a0Deg + ((a1Deg - a0Deg) * i) / steps) * Math.PI) / 180;
    pts.push([cx + rx * Math.cos(t), cy + ry * Math.sin(t)]);
  }
  return pts;
}

// ~55 gabarits de symboles mathématiques fréquents
const RAW_TEMPLATES = [
  // Grecques minuscules
  ["α", [P([88, 30], [72, 58], [50, 78], [26, 76], [14, 56], [22, 30], [46, 26], [68, 46], [88, 76])]],
  ["β", [P([30, 92], [30, 22], [46, 10], [66, 16], [68, 36], [42, 48], [72, 58], [74, 78], [46, 86], [30, 76])]],
  ["γ", [P([18, 28], [48, 62], [54, 88], [46, 90], [44, 68], [78, 26])]],
  ["δ", [P([68, 22], [48, 12], [34, 24], [54, 42], [72, 62], [66, 84], [40, 88], [26, 72], [34, 52], [58, 48])]],
  ["ε", [A(58, 34, 24, 18, -25, -180, 8), A(58, 66, 24, 18, 180, 35, 8)]],
  ["θ", [A(50, 50, 26, 36, 0, 360, 14), L(24, 50, 76, 50)]],
  ["λ", [L(24, 18, 80, 84), L(52, 50, 20, 84)]],
  ["μ", [L(26, 92, 30, 28), P([30, 46], [34, 72], [54, 74], [70, 54], [72, 28], [72, 74], [84, 74])]],
  ["π", [L(16, 28, 84, 28), L(36, 28, 32, 82), L(64, 28, 68, 82)]],
  ["σ", [A(42, 60, 22, 22, 0, 360, 12), L(44, 38, 86, 38)]],
  ["φ", [A(50, 52, 28, 24, 0, 360, 12), L(54, 14, 46, 92)]],
  ["ω", [P([16, 34], [18, 70], [34, 78], [50, 56], [64, 78], [82, 70], [84, 34])]],
  // Grecques majuscules
  ["Δ", [P([50, 16], [16, 84], [84, 84], [50, 16])]],
  ["Θ", [A(50, 50, 34, 34, 0, 360, 14), L(30, 50, 70, 50)]],
  ["Λ", [P([18, 84], [50, 16], [82, 84])]],
  ["Π", [L(18, 22, 82, 22), L(28, 22, 28, 84), L(72, 22, 72, 84)]],
  ["Σ", [P([80, 18], [22, 18], [56, 50], [22, 82], [80, 82])]],
  ["Φ", [A(50, 50, 26, 26, 0, 360, 12), L(50, 12, 50, 88)]],
  ["Ψ", [P([20, 24], [24, 54], [50, 62], [76, 54], [80, 24]), L(50, 14, 50, 88)]],
  ["Ω", [L(16, 82, 34, 82), A(50, 50, 28, 30, 130, 410, 14), L(66, 82, 84, 82)]],
  // Opérateurs & relations
  ["±", [L(50, 16, 50, 64), L(26, 40, 74, 40), L(24, 80, 76, 80)]],
  ["×", [L(20, 20, 80, 80), L(80, 20, 20, 80)]],
  ["÷", [L(16, 50, 84, 50), A(50, 24, 5, 5, 0, 360, 6), A(50, 76, 5, 5, 0, 360, 6)]],
  ["≠", [L(18, 38, 82, 38), L(18, 62, 82, 62), L(68, 16, 32, 84)]],
  ["≈", [P([16, 42], [34, 28], [66, 50], [84, 36]), P([16, 68], [34, 54], [66, 76], [84, 62])]],
  ["≤", [P([76, 18], [22, 42], [76, 64]), L(22, 80, 76, 80)]],
  ["≥", [P([24, 18], [78, 42], [24, 64]), L(24, 80, 78, 80)]],
  ["≡", [L(18, 28, 82, 28), L(18, 50, 82, 50), L(18, 72, 82, 72)]],
  ["∞", [P([50, 50], [32, 26], [12, 50], [32, 74], [50, 50], [68, 26], [88, 50], [68, 74], [50, 50])]],
  ["+", [L(50, 18, 50, 82), L(18, 50, 82, 50)]],
  ["=", [L(18, 38, 82, 38), L(18, 62, 82, 62)]],
  ["<", [P([76, 20], [24, 50], [76, 80])]],
  [">", [P([24, 20], [76, 50], [24, 80])]],
  ["∑", [P([80, 18], [22, 18], [56, 50], [22, 82], [80, 82])]],
  ["∏", [L(18, 22, 82, 22), L(30, 22, 30, 84), L(70, 22, 70, 84)]],
  ["∫", [P([70, 16], [56, 12], [50, 26], [50, 74], [44, 88], [30, 84])]],
  ["∂", [P([34, 20], [60, 14], [76, 36], [70, 72], [44, 86], [24, 72], [32, 48], [66, 48])]],
  ["∇", [P([16, 20], [84, 20], [50, 84], [16, 20])]],
  ["√", [P([14, 54], [30, 82], [52, 18], [88, 18])]],
  // Ensembles & logique
  ["∈", [A(56, 50, 32, 30, 90, 270, 10), L(24, 50, 78, 50)]],
  ["∉", [A(56, 50, 32, 30, 90, 270, 10), L(24, 50, 78, 50), L(74, 16, 28, 84)]],
  ["⊂", [A(58, 50, 32, 28, 90, 270, 10)]],
  ["∪", [P([20, 20], [22, 62], [50, 84], [78, 62], [80, 20])]],
  ["∩", [P([20, 84], [22, 42], [50, 18], [78, 42], [80, 84])]],
  ["∅", [A(50, 50, 28, 28, 0, 360, 14), L(20, 84, 80, 16)]],
  ["∀", [P([16, 18], [50, 84], [84, 18]), L(32, 54, 68, 54)]],
  ["∃", [L(24, 20, 74, 20), L(74, 20, 74, 80), L(24, 80, 74, 80), L(30, 50, 74, 50)]],
  ["¬", [P([18, 40], [80, 40], [80, 72])]],
  ["∧", [P([18, 80], [50, 22], [82, 80])]],
  ["∨", [P([18, 22], [50, 80], [82, 22])]],
  ["ℝ", [L(24, 16, 24, 84), L(36, 16, 36, 84), P([24, 16], [68, 20], [70, 44], [36, 50]), L(44, 50, 78, 84)]],
  ["ℕ", [L(22, 84, 22, 16), L(26, 16, 74, 84), L(34, 16, 78, 80), L(78, 16, 78, 84)]],
  ["ℤ", [L(20, 20, 80, 20), L(76, 20, 22, 80), L(82, 24, 30, 80), L(20, 80, 80, 80)]],
  // Flèches
  ["→", [L(14, 50, 86, 50), P([64, 28], [86, 50], [64, 72])]],
  ["←", [L(86, 50, 14, 50), P([36, 28], [14, 50], [36, 72])]],
  ["↔", [L(14, 50, 86, 50), P([34, 30], [14, 50], [34, 70]), P([66, 30], [86, 50], [66, 70])]],
  ["⇒", [L(14, 38, 72, 38), L(14, 62, 72, 62), P([62, 22], [88, 50], [62, 78])]],
  ["⇔", [L(28, 38, 72, 38), L(28, 62, 72, 62), P([38, 22], [12, 50], [38, 78]), P([62, 22], [88, 50], [62, 78])]],
  ["↑", [L(50, 86, 50, 14), P([28, 36], [50, 14], [72, 36])]],
  ["↓", [L(50, 14, 50, 86), P([28, 64], [50, 86], [72, 64])]],
];

function dist(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function pathLength(points) {
  let d = 0;
  for (let i = 1; i < points.length; i++) {
    if (points[i].id === points[i - 1].id) d += dist(points[i - 1], points[i]);
  }
  return d;
}

function resample(points, n = NUM_POINTS) {
  const len = pathLength(points);
  if (len < 1e-6) {
    return Array.from({ length: n }, () => ({ x: points[0].x, y: points[0].y, id: 0 }));
  }
  const interval = len / (n - 1);
  let D = 0;
  const src = points.map((p) => ({ ...p }));
  const out = [src[0]];
  for (let i = 1; i < src.length; i++) {
    if (src[i].id !== src[i - 1].id) continue;
    const d = dist(src[i - 1], src[i]);
    if (D + d >= interval) {
      const t = (interval - D) / d;
      const q = {
        x: src[i - 1].x + t * (src[i].x - src[i - 1].x),
        y: src[i - 1].y + t * (src[i].y - src[i - 1].y),
        id: src[i].id,
      };
      out.push(q);
      src.splice(i, 0, q);
      D = 0;
    } else {
      D += d;
    }
  }
  while (out.length < n) out.push({ ...src[src.length - 1] });
  return out.slice(0, n);
}

function scale(points) {
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const p of points) {
    minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
    minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
  }
  const size = Math.max(maxX - minX, maxY - minY, 1e-6);
  return points.map((p) => ({ x: (p.x - minX) / size, y: (p.y - minY) / size, id: p.id }));
}

function translateToOrigin(points) {
  let cx = 0, cy = 0;
  for (const p of points) { cx += p.x; cy += p.y; }
  cx /= points.length; cy /= points.length;
  return points.map((p) => ({ x: p.x - cx, y: p.y - cy, id: p.id }));
}

function toFlatPoints(strokes) {
  const pts = [];
  strokes.forEach((stroke, id) => {
    for (const p of stroke) {
      const x = Array.isArray(p) ? p[0] : p.x;
      const y = Array.isArray(p) ? p[1] : p.y;
      pts.push({ x, y, id });
    }
  });
  return pts;
}

export function normalize(strokes) {
  const flat = toFlatPoints(strokes);
  if (!flat.length) return [];
  return translateToOrigin(scale(resample(flat, NUM_POINTS)));
}

function cloudDistance(pts1, pts2, start) {
  const matched = new Uint8Array(pts1.length);
  let sum = 0;
  let i = start;
  do {
    let best = Infinity;
    let index = -1;
    for (let j = 0; j < pts2.length; j++) {
      if (matched[j]) continue;
      const d = dist(pts1[i], pts2[j]);
      if (d < best) { best = d; index = j; }
    }
    if (index >= 0) matched[index] = 1;
    const weight = 1 - ((i - start + pts1.length) % pts1.length) / pts1.length;
    sum += weight * best;
    i = (i + 1) % pts1.length;
  } while (i !== start);
  return sum;
}

function greedyCloudMatch(pts1, pts2) {
  const step = Math.floor(Math.pow(pts1.length, 0.5)) || 1;
  let min = Infinity;
  for (let i = 0; i < pts1.length; i += step) {
    min = Math.min(min, cloudDistance(pts1, pts2, i), cloudDistance(pts2, pts1, i));
  }
  return min;
}

const BUILTIN_TEMPLATES = RAW_TEMPLATES.map(([glyph, strokes]) => ({
  glyph,
  points: normalize(strokes),
  custom: false,
}));

function loadCustom() {
  try {
    if (typeof localStorage === "undefined") return [];
    const raw = JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
    if (!Array.isArray(raw)) return [];
    return raw.filter((x) => x && typeof x.glyph === "string" && Array.isArray(x.points) && x.points.length === NUM_POINTS)
      .map((x) => ({ glyph: x.glyph, points: x.points, custom: true }));
  } catch (_) {
    return [];
  }
}

let customTemplates = loadCustom();

function saveCustom() {
  try {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(STORE_KEY, JSON.stringify(customTemplates.map(({ glyph, points }) => ({ glyph, points }))));
  } catch (_) {}
}

export function addCustomTemplate(glyph, strokes) {
  const points = normalize(strokes);
  if (!points.length || !glyph) return false;
  customTemplates.push({ glyph, points, custom: true });
  saveCustom();
  return true;
}

export function clearCustomTemplates() {
  customTemplates = [];
  saveCustom();
}

export function customCount() {
  return customTemplates.length;
}

/** Retourne les topK meilleurs symboles { glyph, score, dist, custom }. */
export function recognize(strokes, topK = 5) {
  const candidate = normalize(strokes);
  if (!candidate.length) return [];
  const bestByGlyph = new Map();
  const all = [...customTemplates, ...BUILTIN_TEMPLATES];
  for (const tpl of all) {
    const d = greedyCloudMatch(candidate, tpl.points) * (tpl.custom ? CUSTOM_BONUS : 1);
    const prev = bestByGlyph.get(tpl.glyph);
    if (!prev || d < prev.dist) {
      bestByGlyph.set(tpl.glyph, { glyph: tpl.glyph, dist: d, custom: tpl.custom });
    }
  }
  const ranked = [...bestByGlyph.values()].sort((a, b) => a.dist - b.dist).slice(0, topK);
  const maxD = 8.0;
  return ranked.map((r) => ({
    glyph: r.glyph,
    dist: r.dist,
    custom: r.custom,
    score: Math.max(0, Math.min(1, 1 - r.dist / maxD)),
  }));
}
