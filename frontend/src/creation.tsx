import { useEffect, useRef, useState, type RefObject } from "react";
import {
  MessageSquare,
  Users,
  Play,
  Pause,
  Square,
  Send,
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api } from "./api";
import { IntelligenceContext } from "./intelligence";
import { Button } from "./components/ui/button";
type Row = Record<string, any>;
const taskStates: Row = {
  pending: "等待执行",
  running: "正在执行",
  completed: "已完成",
  paused: "已暂停",
  cancelled: "已取消",
  blocked: "已阻塞",
  failed: "已失败",
  interrupted: "已中断",
  awaiting_authorization: "等待授权",
  blocked_input: "缺少输入",
  blocked_model: "渠道阻塞",
  blocked_capability: "能力不足",
  skipped: "已跳过",
};
const roleNames: Row = {
  researcher: "主题研究员",
  hook_director: "开场导演",
  head_writer: "主编剧",
  storyboard_director: "分镜导演",
  content_reviewer: "内容审核员",
  animation_engineer: "动画开发工程师",
  composition_engineer: "视频合成工程师",
  qa_engineer: "技术测试工程师",
  audiovisual_reviewer: "音画审核员",
};
const label = (value: string) =>
  ({
    visual: "视觉参数",
    content: "内容",
    voice: "语音",
    timing: "时间轴",
    audio: "音频",
  })[value] || value;

export function Tracks({
  project,
  selected,
  video,
  current,
  onRange,
}: {
  project: string;
  selected?: Row;
  video: RefObject<HTMLVideoElement | null>;
  current: number;
  onRange: (a: number, b: number) => void;
}) {
  const [data, setData] = useState<Row | null>(null),
    [error, setError] = useState(""),
    [zoom, setZoom] = useState(1),
    [start, setStart] = useState(0),
    [end, setEnd] = useState(1);
  useEffect(() => {
    let active = true;
    setData(null);
    if (selected?.url)
      api(
        "projects/" +
          project +
          "/timeline?video=" +
          encodeURIComponent(selected.url),
      )
        .then((r) => {
          if (active) {
            setData(r);
            setError("");
            setStart(0);
            setEnd(Math.min(r.duration || 1, 1));
            onRange(0, Math.min(r.duration || 1, 1));
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [project, selected?.url]);
  const duration = data?.duration || video.current?.duration || 1;
  const seek = (t: number) => {
    if (video.current)
      video.current.currentTime = Math.max(0, Math.min(duration, t));
  };
  return (
    <section className="creative-timeline" aria-label="真实视频多轨时间轴">
      <div className="track-tools">
        <strong>视频时间轴</strong>
        <span>
          {current.toFixed(2)}s / {duration.toFixed(2)}s
        </span>
        <Button
          size="icon"
          variant="ghost"
          aria-label="缩小时间轴"
          onClick={() => setZoom(Math.max(1, zoom / 1.5))}
        >
          <ZoomOut size={16} />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          aria-label="放大时间轴"
          onClick={() => setZoom(Math.min(8, zoom * 1.5))}
        >
          <ZoomIn size={16} />
        </Button>
      </div>
      {error && <p role="alert">{error}</p>}
      <input
        aria-label="播放指针"
        type="range"
        min={0}
        max={duration}
        step={0.01}
        value={Math.min(current, duration)}
        onChange={(e) => seek(Number(e.target.value))}
      />
      <div className="track-scroll">
        <div style={{ minWidth: Math.round(zoom * 100) + "%" }}>
          {data?.tracks.map((track: Row) => (
            <div className="track-row" key={track.id}>
              <span className="track-name">{track.name}</span>
              <div
                className="track-content"
                onClick={(e) => {
                  const b = e.currentTarget.getBoundingClientRect();
                  seek(((e.clientX - b.left) / b.width) * duration);
                }}
              >
                {track.items.map((item: Row, i: number) => (
                  <button
                    key={item.id || i}
                    title={`${item.label} ${item.start.toFixed(2)}–${item.end.toFixed(2)}s`}
                    style={{
                      left: (item.start / duration) * 100 + "%",
                      width:
                        Math.max(
                          0.4,
                          ((item.end - item.start) / duration) * 100,
                        ) + "%",
                    }}
                    onClick={(e) => {
                      e.stopPropagation();
                      setStart(item.start);
                      setEnd(item.end);
                      onRange(item.start, item.end);
                      seek(item.start);
                    }}
                  >
                    {item.label}
                  </button>
                ))}
                <div
                  className="playhead"
                  style={{ left: (current / duration) * 100 + "%" }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="range-picker">
        <label>
          起点
          <input
            aria-label="修改区间起点"
            type="number"
            min={0}
            max={duration}
            step={0.1}
            value={start}
            onChange={(e) => {
              setStart(+e.target.value);
              onRange(+e.target.value, end);
            }}
          />
        </label>
        <label>
          终点
          <input
            aria-label="修改区间终点"
            type="number"
            min={0}
            max={duration}
            step={0.1}
            value={end}
            onChange={(e) => {
              setEnd(+e.target.value);
              onRange(start, +e.target.value);
            }}
          />
        </label>
        <span>选择片段后，在右侧描述修改。没有实测数据的轨道保持为空。</span>
      </div>
    </section>
  );
}

export function CreativeAssistant({
  id,
  selected,
  range,
  job,
  refresh,
  fail,
}: {
  id: string;
  selected?: Row;
  range: [number, number];
  job?: Row;
  refresh: () => Promise<void>;
  fail: (s: string) => void;
}) {
  const [messages, setMessages] = useState<Row[]>([]),
    [text, setText] = useState(""),
    [busy, setBusy] = useState(false),
    [scope, setScope] = useState("current");
  const [modelPreview, setModelPreview] = useState<Row | null>(null);
  const load = () =>
    api("projects/" + id + "/dialogue")
      .then(setMessages)
      .catch((e) => fail(e.message));
  useEffect(() => {
    void load();
  }, [id]);
  const control = async (action: string) => {
    try {
      await api("projects/" + id + "/control", { job: job?.id, action });
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    }
  };
  const send = async () => {
    setBusy(true);
    try {
      await api("projects/" + id + "/dialogue", {
        text,
        video_url: selected?.url,
        start: range[0],
        end: range[1],
        scope,
        idempotency_key: crypto.randomUUID(),
      });
      setText("");
      await load();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="creative-assistant">
      <IntelligenceContext
        id={id}
        selected={selected}
        range={range}
        fail={fail}
        onDialogue={async () => {
          await load();
        }}
      />
      <div className="assistant-history" aria-live="polite">
        {!messages.length && (
          <p className="empty-inline">
            选择实际视频片段，描述想改的地方。先生成计划，确认后才执行。
          </p>
        )}
        {messages.map((m) => (
          <article key={m.id}>
            {m.model_proposals?.map((p: Row) => (
              <div className="assistant-bubble" key={p.call}>
                <strong>模型创作建议（未执行）</strong>
                <p>{p.proposal.summary}</p>
              </div>
            ))}
            <div className="user-bubble">
              {m.text}
              <small>
                {m.plan.interval
                  ? `${m.plan.interval.start.toFixed(1)}–${m.plan.interval.end.toFixed(1)}s`
                  : "项目创作要求"}
              </small>
            </div>
            <div className="assistant-bubble">
              <strong>创作助手 · 本地规划</strong>
              <p>{m.plan.explanation}</p>
              <span>
                {label(m.plan.kind)} /{" "}
                {m.plan.requires_model
                  ? "需要另行确认能力与调用授权"
                  : "本地修改，模型调用0"}
              </span>
              {m.plan.reuses?.length > 0 && (
                <p>复用：{m.plan.reuses.join("、")}</p>
              )}
              {!m.plan.requires_model && m.plan.signature && (
                <Button
                  size="sm"
                  disabled={
                    busy ||
                    [
                      "running",
                      "reserved",
                      "paused",
                      "pause_requested",
                      "cancel_requested",
                    ].includes(job?.status)
                  }
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await api(
                        "projects/" + id + "/dialogue/" + m.id + "/execute",
                        {
                          signature: m.plan.signature,
                          idempotency_key: "edit-" + m.id,
                        },
                      );
                      await refresh();
                      await load();
                    } catch (e) {
                      fail((e as Error).message);
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  确认此计划并局部渲染
                </Button>
              )}
              {m.plan.preference_candidate && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={async () => {
                    try {
                      await api(
                        "projects/" + id + "/dialogue/" + m.id + "/preference",
                        {
                          scope: scope === "current" ? "project" : scope,
                          confirmed: false,
                        },
                      );
                      fail("已记录偏好候选，需在审美记忆中明确确认后生效。");
                    } catch (e) {
                      fail((e as Error).message);
                    }
                  }}
                >
                  保存为待确认偏好
                </Button>
              )}
              <details>
                <summary>范围与依赖</summary>
                <pre>{JSON.stringify(m.plan, null, 2)}</pre>
              </details>
              {m.request.video_url && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={async () => {
                    try {
                      setModelPreview({
                        ...(await api(
                          "projects/" +
                            id +
                            "/dialogue/" +
                            m.id +
                            "/agent-preview",
                        )),
                        message_id: m.id,
                      });
                    } catch (e) {
                      fail((e as Error).message);
                    }
                  }}
                >
                  预览一次模型创作建议
                </Button>
              )}
            </div>
          </article>
        ))}
      </div>
      {modelPreview && (
        <div className="assistant-bubble">
          <strong>独立模型建议授权</strong>
          <p>
            {modelPreview.model.actual_model_id} / {modelPreview.model.provider}{" "}
            / {modelPreview.model.protocol}
          </p>
          <p>
            仅文本1次，输出1024
            Token，读取60秒/任务120秒；费用未知、无重试、无媒体/TTS。不直接修改视频。
          </p>
          {modelPreview.blocked && <p>渠道不可用，未探测；仅保留预览。</p>}
          <Button
            size="sm"
            disabled={busy || modelPreview.blocked}
            onClick={async () => {
              setBusy(true);
              try {
                const r = await api(
                  "projects/" +
                    id +
                    "/dialogue/" +
                    modelPreview.message_id +
                    "/agent-execute",
                  {
                    signature: modelPreview.signature,
                    confirmed: true,
                    idempotency_key: "assistant-" + modelPreview.message_id,
                  },
                );
                fail(
                  r.status === "completed"
                    ? "已获得待确认的模型建议，尚未修改视频。"
                    : "模型请求未通过，保留收据，不自动重试。",
                );
                setModelPreview(null);
                await load();
              } catch (e) {
                fail((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            确认并仅请求这一次模型建议
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setModelPreview(null)}
          >
            关闭预览
          </Button>
        </div>
      )}
      <div className="assistant-compose">
        <select
          aria-label="创作要求范围"
          value={scope}
          onChange={(e) => setScope(e.target.value)}
        >
          <option value="current">仅本次片段</option>
          <option value="project">项目要求候选</option>
          <option value="global">长期偏好候选</option>
        </select>
        <textarea
          aria-label="AI创作要求"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="比如：这里的字太小了；这个转场更自然一些。"
          rows={3}
        />
        <Button disabled={busy || !text.trim()} onClick={send}>
          <Send size={14} />
          生成修改计划
        </Button>
        <p className="small muted">
          {range[0].toFixed(1)}–{range[1].toFixed(1)}
          s。未执行的计划不会显示为完成。
        </p>
      </div>
      {job && (
        <div className="production-controls">
          <Button
            size="sm"
            variant="outline"
            disabled={!["running", "reserved"].includes(job.status)}
            onClick={() => control("pause")}
          >
            <Pause size={14} />
            暂停后续调度
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={!["paused", "pause_requested"].includes(job.status)}
            onClick={() => control("resume")}
          >
            <Play size={14} />
            恢复调度
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={
              !["running", "reserved", "paused", "pause_requested"].includes(
                job.status,
              )
            }
            onClick={() => control("cancel")}
          >
            <Square size={14} />
            请求安全取消
          </Button>
          <p className="small muted">
            暂停等待当前操作边界；远程请求在途取消可能仍收费，不自动重发。
          </p>
        </div>
      )}
    </div>
  );
}

export function ProductionConsent({
  id,
  fail,
  refresh,
}: {
  id: string;
  fail: (s: string) => void;
  refresh: () => Promise<void>;
}) {
  const [plan, setPlan] = useState<Row | null>(null),
    [grant, setGrant] = useState(""),
    [roles, setRoles] = useState<string[]>([]),
    [tts, setTts] = useState(false),
    [media, setMedia] = useState(false),
    [chars, setChars] = useState(2000),
    [busy, setBusy] = useState(false);
  return (
    <section className="production-consent">
      <Button
        variant="outline"
        onClick={async () => {
          setBusy(true);
          try {
            const latest = await api("projects/" + id + "/production-plan");
            setPlan(latest);
            if (latest.prepared_content)
              setChars(Array.from(latest.prepared_content.narration).length);
            setGrant("");
            setRoles([]);
          } catch (e) {
            fail((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
        disabled={busy}
      >
        正式生产计划与授权
      </Button>
      {plan && (
        <div>
          <h3>本次生产范围</h3>
          {plan.prepared_content && (
            <div className="creative-evidence">
              <strong>路线A：外部资料与双稿</strong>
              <p>
                来源：本轮公开资料准备，不是研究员/开场导演/主编剧模型交付。当前计划最多
                {plan.prepared_content.planned_max_units}
                个Agent单元，未用额度不挪用。
              </p>
              <details>
                <summary>审阅待确认研究与文稿</summary>
                <details>
                  <summary>查看真实来源</summary>
                  {plan.prepared_content.evidence?.map((e: Row) => (
                    <article key={e.id}>
                      <strong>{e.id}</strong>
                      <p>{e.url}</p>
                      <p>{e.body}</p>
                    </article>
                  ))}
                </details>
                <p>{plan.prepared_content.script.title}</p>
                <pre style={{ whiteSpace: "pre-wrap" }}>
                  {plan.prepared_content.narration}
                </pre>
                <pre style={{ whiteSpace: "pre-wrap" }}>
                  {JSON.stringify(plan.prepared_content.facts, null, 2)}
                </pre>
              </details>
              <p>
                {plan.prepared_content.confirmed
                  ? "资料和稿件已确认；仍需另行确认收费范围。"
                  : "资料和双稿尚未确认，收费生产保持阻塞。"}
              </p>
              {!plan.prepared_content.confirmed && (
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await api(
                        "projects/" + id + "/prepared-content/confirm",
                        {
                          signature: plan.prepared_content.signature,
                          confirmed: true,
                        },
                      );
                      setPlan(await api("projects/" + id + "/production-plan"));
                      setGrant("");
                    } catch (e) {
                      fail((e as Error).message);
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  确认本版研究资料与双稿（不授权收费）
                </Button>
              )}
            </div>
          )}

          <p>
            模型最多{plan.max_agent_calls}次，每次输出参数≤
            {plan.output_tokens_per_call}{" "}
            Token；费用未知。未生成输入将在实际任务许可中登记，不预造哈希。
          </p>
          {plan.blocked.map((s: string) => (
            <p key={s} className="error-text">
              {s}
            </p>
          ))}
          <label>
            <input
              type="checkbox"
              checked={roles.length > 0}
              onChange={(e) =>
                setRoles(
                  e.target.checked ? plan.roles.map((r: Row) => r.id) : [],
                )
              }
            />
            允许以下指定岗位（可逐项选择）
          </label>
          <div className="consent-roles">
            {plan.roles.map((r: Row) => (
              <label key={r.id}>
                <input
                  type="checkbox"
                  checked={roles.includes(r.id)}
                  onChange={(e) =>
                    setRoles(
                      e.target.checked
                        ? [...roles, r.id]
                        : roles.filter((x) => x !== r.id),
                    )
                  }
                />
                {r.name}
                <small>
                  {r.model || r.alias} / {r.provider} / {r.protocol}
                </small>
              </label>
            ))}
          </div>
          <label>
            <input
              type="checkbox"
              checked={tts}
              onChange={(e) => setTts(e.target.checked)}
            />
            允许新稿MiniMax TTS最多1次
          </label>
          <input
            aria-label="TTS字符上限"
            type="number"
            min={1}
            max={20000}
            value={chars}
            onChange={(e) => setChars(+e.target.value)}
          />
          <label>
            <input
              type="checkbox"
              checked={media}
              onChange={(e) => setMedia(e.target.checked)}
            />
            仅允许上传本项目最终视频与修订版；不含私人参考
          </label>
          <Button
            disabled={busy || !roles.length}
            onClick={async () => {
              setBusy(true);
              try {
                const r = await api("projects/" + id + "/authorize", {
                  signature: plan.signature,
                  scope: {
                    roles,
                    tts,
                    media,
                    max_calls: plan.max_agent_calls,
                    output_tokens: plan.output_tokens_per_call,
                    tts_characters: chars,
                  },
                  idempotency_key: crypto.randomUUID(),
                });
                setGrant(r.id);
              } catch (e) {
                fail((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            保存本次范围授权
          </Button>
          <Button
            disabled={!grant || busy || plan.blocked.length > 0}
            onClick={async () => {
              setBusy(true);
              try {
                await api("projects/" + id + "/execute", {
                  preview_signature: plan.signature,
                  idempotency_key: "produce-" + grant,
                  operation: "produce",
                  authorization_id: grant,
                });
                await refresh();
              } catch (e) {
                fail((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            按此授权启动生产
          </Button>
          <p className="small muted">
            独立子许可逐次消费，输入/模型/供应商变更须重新确认；未授权时无法启动。
          </p>
        </div>
      )}
    </section>
  );
}

export function VersionCompare({
  videos,
  current,
}: {
  videos: Row[];
  current: number;
}) {
  const [open, setOpen] = useState(false),
    [other, setOther] = useState(0);
  const left = useRef<HTMLVideoElement>(null),
    right = useRef<HTMLVideoElement>(null);
  const firstFrame = useRef<HTMLCanvasElement>(null),
    secondFrame = useRef<HTMLCanvasElement>(null);
  const [frameMessage, setFrameMessage] = useState(""),
    [captured, setCaptured] = useState(false);
  useEffect(() => {
    setCaptured(false);
    setFrameMessage("");
  }, [other, current]);
  if (videos.length < 2) return null;
  return (
    <section className="version-comparison">
      <Button variant="outline" size="sm" onClick={() => setOpen(!open)}>
        新旧版本并排对比
      </Button>
      {open && (
        <>
          <select
            aria-label="对比版本"
            value={other}
            onChange={(e) => setOther(+e.target.value)}
          >
            {videos.map((v, i) => (
              <option value={i} key={v.url}>
                {v.label}
              </option>
            ))}
          </select>
          <div className="compare-pair">
            <video
              controls
              ref={left}
              src={videos[other]?.url}
              aria-label="历史版本对比播放器"
              onSeeked={(e) => {
                if (
                  right.current &&
                  Math.abs(
                    right.current.currentTime - e.currentTarget.currentTime,
                  ) > 0.1
                )
                  right.current.currentTime = e.currentTarget.currentTime;
              }}
              onPlay={() => {
                void right.current?.play().catch(() => {});
              }}
              onPause={() => right.current?.pause()}
            />
            <video
              controls
              ref={right}
              src={videos[current]?.url}
              aria-label="当前版本对比播放器"
            />
          </div>
          <p className="small muted">
            左侧拖动与播放同步右侧位置；两个文件和反馈版本保持独立。
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              if (
                !left.current ||
                !right.current ||
                left.current.readyState < 2 ||
                right.current.readyState < 2
              ) {
                setFrameMessage(
                  "请等待两个实际视频帧加载，或先播放到要比较的位置。",
                );
                return;
              }
              for (const [v, c] of [
                [left.current, firstFrame.current],
                [right.current, secondFrame.current],
              ] as const) {
                if (v && c && v.readyState >= 2) {
                  c.width = v.videoWidth;
                  c.height = v.videoHeight;
                  c.getContext("2d")?.drawImage(v, 0, 0);
                  if (
                    !c
                      .getContext("2d")
                      ?.getImageData(
                        Math.floor(c.width / 2),
                        Math.floor(c.height / 2),
                        1,
                        1,
                      ).data[3]
                  ) {
                    setCaptured(false);
                    setFrameMessage(
                      "此位置暂未解出实际画面，请先播放到要比较的位置后再提取。",
                    );
                    return;
                  }
                }
              }
              setCaptured(true);
              setFrameMessage(
                `已从实际视频提取 ${left.current.currentTime.toFixed(2)}s / ${right.current.currentTime.toFixed(2)}s 的帧。`,
              );
            }}
          >
            提取当前真实关键帧
          </Button>
          {frameMessage && (
            <p role="status" className="small muted">
              {frameMessage}
            </p>
          )}
          <div
            className="compare-pair"
            style={{ display: captured ? "grid" : "none" }}
          >
            <canvas ref={firstFrame} />
            <canvas ref={secondFrame} />
          </div>
        </>
      )}
    </section>
  );
}

export function PaneHandle({ side }: { side: "left" | "right" }) {
  return (
    <div
      role="separator"
      aria-label={side === "left" ? "调整项目结构宽度" : "调整助手宽度"}
      aria-orientation="vertical"
      tabIndex={0}
      className="pane-handle"
      onPointerDown={(e) => {
        const grid = e.currentTarget.parentElement!;
        const initial = e.clientX;
        const rect = grid.getBoundingClientRect();
        const prior =
          parseInt(
            getComputedStyle(grid).getPropertyValue(
              side === "left" ? "--left-width" : "--right-width",
            ),
          ) || (side === "left" ? 220 : 330);
        e.currentTarget.setPointerCapture(e.pointerId);
        const move = (ev: PointerEvent) =>
          grid.style.setProperty(
            side === "left" ? "--left-width" : "--right-width",
            Math.min(
              rect.width * 0.38,
              Math.max(
                170,
                prior + (side === "left" ? 1 : -1) * (ev.clientX - initial),
              ),
            ) + "px",
          );
        const done = () => {
          window.removeEventListener("pointermove", move);
          window.removeEventListener("pointerup", done);
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", done);
      }}
      onKeyDown={(e) => {
        if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
          const grid = e.currentTarget.parentElement!;
          const name = side === "left" ? "--left-width" : "--right-width";
          const old =
            parseInt(getComputedStyle(grid).getPropertyValue(name)) || 220;
          grid.style.setProperty(
            name,
            Math.max(170, old + (e.key === "ArrowRight" ? 20 : -20)) + "px",
          );
        }
      }}
    />
  );
}

export function ResourcePanel({ fail }: { fail: (s: string) => void }) {
  const [value, setValue] = useState<Row | null>(null),
    [temporary, setTemporary] = useState("D:/TrendFlowTemporary"),
    [workspace, setWorkspace] = useState("D:/TrendFlowWorkspace");
  useEffect(() => {
    api("resources")
      .then(setValue)
      .catch((e) => fail(e.message));
  }, []);
  const save = async (kind: string, path: string) => {
    try {
      await api("resources/" + kind, { path });
      setValue(await api("resources"));
      fail(
        kind === "workspace"
          ? "仅新项目使用所选工作目录；原项目和素材未移动。"
          : "已设置受控临时目录，未迁移或删除文件。",
      );
    } catch (e) {
      fail((e as Error).message);
    }
  };
  return (
    <section className="panel resource-panel">
      <h3>磁盘与生产资源</h3>
      {value?.volumes.map((v: Row) => (
        <p key={v.kind}>
          {
            (
              {
                system: "系统盘",
                output: "新项目盘",
                temporary: "临时盘",
              } as Row
            )[v.kind]
          }{" "}
          {v.volume}：剩余 {(v.free_bytes / 1024 ** 3).toFixed(2)} GB
        </p>
      ))}
      <p>
        可用内存 {((value?.available_memory_bytes || 0) / 1024 ** 3).toFixed(2)}{" "}
        GB；渲染并发1
      </p>
      <label>
        新项目目录
        <input
          aria-label="新项目工作目录"
          value={workspace}
          onChange={(e) => setWorkspace(e.target.value)}
        />
      </label>
      <Button variant="outline" onClick={() => save("workspace", workspace)}>
        仅新项目使用此目录
      </Button>
      <label>
        专用临时目录
        <input
          aria-label="受控临时目录"
          value={temporary}
          onChange={(e) => setTemporary(e.target.value)}
        />
      </label>
      <Button variant="outline" onClick={() => save("temporary", temporary)}>
        设置受控临时目录
      </Button>
      <p className="small muted">
        仅允许原应用目录或专用D盘目录。不会迁移项目、WSL、素材库或清理历史成片。
      </p>
    </section>
  );
}

export function TeamFlow({ tasks }: { tasks: Row[] }) {
  const [zoom, setZoom] = useState(1),
    [pan, setPan] = useState({ x: 0, y: 0 });
  return (
    <section className="team-flow" aria-label="实际任务协作流程">
      <div className="track-tools">
        <strong>实际任务流程</strong>
        <Button
          size="icon"
          variant="ghost"
          aria-label="缩小协作图"
          onClick={() => setZoom(Math.max(0.4, zoom - 0.2))}
        >
          <ZoomOut size={14} />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          aria-label="放大协作图"
          onClick={() => setZoom(Math.min(2, zoom + 0.2))}
        >
          <ZoomIn size={14} />
        </Button>
      </div>
      <div
        className="flow-viewport"
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          const from = { ...pan },
            x = e.clientX,
            y = e.clientY;
          const move = (v: PointerEvent) =>
            setPan({ x: from.x + v.clientX - x, y: from.y + v.clientY - y });
          const up = () => {
            window.removeEventListener("pointermove", move);
            window.removeEventListener("pointerup", up);
          };
          window.addEventListener("pointermove", move);
          window.addEventListener("pointerup", up);
        }}
      >
        <div
          style={{
            transform: `translate(${pan.x}px,${pan.y}px) scale(${zoom})`,
            transformOrigin: "top left",
          }}
        >
          {tasks.length ? (
            tasks.map((t) => (
              <div className="flow-node" key={t.task}>
                <strong>{roleNames[t.role] || t.role}</strong>
                <span>{taskStates[t.status] || t.status}</span>
                <small>
                  {t.dependencies?.length
                    ? "等待：" + t.dependencies.join("、")
                    : t.reason || "实际任务记录"}
                </small>
              </div>
            ))
          ) : (
            <p className="small muted">
              没有正式Agent任务，宿主渲染事件另列，不生成虚构节点。
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
