import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { BookOpen, Check, Clock3, LoaderCircle, Pause, Play, Sparkles } from "lucide-react"

import {
  getLesson,
  lookupWord,
  mediaUrl,
  patchWord,
  youtubeVideoId,
  type Lesson,
  type Token,
  type Word,
  type WordStatus,
} from "@/api"
import { EpubChapter } from "@/components/EpubChapter"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { Slider } from "@/components/ui/slider"
import { cn } from "@/lib/utils"
import { Library } from "@/pages/Library"

const tint: Record<WordStatus, string> = {
  unknown: "bg-sky-100 text-sky-950 hover:bg-sky-200",
  learning: "bg-amber-100 text-amber-950 hover:bg-amber-200",
  known: "hover:bg-muted",
}

const statusLabel: Record<WordStatus, string> = {
  unknown: "Nieuw",
  learning: "Leren",
  known: "Bekend",
}

type SelectedWord = Token & { segmentIndex: number }

function idFromHash(): number | null {
  const match = window.location.hash.match(/^#\/lessons\/(\d+)$/)
  return match ? Number(match[1]) : null
}

function formatTime(seconds: number) {
  const safeSeconds = Number.isFinite(seconds) ? Math.max(0, seconds) : 0
  return `${Math.floor(safeSeconds / 60)}:${Math.floor(safeSeconds % 60)
    .toString()
    .padStart(2, "0")}`
}

type YtPlayer = {
  destroy: () => void
  playVideo: () => void
  pauseVideo: () => void
  seekTo: (seconds: number, allowSeekAhead: boolean) => void
  getCurrentTime: () => number
  getDuration: () => number
  getPlayerState: () => number
}

declare global {
  interface Window {
    YT?: {
      Player: new (
        element: HTMLElement | string,
        options: {
          videoId: string
          width?: string | number
          height?: string | number
          playerVars?: Record<string, number | string>
          events?: {
            onReady?: () => void
            onStateChange?: (event: { data: number }) => void
          }
        },
      ) => YtPlayer
      PlayerState: { PLAYING: number; PAUSED: number; ENDED: number }
    }
    onYouTubeIframeAPIReady?: () => void
  }
}

function loadYouTubeApi(): Promise<void> {
  if (window.YT?.Player) return Promise.resolve()
  return new Promise((resolve) => {
    const prior = window.onYouTubeIframeAPIReady
    window.onYouTubeIframeAPIReady = () => {
      prior?.()
      resolve()
    }
    if (!document.querySelector("script[src='https://www.youtube.com/iframe_api']")) {
      const script = document.createElement("script")
      script.src = "https://www.youtube.com/iframe_api"
      document.head.appendChild(script)
    }
  })
}

export function Reader() {
  const audioRef = useRef<HTMLAudioElement>(null)
  const ytHostRef = useRef<HTMLDivElement>(null)
  const ytPlayerRef = useRef<YtPlayer | null>(null)
  const lessonRef = useRef<Lesson | null>(null)
  const [lessonId, setLessonId] = useState<number | null>(idFromHash)
  const [lesson, setLesson] = useState<Lesson | null>(null)
  lessonRef.current = lesson
  const [selectedWord, setSelectedWord] = useState<SelectedWord | null>(null)
  const [currentSegment, setCurrentSegment] = useState(0)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [loadingWord, setLoadingWord] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [chapterIdx, setChapterIdx] = useState(0)
  const videoId = youtubeVideoId(lesson?.source_url)
  const isYouTube = lesson?.source_type === "youtube" && Boolean(videoId)
  const isEpub = lesson?.source_type === "epub" && (lesson.chapters?.length ?? 0) > 0
  const chapters = lesson?.chapters ?? []
  const activeChapter = chapters[chapterIdx] ?? chapters[0] ?? null
  const activeSegmentId = lesson?.segments[currentSegment]?.id ?? null
  const epubStatusByKey = useMemo(() => {
    const map = new Map<string, WordStatus>()
    for (const segment of lesson?.segments ?? []) {
      for (const token of segment.tokens) map.set(token.key, token.status)
    }
    return map
  }, [lesson?.segments])

  useEffect(() => {
    const onHashChange = () => {
      const nextId = idFromHash()
      setLessonId(nextId)
      if (nextId === null) setLesson(null)
    }
    window.addEventListener("hashchange", onHashChange)
    return () => window.removeEventListener("hashchange", onHashChange)
  }, [])

  const selectLesson = useCallback((id: number) => {
    window.location.hash = `/lessons/${id}`
    setLessonId(id)
  }, [])

  useEffect(() => {
    if (lessonId === null) return
    let cancelled = false
    setLesson(null)
    setSelectedWord(null)
    setCurrentSegment(0)
    setCurrentTime(0)
    setPlaying(false)
    setChapterIdx(0)
    getLesson(lessonId)
      .then((nextLesson) => {
        if (cancelled) return
        setLesson(nextLesson)
        setDuration((nextLesson.segments.at(-1)?.end_ms ?? 0) / 1000)
      })
      .catch((loadError) => {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : "Les laden mislukt")
        }
      })
    return () => {
      cancelled = true
    }
  }, [lessonId])

  function mergeWord(word: Word) {
    setLesson((current) =>
      current
        ? {
            ...current,
            segments: current.segments.map((segment) => ({
              ...segment,
              tokens: segment.tokens.map((token) =>
                token.key === word.key ? { ...token, ...word } : token,
              ),
            })),
          }
        : current,
    )
    setSelectedWord((current) =>
      current?.key === word.key ? { ...current, ...word } : current,
    )
  }

  async function selectWord(token: Token, segmentIndex: number) {
    setSelectedWord({ ...token, segmentIndex })
    if (token.gloss || !lesson) return
    setLoadingWord(true)
    setError(null)
    const context = lesson.segments
      .slice(Math.max(0, segmentIndex - 1), segmentIndex + 2)
      .map((segment) => segment.text)
      .join(" ")
    try {
      mergeWord(await lookupWord(token.key, token.surface, context))
    } catch (lookupError) {
      setError(lookupError instanceof Error ? lookupError.message : "Woordenboek niet beschikbaar")
    } finally {
      setLoadingWord(false)
    }
  }

  async function setWordStatus(status: WordStatus) {
    if (!selectedWord) return
    try {
      mergeWord(await patchWord(selectedWord.key, { status }))
    } catch (patchError) {
      setError(patchError instanceof Error ? patchError.message : "Woord bijwerken mislukt")
    }
  }

  async function saveNote() {
    if (!selectedWord) return
    try {
      mergeWord(await patchWord(selectedWord.key, { note: selectedWord.note }))
    } catch (patchError) {
      setError(patchError instanceof Error ? patchError.message : "Notitie opslaan mislukt")
    }
  }

  function updatePlaybackTime(seconds: number) {
    setCurrentTime(seconds)
    const current = lessonRef.current
    if (current) {
      const index = current.segments.findIndex(
        (segment) => seconds * 1000 >= segment.start_ms && seconds * 1000 < segment.end_ms,
      )
      if (index >= 0) {
        setCurrentSegment(index)
        const chapterId = current.segments[index]?.chapter_id
        if (chapterId != null && current.chapters?.length) {
          const nextChapter = current.chapters.findIndex((ch) => ch.id === chapterId)
          if (nextChapter >= 0) setChapterIdx(nextChapter)
        }
      }
    }
  }

  async function selectEpubWord(surface: string, key: string) {
    const tokenFromLesson = lesson?.segments
      .flatMap((segment, segmentIndex) =>
        segment.tokens.map((token) => ({ ...token, segmentIndex })),
      )
      .find((token) => token.key === key)
    const token: Token = tokenFromLesson ?? {
      idx: 0,
      surface,
      key,
      status: "unknown",
      gloss: null,
      note: null,
    }
    await selectWord(token, tokenFromLesson?.segmentIndex ?? currentSegment)
  }

  function seek(seconds: number) {
    if (isYouTube && ytPlayerRef.current) {
      ytPlayerRef.current.seekTo(seconds, true)
    } else if (audioRef.current) {
      audioRef.current.currentTime = seconds
    }
    updatePlaybackTime(seconds)
  }

  async function togglePlayback() {
    try {
      if (isYouTube) {
        const player = ytPlayerRef.current
        if (!player) return
        if (player.getPlayerState() === window.YT?.PlayerState.PLAYING) player.pauseVideo()
        else player.playVideo()
        return
      }
      const audio = audioRef.current
      if (!audio) return
      if (audio.paused) await audio.play()
      else audio.pause()
    } catch {
      setError("Audio kon niet worden afgespeeld")
    }
  }

  useEffect(() => {
    if (!isYouTube || !videoId || !ytHostRef.current) {
      try {
        ytPlayerRef.current?.destroy()
      } catch {
        // already torn down
      }
      ytPlayerRef.current = null
      if (ytHostRef.current) ytHostRef.current.replaceChildren()
      return
    }

    const host = ytHostRef.current
    let cancelled = false
    let poll: number | undefined

    void loadYouTubeApi().then(() => {
      if (cancelled || !window.YT) return
      try {
        ytPlayerRef.current?.destroy()
      } catch {
        // already torn down
      }
      // YT.Player replaces its target node; keep that off React's tree.
      host.replaceChildren()
      const mount = document.createElement("div")
      mount.style.width = "100%"
      mount.style.height = "100%"
      host.appendChild(mount)
      const player = new window.YT.Player(mount, {
        videoId,
        width: "100%",
        height: "100%",
        playerVars: {
          controls: 0,
          modestbranding: 1,
          rel: 0,
          playsinline: 1,
          enablejsapi: 1,
        },
        events: {
          onReady: () => {
            if (!cancelled) setDuration(player.getDuration() || 0)
          },
          onStateChange: (event) => {
            if (cancelled || !window.YT) return
            setPlaying(event.data === window.YT.PlayerState.PLAYING)
            if (event.data === window.YT.PlayerState.ENDED) setPlaying(false)
          },
        },
      })
      ytPlayerRef.current = player
      poll = window.setInterval(() => {
        if (!ytPlayerRef.current) return
        try {
          const seconds = ytPlayerRef.current.getCurrentTime()
          if (Number.isFinite(seconds)) updatePlaybackTime(seconds)
        } catch {
          // player not ready yet
        }
      }, 250)
    })

    return () => {
      cancelled = true
      if (poll) window.clearInterval(poll)
      try {
        ytPlayerRef.current?.destroy()
      } catch {
        // already torn down
      }
      ytPlayerRef.current = null
      host.replaceChildren()
    }
  }, [isYouTube, videoId, lessonId])

  const fallbackDuration = (lesson?.segments.at(-1)?.end_ms ?? 0) / 1000
  const playerDuration = duration || fallbackDuration
  const source = mediaUrl(lesson?.media_path ?? null)
  const canPlay = isYouTube || Boolean(source)

  return (
    <div className="min-h-dvh bg-stone-50 text-stone-950">
      <header className="flex h-14 items-center justify-between border-b bg-white px-5">
        <button
          type="button"
          onClick={() => {
            window.location.hash = ""
            setLessonId(null)
            setLesson(null)
          }}
          className="flex items-center gap-2 font-semibold"
        >
          <span className="grid size-8 place-items-center rounded-lg bg-stone-950 text-white">
            <BookOpen className="size-4" />
          </span>
          Begrijpelijk
        </button>
        <span className="text-sm text-muted-foreground">Nederlands</span>
      </header>

      <main className="mx-auto grid max-w-[1500px] gap-4 p-4 pb-24 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section className="min-w-0 space-y-4">
          {isYouTube && (
            <div className="relative aspect-video overflow-hidden rounded-2xl bg-stone-900 text-white shadow-sm">
              <div
                ref={ytHostRef}
                className="absolute inset-0 [&_iframe]:h-full [&_iframe]:w-full"
              />
            </div>
          )}
          {!isYouTube && source && (
            <audio
              ref={audioRef}
              src={source}
              className="hidden"
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
              onTimeUpdate={(event) => updatePlaybackTime(event.currentTarget.currentTime)}
              onEnded={() => setPlaying(false)}
            />
          )}

          <section className="rounded-2xl border bg-white shadow-sm">
            <div className="flex items-center justify-between gap-3 border-b px-5 py-4">
              <div className="min-w-0">
                <h1 className="truncate font-semibold">
                  {isEpub ? (lesson?.title ?? "E-book") : "Transcript"}
                </h1>
                <p className="text-sm text-muted-foreground">
                  {isEpub
                    ? "Klik op een woord voor de betekenis · audio onderaan"
                    : "Klik op een regel om te zoeken, of op een woord voor de betekenis"}
                </p>
              </div>
              <div className="flex shrink-0 gap-3 text-xs text-muted-foreground">
                <span><i className="mr-1 inline-block size-2 rounded-full bg-sky-300" />Nieuw</span>
                <span><i className="mr-1 inline-block size-2 rounded-full bg-amber-300" />Leren</span>
              </div>
            </div>

            {isEpub && chapters.length > 0 ? (
              <div className="flex h-[min(70vh,640px)] min-h-[420px] flex-col md:flex-row">
                <nav className="max-h-40 w-full shrink-0 overflow-y-auto border-b md:max-h-none md:w-52 md:border-b-0 md:border-r">
                  <ul className="space-y-0.5 p-2">
                    {chapters.map((chapter, idx) => (
                      <li key={chapter.id}>
                        <button
                          type="button"
                          onClick={() => setChapterIdx(idx)}
                          className={cn(
                            "w-full rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-stone-50",
                            idx === chapterIdx && "bg-sky-50 font-medium text-sky-950",
                          )}
                        >
                          {chapter.title}
                        </button>
                      </li>
                    ))}
                  </ul>
                </nav>
                <ScrollArea className="min-h-0 flex-1">
                  <div className="p-4">
                    {activeChapter && (
                      <EpubChapter
                        key={activeChapter.id}
                        html={activeChapter.html}
                        statusByKey={epubStatusByKey}
                        activeSegmentId={activeSegmentId}
                        onWordClick={(surface, key) => void selectEpubWord(surface, key)}
                      />
                    )}
                  </div>
                </ScrollArea>
              </div>
            ) : (
              <ScrollArea className="h-[420px]">
                <div className="space-y-1 p-3">
                  {lesson?.segments.map((segment, segmentIndex) => (
                    <div
                      key={segment.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => seek(segment.start_ms / 1000)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") seek(segment.start_ms / 1000)
                      }}
                      className={cn(
                        "flex w-full gap-4 rounded-xl px-3 py-4 text-left transition-colors hover:bg-stone-50",
                        segmentIndex === currentSegment && "bg-sky-50 ring-1 ring-inset ring-sky-100",
                      )}
                    >
                      <span className="w-10 pt-1 font-mono text-xs text-muted-foreground">
                        {formatTime(segment.start_ms / 1000)}
                      </span>
                      <span className="flex-1 text-[1.05rem] leading-8">
                        {segment.tokens.map((token) => (
                          <button
                            type="button"
                            key={`${segment.id}-${token.idx}`}
                            onClick={(event) => {
                              event.stopPropagation()
                              void selectWord(token, segmentIndex)
                            }}
                            className={cn("mr-1 rounded px-0.5 py-0.5 transition-colors", tint[token.status])}
                          >
                            {token.surface}
                          </button>
                        ))}
                      </span>
                    </div>
                  ))}
                  {!lesson && (
                    <p className="py-16 text-center text-sm text-muted-foreground">
                      Selecteer een les in de bibliotheek.
                    </p>
                  )}
                </div>
              </ScrollArea>
            )}
          </section>
        </section>

        <aside className="flex min-h-[650px] flex-col gap-4 rounded-2xl border bg-white p-4 shadow-sm">
          <section>
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Geselecteerd woord</p>
                <h2 className="mt-2 text-3xl font-semibold">{selectedWord?.surface ?? "—"}</h2>
              </div>
              {selectedWord && (
                <span className={cn("rounded-full px-2 py-1 text-xs font-medium", tint[selectedWord.status])}>
                  {statusLabel[selectedWord.status]}
                </span>
              )}
            </div>
            <div className="mt-5 min-h-28 rounded-xl bg-stone-50 p-4">
              <div className="mb-2 flex items-center gap-2 text-xs font-medium text-muted-foreground">
                {loadingWord ? <LoaderCircle className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
                Contextuele betekenis
              </div>
              <p className="text-lg font-medium">{selectedWord?.gloss ?? (selectedWord ? "Betekenis ophalen…" : "Kies een woord")}</p>
              {selectedWord && (
                <textarea
                  value={selectedWord.note ?? ""}
                  onChange={(event) => setSelectedWord({ ...selectedWord, note: event.target.value })}
                  onBlur={() => void saveNote()}
                  placeholder="Eigen notitie…"
                  className="mt-3 min-h-14 w-full resize-y rounded-md border bg-white p-2 text-sm"
                />
              )}
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2">
              {(["unknown", "learning", "known"] as const).map((status) => (
                <Button
                  key={status}
                  type="button"
                  disabled={!selectedWord}
                  variant={selectedWord?.status === status ? "default" : "outline"}
                  size="sm"
                  onClick={() => void setWordStatus(status)}
                >
                  {status === "known" && <Check />}
                  {statusLabel[status]}
                </Button>
              ))}
            </div>
            {error && <p className="mt-3 text-xs text-red-600">{error}</p>}
          </section>

          <Separator />
          <Library
            selectedId={lessonId}
            onSelect={selectLesson}
            onDeleted={(id) => {
              if (id === lessonId) {
                window.location.hash = ""
                setLessonId(null)
                setLesson(null)
              }
            }}
          />
        </aside>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-20 border-t bg-white/95 shadow-[0_-8px_25px_rgba(0,0,0,0.06)] backdrop-blur">
        <div className="mx-auto flex h-20 max-w-[1500px] items-center gap-4 px-5">
          <Button
            type="button"
            size="icon-lg"
            disabled={!canPlay}
            aria-label={playing ? "Pauzeren" : "Afspelen"}
            onClick={togglePlayback}
            className="rounded-full"
          >
            {playing ? <Pause className="fill-current" /> : <Play className="ml-0.5 fill-current" />}
          </Button>
          <span className="w-10 font-mono text-xs">{formatTime(currentTime)}</span>
          <Slider
            aria-label="Afspeelpositie"
            value={[currentTime]}
            max={playerDuration || 1}
            step={0.1}
            onValueChange={(value) => seek(value[0] ?? 0)}
          />
          <span className="w-10 font-mono text-xs text-muted-foreground">{formatTime(playerDuration)}</span>
          <div className="hidden items-center gap-1 text-xs text-muted-foreground sm:flex">
            <Clock3 className="size-3.5" />
            1×
          </div>
        </div>
      </div>
    </div>
  )
}
