import { Link } from "react-router";
import { isImage } from "../services/media";
import { formatTime } from "../services/time";
import { usePlayer } from "./player";

export interface Moment {
  videoId: number;
  youtubeId: string;
  title: string;
  start: number;
}

const chip =
  "inline-flex max-w-full items-baseline gap-1.5 rounded bg-mark px-1.5 py-0.5 font-mono text-xs text-ink hover:underline";

/** A time that seeks the player here, or opens the video's workspace from anywhere else. */
export function Timestamp({ moment, showTitle }: { moment: Moment; showTitle?: boolean }) {
  const player = usePlayer();
  // A picture has no timeline.
  const picture = isImage(moment.youtubeId);
  const time = picture ? "Photo" : formatTime(moment.start);
  const label = `${picture ? "Show" : "Play"} ${time} ${moment.title}`;
  const content = (
    <>
      <span>{time}</span>{" "}
      {showTitle && <span className="max-w-56 truncate font-sans">{moment.title}</span>}
    </>
  );
  if (player) {
    return (
      <button type="button" className={chip} aria-label={label} onClick={() => player.seekTo(moment.youtubeId, moment.start)}>
        {content}
      </button>
    );
  }
  return (
    <Link className={chip} aria-label={label} to={`/videos/${moment.videoId}?t=${Math.floor(moment.start)}`}>
      {content}
    </Link>
  );
}
