import { useEffect, useState } from "react";
import { api } from "./api";
import { Button } from "./components/ui/button";
import { Check, LockKeyhole, RefreshCw, Undo2 } from "lucide-react";
import { SegmentPlanning, SegmentQueue } from "./segment_planning";
import { VersionCompare } from "./creation";

type Row = Record<string, any>;
const labels: Record<string, string> = {
  planned: "待制作",
  queued: "排队中",
  producing: "制作中",
  technical_review: "技术检测",
  professional_review: "专业审片",
  awaiting_user_review: "待你审核",
  revision_requested: "已退回",
  revising: "修改中",
  approved_frozen: "已认可 · 冻结",
  approval_stale: "认可已失效",
  blocked: "被阻塞",
  failed: "失败",
  cancelled: "已取消",
};

export function SegmentBoard({
  project,
  fail,
}: {
  project: string;
  fail: (s: string) => void;
}) {
  const [data, setData] = useState<Row | null>(null);
  const [selected, setSelected] = useState("");
  const [filter, setFilter] = useState("");
  const [text, setText] = useState("");
  const [projectScope, setProjectScope] = useState(false);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(1);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState("");
  const [proofs, setProofs] = useState("");
  const [checked, setChecked] = useState<string[]>([]);
  const [taskPreview, setTaskPreview] = useState<Row | null>(null);
  const [reworkPreview, setReworkPreview] = useState<Row | null>(null);
  const [durations, setDurations] = useState<Record<string, number>>({});
  const load = async () => {
    try {
      const value = await api(`projects/${project}/segments`);
      setData(value);
    } catch (e) {
      fail(String(e));
    }
  };
  useEffect(() => {
    let alive = true;
    let loading = false;
    let supported = false;
    const refresh = () => {
      if (loading || !supported) return;
      loading = true;
      void api(`projects/${project}/segments`)
        .then((d) => {
          if (alive) setData(d);
        })
        .catch((e) => {
          if (alive) fail(String(e));
        })
        .finally(() => {
          loading = false;
        });
    };
    void api("session")
      .then((session) => {
        if (!alive) return;
        supported = session.segment_studio === true && session.segment_planning === true;
        if (supported) refresh();
        else setData({ mode: "backend_outdated" });
      })
      .catch((e) => {
        if (alive) fail(String(e));
      });
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, 5000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [project]);
  if (data?.mode === "backend_outdated")
    return (
      <section className="panel segment-studio" role="status">
        <h2>分段审核等待后台更新</h2>
        <p>
          当前服务尚未加载新版分段接口。请在没有生产任务时，依次运行“停止创作工作台.bat”和“启动创作工作台.bat”，再刷新页面。现有项目和产物不会被迁移。
        </p>
      </section>
    );
  if (!data || data.mode !== "manual_segments") return null;
  const rows: Row[] = data.segments;
  const row = rows.find((r) => r.id === selected) || rows[0];
  const buildReworkPreview = async () => {
    if (!row || busy) return;
    setBusy(true);
    try {
      const result = await api(
        `projects/${project}/segments/${row.id}/rework-preview`,
        { text, start, end, signature: row.signature },
      );
      setReworkPreview(result);
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const professionalPreview = async (role: string) => {
    if (!row || busy) return;
    setBusy(true);
    try {
      setTaskPreview(
        await api(
          `projects/${project}/segments/${row.id}/agent-preview?role=${encodeURIComponent(role)}`,
        ),
      );
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const mutate = async (action: string) => {
    if (!row || busy) return;
    setBusy(true);
    try {
      await api(`projects/${project}/segments/${row.id}/review`, {
        revision: row.revision,
        action,
        signature: row.signature,
        request_key: crypto.randomUUID(),
        text,
        start: action === "reject" ? start : null,
        end: action === "reject" ? end : null,
        project_scope_confirmed: projectScope,
      });
      setText("");
      await load();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const launch = async (patch?: Row) => {
    setBusy(true);
    try {
      const detail = await api(`projects/${project}`);
      await api(`projects/${project}/execute`, {
        preview_signature: detail.preview.signature,
        idempotency_key: crypto.randomUUID(),
        operation: patch ? "revise" : detail.job ? "resume" : "run",
        chapter: row.id,
        ...(patch ? { patch } : {}),
      });
      await load();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const evidence = async (continuity = false) => {
    setBusy(true);
    try {
      const body: Row = { revision: row.revision, signature: row.signature };
      if (continuity) body.continuity_signature = row.continuity_signature;
      else body.reports = JSON.parse(proofs);
      await api(`projects/${project}/segments/${row.id}/evidence`, body);
      await load();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const compose = async () => {
    setBusy(true);
    try {
      await api(`projects/${project}/segment-compose`, {});
      const detail = await api(`projects/${project}`);
      await api(`projects/${project}/execute`, {
        preview_signature: detail.preview.signature,
        idempotency_key: crypto.randomUUID(),
        operation: "compose",
        segment_signature: data.gate.signature,
      });
      await load();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="panel segment-studio" aria-label="分段制作与人工审核">
      <div className="section-heading">
        <div>
          <h2>分段制作 · 你来定稿</h2>
          <p>
            每段单独审核，认可后冻结精确版本。专业审片与最终发布门禁继续生效。
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()}>
          <RefreshCw size={15} />
          刷新
        </Button>
      </div>
      <SegmentPlanning
        project={project}
        fail={fail}
        changed={() => void load()}
      />
      <SegmentQueue
        project={project}
        selected={checked.filter((id) =>
          rows.some(
            (r) =>
              r.id === id &&
              !r.approval &&
              !["approved_frozen", "approval_stale"].includes(r.state),
          ),
        )}
        fail={fail}
        changed={() => void load()}
      />
      <div className="segment-summary">
        共 {rows.length} 段 · 已冻结{" "}
        {rows.filter((r) => r.state === "approved_frozen").length} · 已退回{" "}
        {rows.filter((r) => r.state === "revision_requested").length} ·
        新增收费调用 0
      </div>
      <div className="segment-layout">
        <aside>
          <label
            style={{
              display: "flex",
              gap: 8,
              alignItems: "center",
              marginBottom: 10,
            }}
          >
            <input
              aria-label="批量选择未冻结片段"
              type="checkbox"
              checked={
                rows.some((r) => !r.approval) &&
                rows
                  .filter(
                    (r) =>
                      !r.approval &&
                      !["approved_frozen", "approval_stale"].includes(r.state),
                  )
                  .every((r) => checked.includes(r.id))
              }
              onChange={(e) =>
                setChecked(
                  e.target.checked
                    ? rows
                        .filter(
                          (r) =>
                            !r.approval &&
                            !["approved_frozen", "approval_stale"].includes(
                              r.state,
                            ),
                        )
                        .map((r) => r.id)
                    : [],
                )
              }
            />
            选择可制作片段
          </label>
          <select
            aria-label="片段状态筛选"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">全部片段</option>
            {Object.entries(labels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          {rows
            .filter((r) => !filter || r.state === filter)
            .map((r, i) => (
              <div
                key={r.id}
                style={{ display: "flex", gap: 8, alignItems: "center" }}
              >
                <input
                  aria-label={`选择制作片段 ${r.name}`}
                  type="checkbox"
                  checked={checked.includes(r.id)}
                  disabled={
                    !!r.approval ||
                    ["approved_frozen", "approval_stale"].includes(r.state)
                  }
                  onChange={(e) =>
                    setChecked((ids) =>
                      e.target.checked
                        ? [...ids, r.id]
                        : ids.filter((id) => id !== r.id),
                    )
                  }
                />
                <button
                  className={
                    "chapter-item " + (r.id === row?.id ? "chosen" : "")
                  }
                  key={r.id}
                  onClick={() => {
                    setSelected(r.id);
                    setVersion("");
                    setText("");
                    setTaskPreview(null);
                    setReworkPreview(null);
                    setStart(0);
                    setEnd(Math.min(1, r.target_duration));
                  }}
                >
                  <b>
                    {i + 1}. {r.name}
                  </b>
                  <span>
                    {labels[r.state] || r.state} · 目标 {r.target_duration}s · V
                    {r.current?.version || "—"}
                    {typeof durations[r.video_url] === "number" && (
                      <span> · 实际 {durations[r.video_url].toFixed(2)}s</span>
                    )}
                  </span>
                </button>
              </div>
            ))}
        </aside>
        <div className="segment-review">
          {row ? (
            <>
              <div className="section-heading">
                <h3>{row.name}</h3>
                <b>{labels[row.state]}</b>
              </div>
              {row.video_url ? (
                <>
                  <video
                    key={version || row.video_url}
                    src={version || row.video_url}
                    controls
                    preload="metadata"
                    onLoadedMetadata={(e) => {
                      const duration = e.currentTarget.duration;
                      if (Number.isFinite(duration) && duration > 0)
                        setDurations((d) => ({
                          ...d,
                          [version || row.video_url]: duration,
                        }));
                    }}
                    onTimeUpdate={(e) =>
                      setStart(
                        Math.round(e.currentTarget.currentTime * 100) / 100,
                      )
                    }
                  />
                  <label>
                    历史视频版本{" "}
                    <select
                      aria-label="片段视频版本"
                      value={version || row.video_url}
                      onChange={(e) => setVersion(e.target.value)}
                    >
                      {(row.versions || []).map((v: Row) => (
                        <option value={v.url} key={v.url}>
                          {v.label}
                          {v.url === row.video_url ? " · 当前" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p className="small">
                    当前 SHA256：{row.current?.video_sha256}
                  </p>
                  <p className="small">
                    计划目标 {row.target_duration}s；当前所选文件实测时长{" "}
                    {durations[version || row.video_url]?.toFixed(3) ??
                      "等待媒体元数据"}
                    {durations[version || row.video_url] ? "秒" : ""}
                    。计划时间不等于旁白或字幕实测时间。
                  </p>
                </>
              ) : (
                <p>尚无实际视频。先核对输入，再独立制作此段。</p>
              )}
              {row.reason && <p role="status">{row.reason}</p>}
              <NeighbourPlayback rows={rows} selected={row.id} />
              {!!row.versions?.length && (
                <VersionCompare
                  videos={row.versions}
                  current={Math.max(
                    0,
                    row.versions.findIndex((v: Row) => v.url === row.video_url),
                  )}
                />
              )}
              <details>
                <summary>此段预算与实际用量</summary>
                <p>
                  模型调用 {row.usage?.model_calls ?? "未记录"} · TTS{" "}
                  {row.usage?.tts_calls ?? "未记录"} · 上传{" "}
                  {row.usage?.media_uploads ?? "未记录"} · 费用{" "}
                  {row.usage?.fee === "unknown"
                    ? "未知"
                    : (row.usage?.fee ?? "未知")}
                </p>
                <p>
                  本轮新增收费额度为0；历史未知费用不计为0。具体岗位调用前必须核对独立许可。
                </p>
                <pre>
                  {JSON.stringify(
                    {
                      budget: row.budget || row.budgets || null,
                      usage: row.usage,
                      remaining_authorization:
                        row.remaining_authorization ?? null,
                    },
                    null,
                    2,
                  )}
                </pre>
              </details>
              <div className="segment-feedback">
                <label>
                  片段内起止时间{" "}
                  <input
                    aria-label="退回开始秒"
                    type="number"
                    min="0"
                    step="0.1"
                    value={start}
                    onChange={(e) => setStart(Number(e.target.value))}
                  />
                  <input
                    aria-label="退回结束秒"
                    type="number"
                    min="0"
                    step="0.1"
                    value={end}
                    onChange={(e) => setEnd(Number(e.target.value))}
                  />
                </label>
                <textarea
                  aria-label="片段审核意见"
                  placeholder="例如：2–4秒标题太小，保留文稿和旁白，放大主题文字。"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                />
                <label>
                  <input
                    type="checkbox"
                    checked={projectScope}
                    onChange={(e) => setProjectScope(e.target.checked)}
                  />
                  明确作为本项目后续片段要求（不升级为全局偏好）
                </label>
                {version && version !== row.video_url && (
                  <p>正在查看历史版本；请切回当前版本后提交审核。</p>
                )}
                <div className="toolbar">
                  <Button
                    disabled={
                      busy ||
                      !row.signature ||
                      (!!version && version !== row.video_url) ||
                      row.state === "approved_frozen"
                    }
                    onClick={() => void mutate("approve")}
                  >
                    <Check size={15} />
                    认可并冻结当前版本
                  </Button>
                  <Button
                    variant="outline"
                    disabled={
                      busy ||
                      !text ||
                      !row.signature ||
                      (!!version && version !== row.video_url) ||
                      row.state === "approved_frozen"
                    }
                    onClick={() => void mutate("reject")}
                  >
                    <Undo2 size={15} />
                    退回修改
                  </Button>
                  {row.approval && (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => void mutate("unfreeze")}
                    >
                      <LockKeyhole size={15} />
                      明确解冻
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    disabled={busy || row.state === "approved_frozen"}
                    onClick={() => void launch()}
                  >
                    制作此段
                  </Button>
                  <Button
                    variant="outline"
                    disabled={
                      busy ||
                      !text.trim() ||
                      !row.signature ||
                      (!!version && version !== row.video_url) ||
                      !(start >= 0 && end > start)
                    }
                    onClick={() => void buildReworkPreview()}
                  >
                    生成Agent返工预览
                  </Button>
                </div>
              </div>
              {reworkPreview && (
                <TaskPreview
                  value={reworkPreview}
                  title="Agent返工计划 · 尚未执行"
                />
              )}
              {row.revision_plan && (
                <details open>
                  <summary>受控修改计划 · 尚未执行</summary>
                  <p>{row.revision_plan.reason}</p>
                  <p>
                    仅影响 {row.id}
                    ；保留事实、文稿、旁白及其他片段。请在原局部修改入口提交明确视觉补丁，不会自动调用模型。
                  </p>
                  {row.revision_plan.creative_plan && (
                    <p>{row.revision_plan.creative_plan.explanation}</p>
                  )}
                  {row.state === "revision_requested" &&
                    row.revision_plan.creative_plan?.patches?.[row.id] && (
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() =>
                          void launch(
                            row.revision_plan.creative_plan.patches[row.id],
                          )
                        }
                      >
                        核对后执行本地定向修改
                      </Button>
                    )}
                </details>
              )}
              <details>
                <summary>衔接确认与专业审核证据</summary>
                <p>
                  观看相邻片段、核对实际旁白和音乐后，明确确认当前衔接。添加证据后，原认可需要重新确认。
                </p>
                <div
                  className="toolbar"
                  style={{
                    display: "flex",
                    gap: 8,
                    flexWrap: "wrap",
                    margin: "12px 0",
                  }}
                >
                  <Button
                    variant="outline"
                    disabled={busy || !row.video_url}
                    onClick={() => void professionalPreview("visual_reviewer")}
                  >
                    视觉审片授权预览
                  </Button>
                  <Button
                    variant="outline"
                    disabled={busy || !row.video_url}
                    onClick={() =>
                      void professionalPreview("audiovisual_reviewer")
                    }
                  >
                    完整音画审片授权预览
                  </Button>
                  <Button
                    variant="outline"
                    disabled={busy || !row.video_url}
                    onClick={() =>
                      void professionalPreview("audience_reviewer")
                    }
                  >
                    观众体验授权预览
                  </Button>
                </div>
                {taskPreview && (
                  <TaskPreview
                    value={taskPreview}
                    title="专业审片任务 · 仅预览"
                  />
                )}
                <Button
                  variant="outline"
                  disabled={busy || !row.continuity_signature}
                  onClick={() => void evidence(true)}
                >
                  确认当前相邻衔接
                </Button>
                <pre>{JSON.stringify(row.continuity, null, 2)}</pre>
                <label>
                  原专业审核产物引用（视觉、音画、观众体验）
                  <textarea
                    aria-label="原专业审核产物引用"
                    value={proofs}
                    onChange={(e) => setProofs(e.target.value)}
                    placeholder="原 ArtifactStore 引用，手工 pass 标签不能通过校验"
                  />
                </label>
                <Button
                  variant="outline"
                  disabled={busy || !proofs || !row.signature}
                  onClick={() => void evidence()}
                >
                  核对并登记原审核证据
                </Button>
              </details>
              <details>
                <summary>版本、输入、审核与操作记录</summary>
                <pre>
                  {JSON.stringify(
                    {
                      inputs: row.current?.inputs,
                      technical_passed: row.current?.technical_passed,
                      professional_review: row.current?.professional_review,
                      history: row.history,
                    },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </>
          ) : (
            <p>
              尚无片段计划。需要正式双稿、分镜和实测旁白后，才能导入可制作的独立片段。
            </p>
          )}
        </div>
      </div>
      <div className="segment-gate">
        <b>正式合成长视频</b>
        <ul>
          {(data.gate?.blockers || []).map((s: string) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        <details>
          <summary>最终采用版本与合成准备清单</summary>
          <ol>
            {rows.map((r: Row) => (
              <li key={r.id}>
                {r.name} · V{r.current?.version ?? "—"} · {r.target_duration}s ·{" "}
                {labels[r.state] || r.state}
                <span
                  className="small"
                  style={{ display: "block", overflowWrap: "anywhere" }}
                >
                  {r.current?.video_sha256 || "尚无真实视频"}
                </span>
              </li>
            ))}
          </ol>
          <p>
            全局时间轴与字幕沿用原实测语音偏移；混音、独立转场等感知变化需要新预览确认，不静默改写冻结片段。
          </p>
        </details>
        <Button
          disabled={busy || !data.gate?.allowed}
          onClick={() => void compose()}
        >
          全部条件通过后正式合成
        </Button>
      </div>
    </section>
  );
}

function TaskPreview({ value, title }: { value: Row; title: string }) {
  const rawTasks = value.tasks || value.roles || value.plan?.tasks || [];
  const tasks: Row[] = (
    Array.isArray(rawTasks)
      ? rawTasks
      : typeof rawTasks === "string"
        ? [rawTasks]
        : Object.values(rawTasks)
  )
    .map((task: any) => (typeof task === "string" ? { role_id: task } : task))
    .filter((task: any) => task && typeof task === "object");
  const rawBlockers = value.blocked || value.blockers || [];
  const blockers: any[] = Array.isArray(rawBlockers)
    ? rawBlockers
    : typeof rawBlockers === "string"
      ? [rawBlockers]
      : [];
  return (
    <section className="remote-preview" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {value.explanation ||
          value.summary ||
          "根据当前实际片段、版本、源码和输入生成；未发送模型或媒体请求。"}
      </p>
      {tasks.length > 0 && (
        <ul>
          {tasks.map((task: Row, i: number) => (
            <li key={task.task_id || task.role_id || i}>
              {task.display_name || task.role || task.role_id || task.id} ·{" "}
              {task.model?.actual_model_id ||
                task.actual_model_id ||
                task.model_id ||
                task.model_alias ||
                "按原绑定核对"}{" "}
              · 最多 {task.max_calls ?? 1} 次
            </li>
          ))}
        </ul>
      )}
      {blockers.length > 0 && (
        <ul>
          {blockers.map((b, i) => (
            <li key={i}>{typeof b === "string" ? b : JSON.stringify(b)}</li>
          ))}
        </ul>
      )}
      <p>
        当前只准备任务和授权预览。本轮不新增收费调用、Codex生产回合、TTS或远程上传。
      </p>
      <details>
        <summary>实际输入、路由、预算与依赖详情</summary>
        <pre>{JSON.stringify(value, null, 2)}</pre>
      </details>
    </section>
  );
}

function NeighbourPlayback({
  rows,
  selected,
}: {
  rows: Row[];
  selected: string;
}) {
  const [playing, setPlaying] = useState(false),
    [index, setIndex] = useState(0);
  const at = rows.findIndex((r) => r.id === selected);
  const neighbours = rows.slice(
    Math.max(0, at - 1),
    Math.min(rows.length, at + 2),
  );
  const available = neighbours.filter((r) => r.video_url);
  useEffect(() => {
    setPlaying(false);
    setIndex(0);
  }, [selected]);
  if (neighbours.length < 2) return null;
  return (
    <details className="segment-gate">
      <summary>前后相邻片段连续播放</summary>
      <p>
        {neighbours
          .map((r) => `${r.name} V${r.current?.version ?? "—"}`)
          .join(" → ")}
      </p>
      <Button
        variant="outline"
        disabled={available.length !== neighbours.length}
        onClick={() => {
          setIndex(0);
          setPlaying(true);
        }}
      >
        从前段开始连续查看
      </Button>
      {available.length !== neighbours.length && (
        <p>相邻片段尚未全部生成真实视频，不能确认完整衔接。</p>
      )}
      {playing && available[index] && (
        <>
          <p>
            正在查看 {index + 1}/{available.length}：{available[index].name}
            。该播放器仅用于核对衔接，不改变当前审核片段。
          </p>
          <video
            aria-label="相邻片段连续播放器"
            key={available[index].video_url}
            src={available[index].video_url}
            controls
            autoPlay
            preload="metadata"
            onEnded={() => {
              if (index + 1 < available.length) setIndex(index + 1);
              else setPlaying(false);
            }}
          />
        </>
      )}
    </details>
  );
}
