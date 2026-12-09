import { useEffect, useState } from "react";
import { api } from "./api";
import { Button } from "./components/ui/button";
import {
  ArrowDown,
  ArrowUp,
  Check,
  GripVertical,
  Merge,
  Plus,
  Scissors,
  Trash2,
} from "lucide-react";

type Row = Record<string, any>;
type Draft = {
  name: string;
  duration: string;
  requirements: string;
  priority: string;
  review_priority: string;
};
const empty: Draft = {
  name: "",
  duration: "15",
  requirements: "",
  priority: "50",
  review_priority: "normal",
};
const draftFor = (row?: Row): Draft =>
  row
    ? {
        name: row.name || "",
        duration: String(row.target_duration ?? row.duration ?? 15),
        requirements: (row.requirements || []).join("\n"),
        priority: String(row.priority ?? 50),
        review_priority: row.review_priority || "normal",
      }
    : { ...empty };

export function SegmentPlanning({
  project,
  fail,
  changed,
}: {
  project: string;
  fail: (s: string) => void;
  changed: () => void;
}) {
  const [plan, setPlan] = useState<Row | null>(null),
    [selected, setSelected] = useState("");
  const [draft, setDraft] = useState<Draft>({ ...empty }),
    [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<string[]>([]),
    [splitAt, setSplitAt] = useState("7.5");
  const [dragging, setDragging] = useState(""),
    [message, setMessage] = useState("");
  const [formalInput, setFormalInput] = useState("");
  useEffect(() => {
    let live = true;
    void api(`projects/${project}/editable-segment-plan`)
      .then((p) => {
        if (!live) return;
        setPlan(p);
        const first = p.segments?.[0];
        setSelected(first?.id || "");
        setDraft(draftFor(first));
      })
      .catch((e) => {
        if (live) fail(String(e));
      });
    return () => {
      live = false;
    };
  }, [project]);
  if (!plan)
    return (
      <details className="segment-gate">
        <summary>语义分段计划</summary>
        <p>正在读取实际分段计划。</p>
      </details>
    );
  const rows: Row[] = plan.segments || [];
  const current = rows.find((r) => r.id === selected);
  const locked =
    current?.state === "approved_frozen" ||
    current?.frozen === true ||
    plan.frozen_segments?.includes(current?.id);
  const choose = (row: Row) => {
    setSelected(row.id);
    setDraft(draftFor(row));
    setSplitAt(
      String(
        Math.round(Number(row.target_duration ?? row.duration ?? 15) * 50) /
          100,
      ),
    );
    setMessage("");
  };
  const patch = () => ({
    name: draft.name.trim(),
    target_duration: Number(draft.duration),
    requirements: draft.requirements
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean),
    priority: Number(draft.priority),
    review_priority: draft.review_priority,
  });
  const mutate = async (action: string, more: Row = {}) => {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      await api(`projects/${project}/editable-segment-plan`, {
        version: plan.version,
        request_key: crypto.randomUUID(),
        action,
        ...more,
      });
      const next = await api(`projects/${project}/editable-segment-plan`);
      setPlan(next);
      const nextRow =
        next.segments?.find((r: Row) => r.id === selected) ||
        next.segments?.[0];
      setSelected(nextRow?.id || "");
      setDraft(draftFor(nextRow));
      setChecked([]);
      setMessage(
        action === "confirm"
          ? "已登记这版计划确认；制作仍需实际输入、原审核和独立许可。"
          : "已登记新的计划版本；原媒体与冻结记录未被覆盖。",
      );
      changed();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const move = (id: string, before: string) => {
    const ids = rows.map((r) => r.id);
    const from = ids.indexOf(id),
      to = ids.indexOf(before);
    if (from < 0 || to < 0 || from === to) return;
    ids.splice(from, 1);
    ids.splice(to, 0, id);
    void mutate("reorder", { segments: ids });
  };
  return (
    <details className="segment-gate" open={rows.length === 0}>
      <summary>
        <b>语义分段计划</b> · V{plan.version} ·{" "}
        {plan.confirmed ? "已确认" : "待确认"}
      </summary>
      <p>
        这里编辑目标结构和目标时长。正式旁白、字幕及实测媒体时间保持独立，拆分与合并不会静默切割声音。
      </p>
      <div
        className="toolbar"
        style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "12px 0" }}
      >
        <Button
          variant="outline"
          size="sm"
          disabled={busy}
          onClick={() => {
            setSelected("");
            setDraft({ ...empty });
          }}
        >
          <Plus size={15} />
          新增片段
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={busy || checked.length < 2}
          onClick={() =>
            void mutate("merge", {
              segments: rows
                .filter((r) => checked.includes(r.id))
                .map((r) => r.id),
            })
          }
        >
          <Merge size={15} />
          合并选中片段
        </Button>
        <Button
          size="sm"
          disabled={busy || !rows.length || !!plan.confirmed}
          onClick={() => void mutate("confirm")}
        >
          <Check size={15} />
          确认当前分段方案
        </Button>
      </div>
      <div
        className="segment-plan-layout"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,280px),1fr))",
          gap: 20,
        }}
      >
        <aside aria-label="可编辑语义片段">
          {rows.map((r, index) => (
            <div
              key={r.id}
              draggable={!busy && r.state !== "approved_frozen" && !r.frozen}
              onDragStart={(e) => {
                setDragging(r.id);
                e.dataTransfer.setData("text/plain", r.id);
              }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                move(dragging || e.dataTransfer.getData("text/plain"), r.id);
                setDragging("");
              }}
              style={{ borderBottom: "1px solid #dbe3ec", padding: "8px 0" }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <input
                  aria-label={`选择计划片段 ${r.name}`}
                  type="checkbox"
                  checked={checked.includes(r.id)}
                  disabled={busy || r.state === "approved_frozen" || r.frozen}
                  onChange={(e) =>
                    setChecked((ids) =>
                      e.target.checked
                        ? [...ids, r.id]
                        : ids.filter((id) => id !== r.id),
                    )
                  }
                />
                <GripVertical size={14} aria-label="拖动片段排序" />
                <button
                  className={
                    "chapter-item " + (selected === r.id ? "chosen" : "")
                  }
                  style={{ margin: 0 }}
                  onClick={() => choose(r)}
                >
                  <b>
                    {index + 1}. {r.name}
                  </b>
                  <span>
                    目标 {r.target_duration ?? r.duration}s ·{" "}
                    {r.state === "approved_frozen" || r.frozen
                      ? "已冻结"
                      : "可编辑计划"}
                  </span>
                </button>
              </div>
              <div
                style={{ display: "flex", gap: 4, justifyContent: "flex-end" }}
              >
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`上移 ${r.name}`}
                  disabled={
                    busy ||
                    index === 0 ||
                    r.state === "approved_frozen" ||
                    r.frozen
                  }
                  onClick={() => move(r.id, rows[index - 1].id)}
                >
                  <ArrowUp size={14} />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`下移 ${r.name}`}
                  disabled={
                    busy ||
                    index === rows.length - 1 ||
                    r.state === "approved_frozen" ||
                    r.frozen
                  }
                  onClick={() => move(r.id, rows[index + 1].id)}
                >
                  <ArrowDown size={14} />
                </Button>
              </div>
            </div>
          ))}
          {!rows.length && (
            <p>还没有语义片段。添加片段，或先准备有来源的完整文稿。</p>
          )}
        </aside>
        <div className="segment-feedback">
          <h3>{current ? "编辑片段计划" : "新增片段计划"}</h3>
          <label>
            片段名称
            <input
              aria-label="计划片段名称"
              value={draft.name}
              disabled={busy || locked}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              style={{ width: "100%", margin: "6px 0" }}
            />
          </label>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
            <label>
              目标秒数
              <input
                aria-label="计划目标时长"
                type="number"
                min="0.1"
                max="60"
                step="0.1"
                value={draft.duration}
                disabled={busy || locked}
                onChange={(e) =>
                  setDraft({ ...draft, duration: e.target.value })
                }
              />
            </label>
            <label>
              制作优先级
              <input
                aria-label="计划制作优先级"
                type="number"
                min="0"
                max="100"
                value={draft.priority}
                disabled={busy || locked}
                onChange={(e) =>
                  setDraft({ ...draft, priority: e.target.value })
                }
              />
            </label>
            <label>
              审核优先级{" "}
              <select
                aria-label="计划审核优先级"
                value={draft.review_priority}
                disabled={busy || locked}
                onChange={(e) =>
                  setDraft({ ...draft, review_priority: e.target.value })
                }
              >
                <option value="normal">普通</option>
                <option value="high">优先审核</option>
              </select>
            </label>
          </div>
          <label>
            片段创作要求
            <textarea
              aria-label="计划片段创作要求"
              value={draft.requirements}
              disabled={busy || locked}
              placeholder="每行一项，仅对本项目及片段生效"
              onChange={(e) =>
                setDraft({ ...draft, requirements: e.target.value })
              }
            />
          </label>
          <div
            className="toolbar"
            style={{ display: "flex", gap: 8, flexWrap: "wrap" }}
          >
            <Button
              disabled={
                busy ||
                locked ||
                !draft.name.trim() ||
                !Number.isFinite(Number(draft.duration)) ||
                Number(draft.duration) <= 0 ||
                Number(draft.duration) > 60
              }
              onClick={() =>
                void mutate(current ? "edit" : "add", {
                  ...(current ? { segment: current.id } : {}),
                  patch: patch(),
                })
              }
            >
              {current ? "保存计划新版本" : "添加片段"}
            </Button>
            {current && (
              <>
                <Button
                  variant="outline"
                  disabled={busy || locked}
                  onClick={() => void mutate("delete", { segment: current.id })}
                >
                  <Trash2 size={15} />
                  从计划删除
                </Button>
                <label>
                  拆分位置（目标秒）
                  <input
                    aria-label="计划拆分位置"
                    type="number"
                    min="0.1"
                    step="0.1"
                    value={splitAt}
                    onChange={(e) => setSplitAt(e.target.value)}
                  />
                </label>
                <Button
                  variant="outline"
                  disabled={
                    busy ||
                    locked ||
                    !(
                      Number(splitAt) > 0 &&
                      Number(splitAt) <
                        Number(current.target_duration ?? current.duration)
                    )
                  }
                  onClick={() =>
                    void mutate("split", {
                      segment: current.id,
                      at: Number(splitAt),
                    })
                  }
                >
                  <Scissors size={15} />
                  拆分计划片段
                </Button>
              </>
            )}
          </div>
          {locked && (
            <p>该片段已冻结。必须先明确解冻，不能通过计划编辑覆盖认可产物。</p>
          )}
          {current?.binding?.length > 0 && (
            <p className="small">
              正式输入映射：{current?.binding?.join("、")}
              。计划改变不代表已重做双稿、语音或审核。
            </p>
          )}
          {current && (
            <details>
              <summary>绑定新版本正式片段输入</summary>
              <p>
                拆分、合并或调整时长后，导入已登记双稿、分镜、审核、真实配音、字幕及收据的引用清单。只在本机核对，不切割旧声音，也不授予模型调用。
              </p>
              <input
                aria-label="导入正式片段输入清单"
                type="file"
                accept="application/json,.json"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    if (f.size > 2000000) {
                      fail("正式输入清单超过2MB");
                      return;
                    }
                    setFormalInput(await f.text());
                  }
                }}
              />
              <textarea
                aria-label="正式片段输入引用"
                value={formalInput}
                onChange={(e) => setFormalInput(e.target.value)}
              />
              <Button
                variant="outline"
                disabled={busy || locked || !formalInput}
                onClick={() => {
                  try {
                    void mutate("bind", {
                      segment: current.id,
                      formal_input: JSON.parse(formalInput),
                    });
                  } catch (e) {
                    fail(String(e));
                  }
                }}
              >
                校验并绑定正式输入新版本
              </Button>
            </details>
          )}
        </div>
      </div>
      {message && <p role="status">{message}</p>}
      {!!plan.affected?.length && (
        <details open>
          <summary>受影响依赖</summary>
          <pre>{JSON.stringify(plan.affected, null, 2)}</pre>
        </details>
      )}
      {!!plan.blocked?.length && (
        <ul>
          {plan.blocked.map((v: any, i: number) => (
            <li key={i}>{typeof v === "string" ? v : JSON.stringify(v)}</li>
          ))}
        </ul>
      )}
    </details>
  );
}

export function SegmentQueue({
  project,
  selected,
  fail,
  changed,
}: {
  project: string;
  selected: string[];
  fail: (s: string) => void;
  changed: () => void;
}) {
  const [queue, setQueue] = useState<Row | null>(null),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true,
      loading = false;
    const load = () => {
      if (loading) return;
      loading = true;
      void api(`projects/${project}/segment-queue`)
        .then((d) => {
          if (live) setQueue(d);
        })
        .catch((e) => {
          if (live) fail(String(e));
        })
        .finally(() => {
          loading = false;
        });
    };
    load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, 5000);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [project]);
  const action = async (sid?: string, verb?: string) => {
    setBusy(true);
    try {
      await api(
        sid
          ? `projects/${project}/segment-queue/${sid}/${verb}`
          : `projects/${project}/segment-queue`,
        sid ? {} : { request_key: crypto.randomUUID(), segments: selected },
      );
      setQueue(await api(`projects/${project}/segment-queue`));
      changed();
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  };
  const rawItems: any = Array.isArray(queue)
    ? queue
    : queue?.items || queue?.entries || queue?.queue || queue?.segments || [];
  const items: Row[] = Array.isArray(rawItems)
    ? rawItems
    : Object.values(rawItems || {});
  const states: Row = {
    queued: "排队中",
    running: "制作中",
    producing: "制作中",
    completed: "已完成",
    paused: "已暂停",
    pause_requested: "等待暂停边界",
    cancelled: "已取消",
    cancel_requested: "等待取消边界",
    failed: "失败",
    blocked: "被阻塞",
    awaiting_user_review: "等待人工审核",
    planned: "待制作",
  };
  return (
    <details className="segment-gate" open={items.length > 0}>
      <summary>
        <b>片段制作队列</b> · 已选 {selected.length} 段
      </summary>
      <p>
        批量制作沿用已校验的本地输入和原资源门禁；不会因此授权收费模型、TTS或上传。
      </p>
      <Button disabled={busy || !selected.length} onClick={() => void action()}>
        批量启动本地制作（{selected.length}段）
      </Button>
      {items.length ? (
        <div style={{ overflowX: "auto", marginTop: 12 }}>
          <table style={{ width: "100%", minWidth: 530 }}>
            <thead>
              <tr>
                <th>片段</th>
                <th>状态</th>
                <th>优先级</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item, index) => {
                const id = item.segment || item.segment_id || item.id;
                const state = item.state || item.status;
                return (
                  <tr key={item.queue_id || id || index}>
                    <td>
                      {item.name || id}
                      {item.reason && <p className="small">{item.reason}</p>}
                    </td>
                    <td>{states[state] || state}</td>
                    <td>{item.priority ?? "—"}</td>
                    <td>
                      <div
                        style={{ display: "flex", gap: 6, flexWrap: "wrap" }}
                      >
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={
                            busy ||
                            !["queued", "running", "producing"].includes(state)
                          }
                          onClick={() => void action(id, "pause")}
                        >
                          暂停此段
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={
                            busy ||
                            ![
                              "paused",
                              "failed",
                              "blocked",
                              "cancelled",
                            ].includes(state)
                          }
                          onClick={() => void action(id, "resume")}
                        >
                          核对后恢复此段
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={
                            busy ||
                            ["completed", "cancelled", "failed"].includes(state)
                          }
                          onClick={() => void action(id, "cancel")}
                        >
                          取消此段
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p>队列为空。勾选未冻结片段后加入制作队列。</p>
      )}
      {!!queue?.blocked?.length && (
        <ul>
          {queue.blocked.map((s: any, i: number) => (
            <li key={i}>{typeof s === "string" ? s : JSON.stringify(s)}</li>
          ))}
        </ul>
      )}
      <p className="small">
        取消在安全操作边界生效。已有结果未知的收费请求不会自动重发。
      </p>
    </details>
  );
}
