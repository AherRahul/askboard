/**
 * The product video (plan 12, 3.11 `VideoPlayer`): our own recording with its poster, captions and a chapters
 * list beside it. A recording on our YouTube channel (`youtubeId`) plays in YouTube's privacy-enhanced embed,
 * which brings its own captions; the chapter buttons move it through the embed's postMessage commands. Until a recording exists, the screen says so ("Recording on the way") on the ink board instead
 * of showing someone else's video.
 *
 * Chapters are buttons that move the video to their time, so the list works by keyboard too; their times are
 * set in mono like the rest of the site's small numbers.
 */
import clsx from 'clsx';
import { Clapperboard, Play } from 'lucide-react';
import { ReactElement, useRef } from 'react';
import { IVideoChapter } from '../content/types';

export type { IVideoChapter };

export interface IVideoSource {
  title: string;
  /** "2:41" */
  length: string;
  /** The recording, under public/site/videos; null until it is recorded (or when it plays from YouTube). */
  src: string | null;
  /** The YouTube video id when the recording plays from our channel. */
  youtubeId?: string | null;
  poster?: string | null;
  captions?: string | null;
}

/** The privacy-enhanced YouTube player; enablejsapi lets the chapter buttons move it. */
function youtubeEmbed(id: string): string {
  const params = new URLSearchParams({ rel: '0', modestbranding: '1', playsinline: '1', enablejsapi: '1' });
  return `https://www.youtube-nocookie.com/embed/${id}?${params.toString()}`;
}

/** "1:06" */
function clock(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, '0')}`;
}

export function VideoPlayer({
  video,
  chapters = []
}: {
  video: IVideoSource;
  chapters?: IVideoChapter[];
}): ReactElement {
  const player = useRef<HTMLVideoElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const playable = Boolean(video.src || video.youtubeId);

  const jump = (seconds: number): void => {
    // A YouTube recording: the embed takes player commands by postMessage (the IFrame API's wire format).
    const embed = frame.current?.contentWindow;
    if (video.youtubeId && embed) {
      const send = (func: string, args: unknown[] = []): void =>
        embed.postMessage(JSON.stringify({ event: 'command', func, args }), '*');
      send('seekTo', [seconds, true]);
      send('playVideo');
      return;
    }
    const element = player.current;
    if (!element) return;
    element.currentTime = seconds;
    void element.play().catch(() => undefined);
    element.focus();
  };

  return (
    // the chapters column only when there are chapters: an empty 240 px track left the video short of its box
    <div className={clsx('grid gap-6', chapters.length > 0 && 'lg:grid-cols-[minmax(0,1fr)_240px] lg:items-start')}>
      {/* the placeholder grows with its text on phones, where a 16:9 box is too short and cut the last line off */}
      <div
        className={clsx(
          'relative overflow-hidden rounded-xl bg-ink shadow-[0_24px_60px_-30px_rgba(11,18,34,0.6)]',
          playable ? 'aspect-video' : 'sm:aspect-video'
        )}
      >
        {video.youtubeId ? (
          <iframe
            ref={frame}
            className="h-full w-full"
            src={youtubeEmbed(video.youtubeId)}
            title={`${video.title}, ${video.length}`}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
            referrerPolicy="strict-origin-when-cross-origin"
            allowFullScreen
            loading="lazy"
          />
        ) : video.src ? (
          <video
            ref={player}
            className="h-full w-full"
            controls
            preload="none"
            poster={video.poster ?? undefined}
            aria-label={`${video.title}, ${video.length}`}
          >
            <source src={video.src} />
            {video.captions ? (
              <track kind="captions" src={video.captions} srcLang="en" label="English" default />
            ) : null}
          </video>
        ) : (
          <div className="dot-grid-dark flex h-full flex-col items-center justify-center gap-3 px-6 py-10 text-center text-white">
            <span className="grid h-14 w-14 place-items-center rounded-full bg-white/10 text-saffron">
              <Clapperboard className="h-7 w-7" aria-hidden="true" />
            </span>
            <p className="font-brand text-[1.4rem] font-bold">Recording on the way</p>
            <p className="max-w-sm text-[0.9375rem] leading-relaxed text-white/70">
              We are recording this one now. Until it is out, the written guide walks through the same steps.
            </p>
            <span className="mt-1 inline-flex max-w-full items-center gap-2 rounded-full border border-white/20 px-3 py-1 font-mono text-[0.75rem] text-white/85">
              <Play className="h-3 w-3 flex-none text-saffron" aria-hidden="true" />
              <span className="min-w-0 truncate">{video.title}</span>
              {video.length ? <span className="text-white/55">{video.length}</span> : null}
            </span>
          </div>
        )}
      </div>
      {chapters.length > 0 ? (
        <ol className="border-t-2 border-ink" aria-label="Chapters">
          {chapters.map((chapter) => (
            <li key={chapter.at} className="border-b border-ink/10">
              {playable ? (
                <button
                  type="button"
                  onClick={() => jump(chapter.at)}
                  className="flex w-full gap-3 px-1 py-2.5 text-left text-[0.9375rem] text-gray-700 hover:bg-paper hover:text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
                >
                  <span className="w-11 flex-none font-mono text-[0.8rem] leading-6 text-gray-500 tabular-nums">
                    {clock(chapter.at)}
                  </span>
                  {chapter.title}
                </button>
              ) : (
                <span className="flex gap-3 px-1 py-2.5 text-[0.9375rem] text-gray-700">
                  <span className="w-11 flex-none font-mono text-[0.8rem] leading-6 text-gray-500 tabular-nums">
                    {clock(chapter.at)}
                  </span>
                  {chapter.title}
                </span>
              )}
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
