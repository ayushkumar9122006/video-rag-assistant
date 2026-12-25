import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { formatTime } from "../services/time";
import { fakeYouTube, transcript, video } from "../test/fixtures";
import { apiError, mockApi, renderApp } from "../test/render";
import { looksLikeYouTube } from "./AddVideo";

describe("library", () => {
  it("shows an empty state", async () => {
    mockApi({ "GET /videos": [] });
    renderApp(<App />, "/videos");
    expect(await screen.findByText("No videos yet")).toBeVisible();
  });

  it("lists and filters videos", async () => {
    mockApi({ "GET /videos": [video, { ...video, id: 2, title: "Eigenvalues", status: "failed" }] });
    renderApp(<App />, "/videos");
    await userEvent.type(await screen.findByLabelText("Filter videos"), "eigen");
    expect(screen.getByText("Eigenvalues")).toBeVisible();
    expect(screen.queryByText("Neural networks")).toBeNull();
  });

  it("asks before removing", async () => {
    const calls = mockApi({ "GET /videos": [video], "DELETE /videos/1": new Response(null, { status: 204 }) });
    const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
    vi.stubGlobal("confirm", confirm);
    renderApp(<App />, "/videos");
    const button = await screen.findByRole("button", { name: "Remove Neural networks" });
    await userEvent.click(button);
    expect(calls.some((c) => c.key.startsWith("DELETE"))).toBe(false);
    await userEvent.click(button);
    await waitFor(() => expect(calls.some((c) => c.key === "DELETE /videos/1")).toBe(true));
  });
});

describe("add video", () => {
  it("rejects other sites before calling the server", async () => {
    const calls = mockApi({});
    renderApp(<App />, "/add");
    await userEvent.type(screen.getByLabelText("YouTube link"), "https://example.com/x");
    await userEvent.click(screen.getByRole("button", { name: "Add video" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a link to a YouTube video");
    expect(calls).toHaveLength(0);
  });

  it("adds the video, uploads its transcript, and opens it", async () => {
    fakeYouTube();
    const calls = mockApi({
      "POST /videos": video,
      "PUT /videos/1/transcript": {},
      "GET /videos/1": video,
      "GET /videos/1/transcript": transcript,
    });
    renderApp(<App />, "/add");
    await userEvent.type(screen.getByLabelText("YouTube link"), "https://youtu.be/aircAruvnKk");
    await userEvent.upload(screen.getByLabelText(/Transcript file/), new File(["x"], "a.srt"));
    await userEvent.click(screen.getByRole("button", { name: "Add video" }));
    expect(await screen.findByRole("heading", { name: "Neural networks" })).toBeVisible();
    expect(calls.map((c) => c.key)).toContain("PUT /videos/1/transcript");
  });

  it("shows server errors", async () => {
    mockApi({ "POST /videos": apiError(422, "video_unavailable", "This video is private.") });
    renderApp(<App />, "/add");
    await userEvent.type(screen.getByLabelText("YouTube link"), "aircAruvnKk");
    await userEvent.click(screen.getByRole("button", { name: "Add video" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This video is private.");
  });
});

describe("workspace", () => {
  it("seeks the player when a transcript time is clicked", async () => {
    const log = fakeYouTube();
    mockApi({ "GET /videos/1": video, "GET /videos/1/transcript": transcript });
    renderApp(<App />, "/videos/1");
    const button = await screen.findByRole("button", { name: "Play Neural networks from 1:15" });
    await userEvent.click(button);
    expect(log).toContainEqual(["seekTo", 75.9, true]);
  });

  it("offers an upload when the transcript is missing", async () => {
    fakeYouTube();
    mockApi({
      "GET /videos/1": { ...video, status: "needs_transcript", error_message: "This video has no captions." },
    });
    renderApp(<App />, "/videos/1");
    expect(await screen.findByText("This video has no captions.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Upload transcript" })).toBeEnabled();
  });
});

it("formats times without rounding up", () => {
  expect([0, 59.99, 75, 3661].map(formatTime)).toEqual(["0:00", "0:59", "1:15", "1:01:01"]);
});

it("recognises YouTube hosts only", () => {
  expect(looksLikeYouTube("youtube.com/watch?v=aircAruvnKk")).toBe(true);
  expect(looksLikeYouTube("https://youtube.com.evil.com/x")).toBe(false);
});
