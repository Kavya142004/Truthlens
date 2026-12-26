import { useMutation } from "@tanstack/react-query";
import { ImageUp, Video } from "lucide-react";
import { useEffect, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  Button,
  Card,
  Checkbox,
  cx,
  FormError,
  PageHeader,
} from "../components/ui";
import { api } from "../lib/api";
import type { Analysis } from "../lib/analyses";

const ACCEPT =
  "image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm,video/x-msvideo";

export function CheckPage() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [dragging, setDragging] = useState(false);
  const [permission, setPermission] = useState(false);
  const start = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("file", file as File);
      form.append("permission", String(permission));
      return api.post<Analysis>("/analyses", form);
    },
    onSuccess: (analysis) => navigate(`/app/analyses/${analysis.id}`),
  });

  useEffect(() => {
    if (!file?.type.startsWith("image/")) return setPreview("");
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function choose(chosen: File | undefined) {
    if (chosen) setFile(chosen);
    start.reset();
  }
  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Check a file"
        subtitle="Choose a photo or a short video that shows a face."
      />
      <Card>
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cx(
            "flex min-h-72 cursor-pointer flex-col items-center justify-center gap-3 rounded-card border-2 border-dashed p-6 text-center",
            "focus-within:outline-2 focus-within:outline-focus",
            dragging
              ? "border-accent bg-accent-soft"
              : "border-line-strong hover:bg-hover",
          )}
        >
          {preview ? (
            <img
              src={preview}
              alt="Chosen file"
              className="max-h-72 rounded-lg"
            />
          ) : file ? (
            <Video className="size-10 text-accent-ink" strokeWidth={1.5} />
          ) : (
            <ImageUp className="size-10 text-accent-ink" strokeWidth={1.5} />
          )}
          <span className="font-semibold">
            {file ? file.name : "Drop a file here or click to choose"}
          </span>
          <span className="text-sm text-muted">
            {file
              ? `${(file.size / 1024 / 1024).toFixed(1)} MB. Click to choose another one.`
              : "JPG, PNG or WebP up to 10 MB. MP4, MOV, WebM or AVI up to 50 MB and 3 minutes."}
          </span>
          <input
            type="file"
            aria-label="Photo or video"
            accept={ACCEPT}
            className="sr-only"
            onChange={(e) => choose(e.target.files?.[0])}
          />
        </label>
        <div className="mt-5 space-y-5">
          <Checkbox
            label="I am allowed to use this file"
            hint="It shows me, it is public, or the person agreed. Only you can see it here, and it is deleted after 30 days."
            checked={permission}
            onChange={(e) => setPermission(e.target.checked)}
          />
          <FormError>{start.error?.message}</FormError>
          <Button
            loading={start.isPending}
            disabled={!file || !permission}
            onClick={() => start.mutate()}
          >
            Check this file
          </Button>
        </div>
      </Card>
    </div>
  );
}
