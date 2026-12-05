let token = "";
export async function initialize() {
  const r = await fetch("/api/session");
  if (!r.ok) throw Error("本机服务不可用");
  const d = await r.json();
  token = d.token;
  return d;
}
export async function api(path: string, body?: unknown, method = "POST") {
  const response = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : method,
    headers:
      body === undefined
        ? {}
        : { "Content-Type": "application/json", "X-Studio-Token": token },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "输入无效，请核对填写内容。",
    );
  return data;
}
export async function upload(path: string, file: File, metadata?: object) {
  const form = new FormData();
  form.append("file", file);
  if (metadata) form.append("metadata", JSON.stringify(metadata));
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "X-Studio-Token": token },
    body: form,
  });
  const data = await response.json();
  if (!response.ok)
    throw Error(typeof data.detail === "string" ? data.detail : "文件导入失败");
  return data;
}
