import { useEffect, useState } from "react";
import { BookOpen, Check, FileSearch, Sparkles, Upload } from "lucide-react";
import { api, upload } from "./api";
import { Button } from "./components/ui/button";
type Row = Record<string, any>;
const labels: Row = {
  opening: "开场",
  information_density: "信息密度",
  composition: "构图",
  color: "色彩",
  typography: "字体",
  camera_motion: "镜头运动",
  entry_exit: "入场/退场",
  transitions: "转场",
  editing_rhythm: "剪辑节奏",
  music_accents: "音乐卡点",
  visual_narrative: "视觉叙事",
  text_image_relationship: "图文关系",
  attention: "注意力引导",
  spatial_layers: "空间层次",
};

export function IntelligenceLibrary({
  mode = "reference",
  fail,
}: {
  mode?: string;
  fail: (s: string) => void;
}) {
  const [data, setData] = useState<Row | null>(null),
    [assets, setAssets] = useState<Row[]>([]),
    [selected, setSelected] = useState<Row | null>(null),
    [busy, setBusy] = useState(false),
    [asset, setAsset] = useState(""),
    [url, setUrl] = useState(""),
    [source, setSource] = useState(""),
    [author, setAuthor] = useState(""),
    [likes, setLikes] = useState(""),
    [dislikes, setDislikes] = useState(""),
    [videoTypes, setVideoTypes] = useState(""),
    [components, setComponents] = useState<Row[]>([]),
    [component, setComponent] = useState("dynamic_title"),
    [permission, setPermission] = useState(false),
    [file, setFile] = useState<File | null>(null),
    [name, setName] = useState(""),
    [description, setDescription] = useState(""),
    [end, setEnd] = useState("0"),
    [preview, setPreview] = useState<Row | null>(null);
  const load = async () => {
    const [d, a, c] = await Promise.all([
      api("intelligence"),
      api("assets"),
      api("components"),
    ]);
    setComponents(c.components);
    setData(d);
    setAssets(a);
    return d;
  };
  useEffect(() => {
    load().catch((e) => fail(e.message));
  }, []);
  const act = async (f: () => Promise<any>) => {
    setBusy(true);
    try {
      await f();
      await load();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section
      className="intelligence-library"
      aria-label={mode === "reference" ? "参考作品学习" : "创作技法与设计规则"}
    >
      <header className="intelligence-heading">
        <div>
          <BookOpen size={19} />
          <strong>
            {mode === "reference" ? "参考作品与创作方法" : "设计规则与创作成长"}
          </strong>
        </div>
        <span>真实来源 · 外部记忆</span>
      </header>
      {!data ? (
        <p>正在读取本地创作记录…</p>
      ) : (
        <>
          {mode === "reference" ? (
            <>
              <details className="intelligence-import">
                <summary>登记参考作品或公开来源</summary>
                <div className="intelligence-form">
                  <label>
                    已有本地资产
                    <select
                      aria-label="参考资产"
                      value={asset}
                      onChange={(e) => setAsset(e.target.value)}
                    >
                      <option value="">选择资产，或导入新文件</option>
                      {assets.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.metadata.name} · {a.metadata.rights}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    导入参考文件
                    <input
                      aria-label="导入参考文件"
                      type="file"
                      accept=".mp4,.png,.jpg,.jpeg,.webp,.js,.mjs,.html,.mp3,.wav"
                      onChange={(e) => setFile(e.target.files?.[0] || null)}
                    />
                  </label>
                  <label>
                    公开来源链接（仅登记，不下载）
                    <input
                      aria-label="参考来源链接"
                      value={url}
                      onChange={(e) => setUrl(e.target.value)}
                      placeholder="https://…"
                    />
                  </label>
                  <label>
                    来源与许可说明
                    <input
                      aria-label="参考来源说明"
                      value={source}
                      onChange={(e) => setSource(e.target.value)}
                    />
                  </label>
                  <label>
                    作者
                    <input
                      aria-label="参考作者"
                      value={author}
                      onChange={(e) => setAuthor(e.target.value)}
                    />
                  </label>
                  <label>
                    喜欢的制作方式
                    <input
                      aria-label="参考喜欢部分"
                      value={likes}
                      onChange={(e) => setLikes(e.target.value)}
                    />
                  </label>
                  <label>
                    不喜欢的部分
                    <input
                      aria-label="参考不喜欢部分"
                      value={dislikes}
                      onChange={(e) => setDislikes(e.target.value)}
                    />
                  </label>
                  <label>
                    适用视频类型
                    <input
                      aria-label="参考适用类型"
                      value={videoTypes}
                      onChange={(e) => setVideoTypes(e.target.value)}
                      placeholder="例如：知识解说、编程教学"
                    />
                  </label>
                  <label className="check-row">
                    <input
                      type="checkbox"
                      checked={permission}
                      onChange={(e) => setPermission(e.target.checked)}
                    />
                    我有权在本地分析；不等于复制、上传或公开授权
                  </label>
                  <Button
                    disabled={busy || !source || (!asset && !file && !url)}
                    onClick={() =>
                      act(async () => {
                        let aid = asset;
                        if (file) {
                          const r = await upload("import-asset", file, {
                            kind:
                              file.name.endsWith(".mp3") ||
                              file.name.endsWith(".wav")
                                ? "audio"
                                : "visual",
                            name: file.name,
                            source,
                            rights: "unknown",
                            parameters: { reference_work: true },
                          });
                          aid = r.id;
                        }
                        const r = await api("intelligence/references", {
                          ...(aid ? { asset_id: aid } : { url }),
                          name:
                            assets.find((a) => a.id === aid)?.metadata.name ||
                            file?.name ||
                            "参考作品",
                          source,
                          author,
                          likes: likes ? [likes] : [],
                          dislikes: dislikes ? [dislikes] : [],
                          video_types: videoTypes ? [videoTypes] : [],
                          learning_permission: permission
                            ? "local_analysis"
                            : "none",
                        });
                        setSelected(r);
                        setFile(null);
                      })
                    }
                  >
                    <Upload size={15} />
                    登记参考
                  </Button>
                </div>
              </details>
              <div className="intelligence-split">
                <div className="reference-list">
                  {data.references.length === 0 ? (
                    <p>尚未登记参考。学习抽象方法与复制素材分开管理。</p>
                  ) : (
                    data.references.map((r: Row) => (
                      <button
                        key={r.id}
                        className={selected?.id === r.id ? "selected" : ""}
                        onClick={() => {
                          setSelected(r);
                          setEnd(
                            String(r.analysis?.measurements?.duration || 0),
                          );
                        }}
                      >
                        <strong>{r.name || "参考作品"}</strong>
                        <span>
                          {r.author || "作者未提供"} · {r.rights} · v{r.version}
                        </span>
                        <small>
                          {r.analysis ? "已有本地测量" : "未分析"} /{" "}
                          {r.status === "confirmed" ? "已确认参考" : "候选参考"}
                        </small>
                      </button>
                    ))
                  )}
                </div>
                <div className="reference-evidence">
                  {!selected ? (
                    <p>选择作品，查看来源、测量与技法。</p>
                  ) : (
                    <>
                      <h3>{selected.name}</h3>
                      <p>{selected.source}</p>
                      <p>
                        复制许可：仍以素材原授权为准；学习登记不授予使用权。
                      </p>
                      <div className="button-row">
                        <Button
                          size="sm"
                          disabled={
                            busy ||
                            !selected.asset ||
                            selected.learning_permission !== "local_analysis"
                          }
                          onClick={() =>
                            act(async () =>
                              setSelected(
                                await api(
                                  "intelligence/references/" +
                                    selected.id +
                                    "/analyze",
                                  {},
                                ),
                              ),
                            )
                          }
                        >
                          <FileSearch size={15} />
                          本地分析
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={
                            busy || !selected.analysis?.measurements?.has_video
                          }
                          onClick={() =>
                            act(async () =>
                              setPreview(
                                await api(
                                  "intelligence/records/" +
                                    selected.id +
                                    "/remote-preview?kind=reference_video",
                                ),
                              ),
                            )
                          }
                        >
                          完整视频语义分析预览
                        </Button>
                      </div>
                      {selected.analysis && (
                        <>
                          <div className="measurement-strip">
                            {selected.analysis.measurements.media_properties
                              ?.width && (
                              <span>
                                {
                                  selected.analysis.measurements
                                    .media_properties.width
                                }
                                ×
                                {
                                  selected.analysis.measurements
                                    .media_properties.height
                                }{" "}
                                /{" "}
                                {
                                  selected.analysis.measurements
                                    .media_properties.fps
                                }
                                FPS
                              </span>
                            )}
                            {selected.analysis.measurements.duration && (
                              <span>
                                实测 {selected.analysis.measurements.duration}s
                              </span>
                            )}
                            <span>
                              {selected.analysis.measurements
                                .shot_change_candidates?.length ?? 0}{" "}
                              个镜头变化候选
                            </span>
                            <span>
                              {selected.analysis.measurements.previews
                                ?.length ?? 0}{" "}
                              份真实预览
                            </span>
                          </div>
                          <div className="reference-keyframes">
                            {assets
                              .find((a) => a.id === selected.asset?.id)
                              ?.previews?.map((u: string) => (
                                <img
                                  key={u}
                                  src={u}
                                  alt="本地提取的实际媒体预览"
                                  loading="lazy"
                                />
                              ))}
                          </div>
                          <p className="muted">
                            颜色、波形与镜头变化是测量，不能代表专业审美理解。
                          </p>
                          <div className="semantic-dimensions">
                            {Object.keys(selected.analysis.dimensions).map(
                              (k) => (
                                <span key={k}>
                                  {labels[k] || k}
                                  <small>尚未语义验证</small>
                                </span>
                              ),
                            )}
                          </div>
                        </>
                      )}
                      <details className="intelligence-import">
                        <summary>从明确观察登记技法候选</summary>
                        <div className="intelligence-form">
                          <label>
                            技法名称
                            <input
                              aria-label="技法名称"
                              value={name}
                              onChange={(e) => setName(e.target.value)}
                            />
                          </label>
                          <label>
                            观察、适用场景与来源依据
                            <textarea
                              aria-label="技法描述"
                              value={description}
                              onChange={(e) => setDescription(e.target.value)}
                            />
                          </label>
                          <label>
                            关联已有组件候选
                            <select
                              aria-label="技法关联组件"
                              value={component}
                              onChange={(e) => setComponent(e.target.value)}
                            >
                              {components.map((c) => (
                                <option key={c.id} value={c.id}>
                                  {c.id} · 仍需认可
                                </option>
                              ))}
                            </select>
                          </label>
                          <label>
                            证据区间结束秒
                            <input
                              aria-label="技法结束时间"
                              type="number"
                              value={end}
                              onChange={(e) => setEnd(e.target.value)}
                            />
                          </label>
                          <Button
                            size="sm"
                            disabled={
                              busy || !name || !description || !selected.asset
                            }
                            onClick={() =>
                              act(async () => {
                                await api("intelligence/techniques", {
                                  reference_id: selected.id,
                                  name,
                                  description,
                                  scenarios: [description],
                                  avoid: [],
                                  parameters: {},
                                  components: [component],
                                  start: 0,
                                  end: Number(end),
                                  origin: "user_submitted_candidate",
                                });
                                setName("");
                                setDescription("");
                              })
                            }
                          >
                            保存为候选，不自动生效
                          </Button>
                        </div>
                      </details>
                    </>
                  )}
                </div>
              </div>
            </>
          ) : (
            <>
              <p>
                已确认技法 {data.growth.counts.confirmed_techniques} · 技法候选{" "}
                {data.growth.counts.candidate_techniques} · 问题记录{" "}
                {data.growth.counts.issues} ·{" "}
                {data.growth.user_aesthetic_evidence === "missing"
                  ? "缺少真实用户审美评价"
                  : "已有明确用户反馈来源"}
              </p>
              <div className="rule-list">
                {data.rules.length === 0 ? (
                  <p>添加或确认偏好后，这里会展示可检查的设计规则。</p>
                ) : (
                  data.rules.map((r: Row) => (
                    <article key={r.id}>
                      <strong>{r.text}</strong>
                      <span>
                        {r.category} ·{" "}
                        {r.applied ? "已参与建议" : "被更高优先级要求覆盖/候选"}
                      </span>
                      <p>{r.parameters.goal || JSON.stringify(r.parameters)}</p>
                      <small>来源：{r.source.source || r.source.id}</small>
                    </article>
                  ))
                )}
              </div>
            </>
          )}
          <div className="technique-list">
            {data.techniques.map((t: Row) => (
              <article key={t.id}>
                <div>
                  <strong>{t.name}</strong>
                  <span>
                    {t.status === "confirmed"
                      ? "用户已确认"
                      : t.status === "disabled"
                        ? "已停用"
                        : "待确认候选"}{" "}
                    · v{t.version}
                  </span>
                </div>
                <p>{t.description}</p>
                <small>
                  来源参考 {t.reference_id.slice(0, 8)} ·{" "}
                  {t.source.interval.join("–")}s
                </small>
                <div className="button-row">
                  {t.status !== "confirmed" && (
                    <Button
                      size="sm"
                      disabled={busy}
                      onClick={() =>
                        act(() =>
                          api("intelligence/records/" + t.id + "/confirm", {
                            version: t.version,
                            confirmed: true,
                            source: "Studio用户点击确认技法用于后续推荐",
                          }),
                        )
                      }
                    >
                      <Check size={14} />
                      确认用于后续推荐
                    </Button>
                  )}
                  {t.version > 1 && (
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy}
                      onClick={() =>
                        act(() =>
                          api("intelligence/records/" + t.id + "/rollback", {
                            version: 1,
                            expected: t.version,
                          }),
                        )
                      }
                    >
                      回滚至v1候选
                    </Button>
                  )}
                  {t.status === "confirmed" && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() =>
                        act(() =>
                          api("intelligence/records/" + t.id + "/confirm", {
                            version: t.version,
                            confirmed: true,
                            source: "Studio用户明确停用",
                            status: "disabled",
                          }),
                        )
                      }
                    >
                      停用
                    </Button>
                  )}
                </div>
              </article>
            ))}
          </div>
          {preview && (
            <div className="remote-preview">
              <strong>独立授权预览 · 尚未发送</strong>
              <p>
                {preview.model.actual_model_id ||
                  preview.model.model_id ||
                  "原岗位实际模型"}{" "}
                / {preview.model.provider} / {preview.model.protocol}
              </p>
              <p>
                最多1次 · 输出{preview.max_tokens} Token · 读取
                {preview.read_timeout}秒 / 任务{preview.task_timeout}秒 ·
                完整视频上传{preview.media_uploads}次 · 费用未知
              </p>
              <p>
                {preview.blocked
                  ? "当前渠道阻塞；不探测、不切换。"
                  : "本轮仅预览，等待下一轮具体授权。"}
              </p>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setPreview(null)}
              >
                关闭预览
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

export function IntelligenceContext({
  id,
  selected,
  range,
  fail,
  onDialogue,
}: {
  id: string;
  selected?: Row;
  range: [number, number];
  fail: (s: string) => void;
  onDialogue: () => Promise<void>;
}) {
  const [notice, setNotice] = useState("");
  const [text, setText] = useState(""),
    [plan, setPlan] = useState<Row | null>(null),
    [busy, setBusy] = useState(false),
    [preview, setPreview] = useState<Row | null>(null),
    [revision, setRevision] = useState<Row | null>(null);
  useEffect(() => {
    setPlan(null);
    setPreview(null);
    setRevision(null);
  }, [id, selected?.url]);
  const act = async (f: () => Promise<void>) => {
    setBusy(true);
    try {
      await f();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <details className="intelligence-context">
      <summary>
        <Sparkles size={15} />
        创作记忆与针对性方案
      </summary>
      <Button
        size="sm"
        variant="ghost"
        disabled={busy || !selected}
        onClick={() =>
          act(async () => {
            const d = await api("intelligence");
            const r = d.revisions.find(
              (x: Row) =>
                x.video_sha256 !== selected?.sha256 &&
                (x.project_id === id ||
                  d.growth.recent_issues.some(
                    (i: Row) => i.id === x.issue_id && i.project_id === id,
                  )),
            );
            if (!r) throw new Error("尚无可核对的修订记录");
            await api("projects/" + id + "/intelligence/collect-revision", {
              video_url: selected?.url,
              revision_id: r.id,
            });
            setNotice("已核对实际任务并登记经验候选，尚未认定审美改善。");
          })
        }
      >
        收集已完成修订经验
      </Button>
      <Button
        size="sm"
        variant="ghost"
        disabled={busy || !selected}
        onClick={() =>
          act(async () => {
            const q = await api(
              "projects/" + id + "/intelligence/inspect-quality",
              { video_url: selected?.url },
            );
            setNotice(
              "原技术检测：" +
                q.technical_status +
                "；登记技术问题" +
                q.issues.length +
                "项。审美与用户满意度仍需独立证据。",
            );
          })
        }
      >
        读取当前技术检测证据
      </Button>
      {notice && <p role="status">{notice}</p>}
      <textarea
        aria-label="智能创作需求"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="例如：用清晰大字解释代码，保留旁白，避免图文遮挡"
      />
      <div className="button-row">
        <Button
          size="sm"
          disabled={busy || !text || !selected}
          onClick={() =>
            act(async () => {
              setPlan(
                await api("projects/" + id + "/intelligence", {
                  video_url: selected?.url,
                  request: text,
                  topic: text,
                  duration: selected?.duration || 30,
                }),
              );
              setPreview(null);
            })
          }
        >
          生成有来源的本地方案
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={busy || !text || !selected}
          onClick={() =>
            act(async () => {
              const issue = await api(
                "projects/" + id + "/intelligence/issues",
                {
                  video_url: selected?.url,
                  category: "aesthetic",
                  description: text,
                  start: range[0],
                  end: range[1],
                  severity: "minor",
                  evidence: { origin: "user_report", text },
                },
              );
              setRevision(
                await api("projects/" + id + "/intelligence/revisions", {
                  video_url: selected?.url,
                  issue_id: issue.id,
                  text,
                }),
              );
            })
          }
        >
          登记区间问题与修订计划
        </Button>
      </div>
      {plan && (
        <div className="creative-evidence">
          <strong>{plan.context.strategy.name} · 本地证据方案</strong>
          <p>{plan.context.strategy.structure.join(" → ")}</p>
          <p>
            使用记忆：
            {plan.context.preferences.map((p: Row) => p.text).join("；") ||
              "无确认偏好"}
          </p>
          <p>
            适用技法：
            {plan.context.techniques.map((t: Row) => t.name).join("、") ||
              "无相关已确认技法"}
          </p>
          <p>
            素材建议：
            {plan.context.assets.map((a: Row) => a.name).join("、") ||
              "暂无授权且已认可的相关资产"}
          </p>
          <p>
            组件候选：
            {plan.context.components.shots
              .map((s: Row) => s.component)
              .join("、")}
            ；正式使用仍需原门禁。
          </p>
          <details>
            <summary>查看来源与设计约束</summary>
            <pre>
              {JSON.stringify(
                {
                  techniques: plan.context.techniques,
                  rules: plan.context.rules,
                  assets: plan.context.assets,
                },
                null,
                2,
              )}
            </pre>
          </details>
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() =>
              act(async () =>
                setPreview(
                  await api(
                    "intelligence/records/" + plan.id + "/remote-preview",
                  ),
                ),
              )
            }
          >
            预览独立模型规划授权
          </Button>
        </div>
      )}
      {revision && (
        <div className="creative-evidence">
          <strong>针对性修订 · 尚未执行</strong>
          <p>{revision.why}</p>
          <p>保留：{revision.preserve.join("、")}</p>
          <p>重新验收：{revision.revalidate.join("、")}</p>
          <p>{revision.proposal.explanation}</p>
          <Button
            size="sm"
            disabled={busy}
            onClick={() =>
              act(async () => {
                await api("projects/" + id + "/dialogue", {
                  text,
                  video_url: selected?.url,
                  start: range[0],
                  end: range[1],
                  scope: "current",
                  idempotency_key: "intelligence-" + revision.id,
                });
                await onDialogue();
              })
            }
          >
            送到原区间修改确认
          </Button>
        </div>
      )}
      {preview && (
        <div className="remote-preview">
          <strong>模型规划预览 · 本轮未调用</strong>
          <p>
            原模型 {preview.model.actual_model_id} / {preview.model.provider} /{" "}
            {preview.model.protocol}
          </p>
          <p>
            1次、2048输出Token、180秒读取/240秒任务；费用未知。媒体上传0、TTS0；返回方案不能直接执行代码。
          </p>
          <p>
            {preview.blocked
              ? "原渠道不可用，保持阻塞。"
              : "等待下一轮单独授权。"}
          </p>
        </div>
      )}
    </details>
  );
}
