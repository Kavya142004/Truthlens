import { useQuery } from "@tanstack/react-query";
import { LineChart } from "../components/charts";
import { Card, PageHeader, QueryState, Stat } from "../components/ui";
import { api } from "../lib/api";
import { percent, type Kind, type ModelCard } from "../lib/analyses";
import { formatNumber } from "../lib/format";

const kinds: { id: Kind; name: string; note: string; fake: boolean }[] = [
  { id: "swapped", name: "Swapped faces", note: "OpenForensics", fake: true },
  {
    id: "generated",
    name: "Fully generated faces",
    note: "StyleGAN2",
    fake: true,
  },
  { id: "edited", name: "Edited by hand", note: "Photoshop", fake: true },
  {
    id: "swapped_real",
    name: "Real faces in photos",
    note: "OpenForensics",
    fake: false,
  },
  {
    id: "portraits_real",
    name: "Real portraits",
    note: "close-up",
    fake: false,
  },
];

/** What the app says about each kind of picture. The parts of a row add up to 100%. */
function KindTable({ card }: { card: ModelCard }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-xl">
        <thead>
          <tr className="border-b border-line text-left text-sm text-muted">
            <th className="pb-2 font-semibold">Test pictures</th>
            <th className="pb-2 text-right font-semibold">Likely fake</th>
            <th className="pb-2 text-right font-semibold">Not certain</th>
            <th className="pb-2 text-right font-semibold">No signs found</th>
          </tr>
        </thead>
        <tbody>
          {kinds.map(({ id, name, note, fake }) => {
            const { pictures, likely_fake, likely_real } = card.by_kind[id];
            const cell = (value: number, right: boolean) => (
              <td
                className={`text-right text-lg tabular-nums ${right ? "font-bold" : "text-muted"}`}
              >
                {percent(value, 1)}
              </td>
            );
            return (
              <tr key={id} className="border-b border-line last:border-0">
                <td className="py-3">
                  <b>{name}</b>
                  <span className="block text-sm text-muted">
                    {note}, {formatNumber(pictures)} {fake ? "fakes" : "real"}
                  </span>
                </td>
                {cell(likely_fake, fake)}
                {cell(1 - likely_fake - likely_real, false)}
                {cell(likely_real, !fake)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The test pictures never changed, so the steps can be compared. */
function StepTable({ card }: { card: ModelCard }) {
  const steps = [
    card.first_step,
    card.second_step,
    card.third_step,
    card.by_kind,
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-md">
        <thead>
          <tr className="border-b border-line text-left text-sm text-muted">
            <th className="pb-2 font-semibold">More than 50% for fake</th>
            {["Step 1", "Step 2", "Step 3", "2 and 3 together"].map((step) => (
              <th key={step} className="pb-2 text-right font-semibold">
                {step}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {kinds.map(({ id, name, fake }) => (
            <tr key={id} className="border-b border-line last:border-0">
              <td className="py-2">
                {name}{" "}
                <span className="text-sm text-muted">
                  ({fake ? "should be 100%" : "should be 0%"})
                </span>
              </td>
              {steps.map((step, i) => (
                <td
                  key={i}
                  className={`text-right tabular-nums ${i === 3 ? "font-bold" : "text-muted"}`}
                >
                  {percent(step[id].more_than_half)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ModelPage() {
  const card = useQuery({
    queryKey: ["model-card"],
    queryFn: () => api.get<ModelCard>("/model-card"),
  });
  return (
    <>
      <PageHeader
        title="How good is it?"
        subtitle="Measured on pictures that were not used for training."
      />
      <QueryState query={card}>
        {(data) => (
          <div className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat
                label="Accuracy"
                value={percent(data.test.accuracy, 1)}
                note={`${formatNumber(data.test.pictures)} test pictures`}
              />
              <Stat
                label="Fakes found"
                value={percent(data.test.recall, 1)}
                note="recall"
              />
              <Stat
                label="Right when it says fake"
                value={percent(data.test.precision, 1)}
                note="precision"
              />
              <Stat
                label="ROC AUC"
                value={data.test.roc_auc.toFixed(3)}
                note="1 is perfect, 0.5 is guessing"
              />
            </div>
            <Card title="It is not equally good for every kind of picture">
              <KindTable card={data} />
              <div className="mt-6 grid gap-x-12 gap-y-4 border-t border-line pt-5 lg:grid-cols-2">
                <p>
                  <b>Why there are three training steps.</b> The first model
                  learned only from OpenForensics, and it had learned that a
                  large face is suspicious. The second step added portraits,
                  generated faces and a random zoom. The third step added{" "}
                  {formatNumber(data.own_edits)} edits that we made with a
                  program, and larger pictures. It finds more edits, but it is a
                  little worse for faces in normal photos. So the app asks the
                  networks of step 2 and step 3 and takes the average.
                </p>
                <p>
                  <b>What it cannot do.</b> New image generators leave other
                  traces, and we did not test them. "No signs found" never means
                  that a picture is real.
                </p>
              </div>
            </Card>
            <Card title="How the training steps changed the answers">
              <StepTable card={data} />
            </Card>
            <div className="grid gap-5 lg:grid-cols-2">
              <Card title="Fakes found against false alarms">
                <LineChart
                  labels={data.roc.map(([wrong]) => percent(wrong, 1))}
                  max={1}
                  format={(v) => percent(v)}
                  summary="ROC curve"
                  series={[
                    {
                      name: "Fakes found",
                      color: "var(--series-1)",
                      values: data.roc.map((p) => p[1]),
                    },
                  ]}
                />
                <p className="mt-2 text-sm text-muted">
                  Bottom: share of real pictures wrongly called fake. The points
                  are not evenly spaced.
                </p>
              </Card>
              <Card title="Does 80% really mean 80%?">
                <LineChart
                  labels={data.calibration.map((_, i) => `${i + 1}`)}
                  max={1}
                  format={(v) => percent(v)}
                  summary="Predicted and real share of fakes in ten groups"
                  series={[
                    {
                      name: "Predicted",
                      color: "var(--series-1)",
                      values: data.calibration.map((c) => c.predicted),
                    },
                    {
                      name: "Real",
                      color: "var(--series-2)",
                      values: data.calibration.map((c) => c.actual),
                    },
                  ]}
                />
                <p className="mt-2 text-sm text-muted">
                  Test pictures in ten equal groups, from the lowest to the
                  highest prediction.
                </p>
              </Card>
              <Card title="Pictures saved again with lower quality">
                <table className="w-full">
                  <tbody>
                    {[
                      ["Original", data.test] as const,
                      ...Object.entries(data.saved_again)
                        .sort((a, b) => +b[0] - +a[0])
                        .map(([q, s]) => [`JPEG quality ${q}`, s] as const),
                    ].map(([name, scores]) => (
                      <tr
                        key={name}
                        className="border-b border-line last:border-0"
                      >
                        <td className="py-2.5">{name}</td>
                        <td className="py-2.5 text-right font-bold tabular-nums">
                          {percent(scores.accuracy, 1)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-3 text-sm text-muted">
                  Accuracy on the test pictures. Messengers often do this.
                </p>
              </Card>
              <Card title="How it works">
                <ol className="list-decimal space-y-2 pl-5">
                  <li>
                    BlazeFace finds the faces, and each one is cut out with some
                    space around it.
                  </li>
                  <li>
                    Two EfficientNetV2 networks, trained on{" "}
                    {formatNumber(data.training_pictures)} pictures, look at
                    each face in two sizes. The average gives the probability.
                  </li>
                  <li>
                    From {percent(data.limits.fake)} the result is "Likely
                    fake", up to {percent(data.limits.real)} "No signs found".
                    In between we do not decide.
                  </li>
                  <li>
                    In a video up to 24 frames are checked. Each scene gets its
                    own average, and the most suspicious scene counts.
                  </li>
                </ol>
              </Card>
            </div>
          </div>
        )}
      </QueryState>
    </>
  );
}
