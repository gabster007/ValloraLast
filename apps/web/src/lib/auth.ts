import { Account, Client, ID } from 'appwrite';

const endpoint = import.meta.env.VITE_APPWRITE_ENDPOINT;
const projectId = import.meta.env.VITE_APPWRITE_PROJECT_ID;

let account: Account | null = null;
const BACKEND_JWT_KEY = 'vallora_backend_jwt';

if (endpoint && projectId) {
  const client = new Client().setEndpoint(endpoint).setProject(projectId);
  account = new Account(client);
}

export async function getBackendToken(): Promise<string | null> {
  if (!account) return null;
  try {
    const cached = localStorage.getItem(BACKEND_JWT_KEY);
    if (cached) {
      const [, payload] = cached.split('.');
      if (payload) {
        const decoded = JSON.parse(atob(payload)) as { exp?: number };
        const now = Math.floor(Date.now() / 1000);
        if (decoded.exp && decoded.exp - now > 60) {
          return cached;
        }
      }
    }
  } catch {
    // ignore cache decode errors
  }
  try {
    const jwt = await account.createJWT();
    localStorage.setItem(BACKEND_JWT_KEY, jwt.jwt);
    return jwt.jwt;
  } catch {
    return null;
  }
}

export function clearBackendToken(): void {
  try {
    localStorage.removeItem(BACKEND_JWT_KEY);
  } catch {
    // ignore
  }
}

export async function getCurrentUser(): Promise<{ id: string; email: string | null } | null> {
  if (!account) return null;
  try {
    const user = await account.get();
    return { id: user.$id, email: user.email ?? null };
  } catch {
    return null;
  }
}

export async function signInEmailPassword(email: string, password: string): Promise<{ ok: boolean; error?: string }> {
  if (!account) return { ok: false, error: 'Appwrite client not configured' };
  try {
    await account.createEmailPasswordSession(email, password);
    const jwt = await getBackendToken();
    if (!jwt) {
      return { ok: false, error: 'Login session created, but backend JWT could not be generated.' };
    }
    return { ok: true };
  } catch (err: unknown) {
    const code =
      typeof err === 'object' && err !== null && 'code' in err
        ? Number((err as { code?: number }).code)
        : undefined;
    const message =
      typeof err === 'object' && err !== null && 'message' in err
        ? String((err as { message?: string }).message || 'Unknown Appwrite error')
        : 'Unknown Appwrite error';
    // If user already has an active session, treat as logged-in and continue.
    if (code === 401 && message.toLowerCase().includes('already logged in')) {
      const jwt = await getBackendToken();
      if (jwt) return { ok: true };
    }
    return { ok: false, error: message };
  }
}

export async function signUpEmailPassword(
  name: string,
  email: string,
  password: string
): Promise<{ ok: boolean; error?: string }> {
  if (!account) return { ok: false, error: 'Appwrite client not configured' };
  try {
    await account.create(ID.unique(), email, password, name || undefined);
    await account.createEmailPasswordSession(email, password);
    const jwt = await getBackendToken();
    if (!jwt) {
      return { ok: false, error: 'Account created, but backend JWT could not be generated.' };
    }
    return { ok: true };
  } catch (err: unknown) {
    const message =
      typeof err === 'object' && err !== null && 'message' in err
        ? String((err as { message?: string }).message || 'Unknown Appwrite error')
        : 'Unknown Appwrite error';
    return { ok: false, error: message };
  }
}

export async function signOutCurrent(): Promise<void> {
  if (!account) return;
  try {
    await account.deleteSession('current');
  } catch {
    // ignore
  }
  clearBackendToken();
}

export function isAuthConfigured(): boolean {
  return Boolean(account);
}
