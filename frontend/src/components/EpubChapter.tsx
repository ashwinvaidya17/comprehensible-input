import { useEffect, useRef } from "react"

import type { WordStatus } from "@/api"
import { cn } from "@/lib/utils"

const tint: Record<WordStatus, string> = {
  unknown: "bg-sky-100 text-sky-950 hover:bg-sky-200",
  learning: "bg-amber-100 text-amber-950 hover:bg-amber-200",
  known: "hover:bg-muted",
}

const WORD_RE = /[A-Za-zÀ-öø-ÿÆæØøÅåÄäÖöÜü]+(?:'[A-Za-zÀ-öø-ÿ]+)?/gu

function normalizeKey(surface: string) {
  return surface.replace(/^[\s.,!?;:"'()[\]]+|[\s.,!?;:"'()[\]]+$/g, "").toLowerCase()
}

type EpubChapterProps = {
  html: string
  statusByKey: Map<string, WordStatus>
  activeSegmentId: number | null
  onWordClick: (surface: string, key: string) => void
}

export function EpubChapter({
  html,
  statusByKey,
  activeSegmentId,
  onWordClick,
}: EpubChapterProps) {
  const rootRef = useRef<HTMLDivElement>(null)
  const onWordClickRef = useRef(onWordClick)
  onWordClickRef.current = onWordClick

  useEffect(() => {
    const root = rootRef.current
    if (!root) return
    root.innerHTML = html

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
    const textNodes: Text[] = []
    let node = walker.nextNode()
    while (node) {
      if (
        node.parentElement &&
        !["SCRIPT", "STYLE"].includes(node.parentElement.tagName) &&
        node.textContent?.trim()
      ) {
        textNodes.push(node as Text)
      }
      node = walker.nextNode()
    }

    for (const textNode of textNodes) {
      const text = textNode.textContent ?? ""
      const frag = document.createDocumentFragment()
      let last = 0
      for (const match of text.matchAll(WORD_RE)) {
        const surface = match[0]
        const start = match.index ?? 0
        if (start > last) frag.append(text.slice(last, start))
        const key = normalizeKey(surface)
        const btn = document.createElement("button")
        btn.type = "button"
        btn.textContent = surface
        btn.dataset.wordKey = key
        btn.className = "rounded px-0.5 py-0.5 transition-colors"
        btn.addEventListener("click", (event) => {
          event.preventDefault()
          event.stopPropagation()
          onWordClickRef.current(surface, key)
        })
        frag.append(btn)
        last = start + surface.length
      }
      if (last < text.length) frag.append(text.slice(last))
      textNode.parentNode?.replaceChild(frag, textNode)
    }
  }, [html])

  useEffect(() => {
    const root = rootRef.current
    if (!root) return
    root.querySelectorAll<HTMLButtonElement>("button[data-word-key]").forEach((btn) => {
      const key = btn.dataset.wordKey ?? ""
      btn.className = cn(
        "rounded px-0.5 py-0.5 transition-colors",
        tint[statusByKey.get(key) ?? "unknown"],
      )
    })
  }, [statusByKey, html])

  useEffect(() => {
    const root = rootRef.current
    if (!root) return
    root.querySelectorAll("[data-segment-id]").forEach((el) => {
      el.classList.toggle(
        "epub-active-segment",
        activeSegmentId !== null && el.getAttribute("data-segment-id") === String(activeSegmentId),
      )
    })
    if (activeSegmentId !== null) {
      root
        .querySelector(`[data-segment-id="${activeSegmentId}"]`)
        ?.scrollIntoView({ block: "nearest", behavior: "smooth" })
    }
  }, [activeSegmentId, html])

  return (
    <div
      ref={rootRef}
      className={cn(
        "epub-chapter prose prose-stone max-w-none px-1 py-2 text-[1.05rem] leading-8",
        "[&_img]:my-4 [&_img]:max-h-[28rem] [&_img]:w-auto [&_img]:max-w-full [&_img]:rounded-lg [&_img]:shadow-sm",
        "[&_.epub-active-segment]:rounded-md [&_.epub-active-segment]:bg-sky-50 [&_.epub-active-segment]:ring-1 [&_.epub-active-segment]:ring-sky-100",
      )}
    />
  )
}
