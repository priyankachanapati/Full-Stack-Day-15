import { randomBytes } from 'node:crypto'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'

// Secrets and the database exist only for this run; workers inherit the values.
process.env.E2E_PASSWORD ??= randomBytes(12).toString('hex')
process.env.E2E_DIR ??= mkdtempSync(join(tmpdir(), 'ticket-e2e-'))
const api = 'http://127.0.0.1:8020'
const jwt = randomBytes(36).toString('hex')

// Day 14: the AI tests use their own APIs and databases, so the SLA test's counts are not affected.
// 8022 talks to the local stub provider (or to real Groq with E2E_REAL_AI=1); 8021's provider is unreachable.
const realAi = process.env.E2E_REAL_AI === '1'
const envFile = process.env.E2E_ENV_FILE ?? '../.env' // where GROQ_API_KEY is kept; never committed
if (realAi && existsSync(envFile)) process.loadEnvFile(envFile)
if (realAi && !process.env.GROQ_API_KEY) throw new Error(`E2E_REAL_AI=1 needs GROQ_API_KEY in ${envFile}`)

function aiApi(port: number, uiPort: number, ai: Record<string, string>) {
  return {
    command: `uv run alembic upgrade head && uv run python ../frontend/e2e/prepare_data.py && uv run uvicorn ticket_api.main:app --app-dir src --port ${port} --log-level warning`,
    cwd: '../backend',
    url: `http://127.0.0.1:${port}/health`,
    reuseExistingServer: false,
    env: {
      DATABASE_URL: `sqlite:///${process.env.E2E_DIR}/e2e-${port}.db`,
      JWT_SECRET: jwt,
      CORS_ORIGINS: `http://localhost:${uiPort}`,
      E2E_PASSWORD: process.env.E2E_PASSWORD ?? '',
      PYTHONPATH: 'src',
      AI_TIMEOUT_SECONDS: '20',
      ...ai,
    },
  }
}

function ui(port: number, apiPort: number) {
  return {
    command: `npx vite --port ${port} --strictPort --bypass-lock`, // a second dev server of the same project
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
    env: { VITE_API_BASE_URL: `http://127.0.0.1:${apiPort}` },
  }
}

export default defineConfig({
  testDir: './e2e',
  reporter: [['list']],
  use: { baseURL: 'http://localhost:5174', timezoneId: 'UTC', screenshot: 'only-on-failure' },
  webServer: [
    {
      command:
        'uv run alembic upgrade head && uv run python ../frontend/e2e/prepare_data.py && uv run uvicorn ticket_api.main:app --app-dir src --port 8020 --log-level warning',
      cwd: '../backend',
      url: `${api}/health`,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: `sqlite:///${process.env.E2E_DIR}/e2e.db`,
        JWT_SECRET: jwt,
        CORS_ORIGINS: 'http://localhost:5174',
        E2E_PASSWORD: process.env.E2E_PASSWORD,
        PYTHONPATH: 'src',
      },
    },
    {
      command: 'npx vite --port 5174 --strictPort',
      url: 'http://localhost:5174',
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: api },
    },
    {
      command: 'node e2e/stub_provider.mjs',
      url: 'http://127.0.0.1:8030/health',
      reuseExistingServer: false,
      env: { STUB_PORT: '8030' },
    },
    aiApi(8022, 5176, realAi
      ? { GROQ_API_KEY: process.env.GROQ_API_KEY ?? '', AI_LOG_FILE: `${process.env.E2E_DIR}/ai-8022.log` }
      : { GROQ_API_KEY: 'e2e-stub-key', AI_BASE_URL: 'http://127.0.0.1:8030', AI_LOG_FILE: `${process.env.E2E_DIR}/ai-8022.log` }),
    ui(5176, 8022),
    aiApi(8021, 5175, { GROQ_API_KEY: 'e2e-unused-key', AI_BASE_URL: 'http://127.0.0.1:9', AI_MAX_RETRIES: '0' }),
    ui(5175, 8021),
  ],
})
