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
  chapter_id?: number | null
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
  completed: boolean
  created_at: string
}

export type Chapter = {
  id: number
  idx: number
  title: string
  html: string
}

export type Lesson = LessonSummary & {
  segments: Segment[]
  chapters?: Chapter[]
}

export type LessonStatus = Pick<LessonSummary, "status" | "progress" | "error">

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isForm = typeof FormData !== "undefined" && init?.body instanceof FormData
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: isForm
      ? init.headers
      : init?.body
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

export const importTextLesson = (
  body: { title: string; text: string } | { title?: string; url: string },
) =>
  request<{ id: number }>("/lessons/text", {
    method: "POST",
    body: JSON.stringify(body),
  })

export const importEpubLesson = (title: string, file: File) => {
  const body = new FormData()
  body.append("title", title)
  body.append("file", file)
  return request<{ id: number }>("/lessons/text", { method: "POST", body })
}

export const importYouTubeLesson = (url: string) =>
  request<{ id: number }>("/lessons/youtube", {
    method: "POST",
    body: JSON.stringify({ url }),
  })

export const deleteLesson = (id: number) =>
  request<{ ok: boolean }>(`/lessons/${id}`, { method: "DELETE" })

export const patchLesson = (id: number, patch: { completed: boolean }) =>
  request<LessonSummary>(`/lessons/${id}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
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

export function youtubeVideoId(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const parsed = new URL(url)
    if (parsed.hostname === "youtu.be") {
      return parsed.pathname.split("/").filter(Boolean)[0] ?? null
    }
    if (parsed.hostname.endsWith("youtube.com")) {
      return parsed.searchParams.get("v")
    }
  } catch {
    return null
  }
  return null
}
