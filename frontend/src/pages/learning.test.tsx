import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { App } from "../App";
import { answer, fakeYouTube, question, transcript, video } from "../test/fixtures";
import { apiError, mockApi, renderApp } from "../test/render";

const other = { ...video, id: 2, youtube_id: "bbbbbbbbbbb", title: "Linear algebra" };
const session = { id: 5, title: "What is a neuron?", video_ids: [1], created_at: "2026-01-01T00:00:00Z" };
const material = {
  id: 9,
  kind: "quiz",
  title: "Neural networks",
  options: { difficulty: "easy", count: 2 },
  status: "ready",
  error_message: null,
  videos: [{ id: 1, youtube_id: video.youtube_id, title: video.title }],
  created_at: "2026-01-01T00:00:00Z",
};
const base = {
  "GET /videos": [video, other],
  "GET /videos/1": video,
  "GET /videos/1/transcript": transcript,
  "GET /sessions?video_id=1": [],
  "GET /sessions": [],
  "GET /collections": [],
};

let youtube: unknown[][];
beforeEach(() => {
  youtube = fakeYouTube();
  vi.stubGlobal("confirm", () => true);
});

it("asks a question and plays the cited moment", async () => {
  const calls = mockApi({
    ...base,
    "POST /sessions": session,
    "POST /sessions/5/messages": { question, answer },
    "GET /sessions/5/messages": [question, answer],
  });
  renderApp(<App />, "/videos/1");
  await userEvent.type(await screen.findByLabelText("Your question"), "What is a neuron?{Enter}");
  const conversation = await screen.findByRole("list", { name: "Conversation" });
  await waitFor(() => expect(conversation).toHaveTextContent("A neuron holds a number."));
  expect(calls.find((c) => c.key === "POST /sessions/5/messages")?.body).toEqual({
    content: "What is a neuron?",
    level: "intermediate",
  });
  // Links written by the model are not followed.
  expect(within(conversation).queryByRole("link", { name: "this" })).toBeNull();
  await userEvent.click(within(conversation).getAllByRole("button", { name: "Play 1:15 Neural networks" })[0]!);
  expect(youtube).toContainEqual(["seekTo", 75.9, true]);
});

it("says plainly when the video has no answer", async () => {
  const declined = {
    ...answer,
    content: "The selected videos do not contain enough evidence.",
    outcome: "insufficient_evidence",
    citations: [],
  };
  mockApi({ ...base, "GET /sessions?video_id=1": [session], "GET /sessions/5/messages": [question, declined] });
  renderApp(<App />, "/videos/1");
  expect(await screen.findByText("Not enough evidence")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Save to notes" })).toBeNull();
});

it("keeps the question and removes the empty session when answering fails", async () => {
  const calls = mockApi({
    ...base,
    "POST /sessions": session,
    "POST /sessions/5/messages": () => apiError(503, "llm_not_configured", "No language model key is set."),
    "DELETE /sessions/5": () => new Response(null, { status: 204 }),
  });
  renderApp(<App />, "/videos/1");
  const box = await screen.findByLabelText("Your question");
  await userEvent.type(box, "Why?{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("No language model key is set.");
  expect(box).toHaveValue("Why?");
  expect(calls.map((c) => c.key)).toContain("DELETE /sessions/5");
});

it("switches the player before seeking when a citation is from another video", async () => {
  const cited = { ...answer.citations[0]!, video_id: 2, youtube_id: other.youtube_id, title: other.title, start_s: 30 };
  mockApi({
    ...base,
    "POST /sessions": { ...session, video_ids: [1, 2] },
    "POST /sessions/5/messages": { question, answer: { ...answer, citations: [cited], trace: null } },
    "GET /sessions/5/messages": [question, { ...answer, citations: [cited], trace: null }],
  });
  renderApp(<App />, "/multi");
  await userEvent.click(await screen.findByLabelText("Neural networks"));
  await userEvent.click(screen.getByLabelText("Linear algebra"));
  await userEvent.click(await screen.findByRole("button", { name: "How do they differ?" }));
  await userEvent.click((await screen.findAllByRole("button", { name: "Play 0:30 Linear algebra" }))[0]!);
  expect(youtube).toContainEqual(["loadVideoById", { videoId: "bbbbbbbbbbb", startSeconds: 30 }]);
});

it("takes a quiz and shows the explanations afterwards", async () => {
  const source = { video_id: 1, quote: "q", start_s: 75.9, end_s: 77 };
  const calls = mockApi({
    ...base,
    "GET /materials?kind=quiz": [material],
    "GET /materials/9": {
      ...material,
      content: {
        kind: "quiz",
        questions: [
          { topic: "t", question: "First?", options: ["a", "b", "c", "d"] },
          { topic: "t", question: "Second?", options: ["e", "f", "g", "h"] },
        ],
      },
    },
    "GET /materials/9/attempts": [],
    "POST /materials/9/attempts": {
      id: 1,
      score: 1,
      total: 2,
      created_at: "2026-01-01T00:00:00Z",
      results: [
        { selected: 1, correct_index: 1, is_correct: true, explanation: "Since b.", source },
        { selected: null, correct_index: 0, is_correct: false, explanation: "Since e.", source },
      ],
    },
  });
  renderApp(<App />, "/quizzes");
  await userEvent.click(await screen.findByRole("button", { name: /Easy quiz/ }));
  await userEvent.click(await screen.findByLabelText("b"));
  expect(screen.queryByText(/Since/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Check answers" }));
  const score = await screen.findByText("You got 1 of 2 right.");
  await waitFor(() => expect(score).toHaveFocus());
  expect(calls.find((c) => c.key === "POST /materials/9/attempts")?.body).toEqual({ answers: [1, null] });
  expect(screen.getByText(/Since e/)).toHaveTextContent("Skipped.");
  // Outside a workspace, a time links to one.
  expect(screen.getAllByRole("link", { name: /1:15/ })[0]).toHaveAttribute("href", "/videos/1?t=75");
});

it("shows a summary with its sources, and a failure with a retry", async () => {
  const summary = { ...material, id: 10, kind: "summary", options: { style: "short" } };
  let status = "failed";
  mockApi({
    ...base,
    "GET /materials?kind=summary": [summary],
    "GET /materials/10": () => ({
      ...summary,
      status,
      error_message: status === "failed" ? "The model failed." : null,
      content:
        status === "failed"
          ? null
          : {
              kind: "summary",
              overview: { text: "Overview here.", sources: [{ video_id: 1, quote: "q", start_s: 4, end_s: 5 }] },
              sections: [{ heading: "Neurons", points: [{ text: "They hold numbers.", sources: [] }] }],
            },
    }),
    "POST /materials/10/retry": () => {
      status = "ready";
      return null;
    },
  });
  renderApp(<App />, "/summaries");
  await userEvent.click(await screen.findByRole("button", { name: /Short summary/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByText(/Overview here/)).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Neurons" })).toBeInTheDocument();
});

it("saves a note linked to the video", async () => {
  const calls = mockApi({ ...base, "GET /notes?video_id=1": [], "POST /notes": { id: 1 } });
  renderApp(<App />, "/videos/1");
  await userEvent.click(await screen.findByRole("tab", { name: "My notes" }));
  await userEvent.click(await screen.findByRole("button", { name: "Write a note" }));
  await userEvent.type(screen.getByLabelText("Title"), "Idea");
  await userEvent.click(screen.getByRole("button", { name: "Save note" }));
  await waitFor(() =>
    expect(calls.find((c) => c.key === "POST /notes")?.body).toMatchObject({ title: "Idea", video_id: 1 }),
  );
});

it("moves between tabs with the arrow keys", async () => {
  mockApi({ ...base, "GET /materials?kind=summary&video_id=1": [] });
  renderApp(<App />, "/videos/1");
  (await screen.findByRole("tab", { name: "Ask" })).focus();
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Summary" })).toHaveFocus();
  expect(await screen.findByRole("button", { name: "Create summary" })).toBeVisible();
});

it("changes the search method", async () => {
  const settings = {
    chunking: { strategy: "fixed", size: 400, overlap: 80, breakpoint_percentile: 85, min_size: 100 },
    retrieval: {
      strategy: "hybrid_reranked", top_k: 6, candidate_k: 30, rerank_k: 20, rrf_k0: 60,
      context_tokens: 2400, min_per_video: 0, min_cosine: null, min_rerank_score: null,
    },
    embedding_model: "e",
    reranker_model: "r",
    llm_model: "l",
    llm_configured: true,
    transcript_autofetch_enabled: false,
  };
  const calls = mockApi({
    ...base,
    "GET /settings": settings,
    "PATCH /settings": settings,
    "GET /health/ready": { status: "ready", database: true, index_storage: true, worker: true, llm_configured: true },
  });
  renderApp(<App />, "/settings");
  await userEvent.selectOptions((await screen.findAllByLabelText(/Method/))[0]!, "Keywords only");
  await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
  expect(await screen.findByText("Saved")).toBeInTheDocument();
  expect(calls.find((c) => c.key === "PATCH /settings")?.body).toMatchObject({ retrieval: { strategy: "bm25" } });
});

it("shows recorded experiments, and says so when there are none", async () => {
  mockApi({ "GET /evaluation/experiments": [] });
  const { unmount } = renderApp(<App />, "/evaluation");
  expect(await screen.findByText("No experiments recorded")).toBeInTheDocument();
  unmount();
  mockApi({
    "GET /evaluation/experiments": [
      {
        id: "E3",
        title: "Search methods",
        question: "Which finds the right passage?",
        created_at: "2026-01-01T00:00:00Z",
        git_commit: "abcdef123",
        dataset: {
          name: "d", version: "1", content_hash: "x", split: "test", questions: 10, videos: 3, review_status: "Not reviewed",
        },
        models: {},
        environment: {},
        primary_metric: "mrr",
        variants: [
          { name: "bm25", config: {}, questions: 10, metrics: { mrr: { mean: 0.5, low: 0.4, high: 0.6 }, latency_ms: { mean: 12 } } },
        ],
        notes: ["Preliminary."],
      },
    ],
  });
  renderApp(<App />, "/evaluation");
  expect(await screen.findByRole("img", { name: /MRR by variant/ })).toBeInTheDocument();
  expect(screen.getByText("Not reviewed")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Metric"), "Retrieval time (ms)");
  expect(screen.getByRole("img", { name: /Retrieval time/ })).toBeInTheDocument();
});

it("names the video beside every time when material covers several", async () => {
  const videos = [video, other].map(({ id, youtube_id, title }) => ({ id, youtube_id, title }));
  const comparison = { ...material, id: 11, kind: "comparison", options: {}, videos };
  const source = { video_id: 2, quote: "q", start_s: 11, end_s: 12 };
  mockApi({
    ...base,
    "GET /materials?kind=comparison": [comparison],
    "GET /materials/11": {
      ...comparison,
      content: { kind: "comparison", overview: { text: "Both.", sources: [source] }, aspects: [] },
    },
  });
  renderApp(<App />, "/multi");
  await userEvent.click(await screen.findByLabelText("Neural networks"));
  await userEvent.click(screen.getByLabelText("Linear algebra"));
  await userEvent.click(await screen.findByRole("tab", { name: "Compare" }));
  await userEvent.click(await screen.findByRole("button", { name: /Comparison ·/ }));
  expect(await screen.findByRole("button", { name: "Play 0:11 Linear algebra" })).toHaveTextContent("Linear algebra");
});

it("tells screen reader users where they are and when an answer arrives", async () => {
  mockApi({
    ...base,
    "POST /sessions": session,
    "POST /sessions/5/messages": { question, answer },
    "GET /sessions/5/messages": [question, answer],
  });
  renderApp(<App />, "/videos/1");
  const box = await screen.findByLabelText("Your question");
  expect(document.title).toBe("Neural networks · YouTube Intelligence");
  await userEvent.type(box, "What is a neuron?{Enter}");
  await waitFor(() => expect(document.getElementById("announcer")).toHaveTextContent("Answer ready"));

  await userEvent.click(screen.getByRole("link", { name: "Library" }));
  await waitFor(() => expect(document.title).toBe("Video library · YouTube Intelligence"));
  expect(screen.getByRole("main")).toHaveFocus();
});
