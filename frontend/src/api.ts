let token = "";
let initializing: Promise<any> | null = null;
const pending = new Map<string, Promise<any>>();
export class APIError extends Error {
  constructor(
    message: string,
    public status = 0,
    public uncertain = false,
  ) {
    super(message);
  }
}
async function request(path: string, init: RequestInit = {}, timeout = 20000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  const writes = !!init.method && !["GET", "HEAD"].includes(init.method);
  try {
    const r = await fetch("/api/" + path, {
      ...init,
      signal: controller.signal,
    });
    if (r.status === 204) return null;
    const text = await r.text();
    let value: any = null;
    if (text && r.headers.get("content-type")?.includes("application/json")) {
      try {
        value = JSON.parse(text);
      } catch {
        throw new APIError(
          "服务返回的数据不完整，请稍后刷新。",
          r.status,
          writes,
        );
      }
    }
    if (!r.ok) {
      if (r.status === 403 && writes && path !== "session") {
        token = "";
        await initialize();
        throw new APIError(
          "本地服务会话已更新。请先核对任务状态，再手动执行；本次操作未自动重发。",
          403,
          true,
        );
      }
      throw new APIError(
        typeof value?.detail === "string"
          ? value.detail
          : `本地服务请求失败（${r.status}），请检查服务状态。`,
        r.status,
        writes && r.status >= 500,
      );
    }
    if (!text || value === null)
      throw new APIError(
        "服务没有返回有效数据，请刷新或检查本地服务。",
        r.status,
        writes,
      );
    if (Array.isArray(value))
      Object.assign(value, {
        total: Number(r.headers.get("x-total-count") || value.length),
        hasMore: r.headers.get("x-has-more") === "true",
      });
    return value;
  } catch (e) {
    if (e instanceof APIError) throw e;
    if ((e as Error).name === "AbortError")
      throw new APIError(
        writes
          ? "请求超时，操作结果尚未确认。请先查询状态，不要重复提交。"
          : "读取超时，请稍后刷新。",
        0,
        writes,
      );
    throw new APIError(
      writes
        ? "本地服务连接中断，操作结果尚未确认。请先查询状态。"
        : "无法连接本地工作台，请确认服务已启动后刷新。",
      0,
      writes,
    );
  } finally {
    clearTimeout(timer);
  }
}
export function initialize(): Promise<any> {
  if (!initializing)
    initializing = request("session")
      .then((d) => {
        token = d.token;
        return d;
      })
      .finally(() => {
        initializing = null;
      });
  return initializing;
}
export function api(
  path: string,
  body?: unknown,
  method = "POST",
): Promise<any> {
  const key = body === undefined ? "" : method + path + JSON.stringify(body);
  if (key && pending.has(key)) return pending.get(key)!;
  const call = (async () => {
    if (body !== undefined && !token) await initialize();
    return request(
      path,
      {
        method: body === undefined ? "GET" : method,
        headers:
          body === undefined
            ? {}
            : { "Content-Type": "application/json", "X-Studio-Token": token },
        body: body === undefined ? undefined : JSON.stringify(body),
      },
      path.endsWith("/agent-execute")
        ? 130000
        : path.includes("preview") || path.includes("execute")
          ? 60000
          : 20000,
    );
  })();
  if (key) {
    pending.set(key, call);
    void call.finally(() => pending.delete(key)).catch(() => {});
  }
  return call;
}
export async function upload(path: string, file: File, metadata?: object) {
  if (!token) await initialize();
  const form = new FormData();
  form.append("file", file);
  if (metadata) form.append("metadata", JSON.stringify(metadata));
  return request(
    path,
    { method: "POST", headers: { "X-Studio-Token": token }, body: form },
    90000,
  );
}
