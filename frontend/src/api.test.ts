import assert from "node:assert/strict"
import test from "node:test"

import {
  getLesson,
  importEpubLesson,
  listLessons,
  mediaUrl,
  youtubeVideoId,
} from "./api.ts"

test("API helpers request lessons and normalize absolute media paths", async () => {
  const originalFetch = globalThis.fetch
  const requests: string[] = []
  globalThis.fetch = (async (input: string | URL | Request) => {
    requests.push(String(input))
    return new Response(JSON.stringify({ id: 7, title: "Hoi", segments: [] }), {
      headers: { "content-type": "application/json" },
    })
  }) as typeof fetch

  try {
    await listLessons()
    const lesson = await getLesson(7)
    assert.deepEqual(requests, ["/api/lessons", "/api/lessons/7"])
    assert.equal(lesson.id, 7)
    assert.equal(mediaUrl("/tmp/media/lesson-7.wav"), "/media/lesson-7.wav")
    assert.equal(mediaUrl(null), null)
    assert.equal(youtubeVideoId("https://youtu.be/YqYWc-1e5NY?si=abc"), "YqYWc-1e5NY")
    assert.equal(youtubeVideoId("https://www.youtube.com/watch?v=YqYWc-1e5NY"), "YqYWc-1e5NY")
    assert.equal(youtubeVideoId(null), null)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test("importEpubLesson posts multipart without forcing JSON content-type", async () => {
  const originalFetch = globalThis.fetch
  let contentType: string | null = null
  let method = ""
  let body: BodyInit | null | undefined
  globalThis.fetch = (async (_input, init) => {
    method = init?.method ?? "GET"
    body = init?.body
    const headers = new Headers(init?.headers)
    contentType = headers.get("content-type")
    return new Response(JSON.stringify({ id: 9 }), {
      headers: { "content-type": "application/json" },
    })
  }) as typeof fetch

  try {
    const file = new File(["epub-bytes"], "boek.epub", {
      type: "application/epub+zip",
    })
    const result = await importEpubLesson("Mijn boek", file)
    assert.equal(result.id, 9)
    assert.equal(method, "POST")
    assert.equal(contentType, null)
    assert.ok(body instanceof FormData)
    assert.equal(body.get("title"), "Mijn boek")
    assert.ok(body.get("file") instanceof File)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test("API helpers render validation detail arrays as messages", async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = (async () =>
    new Response(
      JSON.stringify({
        detail: [
          { loc: ["body", "title"], msg: "Field required", type: "missing" },
          { loc: ["body", "text"], msg: "Field required", type: "missing" },
        ],
      }),
      { status: 422, headers: { "content-type": "application/json" } },
    )) as typeof fetch

  try {
    await assert.rejects(listLessons(), {
      message: "Field required; Field required",
    })
  } finally {
    globalThis.fetch = originalFetch
  }
})
