import { useCallback, useEffect, useRef } from 'react'
import type { MouseEvent } from 'react'
import { AccountBar } from './components/AccountBar'
import { useHashRoute } from './hooks/useHashRoute'
import { useSession } from './hooks/useSession'
import { AssistantPage } from './pages/AssistantPage'
import { LoginPage } from './pages/LoginPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { TicketAgentPage } from './pages/TicketAgentPage'
import { TicketDetailPage } from './pages/TicketDetailPage'
import { TicketsPage } from './pages/TicketsPage'

export default function App() {
  const route = useHashRoute()
  const { signedIn, signIn, signUp, signOut, loadUser } = useSession()

  const mainRef = useRef<HTMLElement | null>(null)
  const headingRef = useRef<HTMLHeadingElement | null>(null)

  const routeKey = route.name === 'detail' ? `detail-${route.id}` : route.name
  const previousRouteKey = useRef(routeKey)

  const focusMain = useCallback((event: MouseEvent<HTMLAnchorElement>): void => {
    event.preventDefault()
    mainRef.current?.focus()
  }, [])

  // Moves focus to the new page heading after navigation, but not on the first load.
  useEffect(() => {
    if (previousRouteKey.current === routeKey) return
    previousRouteKey.current = routeKey
    headingRef.current?.focus()
  }, [routeKey])

  return (
    <>
      <a className="skip-link" href="#main" onClick={focusMain}>
        Skip to main content
      </a>
      <header className="site-header">
        <nav aria-label="Main navigation" className="site-nav">
          <a href="#/">Tickets</a>
          {signedIn && <a href="#/assistant">Assistant</a>}
          {signedIn && <a href="#/ticket-assistant">Ticket Assistant</a>}
        </nav>
        {signedIn && <AccountBar loadUser={loadUser} onSignOut={signOut} />}
      </header>
      <main id="main" ref={mainRef} tabIndex={-1}>
        {!signedIn && <LoginPage onSignIn={signIn} onSignUp={signUp} />}
        {signedIn && route.name === 'list' && <TicketsPage headingRef={headingRef} />}
        {signedIn && route.name === 'detail' && (
          <TicketDetailPage key={route.id} ticketId={route.id} headingRef={headingRef} />
        )}
        {signedIn && route.name === 'assistant' && <AssistantPage headingRef={headingRef} />}
        {signedIn && route.name === 'ticketAgent' && <TicketAgentPage headingRef={headingRef} />}
        {signedIn && route.name === 'notFound' && <NotFoundPage headingRef={headingRef} />}
      </main>
    </>
  )
}