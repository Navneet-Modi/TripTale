const RETRY_STORAGE_PREFIX = "triptale:chunk_reload:";

function isChunkLoadError(err: unknown): boolean {
  if (!(err instanceof Error)) return false;
  return (
    err.name === "ChunkLoadError" ||
    /Loading chunk [\w-]+ failed/i.test(err.message) ||
    /Failed to fetch dynamically imported module/i.test(err.message)
  );
}

/**
 * Retries transient dynamic chunk failures once, then triggers a single
 * guarded page reload if a stale Webpack manifest references a superseded chunk.
 */
export async function retryDynamicImport<T>(
  loader: () => Promise<T>,
  chunkKey: string,
): Promise<T> {
  try {
    const loaded = await loader();
    if (typeof window !== "undefined") {
      try {
        window.sessionStorage.removeItem(`${RETRY_STORAGE_PREFIX}${chunkKey}`);
      } catch {
        // Ignore storage errors in restricted browsing contexts.
      }
    }
    return loaded;
  } catch (err) {
    if (!isChunkLoadError(err)) {
      throw err;
    }

    await new Promise((resolve) => setTimeout(resolve, 350));
    try {
      return await loader();
    } catch (retryErr) {
      if (typeof window !== "undefined" && isChunkLoadError(retryErr)) {
        const storageKey = `${RETRY_STORAGE_PREFIX}${chunkKey}`;
        let alreadyReloaded = false;
        try {
          alreadyReloaded = window.sessionStorage.getItem(storageKey) === "1";
          if (!alreadyReloaded) {
            window.sessionStorage.setItem(storageKey, "1");
          }
        } catch {
          alreadyReloaded = false;
        }
        if (!alreadyReloaded) {
          window.location.reload();
          return new Promise<T>(() => {});
        }
      }
      throw retryErr;
    }
  }
}
