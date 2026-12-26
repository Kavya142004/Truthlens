import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { isActive, percent, verdicts, type Analysis } from "../lib/analyses";
import { Badge, cx } from "./ui";

export function VerdictBadge({ analysis }: { analysis: Analysis }) {
  if (isActive(analysis)) return <Badge tone="accent">Checking</Badge>;
  if (analysis.status === "failed" || !analysis.verdict)
    return <Badge>Failed</Badge>;
  const verdict = verdicts[analysis.verdict];
  return <Badge tone={verdict.tone}>{verdict.text}</Badge>;
}

/** Pictures are private, so they are loaded with the access token and not with a plain URL. */
export function PrivateImage({
  path,
  alt,
  className,
}: {
  path: string;
  alt: string;
  className?: string;
}) {
  const picture = useQuery({
    queryKey: ["picture", path],
    queryFn: () => api.blob(path),
    staleTime: Infinity,
  });
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!picture.data) return;
    const objectUrl = URL.createObjectURL(picture.data);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [picture.data]);
  if (!url) return <div className={cx("bg-hover", className)} />;
  return <img src={url} alt={alt} className={className} />;
}

/** Shows the probability between "real" and "fake" and the zone where we do not decide. */
export function ProbabilityScale({
  probability,
  limits,
}: {
  probability: number;
  limits: { fake: number; real: number };
}) {
  return (
    <div>
      <div
        role="img"
        aria-label={`Probability of fake: ${percent(probability)}`}
        className="relative h-4 rounded-full"
        style={{
          background: `linear-gradient(to right,
            var(--success-soft) ${percent(limits.real)},
            var(--warning-soft) ${percent(limits.real)} ${percent(limits.fake)},
            var(--danger-soft) ${percent(limits.fake)})`,
        }}
      >
        <span
          className="absolute top-1/2 h-7 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ink ring-2 ring-surface"
          style={{
            left: `clamp(4px, ${percent(probability, 1)}, calc(100% - 4px))`,
          }}
        />
      </div>
      <div className="mt-2.5 flex justify-between text-sm text-muted">
        <span>No signs</span>
        <span>Fake</span>
      </div>
    </div>
  );
}
