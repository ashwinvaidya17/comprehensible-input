import { useState } from "react"
import { BookOpen, Check, Clock3, Pause, Play, Sparkles } from "lucide-react"

import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { Slider } from "@/components/ui/slider"
import { cn } from "@/lib/utils"
import { Library } from "@/pages/Library"

type WordStatus = "unknown" | "learning" | "known"

type Token = {
  text: string
  status?: WordStatus
}

const transcript: { time: string; current?: boolean; tokens: Token[] }[] = [
  {
    time: "0:00",
    tokens: [
      { text: "Nederland", status: "known" },
      { text: "staat", status: "known" },
      { text: "bekend", status: "learning" },
      { text: "als", status: "known" },
      { text: "fietsland.", status: "unknown" },
    ],
  },
  {
    time: "0:05",
    current: true,
    tokens: [
      { text: "Maar", status: "known" },
      { text: "waarom", status: "known" },
      { text: "pakken", status: "unknown" },
      { text: "Nederlanders", status: "known" },
      { text: "zo", status: "known" },
      { text: "vaak", status: "learning" },
      { text: "de", status: "known" },
      { text: "fiets?", status: "known" },
    ],
  },
  {
    time: "0:10",
    tokens: [
      { text: "Dat", status: "known" },
      { text: "komt", status: "known" },
      { text: "onder", status: "known" },
      { text: "andere", status: "known" },
      { text: "door", status: "known" },
      { text: "de", status: "known" },
      { text: "vlakke", status: "unknown" },
      { text: "wegen", status: "learning" },
      { text: "en", status: "known" },
      { text: "goede", status: "known" },
      { text: "fietspaden.", status: "unknown" },
    ],
  },
  {
    time: "0:17",
    tokens: [
      { text: "Ook", status: "known" },
      { text: "is", status: "known" },
      { text: "fietsen", status: "known" },
      { text: "goedkoop,", status: "learning" },
      { text: "gezond", status: "unknown" },
      { text: "en", status: "known" },
      { text: "heel", status: "known" },
      { text: "gewoon.", status: "known" },
    ],
  },
]

const tint: Record<WordStatus, string> = {
  unknown: "bg-sky-100 text-sky-950 hover:bg-sky-200",
  learning: "bg-amber-100 text-amber-950 hover:bg-amber-200",
  known: "hover:bg-muted",
}

export function Reader() {
  const [playing, setPlaying] = useState(false)
  const [status, setStatus] = useState<WordStatus>("learning")

  return (
    <div className="min-h-dvh bg-stone-50 text-stone-950">
      <header className="flex h-14 items-center justify-between border-b bg-white px-5">
        <div className="flex items-center gap-2 font-semibold">
          <span className="grid size-8 place-items-center rounded-lg bg-stone-950 text-white">
            <BookOpen className="size-4" />
          </span>
          Begrijpelijk
        </div>
        <span className="text-sm text-muted-foreground">Nederlands</span>
      </header>

      <main className="mx-auto grid max-w-[1500px] gap-4 p-4 pb-24 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section className="min-w-0 space-y-4">
          <div className="relative aspect-video overflow-hidden rounded-2xl bg-stone-900 text-white shadow-sm">
            <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_25%,rgba(56,189,248,0.25),transparent_35%),linear-gradient(135deg,#1c1917,#292524)]" />
            <div className="absolute inset-0 grid place-items-center">
              <div className="text-center">
                <span className="mx-auto mb-4 grid size-16 place-items-center rounded-full bg-white/15 backdrop-blur">
                  <Play className="ml-1 size-7 fill-white" />
                </span>
                <p className="text-lg font-medium">Waarom fietsen Nederlanders zoveel?</p>
                <p className="mt-1 text-sm text-white/60">NOS op 3 · 8:42</p>
              </div>
            </div>
          </div>

          <section className="rounded-2xl border bg-white shadow-sm">
            <div className="flex items-center justify-between border-b px-5 py-4">
              <div>
                <h1 className="font-semibold">Transcript</h1>
                <p className="text-sm text-muted-foreground">Klik op een woord voor de betekenis</p>
              </div>
              <div className="flex gap-3 text-xs text-muted-foreground">
                <span><i className="mr-1 inline-block size-2 rounded-full bg-sky-300" />Nieuw</span>
                <span><i className="mr-1 inline-block size-2 rounded-full bg-amber-300" />Leren</span>
              </div>
            </div>
            <ScrollArea className="h-[340px]">
              <div className="space-y-1 p-3">
                {transcript.map((line) => (
                  <button
                    key={line.time}
                    type="button"
                    className={cn(
                      "flex w-full gap-4 rounded-xl px-3 py-4 text-left transition-colors hover:bg-stone-50",
                      line.current && "bg-sky-50 ring-1 ring-inset ring-sky-100",
                    )}
                  >
                    <span className="w-10 pt-1 font-mono text-xs text-muted-foreground">{line.time}</span>
                    <span className="flex-1 text-[1.05rem] leading-8">
                      {line.tokens.map((token, index) => (
                        <span
                          key={`${token.text}-${index}`}
                          className={cn("mr-1 rounded px-0.5 py-0.5 transition-colors", tint[token.status ?? "known"])}
                        >
                          {token.text}
                        </span>
                      ))}
                    </span>
                  </button>
                ))}
              </div>
            </ScrollArea>
          </section>
        </section>

        <aside className="flex min-h-[650px] flex-col gap-4 rounded-2xl border bg-white p-4 shadow-sm">
          <section>
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Geselecteerd woord</p>
                <h2 className="mt-2 text-3xl font-semibold">pakken</h2>
              </div>
              <span className="rounded-full bg-sky-100 px-2 py-1 text-xs font-medium text-sky-800">nieuw</span>
            </div>
            <div className="mt-5 rounded-xl bg-stone-50 p-4">
              <div className="mb-2 flex items-center gap-2 text-xs font-medium text-muted-foreground">
                <Sparkles className="size-3.5" />
                Contextuele betekenis
              </div>
              <p className="text-lg font-medium">to take / grab</p>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                “Pakken” betekent hier dat mensen ervoor kiezen om de fiets te gebruiken.
              </p>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2">
              {(["unknown", "learning", "known"] as const).map((value) => (
                <Button
                  key={value}
                  type="button"
                  variant={status === value ? "default" : "outline"}
                  size="sm"
                  onClick={() => setStatus(value)}
                  className="capitalize"
                >
                  {value === "known" && <Check />}
                  {{ unknown: "Nieuw", learning: "Leren", known: "Bekend" }[value]}
                </Button>
              ))}
            </div>
          </section>

          <Separator />
          <Library />
        </aside>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-20 border-t bg-white/95 shadow-[0_-8px_25px_rgba(0,0,0,0.06)] backdrop-blur">
        <div className="mx-auto flex h-20 max-w-[1500px] items-center gap-4 px-5">
          <Button
            type="button"
            size="icon-lg"
            aria-label={playing ? "Pauzeren" : "Afspelen"}
            onClick={() => setPlaying((value) => !value)}
            className="rounded-full"
          >
            {playing ? <Pause className="fill-current" /> : <Play className="ml-0.5 fill-current" />}
          </Button>
          <span className="w-10 font-mono text-xs">0:08</span>
          <Slider aria-label="Afspeelpositie" defaultValue={[8]} max={522} step={1} />
          <span className="w-10 font-mono text-xs text-muted-foreground">8:42</span>
          <div className="hidden items-center gap-1 text-xs text-muted-foreground sm:flex">
            <Clock3 className="size-3.5" />
            1×
          </div>
        </div>
      </div>
    </div>
  )
}

