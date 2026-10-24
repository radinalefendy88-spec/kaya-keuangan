import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, errMsg } from "./api";

export function useFetch(url) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(() => {
    if (!url) return;
    setLoading(true);
    api
      .get(url)
      .then((r) => setData(r.data))
      .catch((e) => toast.error(errMsg(e)))
      .finally(() => setLoading(false));
  }, [url]);
  useEffect(() => {
    load();
  }, [load]);
  return { data, loading, reload: load };
}

export function useList(url) {
  return useFetch(url).data || [];
}

export function useOpenParam(rows, onFound) {
  const [params, setParams] = useSearchParams();
  const id = params.get("open");
  useEffect(() => {
    if (!id || !rows) return;
    const row = rows.find((r) => r.id === id);
    if (row) onFound(row);
    setParams({}, { replace: true });
  }, [id, rows]); // eslint-disable-line react-hooks/exhaustive-deps
}

export async function submit(fn, okMsg) {
  try {
    const r = await fn();
    if (okMsg) toast.success(okMsg);
    return r?.data ?? true;
  } catch (e) {
    toast.error(errMsg(e));
    return null;
  }
}
