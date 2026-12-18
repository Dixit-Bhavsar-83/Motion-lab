export type Point = readonly [x: number, y: number, z: number];

export type Detection = {
  face: readonly Point[] | null;
  hands: readonly (readonly Point[])[];
};

export type TrackingOptions = { face: boolean; hands: boolean };
export type StudioOptions = TrackingOptions & { auto: boolean; mirror: boolean };
export type CameraPhase = "idle" | "requesting" | "loading" | "live" | "error";
export type Engine = "python" | "browser";

export type Readout = {
  face: boolean;
  hands: number;
  faceMoving: boolean;
  handsMoving: boolean;
};

export type Photo = { url: string; blob: Blob; name: string; time: Date };

export const EMPTY_DETECTION: Detection = { face: null, hands: [] };
export const EMPTY_READOUT: Readout = { face: false, hands: 0, faceMoving: false, handsMoving: false };
export const PHOTO_LIMIT = 5;