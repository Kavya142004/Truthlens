import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ProbabilityScale, VerdictBadge } from "../components/AnalysisParts";
import type { Analysis } from "../lib/analyses";
import { CheckPage } from "../pages/CheckPage";

const analysis: Analysis = {
  id: "a1",
  kind: "image",
  filename: "photo.jpg",
  status: "completed",
  error: null,
  created_at: "2026-01-01T10:00:00Z",
  finished_at: null,
  verdict: "uncertain",
  probability: 0.5,
  feedback: null,
};

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => "blob:picture");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

test("badge shows the result in plain words", () => {
  const { rerender } = render(<VerdictBadge analysis={analysis} />);
  expect(screen.getByText("Not certain")).toBeInTheDocument();
  rerender(<VerdictBadge analysis={{ ...analysis, verdict: "likely_real" }} />);
  expect(screen.getByText("No signs found")).toBeInTheDocument();
  rerender(
    <VerdictBadge
      analysis={{ ...analysis, status: "running", verdict: null }}
    />,
  );
  expect(screen.getByText("Checking")).toBeInTheDocument();
});

test("scale tells the probability to screen readers", () => {
  render(
    <ProbabilityScale probability={0.83} limits={{ fake: 0.7, real: 0.3 }} />,
  );
  expect(screen.getByRole("img")).toHaveAccessibleName(
    "Probability of fake: 83%",
  );
});

test("a file is only sent after the permission box is checked", async () => {
  const fetchMock = vi.fn(
    async (_url: string, _options?: RequestInit) =>
      new Response(JSON.stringify(analysis), { status: 202 }),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <CheckPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const button = screen.getByRole("button", { name: "Check this file" });
  const file = new File(["x"], "photo.jpg", { type: "image/jpeg" });
  fireEvent.change(screen.getByLabelText("Photo or video"), {
    target: { files: [file] },
  });
  expect(screen.getByText("photo.jpg")).toBeInTheDocument();
  expect(button).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(button);
  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  const body = fetchMock.mock.calls[0][1]?.body as FormData;
  expect(body.get("permission")).toBe("true");
});
