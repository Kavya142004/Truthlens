import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download, Image, Video } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { VerdictBadge } from "../components/AnalysisParts";
import { DataTable, SearchBox } from "../components/DataTable";
import { useToast } from "../components/toast";
import {
  Button,
  buttonClass,
  Card,
  EmptyState,
  PageHeader,
  Select,
} from "../components/ui";
import { api, downloadFile, query, type Page } from "../lib/api";
import { isActive, percent, verdicts, type Analysis } from "../lib/analyses";
import { formatDateTime, label } from "../lib/format";
import { useFilters } from "../lib/hooks";

export function AnalysesPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { get, setFilter } = useFilters();
  const params = query({
    q: get("q"),
    kind: get("kind"),
    verdict: get("verdict"),
    page: get("page"),
  });
  const analyses = useQuery({
    queryKey: ["analyses", params],
    queryFn: () => api.get<Page<Analysis>>(`/analyses${params}`),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.items.some(isActive) ? 1500 : false),
  });
  return (
    <>
      <PageHeader title="My results">
        <Button
          variant="secondary"
          onClick={() =>
            downloadFile("/analyses/export.csv", "truthlens.csv").catch(
              toast.error,
            )
          }
        >
          <Download className="size-4" /> Export CSV
        </Button>
        <Link to="/app/check" className={buttonClass()}>
          Check a file
        </Link>
      </PageHeader>
      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <SearchBox
            value={get("q")}
            onChange={(v) => setFilter("q", v)}
            placeholder="Search file name"
          />
          <Select
            label="Result"
            hideLabel
            value={get("verdict")}
            onChange={(e) => setFilter("verdict", e.target.value)}
            options={[
              { value: "", label: "All results" },
              ...Object.entries(verdicts).map(([value, v]) => ({
                value,
                label: v.text,
              })),
            ]}
          />
          <Select
            label="Kind"
            hideLabel
            value={get("kind")}
            onChange={(e) => setFilter("kind", e.target.value)}
            options={[
              { value: "", label: "Photos and videos" },
              { value: "image", label: "Photos" },
              { value: "video", label: "Videos" },
            ]}
          />
        </div>
        <div className="-mx-5 -mb-5 border-t border-line">
          <DataTable
            query={analyses}
            rowKey={(a) => a.id}
            onRowClick={(a) => navigate(`/app/analyses/${a.id}`)}
            onPage={(page) => setFilter("page", String(page))}
            empty={
              <EmptyState title="No results here">
                Check a photo, or remove a filter.
              </EmptyState>
            }
            columns={[
              {
                header: "File",
                className: "min-w-52",
                cell: (a) => (
                  <span className="flex items-center gap-3">
                    {a.kind === "image" ? (
                      <Image
                        className="size-5 shrink-0 text-muted"
                        aria-label="Photo"
                      />
                    ) : (
                      <Video
                        className="size-5 shrink-0 text-muted"
                        aria-label="Video"
                      />
                    )}
                    <Link
                      to={`/app/analyses/${a.id}`}
                      onClick={(e) => e.stopPropagation()}
                      className="break-all font-semibold hover:underline"
                    >
                      {a.filename}
                    </Link>
                  </span>
                ),
              },
              { header: "Result", cell: (a) => <VerdictBadge analysis={a} /> },
              {
                header: "Probability of fake",
                align: "right",
                cell: (a) =>
                  a.probability === null ? "-" : percent(a.probability),
              },
              {
                header: "Your rating",
                cell: (a) => (a.feedback ? label(a.feedback) : "-"),
              },
              {
                header: "Checked",
                className: "whitespace-nowrap text-muted",
                cell: (a) => formatDateTime(a.created_at),
              },
            ]}
          />
        </div>
      </Card>
    </>
  );
}
