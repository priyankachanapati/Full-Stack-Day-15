export type FieldErrors = Record<string, string>

/** Same limits as the API, applied after trimming. */
export const LIMITS = {
  title: { min: 3, max: 100 },
  description: { min: 1, max: 2000 },
  body: { min: 1, max: 1000 },
} as const

export function checkLength(label: string, value: string, limit: { min: number; max: number }): string | undefined {
  const length = [...value.trim()].length
  if (length === 0) return `${label} is required.`
  if (length < limit.min) return `${label} needs at least ${limit.min} characters.`
  if (length > limit.max) return `${label} can have at most ${limit.max} characters.`
  return undefined
}
