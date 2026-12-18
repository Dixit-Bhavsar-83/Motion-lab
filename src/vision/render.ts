import mesh from "./mesh.json";
import preview from "./preview.json";
import { bounds } from "./geometry";
import type { Detection, Point, StudioOptions } from "./types";

export const SAMPLE_SIZE = { width: preview.width, height: preview.height };
const SAMPLE = { face: preview.face, hands: preview.hands } as unknown as Detection;

export function drawScene(canvas: HTMLCanvasElement, video: HTMLVideoElement | null, useVideo: boolean, detection: Detection, options: StudioOptions) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const sourceWidth = useVideo ? video?.videoWidth : SAMPLE_SIZE.width;
  const sourceHeight = useVideo ? video?.videoHeight : SAMPLE_SIZE.height;
  if (!sourceWidth || !sourceHeight) return;
  const source = useVideo ? detection : SAMPLE;
  const contain = useVideo || document.fullscreenElement === canvas.parentElement || canvas.parentElement?.classList.contains("is-expanded");
  const scale = (contain ? Math.min : Math.max)(width / sourceWidth, height / sourceHeight);
  const w = sourceWidth * scale;
  const h = sourceHeight * scale;
  const left = (width - w) / 2;
  const top = (height - h) * (contain ? 0.5 : 0.2);
  const mirrored = useVideo ? options.mirror : !options.mirror;
  const xp = (x: number) => left + (mirrored ? 1 - x : x) * w;
  const yp = (y: number) => top + y * h;

  function edges(points: readonly Point[], lines: number[][], color: string, thickness: number) {
    if (!ctx) return;
    ctx.beginPath();
    for (const [i, j] of lines) {
      const a = points[i];
      const b = points[j];
      if (!a || !b) continue;
      ctx.moveTo(xp(a[0]), yp(a[1]));
      ctx.lineTo(xp(b[0]), yp(b[1]));
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = thickness;
    ctx.stroke();
  }

  function label(points: readonly Point[], isFace: boolean) {
    if (!ctx || width < 510) return;
    const box = bounds(points);
    const isLeft = isFace ? mirrored : !mirrored;
    const sign = isLeft ? -1 : 1;
    const x = xp(isFace ? box.right : box.left) + sign * 7;
    const y = yp(box.y - (isFace ? 0.035 : 0));
    const kink = x + sign * 11;
    const end = kink + sign * 12;
    const text = isFace ? "FACE" : "HAND";
    const ink = isFace ? "#d5baff" : "#a4f0d3";
    ctx.font = "10px 'IBM Plex Mono', monospace";
    const labelWidth = ctx.measureText(text).width + 14;
    const labelLeft = isLeft ? end - labelWidth : end;
    if (labelLeft < 15 || labelLeft + labelWidth > width - 15 || y < 80 || y > height - 70) return;
    ctx.lineWidth = 0.8;
    ctx.strokeStyle = isFace ? "#a98bef99" : "#86dcb599";
    ctx.beginPath();
    ctx.moveTo(x, y + 8);
    ctx.lineTo(kink, y);
    ctx.lineTo(end, y);
    ctx.stroke();
    ctx.fillStyle = "#141023b8";
    ctx.beginPath();
    ctx.roundRect(labelLeft, y - 9, labelWidth, 18, 4);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = ink;
    ctx.textBaseline = "middle";
    ctx.fillText(text, labelLeft + 7, y + 0.3);
  }

  if (source.face && options.face) {
    const face = source.face;
    edges(face, mesh.triangles, "rgba(205, 159, 255, 0.36)", 0.63);
    edges(face, mesh.contours, "rgba(236, 210, 255, 0.82)", 0.88);
    ctx.beginPath();
    for (let i = 0; i < face.length; i += 3) {
      const [x, y] = face[i];
      ctx.moveTo(xp(x) + 0.82, yp(y));
      ctx.arc(xp(x), yp(y), 0.82, 0, 2 * Math.PI);
    }
    ctx.fillStyle = "#ead1ffc9";
    ctx.fill();
    label(face, true);
  }

  if (options.hands) {
    for (const hand of source.hands) {
      edges(hand, mesh.hand, "rgba(128, 243, 204, 0.9)", 1.55);
      ctx.fillStyle = "#c0ffe9";
      ctx.strokeStyle = "#428572";
      ctx.lineWidth = 0.7;
      for (const [x, y] of hand) {
        ctx.beginPath();
        ctx.arc(xp(x), yp(y), 2.35, 0, 2 * Math.PI);
        ctx.fill();
        ctx.stroke();
      }
      label(hand, false);
    }
  }
}