/**
 * Who is signed in. There are two modes (VITE_AUTH_MODE):
 * - dev: a made-up user, sent as X-Dev-User. Only the local API accepts it.
 * - cognito: Amplify signs in, and the ID token goes with every call.
 */
const env = import.meta.env ?? {};

export const AUTH_MODE = env.VITE_AUTH_MODE || "dev";

const DEV_USER_KEY = "demlink-dev-user";
export const DEV_USERS = ["alice:bank_staff", "hana:hospital_staff"];

export function getDevUser() {
  return localStorage.getItem(DEV_USER_KEY) || env.VITE_DEV_USER || DEV_USERS[0];
}

/** Try the dashboard in another role (dev mode only). */
export function setDevUser(user) {
  localStorage.setItem(DEV_USER_KEY, user);
  window.location.assign("/");
}

export async function getAuthHeaders() {
  if (AUTH_MODE !== "cognito") return { "X-Dev-User": getDevUser() };
  const { fetchAuthSession } = await import("aws-amplify/auth");
  const session = await fetchAuthSession(); // renews an expired token by itself
  const token = session.tokens?.idToken?.toString();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function signOut() {
  if (AUTH_MODE !== "cognito") return;
  const { signOut: amplifySignOut } = await import("aws-amplify/auth");
  await amplifySignOut();
}
