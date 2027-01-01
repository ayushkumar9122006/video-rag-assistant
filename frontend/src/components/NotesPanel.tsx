import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import Markdown from "react-markdown";
import { api, type Note, type NoteWrite, type Video } from "../services/api";
import { announce } from "../services/announce";
import { formatTime } from "../services/time";
import { usePlayer } from "./player";
import { Timestamp } from "./Timestamp";
import { Button, Empty, ErrorNote, Field, inputClass, Loading } from "./ui";
import { useVideos } from "./videoStatus";

/** The user's own notes, for one video or for all of them. */
export function NotesPanel({ video }: { video?: Video }) {
  const notes = useQuery({ queryKey: ["notes", video?.id ?? "all"], queryFn: () => api.notes(video?.id) });
  const [editing, setEditing] = useState<number | "new">();
  const panel = useRef<HTMLElement>(null);
  // The form or card that had focus is gone by then.
  const done = (message?: string) => {
    setEditing(undefined);
    panel.current?.focus();
    if (message) announce(message);
  };
  return (
    <section ref={panel} tabIndex={-1} aria-label="My notes" className="space-y-4 outline-none">
      {editing === "new" ? (
        <NoteForm video={video} onDone={done} />
      ) : (
        <Button variant="secondary" onClick={() => setEditing("new")}>
          Write a note
        </Button>
      )}
      {notes.isPending && <Loading />}
      <ErrorNote error={notes.error} onRetry={() => notes.refetch()} />
      {notes.data?.length === 0 && editing !== "new" && (
        <Empty title="No notes yet">Write one here, or save an answer from a chat.</Empty>
      )}
      <ul className="space-y-3">
        {notes.data?.map((n) => (
          <li key={n.id} className="rounded-xl border border-line bg-card p-4">
            {editing === n.id ? (
              <NoteForm note={n} video={video} onDone={done} />
            ) : (
              <NoteCard note={n} onEdit={() => setEditing(n.id)} onDeleted={() => done("Note deleted")} />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function NoteCard({ note, onEdit, onDeleted }: { note: Note; onEdit: () => void; onDeleted: () => void }) {
  const client = useQueryClient();
  const video = useVideos().data?.find((v) => v.id === note.video_id);
  const remove = useMutation({
    mutationFn: () => api.deleteNote(note.id),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["notes"] });
      onDeleted();
    },
  });
  return (
    <>
      <h2 className="text-base">{note.title}</h2>
      {video && (
        <div className="mt-1 text-sm">
          <Timestamp
            showTitle
            moment={{ videoId: video.id, youtubeId: video.youtube_id, title: video.title, start: note.start_s ?? 0 }}
          />
        </div>
      )}
      <div className="prose-md mt-2">
        <Markdown components={{ img: () => null }}>{note.body}</Markdown>
      </div>
      <div className="mt-3 flex gap-2">
        <Button variant="secondary" className="min-h-8 px-3 py-1" aria-label={`Edit ${note.title}`} onClick={onEdit}>
          Edit
        </Button>
        <Button
          variant="danger"
          className="min-h-8 px-3 py-1"
          aria-label={`Delete ${note.title}`}
          busy={remove.isPending}
          onClick={() => {
            if (confirm(`Delete “${note.title}”?`)) remove.mutate();
          }}
        >
          Delete
        </Button>
      </div>
      <ErrorNote error={remove.error} />
    </>
  );
}

function NoteForm({ note, video, onDone }: { note?: Note; video?: Video; onDone: (message?: string) => void }) {
  const client = useQueryClient();
  const player = usePlayer();
  const [draft, setDraft] = useState<NoteWrite>(() => {
    const now = player && player.youtubeId === video?.youtube_id ? player.currentTime() : null;
    return note
      ? { title: note.title, body: note.body, video_id: note.video_id, start_s: note.start_s }
      : { title: "", body: "", video_id: video?.id ?? null, start_s: now ? Math.floor(now) : null };
  });
  const save = useMutation({
    mutationFn: () => (note ? api.updateNote(note.id, draft) : api.createNote(draft)),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["notes"] });
      onDone("Note saved");
    },
  });
  return (
    <form
      className="space-y-3"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <Field label="Title">
        <input
          autoFocus
          required
          maxLength={200}
          className={inputClass}
          value={draft.title}
          onChange={(e) => setDraft({ ...draft, title: e.target.value })}
        />
      </Field>
      <Field label="Note" hint="You can use Markdown.">
        <textarea
          rows={6}
          className={inputClass}
          value={draft.body}
          onChange={(e) => setDraft({ ...draft, body: e.target.value })}
        />
      </Field>
      {typeof draft.start_s === "number" && (
        <p className="text-sm text-muted">Linked to {formatTime(draft.start_s)} in the video.</p>
      )}
      <ErrorNote error={save.error} />
      <div className="flex gap-2">
        <Button type="submit" busy={save.isPending} disabled={!draft.title.trim()}>
          Save note
        </Button>
        <Button variant="secondary" onClick={() => onDone()}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
