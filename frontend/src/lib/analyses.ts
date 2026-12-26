import type { Tone } from "../components/ui";

export type Verdict = "likely_fake" | "uncertain" | "likely_real" | "no_face";

export type Analysis = {
  id: string;
  kind: "image" | "video";
  filename: string;
  status: "queued" | "running" | "completed" | "failed";
  error: string | null;
  created_at: string;
  finished_at: string | null;
  verdict: Verdict | null;
  probability: number | null;
  feedback: "correct" | "wrong" | null;
};

export type Face = {
  id: string;
  seconds: number;
  scene: number;
  probability: number;
  detection_score: number;
  box: [number, number, number, number];
};

export type AnalysisDetail = Analysis & {
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  frames_checked: number;
  file_info: { name: string; value: string; warning: boolean }[];
  feedback_note: string;
  faces: Face[];
  delete_after: string;
};

type Scores = {
  pictures: number;
  accuracy: number;
  precision: number;
  recall: number;
  roc_auc: number;
};
export type Kind =
  "swapped" | "generated" | "edited" | "swapped_real" | "portraits_real";
type Share = {
  pictures: number;
  likely_fake: number;
  likely_real: number;
  more_than_half: number;
};

export type ModelCard = {
  version: string;
  limits: { fake: number; real: number };
  training_pictures: number;
  test: Scores & { decided: number; accuracy_when_decided: number };
  saved_again: Record<string, Scores>;
  by_kind: Record<Kind, Share>;
  first_step: Record<Kind, Share>;
  second_step: Record<Kind, Share>;
  third_step: Record<Kind, Share>;
  own_edits: number;
  roc: [number, number][];
  calibration: { predicted: number; actual: number }[];
};

export const verdicts: Record<
  Verdict,
  { text: string; tone: Tone; color: string }
> = {
  likely_fake: { text: "Likely fake", tone: "danger", color: "var(--danger)" },
  uncertain: { text: "Not certain", tone: "warning", color: "var(--warning)" },
  likely_real: {
    text: "No signs found",
    tone: "success",
    color: "var(--series-3)",
  },
  no_face: {
    text: "No face found",
    tone: "neutral",
    color: "var(--line-strong)",
  },
};

export const isActive = (analysis: Analysis | undefined) =>
  analysis?.status === "queued" || analysis?.status === "running";

export const percent = (value: number, digits = 0) =>
  `${(value * 100).toFixed(digits)}%`;
