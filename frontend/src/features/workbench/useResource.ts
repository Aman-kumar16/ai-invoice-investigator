import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api/client";

type Snapshot<T> = { data?: T; error?: string };

export function useResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  shouldPoll?: (value: T) => boolean,
  retryInitialRead = false,
) {
  const [snapshot, setSnapshot] = useState<Snapshot<T>>({});
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function read(allowRetry = false) {
      try {
        const data = await load(controller.signal);
        if (controller.signal.aborted) return;
        setSnapshot({ data });
        if (shouldPoll?.(data)) timer = setTimeout(read, 2000);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (
          allowRetry &&
          error instanceof ApiError &&
          [408, 502, 503, 504].includes(error.status)
        ) {
          timer = setTimeout(read, 3000);
          return;
        }
        const inaccessible =
          error instanceof ApiError && [401, 403, 404].includes(error.status);
        setSnapshot((previous) => ({
          data: inaccessible ? undefined : previous.data,
          error: error instanceof Error ? error.message : "The request failed.",
        }));
      }
    }
    void read(retryInitialRead && revision === 0);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [load, revision, shouldPoll, retryInitialRead]);
  function refresh(discard = false) {
    setSnapshot((previous) => (discard ? {} : { data: previous.data }));
    setRevision((value) => value + 1);
  }
  return { ...snapshot, refresh };
}
