import assert from "node:assert/strict"
import test from "node:test"

import { getLesson, listLessons, mediaUrl } from "./api.ts"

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
  } finally {
    globalThis.fetch = originalFetch
  }
})
