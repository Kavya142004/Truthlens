import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { PrivateImage, ProbabilityScale } from "../components/AnalysisParts";
import { LineChart } from "../components/charts";
import { useToast } from "../components/toast";
import {
  Button,
  Card,
  cx,
  ErrorState,
  Input,
  Modal,
  PageHeader,
  QueryState,
  Spinner,
} from "../components/ui";
import { api } from "../lib/api";
import {
  isActive,
  percent,
  verdicts,
  type AnalysisDetail,
  type Face,
  type ModelCard,
  type Verdict,
} from "../lib/analyses";
import { formatDate, formatDateTime } from "../lib/format";

const explanations: Record<Verdict, string> = {
  likely_fake:
    "The face looks like the manipulated faces the model learned from. This is strong evidence, but not proof.",
  uncertain:
    "The model cannot decide. Look for the original source of the file.",
  likely_real:
    "The model found no traces of a manipulation that it knows. It can miss new kinds of fakes.",
  no_face:
    "The model only judges faces, and none was found. Try a picture where a face is larger.",
};

export function AnalysisPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const toast = useToast();
  const [deleting, setDeleting] = useState(false);
  const [selectedId, setSelectedId] = useState("");
  const analysis = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api.get<AnalysisDetail>(`/analyses/${id}`),
    refetchInterval: (q) => (isActive(q.state.data) ? 800 : false),
  });
  const card = useQuery({
    queryKey: ["model-card"],
    queryFn: () => api.get<ModelCard>("/model-card"),
    staleTime: Infinity,
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/analyses/${id}`),
    onSuccess: () => {
      client.invalidateQueries();
      navigate("/app/analyses");
    },
    onError: toast.error,
  });

  return (
    <QueryState query={analysis}>
      {(data) => {
        // Start with the most suspicious face.
        const worst = [...data.faces].sort(
          (a, b) => b.probability - a.probability,
        )[0];
        const selected = data.faces.find((f) => f.id === selectedId) ?? worst;
        return (
          <>
            <PageHeader
              title={data.filename}
              subtitle={`Checked ${formatDateTime(data.created_at)}`}
            >
              <Button variant="secondary" onClick={() => setDeleting(true)}>
                <Trash2 className="size-4" /> Delete
              </Button>
            </PageHeader>
            {isActive(data) && (
              <Card>
                <Spinner
                  label={
                    data.status === "queued" ? "Waiting" : "Looking for faces"
                  }
                />
              </Card>
            )}
            {data.status === "failed" && (
              <Card>
                <ErrorState
                  error={new Error(data.error ?? "The analysis failed.")}
                />
              </Card>
            )}
            {data.verdict && (
              <div className="grid items-start gap-5 *:min-w-0 lg:grid-cols-[1fr_1.1fr]">
                <div className="space-y-5">
                  <Card>
                    <p className="text-3xl font-bold tracking-tight">
                      {verdicts[data.verdict].text}
                    </p>
                    <p className="mt-2 text-muted">
                      {explanations[data.verdict]}
                    </p>
                    {data.probability !== null && card.data && (
                      <div className="mt-6">
                        <p className="mb-4">
                          Probability of fake:{" "}
                          <b>{percent(data.probability)}</b>
                          {data.kind === "video" && (
                            <span className="text-muted">
                              {" "}
                              (the most suspicious scene, {data.frames_checked}{" "}
                              frames checked)
                            </span>
                          )}
                        </p>
                        <ProbabilityScale
                          probability={data.probability}
                          limits={card.data.limits}
                        />
                      </div>
                    )}
                  </Card>
                  <Card title="What the file says">
                    <dl className="space-y-2">
                      {[
                        ...data.file_info,
                        {
                          name: "Size",
                          value: `${data.width} x ${data.height}`,
                          warning: false,
                        },
                        {
                          name: "Deleted on",
                          value: formatDate(data.delete_after),
                          warning: false,
                        },
                      ].map((item) => (
                        <div
                          key={item.name}
                          className="flex justify-between gap-4"
                        >
                          <dt className="text-muted">{item.name}</dt>
                          <dd
                            className={cx(
                              "flex min-w-0 items-center gap-1.5 text-right wrap-anywhere",
                              item.warning && "font-semibold text-warning-ink",
                            )}
                          >
                            {item.warning && (
                              <TriangleAlert className="size-4 shrink-0" />
                            )}
                            {item.name === "SHA-256" ? (
                              <span className="font-mono text-xs">{item.value}</span>
                            ) : (
                              item.value
                            )}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </Card>
                  {data.probability !== null && <Feedback data={data} />}
                </div>
                <div className="space-y-5">
                  {data.kind === "image" ? (
                    <div className="relative overflow-hidden rounded-card border border-line">
                      <PrivateImage
                        path={`/analyses/${data.id}/preview`}
                        alt="Checked file"
                        className="block w-full"
                      />
                      {data.faces.map((face) => (
                        <button
                          key={face.id}
                          type="button"
                          aria-label={`Face with ${percent(face.probability)} probability of fake`}
                          onClick={() => setSelectedId(face.id)}
                          className={cx(
                            "absolute cursor-pointer rounded border-white shadow-[0_0_0_1px_#0008]",
                            face.id === selected?.id
                              ? "border-4"
                              : "border-2 opacity-70",
                          )}
                          style={{
                            left: percent(face.box[0], 2),
                            top: percent(face.box[1], 2),
                            width: percent(face.box[2], 2),
                            height: percent(face.box[3], 2),
                          }}
                        />
                      ))}
                    </div>
                  ) : (
                    data.faces.length > 0 && (
                      <Timeline
                        faces={data.faces}
                        selected={selected}
                        onSelect={setSelectedId}
                      />
                    )
                  )}
                  {selected && (
                    <FaceDetails
                      face={selected}
                      isVideo={data.kind === "video"}
                    />
                  )}
                </div>
              </div>
            )}
            {deleting && (
              <Modal title="Delete result" onClose={() => setDeleting(false)}>
                <p>
                  The result and all pictures are deleted. This cannot be
                  undone.
                </p>
                <div className="mt-5 flex justify-end gap-2">
                  <Button
                    variant="secondary"
                    onClick={() => setDeleting(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    variant="danger"
                    loading={remove.isPending}
                    onClick={() => remove.mutate()}
                  >
                    Delete result
                  </Button>
                </div>
              </Modal>
            )}
          </>
        );
      }}
    </QueryState>
  );
}

function FaceDetails({ face, isVideo }: { face: Face; isVideo: boolean }) {
  return (
    <Card
      title={
        isVideo
          ? `Face at ${face.seconds.toFixed(1)} seconds`
          : "Where the model looked"
      }
    >
      <div className="grid grid-cols-2 gap-3">
        <PrivateImage
          path={`/faces/${face.id}/crop`}
          alt="Face"
          className="aspect-square w-full rounded-lg"
        />
        <PrivateImage
          path={`/faces/${face.id}/heatmap`}
          alt="Heatmap of the face"
          className="aspect-square w-full rounded-lg"
        />
      </div>
      <p className="mt-3 text-sm text-muted">
        <b className="text-[#c9570f] dark:text-[#f5975a]">Orange</b> areas raise
        the score for fake, <b className="text-accent-ink">blue</b> areas lower
        it. This face: {percent(face.probability)}.
      </p>
    </Card>
  );
}

function Timeline({
  faces,
  selected,
  onSelect,
}: {
  faces: Face[];
  selected: Face | undefined;
  onSelect: (id: string) => void;
}) {
  // The list is sorted by time and then by probability, so the first face of a time is the highest.
  const highest = faces.filter(
    (face, i) => i === 0 || faces[i - 1].seconds !== face.seconds,
  );
  const scenes = [...new Set(highest.map((face) => face.scene))].map((id) => {
    const inside = highest.filter((face) => face.scene === id);
    return {
      id,
      from: inside[0].seconds,
      to: inside[inside.length - 1].seconds,
      average:
        inside.reduce((sum, face) => sum + face.probability, 0) / inside.length,
    };
  });
  const worst = Math.max(...scenes.map((scene) => scene.average));
  return (
    <Card title="Probability of fake over time">
      <LineChart
        labels={highest.map((f) => `${f.seconds.toFixed(1)} s`)}
        max={1}
        format={(value) => percent(value)}
        summary="Probability of fake in each checked frame"
        series={[
          {
            name: "Fake",
            color: "var(--series-1)",
            values: highest.map((f) => f.probability),
          },
        ]}
      />
      <div className="mt-3 flex gap-2 overflow-x-auto pb-2">
        {highest.map((face) => (
          <button
            key={face.id}
            type="button"
            aria-label={`Frame at ${face.seconds.toFixed(1)} seconds`}
            onClick={() => onSelect(face.id)}
            className={cx(
              "w-16 shrink-0 cursor-pointer overflow-hidden rounded-lg border-2",
              face.id === selected?.id ? "border-accent" : "border-transparent",
            )}
          >
            <PrivateImage
              path={`/faces/${face.id}/crop`}
              alt=""
              className="aspect-square w-full"
            />
          </button>
        ))}
      </div>
      {scenes.length > 1 && (
        <ul className="mt-3 border-t border-line">
          {scenes.map((scene, i) => (
            <li
              key={scene.id}
              className={cx(
                "flex justify-between gap-4 border-b border-line py-2",
                scene.average === worst && "font-semibold",
              )}
            >
              <span>
                Scene {i + 1}{" "}
                <span className="font-normal text-muted">
                  {scene.from.toFixed(1)} to {scene.to.toFixed(1)} s
                </span>
              </span>
              <span className="tabular-nums">
                {percent(scene.average)}
                {scene.average === worst && ", decides the result"}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-sm text-muted">
        The model was tested on photos. How good it is on videos was not
        measured.
      </p>
    </Card>
  );
}

function Feedback({ data }: { data: AnalysisDetail }) {
  const client = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState(data.feedback_note);
  const save = useMutation({
    mutationFn: (feedback: "correct" | "wrong") =>
      api.put(`/analyses/${data.id}/feedback`, { feedback, note }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["analysis", data.id] });
      client.invalidateQueries({ queryKey: ["analyses"] });
      toast.success("Thank you, saved");
    },
    onError: toast.error,
  });
  return (
    <Card title="Do you know the truth?">
      <Input
        label="Note (optional)"
        maxLength={300}
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="mt-4 flex flex-wrap gap-2">
        {(["correct", "wrong"] as const).map((value) => (
          <Button
            key={value}
            small
            variant={data.feedback === value ? "primary" : "secondary"}
            aria-pressed={data.feedback === value}
            onClick={() => save.mutate(value)}
          >
            The result is {value}
          </Button>
        ))}
      </div>
      {data.feedback && (
        <p className="mt-3 text-sm text-muted">
          You rated it as {data.feedback}.{" "}
          <Link to="/app/model" className="underline">
            See how good the model is
          </Link>
        </p>
      )}
    </Card>
  );
}
