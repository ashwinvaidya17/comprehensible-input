import assert from "node:assert/strict"
import test from "node:test"

import { getLesson, listLessons, mediaUrl, youtubeVideoId } from "./api.ts"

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
