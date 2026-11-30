import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import {
  AUTH_PASSWORD_CHANGE_EVENT,
  AUTH_UNAUTHORIZED_EVENT,
  ApiError,
  SESSION_EXPIRED_MESSAGE,
  changePassword as requestPasswordChange,
  getMe,
  login as requestLogin,
  logout as requestLogout,
  type AuthPayload,
} from "./api";

export type AuthStatus =
  | "loading"
  | "anonymous"
  | "authenticated"
  | "passwordChangeRequired";

interface AuthContextValue {
  status: AuthStatus;
  session: AuthPayload | null;
  notice: string | null;
  login: (email: string, password: string) => Promise<AuthPayload>;
  logout: () => Promise<void>;
  changePassword: (password: string, confirmation: string) => Promise<void>;
  clearNotice: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function statusFor(payload: AuthPayload): AuthStatus {
  return payload.debeCambiarPassword ? "passwordChangeRequired" : "authenticated";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [session, setSession] = useState<AuthPayload | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const statusRef = useRef<AuthStatus>("loading");

  const setAuthState = useCallback(
    (nextStatus: AuthStatus, nextSession: AuthPayload | null, nextNotice: string | null = null) => {
      statusRef.current = nextStatus;
      setStatus(nextStatus);
      setSession(nextSession);
      setNotice(nextNotice);
    },
    [],
  );

  const refreshSession = useCallback(async (): Promise<AuthPayload | null> => {
    const hadSession =
      statusRef.current === "authenticated" ||
      statusRef.current === "passwordChangeRequired";
    try {
      const payload = await getMe();
      setAuthState(statusFor(payload), payload);
      return payload;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setAuthState("anonymous", null, hadSession ? SESSION_EXPIRED_MESSAGE : null);
        return null;
      }
      throw error;
    }
  }, [setAuthState]);

  useEffect(() => {
    const controller = new AbortController();
    void getMe(controller.signal)
      .then((payload) => setAuthState(statusFor(payload), payload))
      .catch(() => {
        if (controller.signal.aborted) return;
        setAuthState("anonymous", null);
      });

    return () => controller.abort();
  }, [setAuthState]);

  useEffect(() => {
    const handleUnauthorized = () => {
      const wasAuthenticated =
        statusRef.current === "authenticated" ||
        statusRef.current === "passwordChangeRequired";
      if (wasAuthenticated) {
        setAuthState("anonymous", null, SESSION_EXPIRED_MESSAGE);
      }
    };
    const handlePasswordChangeRequired = () => {
      void refreshSession().catch(() => {
        // The route that received the error will show its own network failure.
      });
    };

    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized);
    window.addEventListener(AUTH_PASSWORD_CHANGE_EVENT, handlePasswordChangeRequired);
    return () => {
      window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized);
      window.removeEventListener(AUTH_PASSWORD_CHANGE_EVENT, handlePasswordChangeRequired);
    };
  }, [refreshSession, setAuthState]);

  const login = useCallback(
    async (email: string, password: string) => {
      setNotice(null);
      const payload = await requestLogin(email, password);
      setAuthState(statusFor(payload), payload);
      return payload;
    },
    [setAuthState],
  );

  const logout = useCallback(async () => {
    try {
      await requestLogout();
    } catch {
      // Local authentication and project state must be cleared even offline.
    } finally {
      setAuthState("anonymous", null);
    }
  }, [setAuthState]);

  const changePassword = useCallback(
    async (password: string, confirmation: string) => {
      await requestPasswordChange(password, confirmation);
      const payload = await getMe();
      setAuthState(statusFor(payload), payload);
    },
    [setAuthState],
  );

  const clearNotice = useCallback(() => setNotice(null), []);

  const value = useMemo(
    () => ({ status, session, notice, login, logout, changePassword, clearNotice }),
    [status, session, notice, login, logout, changePassword, clearNotice],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth debe usarse dentro de AuthProvider.");
  return context;
}
