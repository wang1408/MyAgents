import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

describe('frontend production deployment contract', () => {
  it('uses a multi-stage deterministic frontend image', () => {
    const dockerfile = readFileSync(resolve(process.cwd(), 'Dockerfile'), 'utf8')
    expect(dockerfile).toContain('FROM node:22-alpine AS build')
    expect(dockerfile).toContain('RUN npm ci')
    expect(dockerfile).toContain('RUN npm run build')
    expect(dockerfile).toContain('FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime')
    expect(dockerfile).toContain('EXPOSE 8080')
    expect(dockerfile).toContain('127.0.0.1:8080/healthz')
    expect(dockerfile).toContain('HEALTHCHECK')
  })

  it('provides SPA fallback, API proxy, security headers and immutable asset caching', () => {
    const nginx = readFileSync(resolve(process.cwd(), '../deploy/frontend/nginx.conf'), 'utf8')
    const headers = readFileSync(resolve(process.cwd(), '../deploy/frontend/security-headers.conf'), 'utf8')
    expect(nginx).toContain('listen 8080')
    expect(nginx).toContain('try_files $uri $uri/ /index.html')
    expect(nginx).toContain('location ^~ /api/')
    expect(nginx).toContain('proxy_pass http://backend:8000')
    expect(nginx.match(/include \/etc\/nginx\/security-headers\.conf/g)?.length).toBeGreaterThanOrEqual(3)
    expect(nginx).toContain('location ~ /\\.(?!well-known')
    expect(nginx).toContain('max-age=31536000, immutable')
    expect(headers).toContain('X-Content-Type-Options "nosniff"')
    expect(headers).toContain('X-Frame-Options "DENY"')
    expect(headers).toContain('Content-Security-Policy')
    expect(headers).toContain("object-src 'none'")
  })
})
