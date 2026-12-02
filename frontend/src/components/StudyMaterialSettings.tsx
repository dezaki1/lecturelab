import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import type { GenerationSettings } from '@/lib/types'

const PARTS: Record<string, { label: string; hint: string }> = {
  summary: { label: 'Summary', hint: '5-8 bullets and the 3 things to remember' },
  notes: { label: 'Notes', hint: 'the long version: every topic with definitions, formulas, examples' },
  glossary: { label: 'Glossary', hint: 'every technical term with a definition' },
  announcements: { label: 'Announcements', hint: 'deadlines and exam logistics, for the planner' },
  flashcards: { label: 'Flashcards', hint: 'for the Review page' },
  exercises: { label: 'Exercises', hint: 'worked practice problems' },
  questions: { label: 'Exam questions', hint: 'also used by the exam simulator' },
}

/** When study material is made and which parts: the main lever on what the AI costs. */
export function StudyMaterialSettings() {
  const qc = useQueryClient()
  const { data: g } = useQuery({ queryKey: ['generation-settings'], queryFn: api.generationSettings })
  const save = useMutation({
    mutationFn: api.setGeneration,
    onSuccess: (d: GenerationSettings) => qc.setQueryData(['generation-settings'], d),
    onError: (e: Error) => toast.error(e.message),
  })
  if (!g) return null
  const toggle = (kind: string, on: boolean) =>
    save.mutate({ skip: on ? g.skip.filter((k) => k !== kind) : [...g.skip, kind] })

  return (
    <section className="mt-6 space-y-4 rounded-lg border bg-card p-5">
      <div>
        <h2 className="font-semibold">Study material</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Recording, transcription and search are free (they run on this PC). Only the AI-written material
          costs money, so make it for the lectures you actually study.
        </p>
      </div>
      <label className="flex items-start gap-3 text-sm">
        <Switch
          className="mt-0.5"
          checked={g.auto}
          onCheckedChange={(v) => save.mutate({ auto: v })}
          disabled={save.isPending}
        />
        <span>
          <span className="font-medium">Make it automatically after each lecture</span>
          <span className="block text-muted-foreground">
            Off: a lecture stays recorded, transcribed and searchable, and gets its material when you press{' '}
            <b>Generate</b> on its page (Jobs has one button for all waiting lectures).
          </span>
        </span>
      </label>
      <label className="flex items-start gap-3 text-sm">
        <Switch
          className="mt-0.5"
          checked={g.subject_hub_auto}
          onCheckedChange={(v) => save.mutate({ subject_hub_auto: v })}
          disabled={save.isPending}
        />
        <span>
          <span className="font-medium">Update the course overview after each lecture</span>
          <span className="block text-muted-foreground">
            Off: it is rewritten only when you press <b>Update</b> on the course page.
          </span>
        </span>
      </label>
      <div className="text-sm">
        <p className="font-medium">Parts to make</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {g.skippable.map((kind) => (
            <label key={kind} className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-primary"
                checked={!g.skip.includes(kind)}
                onChange={(e) => toggle(kind, e.target.checked)}
                disabled={save.isPending}
              />
              <span>
                {PARTS[kind]?.label ?? kind}
                <span className="block text-xs text-muted-foreground">{PARTS[kind]?.hint}</span>
              </span>
            </label>
          ))}
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          Exam hints are always made: the lecture is read once for them and the other parts reuse it.
        </p>
      </div>
    </section>
  )
}
