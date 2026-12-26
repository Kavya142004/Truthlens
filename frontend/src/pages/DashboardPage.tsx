import { useQuery } from "@tanstack/react-query";
import { ScanFace } from "lucide-react";
import { Link } from "react-router-dom";
import { VerdictBadge } from "../components/AnalysisParts";
import { LineChart, StackedBar } from "../components/charts";
import {
  buttonClass,
  Card,
  EmptyState,
  PageHeader,
  QueryState,
} from "../components/ui";
import { api } from "../lib/api";
import {
  isActive,
  percent,
  verdicts,
  type Analysis,
  type Verdict,
} from "../lib/analyses";
import { useUser } from "../lib/auth";
import { formatDate, timeAgo } from "../lib/format";

type Dashboard = {
  verdicts: Record<Verdict, number>;
  total: number;
  per_day: { day: string; count: number }[];
  recent: Analysis[];
};

export function DashboardPage() {
  const user = useUser();
  const dashboard = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<Dashboard>("/dashboard"),
    refetchInterval: (q) =>
      q.state.data?.recent.some(isActive) ? 1500 : false,
  });
  const button = (
    <Link to="/app/check" className={buttonClass()}>
      <ScanFace className="size-5" /> Check a file
    </Link>
  );
  return (
    <>
      <PageHeader title={`Hello, ${user.full_name.split(" ")[0]}`}>
        {button}
      </PageHeader>
      <QueryState query={dashboard}>
        {(data) =>
          data.recent.length === 0 ? (
            <Card>
              <EmptyState title="Nothing checked yet" action={button}>
                Upload a photo or a short video. The result is ready after a few
                seconds.
              </EmptyState>
            </Card>
          ) : (
            <div className="space-y-5">
              <div className="grid gap-5 lg:grid-cols-2">
                <Card title={`${data.total} files checked`}>
                  <StackedBar
                    parts={(Object.keys(verdicts) as Verdict[]).map((name) => ({
                      label: verdicts[name].text,
                      value: data.verdicts[name],
                      color: verdicts[name].color,
                    }))}
                  />
                  <p className="mt-5 text-muted">
                    A result is a hint, not proof.{" "}
                    <Link
                      to="/app/model"
                      className="font-semibold text-accent-ink hover:underline"
                    >
                      See how often the model is right
                    </Link>
                  </p>
                </Card>
                <Card title="Last 14 days">
                  <LineChart
                    height={150}
                    labels={data.per_day.map((d) =>
                      formatDate(d.day).slice(0, 6),
                    )}
                    summary="Checked files per day"
                    series={[
                      {
                        name: "Files",
                        color: "var(--series-1)",
                        values: data.per_day.map((d) => d.count),
                      },
                    ]}
                  />
                </Card>
              </div>
              <Card
                title="Recent results"
                action={
                  <Link
                    to="/app/analyses"
                    className="text-sm font-semibold text-accent-ink hover:underline"
                  >
                    All results
                  </Link>
                }
              >
                <ul className="-my-3 divide-y divide-line">
                  {data.recent.map((a) => (
                    <li
                      key={a.id}
                      className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3"
                    >
                      <div className="min-w-40 flex-1">
                        <Link
                          to={`/app/analyses/${a.id}`}
                          className="break-all font-semibold hover:underline"
                        >
                          {a.filename}
                        </Link>
                        <p className="text-sm text-muted">
                          {timeAgo(a.created_at)}
                        </p>
                      </div>
                      {a.probability !== null && (
                        <span className="text-sm tabular-nums text-muted">
                          {percent(a.probability)} fake
                        </span>
                      )}
                      <VerdictBadge analysis={a} />
                    </li>
                  ))}
                </ul>
              </Card>
            </div>
          )
        }
      </QueryState>
    </>
  );
}
