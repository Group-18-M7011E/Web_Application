import Keycloak from 'keycloak-js'

// Login happens on Keycloak's own page (Authorization Code flow with PKCE): the app never sees the password.
const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? `${window.location.origin}/auth`,
  realm: 'outlift',
  clientId: 'outlift-frontend',
})

export async function initAuth(): Promise<void> {
  // login-required: not logged in → redirect to the Keycloak login page.
  await keycloak.init({ onLoad: 'login-required', pkceMethod: 'S256', checkLoginIframe: false })
}

/** A valid access token; refreshed first if it expires within the next 30 seconds. */
export async function getToken(): Promise<string> {
  await keycloak.updateToken(30)
  return keycloak.token ?? ''
}

export function logout(): Promise<void> {
  return keycloak.logout({ redirectUri: window.location.origin })
}

export function currentUserId(): string {
  return keycloak.subject ?? ''
}

export function displayName(): string {
  const claims = keycloak.tokenParsed as { name?: string; preferred_username?: string } | undefined
  return claims?.name || claims?.preferred_username || ''
}

export function isAdmin(): boolean {
  return keycloak.hasRealmRole('admin')
}
