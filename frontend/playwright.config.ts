import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

// Own ports and data folder, so tests never touch a running HalluCheck.
const env = {
  HALLUCHECK_API_PORT: '8911',
  HALLUCHECK_UI_PORT: '5911',
  HALLUCHECK_HOME: process.env.HALLUCHECK_E2E_HOME ??= mkdtempSync(join(tmpdir(), 'hallucheck-e2e-')),
  LLM_PROVIDER: 'ollama',
  LLM_MODEL: 'fake-model',
  OLLAMA_URL: 'http://127.0.0.1:9911',
  CROSSREF_URL: 'http://127.0.0.1:9911/crossref',
  DOI_URL: 'http://127.0.0.1:9911/doi',
}
const python = process.env.PYTHON ?? 'venv/bin/python'

export default defineConfig({
  testDir: 'e2e',
  workers: 1, // the tests share one API and its history
  timeout: 30_000,
  expect: { timeout: 15_000 },
  use: { baseURL: 'http://127.0.0.1:5911', channel: process.env.CI ? undefined : 'chrome', viewport: { width: 1671, height: 941 } },
  webServer: [
    { command: 'node e2e/fake-services.mjs', url: 'http://127.0.0.1:9911/api/tags' },
    { command: `${python} -m api.main`, cwd: '..', url: 'http://127.0.0.1:8911/health', env },
    { command: 'npm run build && npm run preview', url: 'http://127.0.0.1:5911', env, timeout: 90_000 },
  ],
})
