import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"

const lessons = [
  { title: "Waarom fietsen Nederlanders zoveel?", meta: "8:42 · YouTube", active: true },
  { title: "Een ochtend op de markt", meta: "5:18 · Tekst" },
  { title: "De geschiedenis van Amsterdam", meta: "12:06 · YouTube" },
  { title: "Het weerbericht van vandaag", meta: "3:51 · Tekst" },
]

export function Library() {
  return (
    <section className="min-h-0 flex-1">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Lessen</h2>
        <span className="text-xs text-muted-foreground">{lessons.length}</span>
      </div>
      <ScrollArea className="h-[calc(100%-2rem)] pr-3">
        <div className="space-y-2">
          {lessons.map((lesson) => (
            <button
              key={lesson.title}
              type="button"
              className={cn(
                "w-full rounded-xl border p-3 text-left transition-colors hover:bg-muted",
                lesson.active && "border-sky-200 bg-sky-50",
              )}
            >
              <span className="block text-sm font-medium leading-snug">{lesson.title}</span>
              <span className="mt-1 block text-xs text-muted-foreground">{lesson.meta}</span>
            </button>
          ))}
        </div>
      </ScrollArea>
    </section>
  )
}

