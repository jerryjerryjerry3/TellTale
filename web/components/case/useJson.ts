"use client";
/**
 * Fetch a JSON file from public/data in the browser, once per URL.
 * A module-level cache means switching tabs back and forth doesn't refetch.
 */
import { useEffect, useState } from "react";

const cache = new Map<string, unknown>();

export function useJson<T>(url: string): { data: T | null; error: string | null } {
  const [data, setData] = useState<T | null>((cache.get(url) as T) ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (cache.has(url)) {
      setData(cache.get(url) as T);
      return;
    }
    let alive = true; // ignore the result if the component unmounted meanwhile
    fetch(url)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${r.status} ${r.statusText}`))))
      .then((j) => {
        cache.set(url, j);
        if (alive) setData(j as T);
      })
      .catch((e) => alive && setError(String(e)));
    return () => {
      alive = false;
    };
  }, [url]);

  return { data, error };
}

/** Pre-fill the cache, so tabs that fetch a URL get this data instead
 *  (used by /scan, where the bundle comes from the upload API). */
export function primeJson(url: string, data: unknown) {
  cache.set(url, data);
}
