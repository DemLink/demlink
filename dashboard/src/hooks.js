import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "./api.js";

/**
 * Load data from one API path, and again every `every` milliseconds if given.
 * After a failed refresh the last data stays on the screen next to the error.
 * Leaving the page stops the polling and any running call.
 */
export function useApi(path, { every } = {}) {
  const [state, setState] = useState({ data: null, error: null });
  const [round, setRound] = useState(0);

  useEffect(() => {
    if (!path) return undefined;
    const controller = new AbortController();
    let timer;

    async function load() {
      try {
        const data = await api(path, { signal: controller.signal });
        if (!controller.signal.aborted) setState({ data, error: null });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState((old) => ({ data: old.data, error }));
      }
      // The next call is planned only after this one, so calls never overlap.
      if (every && !controller.signal.aborted) timer = setTimeout(load, every);
    }

    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, every, round]);

  const reload = useCallback(() => setRound((n) => n + 1), []);
  return { ...state, reload };
}

/**
 * Run one action at a time. `busy` disables the buttons, `error` holds a failure.
 * `run` returns the result, or undefined after an error.
 */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const running = useRef(false);

  const run = useCallback(async (action) => {
    if (running.current) return undefined;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      return await action();
    } catch (failure) {
      setError(failure);
      return undefined;
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);

  return { busy, error, run };
}

/** Names of the areas by id, for tables. */
export function useAreaNames() {
  const { data } = useApi("/reference/areas");
  return Object.fromEntries((data?.items || []).map((area) => [area.id, area.name]));
}
