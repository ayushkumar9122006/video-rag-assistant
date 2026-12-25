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

export function AddVideo() {
  const navigate = useNavigate();
  const refresh = useInvalidateVideos();
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File>();
  const [invalid, setInvalid] = useState(false);
  const add = useMutation({
    mutationFn: async () => {
      const video = await api.addVideo({ url });
      if (file) await api.uploadTranscript(video.id, file);
      return video;
    },
    onSuccess: (video) => navigate(`/videos/${video.id}`),
    onSettled: refresh,
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const ok = looksLikeYouTube(url);
    setInvalid(!ok);
    if (ok) add.mutate();
  }

  return (
    <>
      <PageHeader title="Add a video" intro="Paste a YouTube link and add its captions file." />
      <Card className="max-w-xl">
        <form onSubmit={submit} noValidate className="space-y-5">
          <Field label="YouTube link">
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
              Enter a link to a YouTube video.
            </p>
          )}
          <Field
            label="Transcript file"
            hint="SRT, VTT, or JSON. You can add it later. Use captions you have the right to use."
          >
            <input
              type="file"
              accept=".srt,.vtt,.json"
              className={inputClass}
              onChange={(e) => setFile(e.target.files?.[0])}
            />
          </Field>
          <ErrorNote error={add.error} />
          <Button type="submit" busy={add.isPending}>
            Add video
          </Button>
        </form>
      </Card>
    </>
  );
}
