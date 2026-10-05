import { type FormEvent, useCallback, useEffect, useRef, useState } from "react"
import { LoaderCircle } from "lucide-react"

import {
  getLessonStatus,
  importTextLesson,
  importYouTubeLesson,
  listLessons,
  type LessonSummary,
} from "@/api"
import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"

type LibraryProps = {
  selectedId: number | null
  onSelect: (id: number) => void
}

const sourceLabel = { text: "Tekst", epub: "E-book", youtube: "YouTube" } as const

export function Library({ selectedId, onSelect }: LibraryProps) {
  const [lessons, setLessons] = useState<LessonSummary[]>([])
  const [youtubeUrl, setYoutubeUrl] = useState("")
  const [title, setTitle] = useState("")
  const [text, setText] = useState("")
  const [submitting, setSubmitting] = useState(false)
  const [navigateWhenReady, setNavigateWhenReady] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const didInitialLoad = useRef(false)

  const loadLessons = useCallback(async () => {
    try {
      const next = await listLessons()
      setLessons(next)
      setError(null)
      if (!didInitialLoad.current && selectedId === null) {
        const firstReady = next.find((lesson) => lesson.status === "ready")
        if (firstReady) onSelect(firstReady.id)
      }
      didInitialLoad.current = true
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Lessen laden mislukt")
    }
  }, [onSelect, selectedId])

  useEffect(() => {
    // Loading remote state is the synchronization this effect owns.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadLessons()
  }, [loadLessons])

  const lessonsRef = useRef(lessons)
  useEffect(() => {
    lessonsRef.current = lessons
  }, [lessons])

  const pollActiveStatuses = useCallback(async () => {
    const activeIds = lessonsRef.current
      .filter((lesson) => lesson.status === "pending" || lesson.status === "processing")
      .map((lesson) => lesson.id)
    if (activeIds.length === 0) return

    const results = await Promise.all(
      activeIds.map(async (id) => {
        try {
          const status = await getLessonStatus(id)
          return { id, status }
        } catch {
          return null
        }
      }),
    )

    setLessons((prev) => {
      let next = prev
      for (const result of results) {
        if (!result) continue
        next = next.map((lesson) =>
          lesson.id === result.id ? { ...lesson, ...result.status } : lesson,
        )
      }
      return next
    })
  }, [])

  const hasActiveImport = lessons.some(
    (lesson) => lesson.status === "pending" || lesson.status === "processing",
  )

  useEffect(() => {
    if (!hasActiveImport) return
    void pollActiveStatuses()
    const timer = window.setInterval(() => void pollActiveStatuses(), 1000)
    return () => window.clearInterval(timer)
  }, [hasActiveImport, pollActiveStatuses])

  useEffect(() => {
    if (navigateWhenReady === null) return

    const id = navigateWhenReady
    const poll = async () => {
      try {
        const status = await getLessonStatus(id)
        setLessons((prev) =>
          prev.map((lesson) => (lesson.id === id ? { ...lesson, ...status } : lesson)),
        )
        if (status.status === "ready") {
          onSelect(id)
          setNavigateWhenReady(null)
        } else if (status.status === "error") {
          setError(status.error ?? "Importeren mislukt")
          setNavigateWhenReady(null)
        }
      } catch {
        // keep polling until ready/error or unmount
      }
    }

    void poll()
    const timer = window.setInterval(() => void poll(), 1000)
    return () => window.clearInterval(timer)
  }, [navigateWhenReady, onSelect])

  async function submitYouTube(event: FormEvent) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const { id } = await importYouTubeLesson(youtubeUrl)
      setYoutubeUrl("")
      setNavigateWhenReady(id)
      await loadLessons()
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Importeren mislukt")
    } finally {
      setSubmitting(false)
    }
  }

  async function submitText(event: FormEvent) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const { id } = await importTextLesson(title, text)
      setTitle("")
      setText("")
      setNavigateWhenReady(id)
      await loadLessons()
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Importeren mislukt")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Lessen</h2>
        <span className="text-xs text-muted-foreground">{lessons.length}</span>
      </div>
      <ScrollArea className="min-h-36 flex-1 pr-3">
        <div className="space-y-2">
          {lessons.map((lesson) => (
            <button
              key={lesson.id}
              type="button"
              disabled={lesson.status !== "ready"}
              onClick={() => onSelect(lesson.id)}
              className={cn(
                "w-full rounded-xl border p-3 text-left transition-colors enabled:hover:bg-muted disabled:cursor-default disabled:opacity-70",
                lesson.id === selectedId && "border-sky-200 bg-sky-50",
              )}
            >
              <span className="block text-sm font-medium leading-snug">{lesson.title}</span>
              <span className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
                {(lesson.status === "pending" || lesson.status === "processing") && (
                  <LoaderCircle className="size-3 animate-spin" />
                )}
                {sourceLabel[lesson.source_type]}
                {lesson.status !== "ready" && ` · ${lesson.status} ${lesson.progress}%`}
              </span>
            </button>
          ))}
          {lessons.length === 0 && (
            <p className="py-5 text-center text-xs text-muted-foreground">Nog geen lessen</p>
          )}
        </div>
      </ScrollArea>

      <details className="mt-3 border-t pt-3">
        <summary className="text-sm font-medium">Les importeren</summary>
        <div className="mt-3 space-y-4">
          <form className="flex gap-2" onSubmit={submitYouTube}>
            <input
              required
              type="url"
              value={youtubeUrl}
              onChange={(event) => setYoutubeUrl(event.target.value)}
              placeholder="YouTube-URL"
              className="min-w-0 flex-1 rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <button
              disabled={submitting}
              className="rounded-md bg-stone-950 px-3 text-xs font-medium text-white disabled:opacity-50"
            >
              Voeg toe
            </button>
          </form>
          <form className="space-y-2" onSubmit={submitText}>
            <input
              required
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Titel"
              className="w-full rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <textarea
              required
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Plak Nederlandse tekst…"
              className="min-h-20 w-full resize-y rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <button
              disabled={submitting}
              className="w-full rounded-md bg-stone-950 py-1.5 text-xs font-medium text-white disabled:opacity-50"
            >
              Maak tekstles
            </button>
          </form>
        </div>
      </details>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </section>
  )
}

