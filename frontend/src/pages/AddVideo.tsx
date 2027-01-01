import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { Button, Card, ErrorNote, Field, inputClass, PageHeader } from "../components/ui";
import { useInvalidateVideos } from "../components/videoStatus";
import { api } from "../services/api";

export function looksLikeYouTube(value: string): boolean {
  const text = value.trim();
  if (/^[\w-]{11}$/.test(text)) return true;
  try {
    const host = new URL(text.includes("://") ? text : `https://${text}`).hostname;
    return /(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be)$/.test(host);
  } catch {
    return false;
  }
}

type Source = "ai" | "english" | "file";

export function AddVideo() {
  const navigate = useNavigate();
  const refresh = useInvalidateVideos();
  const [url, setUrl] = useState("");
  const [media, setMedia] = useState<File>();
  const [source, setSource] = useState<Source>("ai");
  const [captions, setCaptions] = useState<File>();
  const [invalid, setInvalid] = useState(false);
  const task = source === "english" ? "translate" : "transcribe";
  const add = useMutation({
    mutationFn: async () => {
      if (media) return api.addRecording(media, task);
      if (!looksLikeYouTube(url)) return api.addLink({ url: url.trim(), task });
      const video = await api.addVideo({ url });
      if (source === "file") {
        if (captions) await api.uploadTranscript(video.id, captions);
      } else if (video.status === "needs_transcript" || video.status === "failed") {
        // A video that already has a transcript keeps it.
        await api.transcribe(video.id, task);
      }
      return video;
    },
    onSuccess: (video) => navigate(`/videos/${video.id}`),
    onSettled: refresh,
  });
  const youtube = !media && looksLikeYouTube(url);

  function submit(event: FormEvent) {
    event.preventDefault();
    const ok = !!media || /^https?:\/\/\S+$/.test(url.trim()) || looksLikeYouTube(url);
    setInvalid(!ok);
    if (ok) add.mutate();
  }

  return (
    <>
      <PageHeader title="Add a video" intro="Paste a link, or upload a video, audio file, or photo." />
      <Card className="max-w-xl">
        <form onSubmit={submit} noValidate className="space-y-5">
          <Field label="Link" hint="A YouTube video, or a direct link to a video, audio, or image file.">
            <input
              className={inputClass}
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                setInvalid(false);
              }}
              placeholder="https://www.youtube.com/watch?v=…"
              inputMode="url"
              aria-invalid={invalid}
              aria-describedby={invalid ? "url-error" : undefined}
            />
          </Field>
          {invalid && (
            <p id="url-error" role="alert" className="-mt-3 text-sm text-bad">
              Enter a link that starts with http:// or https://, or choose a file.
            </p>
          )}
          <Field label="Or a file from your computer" hint="Used instead of the link.">
            <input
              type="file"
              accept="video/*,audio/*,image/jpeg,image/png,image/webp,.mkv"
              className={inputClass}
              onChange={(e) => {
                setMedia(e.target.files?.[0]);
                setInvalid(false);
              }}
            />
          </Field>
          <Field label="Transcript" hint="AI transcripts are made by Google’s Gemini, so the video or file is sent to Google.">
            <select className={inputClass} value={source} onChange={(e) => setSource(e.target.value as Source)}>
              <option value="ai">Write it with AI, in the spoken language</option>
              <option value="english">Write it with AI, in English</option>
              {youtube && <option value="file">I will add a captions file</option>}
            </select>
          </Field>
          {youtube && source === "file" && (
            <Field
              label="Transcript file"
              hint="SRT, VTT, or JSON. You can add it later. Use captions you have the right to use."
            >
              <input
                type="file"
                accept=".srt,.vtt,.json"
                className={inputClass}
                onChange={(e) => setCaptions(e.target.files?.[0])}
              />
            </Field>
          )}
          <ErrorNote error={add.error} />
          <Button type="submit" busy={add.isPending}>
            Add video
          </Button>
        </form>
      </Card>
    </>
  );
}
