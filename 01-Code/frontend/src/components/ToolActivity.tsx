import type { AgentToolCall } from '../types/ticket'

const STATUS_TEXT: Record<string, string> = {
  ok: 'done',
  not_found: 'not found / no access',
  invalid: 'refused: invalid',
  denied: 'refused',
  error: 'failed',
  paused: 'waiting for your approval',
  approval_required: 'approval requested',
}

function argumentsText(call: AgentToolCall): string {
  const text = JSON.stringify(call.arguments)
  return text === '{}' ? '' : text
}

/** The tool-call log of one request, as recorded by the backend (arguments already redacted). */
export function ToolActivity({ calls, traceId }: { calls: AgentToolCall[]; traceId: string }) {
  const shown = calls.filter((c) => c.tool !== 'agent_run' || c.status !== 'ok')
  if (shown.length === 0) return <p className="meta">No tools were used. Trace {traceId}</p>
  return (
    <details className="tool-activity">
      <summary>
        Tool activity ({shown.length}) · trace <code>{traceId.slice(0, 8)}</code>
      </summary>
      <table>
        <caption className="visually-hidden">Tool calls for trace {traceId}</caption>
        <thead>
          <tr>
            <th scope="col">Tool</th>
            <th scope="col">Arguments</th>
            <th scope="col">Result</th>
            <th scope="col">Approval</th>
            <th scope="col">Wrote</th>
            <th scope="col">Time</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((call, index) => (
            <tr key={index} className={`tool-${call.status}`}>
              <td>{call.tool}</td>
              <td><code>{argumentsText(call)}</code></td>
              <td>
                {STATUS_TEXT[call.status] ?? call.status}
                {call.error && <span className="meta"> – {call.error}</span>}
              </td>
              <td>{call.approval.replace('_', ' ')}</td>
              <td>{call.wrote ? 'yes' : 'no'}</td>
              <td>{call.duration_ms} ms</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}
