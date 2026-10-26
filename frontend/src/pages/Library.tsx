import { type FormEvent, useCallback, useEffect, useRef, useState } from "react"
import { Check, ExternalLink, LoaderCircle, RotateCcw, Trash2 } from "lucide-react"

import {
  deleteLesson,
  getLessonStatus,
  importEpubLesson,
  importTextLesson,
  importYouTubeLesson,
  listLessons,
  patchLesson,
  type LessonSummary,
} from "@/api"
import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"

type LibraryProps = {
  selectedId: number | null
  onSelect: (id: number) => void
  onDeleted?: (id: number) => void
}

type LessonTab = "open" | "completed"

const sourceLabel = { text: "Tekst", epub: "E-book", youtube: "YouTube" } as const

export function Library({ selectedId, onSelect, onDeleted }: LibraryProps) {
  const [lessons, setLessons] = useState<LessonSummary[]>([])
  const [tab, setTab] = useState<LessonTab>("open")
  const [youtubeUrl, setYoutubeUrl] = useState("")
  const [title, setTitle] = useState("")
  const [text, setText] = useState("")
  const [textUrl, setTextUrl] = useState("")
  const [epubTitle, setEpubTitle] = useState("")
  const [epubFile, setEpubFile] = useState<File | null>(null)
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
        const firstReady = next.find(
          (lesson) => lesson.status === "ready" && !lesson.completed,
        )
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
    const url = textUrl.trim()
    if (!url && !text.trim()) {
      setError("Plak tekst of vul een URL in")
      return
    }
    if (!url && !title.trim()) {
      setError("Titel is verplicht bij geplakte tekst")
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const { id } = await importTextLesson(
        url
          ? { url, ...(title.trim() ? { title: title.trim() } : {}) }
          : { title: title.trim(), text },
      )
      setTitle("")
      setText("")
      setTextUrl("")
      setNavigateWhenReady(id)
      await loadLessons()
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Importeren mislukt")
    } finally {
      setSubmitting(false)
    }
  }

  async function submitEpub(event: FormEvent) {
    event.preventDefault()
    if (!epubFile) {
      setError("Kies een .epub-bestand")
      return
    }
    // Empty title → backend uses EPUB dc:title metadata.
    setSubmitting(true)
    setError(null)
    try {
      const { id } = await importEpubLesson(epubTitle.trim(), epubFile)
      setEpubTitle("")
      setEpubFile(null)
      setNavigateWhenReady(id)
      await loadLessons()
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Importeren mislukt")
    } finally {
      setSubmitting(false)
    }
  }

  async function removeLesson(id: number) {
    setError(null)
    try {
      await deleteLesson(id)
      setLessons((prev) => prev.filter((lesson) => lesson.id !== id))
      onDeleted?.(id)
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Verwijderen mislukt")
    }
  }

  async function toggleCompleted(lesson: LessonSummary) {
    setError(null)
    try {
      const updated = await patchLesson(lesson.id, { completed: !lesson.completed })
      setLessons((prev) =>
        prev.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)),
      )
    } catch (patchError) {
      setError(patchError instanceof Error ? patchError.message : "Bijwerken mislukt")
    }
  }

  const visibleLessons = lessons.filter((lesson) =>
    tab === "completed" ? lesson.completed : !lesson.completed,
  )
  const openCount = lessons.filter((lesson) => !lesson.completed).length
  const completedCount = lessons.filter((lesson) => lesson.completed).length

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Lessen</h2>
        <span className="text-xs text-muted-foreground">{visibleLessons.length}</span>
      </div>
      <div className="mb-3 grid grid-cols-2 gap-1 rounded-lg bg-stone-100 p-1">
        {(
          [
            { id: "open", label: "Open", count: openCount },
            { id: "completed", label: "Voltooid", count: completedCount },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={cn(
              "rounded-md px-2 py-1.5 text-xs font-medium transition-colors",
              tab === item.id ? "bg-white text-stone-950 shadow-sm" : "text-muted-foreground",
            )}
          >
            {item.label} ({item.count})
          </button>
        ))}
      </div>
      <ScrollArea className="min-h-36 flex-1 pr-3">
        <div className="space-y-2">
          {visibleLessons.map((lesson) => (
            <div
              key={lesson.id}
              className={cn(
                "flex items-stretch gap-1 rounded-xl border transition-colors",
                lesson.id === selectedId && "border-sky-200 bg-sky-50",
              )}
            >
              <button
                type="button"
                disabled={lesson.status !== "ready"}
                onClick={() => onSelect(lesson.id)}
                className="min-w-0 flex-1 p-3 text-left enabled:hover:bg-muted/60 disabled:cursor-default disabled:opacity-70"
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
              {lesson.source_url && (
                <a
                  href={lesson.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`Open bron van ${lesson.title}`}
                  title="Open originele bron"
                  onClick={(event) => event.stopPropagation()}
                  className="grid shrink-0 place-items-center px-2 text-muted-foreground hover:text-sky-700"
                >
                  <ExternalLink className="size-3.5" />
                </a>
              )}
              {lesson.status === "ready" && (
                <button
                  type="button"
                  aria-label={
                    lesson.completed
                      ? `Zet ${lesson.title} terug naar open`
                      : `Markeer ${lesson.title} als voltooid`
                  }
                  onClick={() => void toggleCompleted(lesson)}
                  className="shrink-0 px-2 text-muted-foreground hover:text-emerald-700"
                >
                  {lesson.completed ? <RotateCcw className="size-3.5" /> : <Check className="size-3.5" />}
                </button>
              )}
              <button
                type="button"
                aria-label={`Verwijder ${lesson.title}`}
                onClick={() => void removeLesson(lesson.id)}
                className="shrink-0 px-2.5 text-muted-foreground hover:text-red-600"
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
          {visibleLessons.length === 0 && (
            <p className="py-5 text-center text-xs text-muted-foreground">
              {tab === "completed" ? "Nog geen voltooide lessen" : "Nog geen lessen"}
            </p>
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
              type="url"
              value={textUrl}
              onChange={(event) => setTextUrl(event.target.value)}
              placeholder="Artikel-URL…"
              className="w-full rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder={textUrl.trim() ? "Titel (optioneel, anders van site)" : "Titel"}
              className="w-full rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <textarea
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
          <form className="space-y-2" onSubmit={submitEpub}>
            <input
              value={epubTitle}
              onChange={(event) => setEpubTitle(event.target.value)}
              placeholder="Titel (optioneel, anders uit e-book)"
              className="w-full rounded-md border bg-white px-2 py-1.5 text-sm"
            />
            <input
              key={epubFile ? epubFile.name + epubFile.size : "epub-empty"}
              required
              type="file"
              accept=".epub,application/epub+zip"
              onChange={(event) => setEpubFile(event.target.files?.[0] ?? null)}
              className="w-full text-xs file:mr-2 file:rounded-md file:border-0 file:bg-stone-200 file:px-2 file:py-1.5 file:text-xs"
            />
            <button
              disabled={submitting || !epubFile}
              className="w-full rounded-md bg-stone-950 py-1.5 text-xs font-medium text-white disabled:opacity-50"
            >
              Importeer e-book
            </button>
          </form>
        </div>
      </details>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </section>
  )
}

