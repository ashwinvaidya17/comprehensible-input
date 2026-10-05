export const API_BASE = "/api"

export type WordStatus = "unknown" | "learning" | "known"

export type Word = {
  key: string
  status: WordStatus
  gloss: string | null
  note: string | null
}

export type Token = Word & {
  idx: number
  surface: string
}

export type Segment = {
  id: number
  idx: number
  start_ms: number
  end_ms: number
  text: string
  tokens: Token[]
}

export type LessonSummary = {
  id: number
  title: string
  source_type: "text" | "epub" | "youtube"
  source_url: string | null
  status: "pending" | "processing" | "ready" | "error"
  progress: number
  error: string | null
  media_path: string | null
  created_at: string
}

export type Lesson = LessonSummary & {
  segments: Segment[]
}

export type LessonStatus = Pick<LessonSummary, "status" | "progress" | "error">

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: init?.body
      ? { "content-type": "application/json", ...init.headers }
      : init?.headers,
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null
    const detail = body?.detail
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .map((item) =>
                typeof item === "object" && item !== null && "msg" in item
                  ? String(item.msg)
                  : String(item),
              )
              .join("; ")
          : `Request failed (${response.status})`
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

export const listLessons = () => request<LessonSummary[]>("/lessons")
export const getLesson = (id: number) => request<Lesson>(`/lessons/${id}`)
export const getLessonStatus = (id: number) =>
  request<LessonStatus>(`/lessons/${id}/status`)

export const importTextLesson = (title: string, text: string) =>
  request<{ id: number }>("/lessons/text", {
    method: "POST",
    body: JSON.stringify({ title, text }),
  })

export const importYouTubeLesson = (url: string) =>
  request<{ id: number }>("/lessons/youtube", {
    method: "POST",
    body: JSON.stringify({ url }),
  })

export const patchWord = (
  key: string,
  patch: Partial<Pick<Word, "status" | "gloss" | "note">>,
) =>
  request<Word>(`/words/${encodeURIComponent(key)}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  })

export const lookupWord = (key: string, surface: string, context: string) =>
  request<Word>(`/words/${encodeURIComponent(key)}/lookup`, {
    method: "POST",
    body: JSON.stringify({ surface, context }),
  })

export function mediaUrl(path: string | null): string | null {
  if (!path) return null
  return `/media/${path.split(/[/\\]/).at(-1)}`
}
