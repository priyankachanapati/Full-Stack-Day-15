import type { RefObject } from 'react'

export interface NotFoundPageProps {
  headingRef: RefObject<HTMLHeadingElement | null>
}

export function NotFoundPage({ headingRef }: NotFoundPageProps) {
  return (
    <section>
      <h1 ref={headingRef} tabIndex={-1}>
        Page not found
      </h1>
      <p>The page you asked for does not exist.</p>
      <p>
        <a href="#/">Return to tickets</a>
      </p>
    </section>
  )
}
