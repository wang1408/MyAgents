import { tokenStorage } from './token-storage'

export function handleUnauthorized(pathname: string, redirect: (target: string) => void): void {
  tokenStorage.clear()
  if (!pathname.startsWith('/auth/')) redirect(`/auth/login?redirect=${encodeURIComponent(pathname)}`)
}
