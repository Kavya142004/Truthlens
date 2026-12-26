import { useQuery } from "@tanstack/react-query";
import { BarList } from "../components/charts";
import { Card, PageHeader, QueryState, Stat } from "../components/ui";
import { api } from "../lib/api";
import { label } from "../lib/format";

type Overview = {
  users: number;
  analyses: number;
  average_seconds: number;
  status: Record<string, number>;
  verdicts: Record<string, number>;
  feedback: Record<string, number>;
};

const toPoints = (counts: Record<string, number>) =>
  Object.entries(counts).map(([name, value]) => ({
    label: label(name),
    value,
  }));

export function SystemPage() {
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: () => api.get<Overview>("/admin/overview"),
    refetchInterval: 10_000,
  });
  return (
    <>
      <PageHeader
        title="System"
        subtitle="Only numbers. The files of other people stay private."
      />
      <QueryState query={overview}>
        {(data) => {
          const wrong = data.feedback.wrong ?? 0;
          const rated = wrong + (data.feedback.correct ?? 0);
          return (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <Stat label="Users" value={data.users} />
                <Stat label="Files checked" value={data.analyses} />
                <Stat
                  label="Average time"
                  value={`${data.average_seconds} s`}
                  note="per file"
                />
                <Stat
                  label="Rated as wrong"
                  value={`${wrong} of ${rated}`}
                  note="by users"
                />
              </div>
              <div className="grid gap-5 lg:grid-cols-2">
                <Card title="Status">
                  <BarList data={toPoints(data.status)} />
                </Card>
                <Card title="Results">
                  <BarList data={toPoints(data.verdicts)} />
                </Card>
              </div>
            </div>
          );
        }}
      </QueryState>
    </>
  );
}
