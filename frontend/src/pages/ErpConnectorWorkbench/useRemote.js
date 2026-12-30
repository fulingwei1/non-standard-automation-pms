import { useCallback, useEffect, useState } from "react";
import { toast } from "../../components/ui";
import { errText, payload } from "./helpers";

/** 加载远程数据；fetcher、refreshKey 变化或调用 reload 时重新请求。 */
export function useRemote(fetcher, initial, refreshKey = 0) {
  const [data, setData] = useState(initial);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetcher()
      .then((res) => {
        if (!active) return;
        setData(payload(res));
        setError("");
      })
      .catch((e) => active && setError(errText(e)))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [fetcher, version, refreshKey]);

  return { data, loading, error, reload };
}

/** 执行写操作，统一处理忙碌状态与错误提示。 */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (action) => {
    setBusy(true);
    try {
      await action();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, run };
}
