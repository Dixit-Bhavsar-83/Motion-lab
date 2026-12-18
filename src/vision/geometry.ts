import type { Detection, Point } from "./types";

export function bounds(points: readonly Point[]) {
  let left = 1;
  let right = 0;
  let top = 1;
  let bottom = 0;
  for (const [x, y] of points) {
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  return { left, right, top, bottom, width: right - left, height: bottom - top, x: (left + right) / 2, y: (top + bottom) / 2 };
}

export function distance(a: Point, b: Point) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}

export function nearestHand(hand: readonly Point[], hands: Detection["hands"]) {
  let closest: readonly Point[] | undefined;
  let minimum = 0.19;
  for (const candidate of hands) {
    const delta = distance(hand[0], candidate[0]);
    if (delta < minimum) {
      closest = candidate;
      minimum = delta;
    }
  }
  return closest;
}

function smooth(next: readonly Point[], previous?: readonly Point[] | null): readonly Point[] {
  if (previous?.length !== next.length) return next;
  return next.map((point, index) => {
    const prior = previous[index];
    const weight = Math.min(0.91, 0.36 + distance(point, prior) * 16);
    return [
      prior[0] + (point[0] - prior[0]) * weight,
      prior[1] + (point[1] - prior[1]) * weight,
      prior[2] + (point[2] - prior[2]) * weight,
    ];
  });
}

export function smoothDetection(next: Detection, previous: Detection): Detection {
  return {
    face: next.face ? smooth(next.face, previous.face) : null,
    hands: next.hands.map((hand) => smooth(hand, nearestHand(hand, previous.hands))),
  };
}

export class FaceGate {
  private anchor: ReturnType<typeof bounds> | null = null;
  private stableSince = 0;
  private lastCheck = 0;

  reset() {
    this.anchor = null;
    this.lastCheck = 0;
  }

  check(face: Detection["face"], now: number) {
    if (!face?.length) {
      this.reset();
      return "Waiting for a face";
    }
    const box = bounds(face);
    if (box.left < 0.025 || box.right > 0.975 || box.top < 0.03 || box.bottom > 0.97) {
      this.reset();
      return "Center your face in the frame";
    }
    if (box.width < 0.1 || box.height < 0.18) {
      this.reset();
      return "Move a little closer";
    }
    // Anchor to the start of the hold so a slow head movement cannot accumulate unnoticed.
    if (!this.anchor || now - this.lastCheck > 650 ||
        Math.hypot(box.x - this.anchor.x, box.y - this.anchor.y) > 0.03 ||
        Math.abs(box.height - this.anchor.height) > 0.055) {
      this.anchor = box;
      this.stableSince = now;
    }
    this.lastCheck = now;
    return now - this.stableSince >= 650 ? "Ready" : "Hold still for a moment";
  }
}