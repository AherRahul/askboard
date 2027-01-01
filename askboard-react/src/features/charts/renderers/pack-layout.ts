/**
 * Circle packing without a library: circles of given radii placed side by side with none overlapping
 * (the front-chain method of Wang, Wang, Dai and Wang, "Visualization of large hierarchical data by circle
 * packing", 2006, the method d3-hierarchy uses), and the smallest circle around a set of circles.
 *
 * Circles are placed one by one, largest first, tangent to two circles on the "front chain" (the outer
 * ring of circles placed so far), at the pair closest to the centre; a candidate that would overlap the
 * chain moves the pair along the chain instead. The enclosing circle is found from points sampled on
 * every circle's rim with Welzl's method, then widened by the largest sampling error, so it never cuts
 * a circle.
 */

export interface ICircle {
  x: number;
  y: number;
  r: number;
}

interface IChainNode {
  circle: ICircle;
  next: IChainNode;
  previous: IChainNode;
}

/** Puts `c` against both `a` and `b` (tangent to each), on the left of the line from a to b. */
function placeBeside(b: ICircle, a: ICircle, c: ICircle): void {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const d2 = dx * dx + dy * dy;
  if (!d2) {
    c.x = a.x + c.r;
    c.y = a.y;
    return;
  }
  const a2 = (a.r + c.r) ** 2;
  const b2 = (b.r + c.r) ** 2;
  if (a2 > b2) {
    const x = (d2 + b2 - a2) / (2 * d2);
    const y = Math.sqrt(Math.max(0, b2 / d2 - x * x));
    c.x = b.x - x * dx - y * dy;
    c.y = b.y - x * dy + y * dx;
  } else {
    const x = (d2 + a2 - b2) / (2 * d2);
    const y = Math.sqrt(Math.max(0, a2 / d2 - x * x));
    c.x = a.x + x * dx - y * dy;
    c.y = a.y + x * dy + y * dx;
  }
}

function overlaps(a: ICircle, b: ICircle): boolean {
  const dr = a.r + b.r - 1e-6;
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  return dr > 0 && dr * dr > dx * dx + dy * dy;
}

/** How far from the origin the meeting point of a chain node and its successor is (squared). */
function distanceOfPair(node: IChainNode): number {
  const a = node.circle;
  const b = node.next.circle;
  const ab = a.r + b.r;
  const x = (a.x * b.r + b.x * a.r) / ab;
  const y = (a.y * b.r + b.y * a.r) / ab;
  return x * x + y * y;
}

function link(circle: ICircle): IChainNode {
  const node = { circle } as IChainNode;
  node.next = node;
  node.previous = node;
  return node;
}

/**
 * Places `circles` (their `r` set) side by side around the origin, in the order given, and returns the
 * radius of the smallest circle around them, centred on the origin (the circles are moved to centre it).
 */
export function packSiblings(circles: ICircle[]): number {
  const n = circles.length;
  if (n === 0) return 0;
  const a = circles[0];
  a.x = 0;
  a.y = 0;
  if (n === 1) return a.r;
  const b0 = circles[1];
  a.x = -b0.r;
  b0.x = a.r;
  b0.y = 0;
  // Two circles side by side already sit centred on the origin: they span -(a.r + b.r) to a.r + b.r.
  if (n === 2) return a.r + b0.r;
  placeBeside(b0, a, circles[2]);
  let na = link(a);
  let nb = link(b0);
  let nc = link(circles[2]);
  na.next = nc.previous = nb;
  nb.next = na.previous = nc;
  nc.next = nb.previous = na;

  for (let i = 3; i < n; i += 1) {
    const c = circles[i];
    placeBeside(na.circle, nb.circle, c);
    nc = link(c);
    // The nearest circle on the chain that the new one overlaps, looking both ways along the chain.
    let j = nb.next;
    let k = na.previous;
    let sj = nb.circle.r;
    let sk = na.circle.r;
    let retry = false;
    do {
      if (sj <= sk) {
        if (overlaps(j.circle, c)) {
          nb = j;
          na.next = nb;
          nb.previous = na;
          retry = true;
          break;
        }
        sj += j.circle.r;
        j = j.next;
      } else {
        if (overlaps(k.circle, c)) {
          na = k;
          na.next = nb;
          nb.previous = na;
          retry = true;
          break;
        }
        sk += k.circle.r;
        k = k.previous;
      }
    } while (j !== k.next);
    if (retry) {
      i -= 1;
      continue;
    }
    // It fits: insert it between a and b, then move to the pair nearest the centre.
    nc.previous = na;
    nc.next = nb;
    na.next = nc;
    nb.previous = nc;
    nb = nc;
    let best = distanceOfPair(na);
    let node = nc.next;
    while (node !== nb) {
      const score = distanceOfPair(node);
      if (score < best) {
        na = node;
        best = score;
      }
      node = node.next;
    }
    nb = na.next;
  }

  const around = encloseCircles(circles);
  for (const circle of circles) {
    circle.x -= around.x;
    circle.y -= around.y;
  }
  return around.r;
}

// ── The smallest enclosing circle ───────────────────────────────────────────────────────────────

interface IPoint {
  x: number;
  y: number;
}

function contains(circle: ICircle, point: IPoint): boolean {
  const dx = point.x - circle.x;
  const dy = point.y - circle.y;
  return dx * dx + dy * dy <= circle.r * circle.r * (1 + 1e-9) + 1e-9;
}

function fromTwo(a: IPoint, b: IPoint): ICircle {
  const x = (a.x + b.x) / 2;
  const y = (a.y + b.y) / 2;
  return { x, y, r: Math.hypot(a.x - x, a.y - y) };
}

function fromThree(a: IPoint, b: IPoint, c: IPoint): ICircle {
  const d = 2 * (a.x * (b.y - c.y) + b.x * (c.y - a.y) + c.x * (a.y - b.y));
  if (Math.abs(d) < 1e-12) {
    // In a line: the widest pair spans them all.
    const pairs = [fromTwo(a, b), fromTwo(a, c), fromTwo(b, c)];
    return pairs.reduce((best, item) => (item.r > best.r ? item : best));
  }
  const a2 = a.x * a.x + a.y * a.y;
  const b2 = b.x * b.x + b.y * b.y;
  const c2 = c.x * c.x + c.y * c.y;
  const x = (a2 * (b.y - c.y) + b2 * (c.y - a.y) + c2 * (a.y - b.y)) / d;
  const y = (a2 * (c.x - b.x) + b2 * (a.x - c.x) + c2 * (b.x - a.x)) / d;
  return { x, y, r: Math.hypot(a.x - x, a.y - y) };
}

/** A fixed shuffle (so the same circles always give the same answer, and Welzl's method stays fast). */
function shuffled<T>(items: T[]): T[] {
  const out = [...items];
  let seed = 1;
  for (let i = out.length - 1; i > 0; i -= 1) {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    const j = Math.floor((seed / 4294967296) * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** The smallest circle around some points (Welzl's method, written as loops). */
export function enclosePoints(points: IPoint[]): ICircle {
  const list = shuffled(points);
  if (list.length === 0) return { x: 0, y: 0, r: 0 };
  let circle: ICircle = { x: list[0].x, y: list[0].y, r: 0 };
  for (let i = 1; i < list.length; i += 1) {
    if (contains(circle, list[i])) continue;
    circle = { x: list[i].x, y: list[i].y, r: 0 };
    for (let j = 0; j < i; j += 1) {
      if (contains(circle, list[j])) continue;
      circle = fromTwo(list[i], list[j]);
      for (let k = 0; k < j; k += 1) {
        if (!contains(circle, list[k])) circle = fromThree(list[i], list[j], list[k]);
      }
    }
  }
  return circle;
}

const RIM_POINTS = 36;
/** How far a rim between two samples bulges past their chord, as a share of the radius. */
const RIM_ERROR = 1 - Math.cos(Math.PI / RIM_POINTS);

/** The smallest circle around some circles (within a hair: never smaller than needed). */
export function encloseCircles(circles: ICircle[]): ICircle {
  if (circles.length === 1) return { ...circles[0] };
  const points: IPoint[] = [];
  let largest = 0;
  for (const circle of circles) {
    largest = Math.max(largest, circle.r);
    for (let k = 0; k < RIM_POINTS; k += 1) {
      const angle = (k / RIM_POINTS) * Math.PI * 2;
      points.push({ x: circle.x + Math.cos(angle) * circle.r, y: circle.y + Math.sin(angle) * circle.r });
    }
  }
  const around = enclosePoints(points);
  return { ...around, r: around.r + largest * RIM_ERROR };
}
