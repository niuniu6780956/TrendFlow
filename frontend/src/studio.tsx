import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  AudioLines,
  Bell,
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Clock,
  Code2,
  Columns3,
  Download,
  FileText,
  Film,
  FolderOpen,
  Grid2X2,
  Heart,
  History,
  Image,
  Layers3,
  LayoutDashboard,
  List,
  LoaderCircle,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Star,
  Upload,
  Users,
  Video,
  Workflow,
  X,
} from "lucide-react";
import { Button } from "./components/ui/button";
import { Dialog } from "./components/ui/dialog";
import { api, initialize, upload } from "./api";
import { IntelligenceLibrary } from "./intelligence";
import { SegmentBoard } from "./segments";
import {
  Tracks,
  CreativeAssistant,
  ProductionConsent,
  VersionCompare,
  PaneHandle,
  ResourcePanel,
  TeamFlow,
} from "./creation";

type Row = Record<string, any>;
const nav = [
  ["home", "创作首页", LayoutDashboard],
  ["produce", "视频制作", Clapperboard],
  ["agents", "Agent团队", Users],
  ["assets", "创作素材库", Layers3],
  ["memory", "个人审美记忆", Heart],
  ["history", "历史作品", History],
  ["settings", "模型及系统设置", Settings2],
] as const;
const labels: Row = {
  test_fixture_candidate: "工程测试候选",
  production_candidate_pending_review: "待专业审核",
  historical_candidate: "历史测试候选",
  blocked: "任务遇阻",
  blocked_missing_inputs: "等待真实输入",
  planned: "待确认计划",
  rendering: "正在渲染",
  composing: "正在合成",
  completed: "已完成",
  interrupted: "执行中断，待核对",
  running: "正在执行",
  ready: "配置就绪",
  unavailable: "暂不可用",
  unconfigured: "缺少配置",
  awaiting_authorization: "等待授权",
  capability_missing: "能力未验证",
  disabled: "已停用",
  active: "已启用",
  candidate: "候选",
  archived: "已归档",
  allowed: "许可明确",
  unknown: "授权未明",
  restricted: "限定使用",
  denied: "不可使用",
  video_ready_for_review: "待完整视频审核",
};
const kinds: Row = {
  visual: "图片与视频",
  animation: "动画组件",
  audio: "音频",
  style: "视觉风格",
  experience: "创作经验",
  feedback: "用户反馈",
};
const componentNames: Row = {
  dynamic_title: "动态标题",
  chapter_open: "章节开场",
  text_reveal: "文字揭示",
  number_roll: "数字滚动",
  image_motion: "图片运动",
  timeline: "动态时间轴",
  chart: "数据图表",
  flowchart: "流程图",
  comparison: "对比构图",
  code_demo: "代码演示",
  transition: "镜头转场",
  background: "背景层次",
  subtitle_safe: "字幕安全区",
};
const badge = (v: string) => (
  <span
    className={
      "badge " +
      (["completed", "active", "allowed"].includes(v)
        ? "success"
        : ["blocked", "unavailable", "denied", "failed"].includes(v)
          ? "warning"
          : "")
    }
  >
    {labels[v] || v || "未验证"}
  </span>
);
const sec = (n: number) =>
  `${Math.floor((n || 0) / 60)
    .toString()
    .padStart(2, "0")}:${Math.floor((n || 0) % 60)
    .toString()
    .padStart(2, "0")}`;
function Empty({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <FolderOpen size={28} />
      <h3>{title}</h3>
      <p>{description}</p>
      {children}
    </div>
  );
}
function Head({
  title,
  sub,
  children,
}: {
  title: string;
  sub?: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      <div className="head-actions">{children}</div>
    </div>
  );
}
function Field({
  label,
  children,
  wide = false,
}: {
  label: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <label className={"field " + (wide ? "wide" : "")}>
      <span>{label}</span>
      {children}
    </label>
  );
}

export function App() {
  const [page, setPage] = useState(location.hash.slice(1) || "home"),
    [collapsed, setCollapsed] = useState(false),
    [projects, setProjects] = useState<Row[]>([]),
    [assets, setAssets] = useState<Row[]>([]),
    [memories, setMemories] = useState<Row[]>([]),
    [roles, setRoles] = useState<Row[]>([]),
    [feedback, setFeedback] = useState<Row[]>([]),
    [components, setComponents] = useState<Row[]>([]),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [loading, setLoading] = useState(true),
    [newOpen, setNewOpen] = useState(false);
  const go = (v: string) => {
    location.hash = v;
    setPage(v);
  };
  const refresh = async () => {
    setError("");
    const results = await Promise.allSettled(
      [
        "projects",
        "assets",
        "preferences",
        "agents",
        "feedback",
        "components",
      ].map((path) => api(path)),
    );
    const setters = [
      setProjects,
      setAssets,
      setMemories,
      setRoles,
      setFeedback,
    ];
    results.forEach((result, i) => {
      if (result.status === "rejected") {
        setError(result.reason.message);
        return;
      }
      if (i === 5) {
        if (Array.isArray(result.value?.components))
          setComponents(result.value.components);
        else setError("组件目录返回格式无效");
      } else if (Array.isArray(result.value)) setters[i](result.value);
      else setError("本地列表返回格式无效，请刷新");
    });
  };
  const act = async (fn: () => Promise<unknown>, message = "已保存到本地") => {
    try {
      await fn();
      setNotice(message);
      await refresh();
    } catch (e) {
      setError(String((e as Error).message));
    }
  };
  useEffect(() => {
    const on = () => setPage(location.hash.slice(1) || "home");
    window.addEventListener("hashchange", on);
    initialize()
      .then(refresh)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => setNotice(""), 4500);
      return () => clearTimeout(t);
    }
  }, [notice]);
  const pid = page.startsWith("project/") ? page.split("/")[1] : null;
  const active = projects.filter((p) =>
    ["running", "rendering", "composing"].includes(p.status),
  );
  const title = pid
    ? "视频制作"
    : nav.find((n) => n[0] === page)?.[1] || "创作首页";
  return (
    <div className={"app " + (collapsed ? "collapsed" : "")}>
      <aside className="sidebar">
        <a className="brand" href="#home">
          <div className="brand-mark">
            <Clapperboard size={22} />
          </div>
          <div>
            <b>TrendFlow</b>
            <span>Studio</span>
          </div>
        </a>
        <div className="workspace-label">
          <span>个人创作空间</span>
          <ChevronDown size={14} />
        </div>
        <nav>
          {nav.map(([id, name, Icon]) => (
            <button
              key={id}
              title={name}
              className={
                page === id || (pid && id === "produce") ? "selected" : ""
              }
              onClick={() => go(id)}
            >
              <Icon size={19} />
              <span>{name}</span>
              {id === "produce" && active.length > 0 && <i>{active.length}</i>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-status">
            <span className="dot" />
            <div>
              本地工作空间<small>文件与记忆保存在这台电脑</small>
            </div>
          </div>
          <button
            className="collapse-toggle"
            aria-label="折叠导航"
            onClick={() => setCollapsed(!collapsed)}
          >
            {collapsed ? (
              <PanelLeftOpen size={18} />
            ) : (
              <PanelLeftClose size={18} />
            )}
            <span>收起侧栏</span>
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            创作空间 <ChevronRight size={14} />
            <strong>{title}</strong>
          </div>
          <div className="top-actions">
            <span className="global-state">
              <Activity size={15} />
              {active.length
                ? `${active.length}个项目正在制作`
                : "当前没有运行中的生产任务"}
            </span>
            <Button size="sm" onClick={() => setNewOpen(true)}>
              <Plus size={16} />
              新建视频
            </Button>
          </div>
        </header>
        <main>
          {error && (
            <div role="alert" className="alert error">
              <span>{error}</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  initialize()
                    .then(refresh)
                    .catch((e) => setError(e.message))
                }
              >
                重新连接并刷新
              </Button>
              <button aria-label="关闭错误" onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}
          {loading ? (
            <div className="loading">
              <LoaderCircle className="spin" />
              正在读取本地创作空间…
            </div>
          ) : pid ? (
            <ProjectDetail id={pid} go={go} act={act} fail={setError} />
          ) : page === "home" ? (
            <Home
              projects={projects}
              assets={assets}
              memories={memories}
              feedback={feedback}
              components={components}
              go={go}
              create={() => setNewOpen(true)}
            />
          ) : page === "produce" ? (
            <>
              <Head title="视频制作" sub="从主题开始，或接着已有产物继续制作。">
                <Button onClick={() => setNewOpen(true)}>
                  <Plus size={17} />
                  创建视频项目
                </Button>
              </Head>
              <ProjectList projects={projects} go={go} />
            </>
          ) : page === "agents" ? (
            <Agents roles={roles} projects={projects} />
          ) : page === "assets" ? (
            <Assets rows={assets} act={act} fail={setError} />
          ) : page === "memory" ? (
            <Memory rows={memories} act={act} />
          ) : page === "history" ? (
            <HistoryWorks projects={projects} go={go} />
          ) : page === "settings" ? (
            <Settings roles={roles} act={act} />
          ) : null}
        </main>
        {["produce", "history"].includes(page) && (projects as any).hasMore && (
          <Button
            variant="outline"
            onClick={async () => {
              try {
                const more = await api("projects?offset=" + projects.length);
                setProjects(
                  Object.assign([...projects, ...more], {
                    total: more.total,
                    hasMore: more.hasMore,
                  }),
                );
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            加载更多项目
          </Button>
        )}
        <footer className="app-footer">
          <span>
            <ShieldCheck size={13} />
            仅本机访问 · 本轮付费执行关闭
          </span>
          <span>TrendFlow Studio / 0.6.0-E.2.1</span>
        </footer>
      </div>
      {notice && (
        <div role="status" className="toast">
          <Check size={17} />
          {notice}
        </div>
      )}
      <CreateDialog
        open={newOpen}
        close={() => setNewOpen(false)}
        fail={setError}
        done={async (id) => {
          setNewOpen(false);
          await refresh();
          go("project/" + id);
        }}
      />
    </div>
  );
}

function Home({
  projects,
  assets,
  memories,
  feedback,
  components,
  go,
  create,
}: {
  projects: Row[];
  assets: Row[];
  memories: Row[];
  feedback: Row[];
  components: Row[];
  go: (p: string) => void;
  create: () => void;
}) {
  const latest = projects.find((p) => p.videos.length),
    running = projects.filter((p) =>
      ["rendering", "running", "composing"].includes(p.status),
    );
  return (
    <>
      <Head
        title="让好想法，成为下一部作品。"
        sub="接着上次的创作，或开始一个新的故事。"
      >
        <Button variant="outline" onClick={() => go("assets")}>
          <Layers3 size={16} />
          浏览素材库
        </Button>
      </Head>
      <div className="home-feature">
        <section className="panel feature-preview">
          <div className="section-heading">
            <h2>最近的视频</h2>
            {latest && badge(latest.status)}
          </div>
          {latest ? (
            <>
              <div className="feature-video">
                <video
                  controls
                  preload="metadata"
                  src={latest.videos.at(-1).url}
                  aria-label="最近生成视频"
                />
              </div>
              <div className="video-caption">
                <div>
                  <h3>{latest.title}</h3>
                  <p>
                    {latest.duration ? `${latest.duration}秒 · ` : ""}
                    本地真实视频 · 发布未授权
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => go("project/" + latest.id)}
                >
                  打开项目
                  <ArrowRight size={15} />
                </Button>
              </div>
            </>
          ) : (
            <Empty
              title="还没有视频"
              description="从一个主题开始，或者导入已有视频。"
            />
          )}
        </section>
        <section className="creation-panel">
          <div className="creation-icon">
            <Clapperboard size={29} />
          </div>
          <h2>下一部，你想讲什么？</h2>
          <p>文稿、分镜、素材与动画，在同一个工作空间里继续。</p>
          <Button onClick={create}>
            <Plus size={17} />
            开始创作
          </Button>
          <div className="creation-divider" />
          <button className="text-link" onClick={create}>
            <Upload size={16} />
            从已有产物导入
            <ChevronRight size={15} />
          </button>
          <p className="small muted">先预览计划，再确认本地执行。</p>
        </section>
      </div>
      <div className="metric-strip">
        {[
          [
            Film,
            "本地创作项目",
            (projects as any).total ??
              projects.filter((p) => p.videos.length).length,
          ],
          [Activity, "正在制作", running.length],
          [Layers3, "创作资产", (assets as any).total ?? assets.length],
          [
            Heart,
            "有效审美记忆",
            memories.filter((m) => m.status === "active").length,
          ],
        ].map(([Icon, label, value]: any) => (
          <div key={label}>
            <Icon size={19} />
            <div>
              <span>{label}</span>
              <strong>{value}</strong>
            </div>
          </div>
        ))}
      </div>
      <div className="section-heading section-space">
        <h2>最近创作项目</h2>
        <button className="text-link" onClick={() => go("produce")}>
          全部项目
          <ChevronRight size={15} />
        </button>
      </div>
      <ProjectList projects={projects.slice(0, 5)} go={go} compact />
      <div className="home-bottom">
        <section className="panel">
          <div className="section-heading">
            <h2>动画组件</h2>
            <span className="muted small">本地候选组件</span>
          </div>
          <div className="component-grid">
            {components.slice(0, 6).map((c) => (
              <button key={c.id} onClick={() => go("assets")}>
                <Code2 size={19} />
                <span>{componentNames[c.id] || c.id}</span>
                <ChevronRight size={14} />
              </button>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="section-heading">
            <h2>最近反馈</h2>
            <MessageSquare size={17} />
          </div>
          {feedback.length ? (
            feedback.slice(0, 3).map((f) => (
              <div className="feedback-summary" key={f.id}>
                <p>{f.comments}</p>
                <span>
                  {f.origin === "user_explicit" ? "用户反馈" : "候选意见"} ·
                  绑定真实视频版本
                </span>
              </div>
            ))
          ) : (
            <p className="empty-inline">播放作品时，留下具体时间点的评价。</p>
          )}
        </section>
      </div>
    </>
  );
}
function ProjectList({
  projects,
  go,
  compact = false,
}: {
  projects: Row[];
  go: (p: string) => void;
  compact?: boolean;
}) {
  return projects.length ? (
    <div className={"project-list panel " + (compact ? "compact" : "")}>
      {projects.map((p) => (
        <button
          className="project-row"
          key={p.id}
          onClick={() => go("project/" + p.id)}
        >
          <div className="project-icon">
            <Film size={20} />
          </div>
          <div className="project-name">
            <strong>{p.title}</strong>
            <span>
              {p.videos.length}个视频版本 ·{" "}
              {p.fixture
                ? "复用历史产物的工程夹具"
                : p.kind === "historical"
                  ? "历史真实测试产物"
                  : "本地生产项目"}
            </span>
          </div>
          {badge(p.status)}
          <ChevronRight size={18} />
        </button>
      ))}
    </div>
  ) : (
    <Empty
      title="没有本地项目"
      description="点击新建视频，填写主题或导入已有产物。"
    />
  );
}

function CreateDialog({
  open,
  close,
  done,
  fail,
}: {
  open: boolean;
  close: () => void;
  done: (id: string) => void;
  fail: (v: string) => void;
}) {
  const [form, setForm] = useState({
      topic: "",
      duration: 30,
      width: 1920,
      height: 1080,
      fps: 30,
      aspect: "16:9",
      style: "modern_editorial",
      team: "reduced",
      voice_id: "",
      evidence_file: "",
      entry_stage: "topic",
      production_mode: "manual_segments",
      import_manifest: "",
      requirements: "",
      references: "",
      output_tokens: 4096,
      max_revisions: 2,
      content: 6,
      preproduction: 7,
      technical: 3,
      review: 3,
      revision: 5,
      tts: 1,
    }),
    [memory, setMemory] = useState(true),
    [auto, setAuto] = useState(false),
    [music, setMusic] = useState("专业背景音乐，人声优先"),
    [type, setType] = useState("知识解说"),
    [preview, setPreview] = useState<Row | null>(null),
    [busy, setBusy] = useState(false);
  const change = (key: string, value: unknown) => {
    setForm((f) => ({ ...f, [key]: value }));
    setPreview(null);
  };
  const payload = () => ({
    config: {
      topic: form.topic,
      duration: Number(form.duration),
      width: Number(form.width),
      height: Number(form.height),
      fps: Number(form.fps),
      aspect: form.aspect,
      style: form.style,
      team: form.team,
      voice_id: form.voice_id || null,
      evidence_file: form.evidence_file || null,
      entry_stage: form.entry_stage,
      production_mode: form.production_mode,
      import_manifest: form.import_manifest || null,
      requirements: form.requirements.split("\n").filter(Boolean),
      references: form.references.split("\n").filter(Boolean),
      max_revisions: Number(form.max_revisions),
      budgets: {
        content: Number(form.content),
        preproduction: Number(form.preproduction),
        technical: Number(form.technical),
        review: Number(form.review),
        revision: Number(form.revision),
        tts: Number(form.tts),
        output_tokens: Number(form.output_tokens),
      },
    },
    use_memory: memory,
    auto_review: auto,
    music_direction: music,
    video_type: type,
  });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      setPreview(await api("preview", payload()));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => !v && close()}
      title={preview ? "确认生产计划" : "创建视频项目"}
      description={
        preview
          ? "这份预览不调用模型；请核对输入、阶段与执行范围。"
          : "选择从哪里开始，已有的工作不必重新生成。"
      }
    >
      {preview ? (
        <div>
          <div className="plan-overview">
            <h3>{preview.topic}</h3>
            <span>
              {preview.duration}秒 / {preview.chapters}章
            </span>
          </div>
          <ol className="plan-stages">
            {preview.stages.map((s: string) => (
              <li key={s}>
                <Check size={15} />
                {s}
              </li>
            ))}
          </ol>
          <div className="notice-box">
            <ShieldCheck size={18} />
            <div>
              <b>本轮新增模型调用、TTS、远程上传均为0</b>
              <p>
                {preview.executable
                  ? "可启动已导入产物的本地工程；原审核与授权门禁仍然生效。"
                  : "当前仅可保存项目。需要真实导入输入或后续独立付费授权才能生产。"}
              </p>
            </div>
          </div>
          <p className="small">
            {preview.asset_plan}
            {preview.missing?.length > 0 && (
              <span>；缺少：{preview.missing.join("；")}</span>
            )}
          </p>
          <details>
            <summary>岗位绑定与可用性（{preview.roles.length}岗）</summary>
            <div className="mini-role-list">
              {preview.roles.map((r: Row) => (
                <div key={r.id}>
                  <span>{r.name}</span>
                  <span>{r.model || r.alias}</span>
                  {badge(r.availability.status)}
                </div>
              ))}
            </div>
          </details>
          <div className="dialog-actions">
            <Button variant="outline" onClick={() => setPreview(null)}>
              返回修改
            </Button>
            <Button
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const r = await api("projects", payload());
                  done(r.id);
                } catch (e) {
                  fail((e as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              确认并保存项目
              <ArrowRight size={16} />
            </Button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit}>
          <div className="form-grid">
            <Field label="视频主题" wide>
              <input
                required
                value={form.topic}
                placeholder="你希望观众记住什么？"
                onChange={(e) => change("topic", e.target.value)}
              />
            </Field>
            <Field label="生产模式">
              <select
                aria-label="生产模式"
                value={form.production_mode}
                onChange={(e) => change("production_mode", e.target.value)}
              >
                <option value="manual_segments">
                  分段制作 · 人工审核（默认）
                </option>
                <option value="automatic">自动制作（保留原流程）</option>
              </select>
            </Field>
            <Field label="从哪里开始">
              <select
                value={form.entry_stage}
                onChange={(e) => change("entry_stage", e.target.value)}
              >
                {[
                  ["topic", "输入主题"],
                  ["research", "已有研究资料"],
                  ["script", "已有文稿"],
                  ["storyboard", "正式分镜"],
                  ["voice", "旁白与实测时间轴"],
                  ["source", "动画源码"],
                  ["video", "已有视频"],
                ].map(([v, l]) => (
                  <option value={v} key={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="视频类型">
              <select value={type} onChange={(e) => setType(e.target.value)}>
                <option>知识解说</option>
                <option>科技纪录片</option>
                <option>数据演示</option>
                <option>自定义</option>
              </select>
            </Field>
            {form.entry_stage !== "topic" && (
              <Field
                label="实际产物导入清单（本机JSON，含哈希及审核来源）"
                wide
              >
                <input
                  value={form.import_manifest}
                  placeholder="本机现有导入清单绝对路径"
                  onChange={(e) => change("import_manifest", e.target.value)}
                />
                <input
                  type="file"
                  accept=".json"
                  aria-label="上传产物导入清单"
                  onChange={async (e) => {
                    if (e.target.files?.[0])
                      try {
                        const r = await upload(
                          "import-manifest",
                          e.target.files[0],
                        );
                        change("import_manifest", r.path);
                      } catch (x) {
                        fail((x as Error).message);
                      }
                  }}
                />
              </Field>
            )}
            <Field label="目标时长（秒）">
              <input
                type="number"
                min={1}
                max={3600}
                value={form.duration}
                onChange={(e) => change("duration", e.target.value)}
              />
            </Field>
            <Field label="画面比例">
              <select
                value={form.aspect}
                onChange={(e) => {
                  change("aspect", e.target.value);
                  const [w, h] =
                    e.target.value === "9:16"
                      ? [1080, 1920]
                      : e.target.value === "1:1"
                        ? [1080, 1080]
                        : [1920, 1080];
                  setForm((f) => ({ ...f, width: w, height: h }));
                }}
              >
                <option>16:9</option>
                <option>9:16</option>
                <option>1:1</option>
              </select>
            </Field>
            <Field label="分辨率">
              <div className="inline-fields">
                <input
                  aria-label="宽度"
                  type="number"
                  value={form.width}
                  onChange={(e) => change("width", e.target.value)}
                />
                <span>×</span>
                <input
                  aria-label="高度"
                  type="number"
                  value={form.height}
                  onChange={(e) => change("height", e.target.value)}
                />
              </div>
            </Field>
            <Field label="帧率">
              <select
                value={form.fps}
                onChange={(e) => change("fps", e.target.value)}
              >
                {[24, 25, 30, 60].map((n) => (
                  <option key={n} value={n}>
                    {n} FPS
                  </option>
                ))}
              </select>
            </Field>
            <Field label="制作风格">
              <select
                value={form.style}
                onChange={(e) => change("style", e.target.value)}
              >
                {[
                  ["modern_editorial", "现代编辑设计"],
                  ["knowledge", "精品知识解说"],
                  ["tech_documentary", "科技纪录片"],
                  ["data_viz", "数据可视化"],
                  ["custom", "自定义风格"],
                ].map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="制作团队">
              <select
                value={form.team}
                onChange={(e) => change("team", e.target.value)}
              >
                <option value="reduced">精简团队</option>
                <option value="full">完整团队</option>
              </select>
            </Field>
            <Field label="旁白音色">
              <input
                placeholder="留空沿用已有配置"
                value={form.voice_id}
                onChange={(e) => change("voice_id", e.target.value)}
              />
            </Field>
            <Field label="背景音乐方向">
              <input value={music} onChange={(e) => setMusic(e.target.value)} />
            </Field>
            <Field label="额外创作要求" wide>
              <textarea
                rows={3}
                value={form.requirements}
                onChange={(e) => change("requirements", e.target.value)}
                placeholder="每行一项；当前要求优先于长期审美记忆。"
              />
            </Field>
            <Field label="研究证据文件（本机已核对JSON）" wide>
              <input
                value={form.evidence_file || ""}
                onChange={(e) => change("evidence_file", e.target.value)}
                placeholder="提供可追溯来源，正式生产前校验"
              />
            </Field>
            <Field label="参考资料（每行一个链接或本机引用）" wide>
              <textarea
                rows={2}
                value={form.references}
                onChange={(e) => change("references", e.target.value)}
              />
            </Field>
          </div>
          <details>
            <summary>模型预算与修订上限</summary>
            <div className="form-grid budget-fields">
              {(
                [
                  "content",
                  "preproduction",
                  "technical",
                  "review",
                  "revision",
                  "tts",
                  "output_tokens",
                  "max_revisions",
                ] as const
              ).map((k) => (
                <Field
                  key={k}
                  label={
                    (
                      {
                        content: "内容岗位上限",
                        preproduction: "前期岗位上限",
                        technical: "技术回合上限",
                        review: "审核上限",
                        revision: "修订调用上限",
                        tts: "TTS上限",
                        output_tokens: "输出请求Token",
                        max_revisions: "最大修订轮数",
                      } as Row
                    )[k]
                  }
                >
                  <input
                    type="number"
                    min={0}
                    value={form[k]}
                    onChange={(e) => change(k, e.target.value)}
                  />
                </Field>
              ))}
            </div>
            <p className="small muted">
              预算仅供计划；网页本轮实际执行额度始终为0，不能凭此启动付费调用。
            </p>
          </details>
          <div className="check-row">
            <label>
              <input
                type="checkbox"
                checked={memory}
                onChange={(e) => setMemory(e.target.checked)}
              />
              使用个人审美记忆
            </label>
            <label>
              <input
                type="checkbox"
                checked={auto}
                onChange={(e) => setAuto(e.target.checked)}
              />
              请求自动审片与修订（待独立授权）
            </label>
          </div>
          <div className="dialog-actions">
            <Button type="button" variant="outline" onClick={close}>
              取消
            </Button>
            <Button disabled={busy} type="submit">
              {busy ? (
                <LoaderCircle size={16} className="spin" />
              ) : (
                <Workflow size={16} />
              )}
              预览生产计划
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

function ProjectDetail({
  id,
  go,
  act,
  fail,
}: {
  id: string;
  go: (s: string) => void;
  act: (f: () => Promise<unknown>, m?: string) => Promise<void>;
  fail: (s: string) => void;
}) {
  const [data, setData] = useState<Row | null>(null),
    [version, setVersion] = useState(0),
    [chapter, setChapter] = useState<string | null>(null),
    [tab, setTab] = useState("字幕"),
    [current, setCurrent] = useState(0),
    [comment, setComment] = useState(""),
    [creativeRange, setCreativeRange] = useState<[number, number]>([0, 1]),
    [rightTab, setRightTab] = useState("assistant"),
    [source, setSource] = useState(""),
    [sourceName, setSourceName] = useState(""),
    [patchOpen, setPatchOpen] = useState(false),
    [patch, setPatch] = useState(
      '{"reason":"用户明确的局部视觉修改","scenes":{"S01":{"params":{"position":{"x":20,"y":-20}}}}}',
    ),
    [busy, setBusy] = useState(false),
    [loadError, setLoadError] = useState("");
  const video = useRef<HTMLVideoElement>(null),
    requestKey = useRef(crypto.randomUUID());
  const selectedFile = useRef(""),
    generation = useRef(0),
    refreshing = useRef(false),
    queuedRefresh = useRef(false);
  const projectIdentity = useRef(id);
  projectIdentity.current = id;
  const refresh = async () => {
    if (refreshing.current) {
      queuedRefresh.current = true;
      return;
    }
    refreshing.current = true;
    const ticket = ++generation.current;
    try {
      const d = await api(
        "projects/" +
          id +
          (selectedFile.current ? "?video=" + selectedFile.current : ""),
      );
      if (ticket !== generation.current || projectIdentity.current !== id)
        return;
      if (!d || !Array.isArray(d.videos) || !Array.isArray(d.chapters))
        throw Error("项目返回格式无效");
      if (!selectedFile.current && d.videos.length) {
        const chosen = d.active_version
          ? d.videos.findIndex((v: Row) => v.url === d.active_version)
          : -1;
        const index = chosen >= 0 ? chosen : d.videos.length - 1;
        setVersion(index);
        selectedFile.current = d.videos[index].url.split("/").at(-1);
      }
      setData(d);
      setLoadError("");
    } catch (e) {
      if (ticket !== generation.current || projectIdentity.current !== id)
        return;
      setLoadError((e as Error).message);
      fail((e as Error).message);
    } finally {
      refreshing.current = false;
      if (queuedRefresh.current && projectIdentity.current === id) {
        queuedRefresh.current = false;
        void refresh();
      }
    }
  };
  useEffect(() => {
    setData(null);
    selectedFile.current = "";
    generation.current++;
    setLoadError("");
    setChapter(null);
    setVersion(0);
    refresh();
    const es = new EventSource("/api/projects/" + id + "/events");
    let timer: ReturnType<typeof setTimeout>;
    es.onmessage = () => {
      clearTimeout(timer);
      timer = setTimeout(refresh, 500);
    };
    const poll = setInterval(refresh, 5000);
    return () => {
      es.close();
      clearInterval(poll);
      clearTimeout(timer);
    };
  }, [id]);
  if (!data && loadError)
    return (
      <div className="empty">
        <p>{loadError}</p>
        <Button onClick={refresh}>重新读取项目</Button>
      </div>
    );
  if (!data)
    return (
      <div className="loading">
        <LoaderCircle className="spin" />
        正在读取真实产物…
      </div>
    );
  const chapterData = data.chapters.find((c: Row) => c.id === chapter),
    versions = data.videos,
    selected =
      chapterData?.video || versions[Math.min(version, versions.length - 1)],
    running = [
      "running",
      "reserved",
      "paused",
      "pause_requested",
      "cancel_requested",
    ].includes(data.job?.status);
  const execute = async (operation: string) => {
    setBusy(true);
    try {
      const r = await api("projects/" + id + "/execute", {
        preview_signature: data.preview.signature,
        idempotency_key: requestKey.current,
        operation,
        chapter:
          operation === "revise" ? chapter || data.chapters[0]?.id : null,
        patch: operation === "revise" ? JSON.parse(patch) : null,
      });
      if (r.deduplicated) fail("相同请求已登记，未重复启动。");
      else requestKey.current = crypto.randomUUID();
      await refresh();
      setPatchOpen(false);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <button className="text-link back-link" onClick={() => go("produce")}>
        <ArrowLeft size={15} />
        全部项目
      </button>
      <Head
        title={data.title}
        sub={
          data.fixture
            ? "历史真实旁白复用的工程夹具 · 不代表全新多Agent作品"
            : "保留原版本、收据及专业审核门禁"
        }
      >
        <Button
          size="sm"
          variant="outline"
          aria-label="折叠项目结构"
          onClick={() =>
            document
              .querySelector(".f3-editor")
              ?.classList.toggle("left-hidden")
          }
        >
          项目结构
        </Button>
        <Button
          size="sm"
          variant="outline"
          aria-label="折叠创作助手"
          onClick={() =>
            document
              .querySelector(".f3-editor")
              ?.classList.toggle("right-hidden")
          }
        >
          创作助手
        </Button>
        {badge(data.status)}
        {data.controls.resume && (
          <Button
            disabled={busy || running || !data.preview?.executable}
            onClick={() => execute(data.job ? "resume" : "run")}
          >
            {running ? (
              <LoaderCircle className="spin" size={16} />
            ) : (
              <Play size={16} />
            )}{" "}
            {running
              ? "本地生产中"
              : data.job
                ? "核对后恢复"
                : "确认启动本地工程"}
          </Button>
        )}
      </Head>
      <SegmentBoard project={id} fail={fail} />
      <div className="studio-columns f3-editor">
        <aside className="panel chapter-panel">
          <div className="section-heading">
            <h2>章节与镜头</h2>
            <Columns3 size={17} />
          </div>
          <button
            className={"chapter-item " + (!chapter ? "chosen" : "")}
            onClick={() => {
              setChapter(null);
              setCurrent(0);
              selectedFile.current =
                data.videos[version]?.url.split("/").at(-1) || "";
              void refresh();
            }}
          >
            <Film size={17} />
            <span>
              完整视频<small>{data.videos.length}个实际版本</small>
            </span>
          </button>
          {data.chapters.map((ch: Row) => (
            <div key={ch.id}>
              <button
                className={
                  "chapter-item " + (chapter === ch.id ? "chosen" : "")
                }
                onClick={() => {
                  setChapter(ch.id);
                  setCurrent(0);
                  selectedFile.current = ch.video?.url.split("/").at(-1) || "";
                  void refresh();
                }}
              >
                <Layers3 size={17} />
                <span>
                  {ch.id}
                  <small>
                    {ch.duration}秒 / v{ch.version} ·{" "}
                    {labels[ch.status] || ch.status}
                  </small>
                </span>
              </button>
              {(chapter === ch.id || !chapter) &&
                ch.scenes.map((s: Row) => (
                  <button
                    key={s.id}
                    className="shot-item"
                    onClick={() => {
                      const t =
                        chapter === ch.id ? s.start : ch.offset + s.start;
                      if (video.current) video.current.currentTime = t;
                      setCurrent(t);
                    }}
                  >
                    <span className="shot-time">{sec(s.start)}</span>
                    <span>{s.text || s.id}</span>
                  </button>
                ))}
            </div>
          ))}
          {!data.chapters.length && (
            <p className="empty-inline">
              尚无已登记章节；未生成内容不会显示为完成。
            </p>
          )}
          <div className="workflow-mini">
            <h3>实际任务</h3>
            {data.tasks.length ? (
              data.tasks.map((t: Row) => (
                <div key={t.task}>
                  <span className="dot" />
                  <span>{t.role}</span>
                  {badge(t.status)}
                </div>
              ))
            ) : (
              <p className="small muted">
                本项目没有正式Agent执行记录。宿主渲染单独登记。
              </p>
            )}
          </div>
        </aside>
        <PaneHandle side="left" />
        <section className="center-stage">
          <div className="player-toolbar">
            <span>
              <Video size={16} />
              {chapter || "完整视频"}
            </span>
            <select
              aria-label="视频版本"
              value={version}
              onChange={(e) => {
                setChapter(null);
                setVersion(Number(e.target.value));
                selectedFile.current = data.videos[Number(e.target.value)].url
                  .split("/")
                  .at(-1);
                void refresh();
              }}
            >
              {versions.length ? (
                versions.map((v: Row, i: number) => (
                  <option value={i} key={i}>
                    {v.label} {v.qa_passed ? "· 技术QA通过" : ""}
                  </option>
                ))
              ) : (
                <option>暂无视频</option>
              )}
            </select>
          </div>
          <div className="player-frame">
            {selected ? (
              <video
                key={selected.url}
                controls
                ref={video}
                src={selected.url}
                preload="metadata"
                onTimeUpdate={(e) => setCurrent(e.currentTarget.currentTime)}
                aria-label="项目实际视频播放器"
              />
            ) : (
              <Empty
                title="尚未生成视频"
                description="确认合法输入与本地执行计划后，产物会出现在这里。"
              />
            )}
          </div>
          <div className="player-meta">
            <span>
              {sec(current)}{" "}
              <span className="muted">
                / {sec(chapterData?.duration || data.duration || 0)}
              </span>
            </span>
            <span>
              {video.current?.videoWidth
                ? `${video.current.videoWidth}×${video.current.videoHeight} · `
                : ""}
              {selected?.bytes
                ? (selected.bytes / 1048576).toFixed(1) + "MB"
                : ""}
            </span>
            {selected && (
              <a
                href={selected.url}
                target="_blank"
                rel="noreferrer"
                className="text-link"
              >
                <Download size={14} />
                打开原片
              </a>
            )}
          </div>
          <Tracks
            project={id}
            selected={selected}
            video={video}
            current={current}
            onRange={(a, b) => setCreativeRange([a, b])}
          />
          <VersionCompare videos={versions} current={version} />
          {selected && data.kind === "studio" && (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                act(
                  () =>
                    api("projects/" + id + "/active-version", {
                      video_url: selected.url,
                    }),
                  "默认查看版本已切换，历史产物未删除",
                )
              }
            >
              将此版本设为默认查看
            </Button>
          )}
          <ProductionConsent id={id} fail={fail} refresh={refresh} />
          <div className="panel detail-tabs">
            <div className="tabbar">
              {["字幕", "动画源码", "素材引用", "审核结果"].map((t) => (
                <button
                  className={tab === t ? "active" : ""}
                  key={t}
                  onClick={() => setTab(t)}
                >
                  {t}
                </button>
              ))}
            </div>
            <div className="tabbody">
              {tab === "字幕" ? (
                data.captions.length ? (
                  data.captions.map((c: Row, i: number) => (
                    <button
                      className="caption-row"
                      key={i}
                      onClick={() => {
                        setTimeout(() => {
                          if (video.current)
                            video.current.currentTime = c.start;
                        }, 50);
                      }}
                    >
                      <span>{sec(c.start)}</span>
                      <p>{c.text}</p>
                    </button>
                  ))
                ) : (
                  <p className="empty-inline">没有正式字幕输入。</p>
                )
              ) : tab === "动画源码" ? (
                <>
                  {data.frozen_sources?.length > 0 && (
                    <div>
                      {data.frozen_sources.map((f: Row) => (
                        <button
                          className="source-row"
                          key={f.url}
                          onClick={async () => {
                            try {
                              const r = await fetch(f.url);
                              if (!r.ok) throw Error("源码版本不可用");
                              setSourceName(f.name);
                              setSource(await r.text());
                            } catch (e) {
                              fail((e as Error).message);
                            }
                          }}
                        >
                          {f.name}
                        </button>
                      ))}
                    </div>
                  )}
                  {(chapterData ? [chapterData] : data.chapters).map(
                    (c: Row) => (
                      <div key={c.id}>
                        <h3>
                          {c.id} / v{c.version}
                        </h3>
                        {c.sources.map((s: Row) => (
                          <button
                            key={s.url}
                            className="source-row"
                            onClick={async () => {
                              try {
                                setSourceName(c.id + "/" + s.name);
                                const response = await fetch(s.url);
                                if (!response.ok) throw Error("源码版本不可用");
                                setSource(await response.text());
                              } catch {
                                fail("源码读取失败");
                              }
                            }}
                          >
                            <Code2 size={15} />
                            {s.name}
                            <ChevronRight size={14} />
                          </button>
                        ))}
                      </div>
                    ),
                  )}
                </>
              ) : tab === "素材引用" ? (
                data.chapters.map((c: Row) => (
                  <div key={c.id}>
                    <h3>{c.id}</h3>
                    {c.matching.matches?.map((m: Row) => (
                      <div className="material-row" key={m.shot}>
                        <span>{m.shot}</span>
                        <div>
                          <b>{m.applied ? "实际应用" : "检索参考 / 未应用"}</b>
                          <p>{m.reason}</p>
                        </div>
                        {badge(m.selected ? "allowed" : "unknown")}
                      </div>
                    ))}
                  </div>
                ))
              ) : (
                <>
                  <div className="section-heading">
                    <h3>原技术QA</h3>
                    {data.qa
                      ? badge(data.qa.passed ? "completed" : "failed")
                      : badge("unknown")}
                  </div>
                  {data.qa?.checks && (
                    <div className="qa-grid">
                      {Object.entries(data.qa.checks).map(([k, v]) => (
                        <div key={k}>
                          {v ? <Check size={14} /> : <X size={14} />}
                          <span>{k}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  <h3>尚未关闭的义务</h3>
                  {data.obligations.map((o: string) => (
                    <p key={o} className="small muted">
                      {o}
                    </p>
                  ))}
                  <p className="small">
                    技术QA通过不等于用户喜欢、专业审片通过或发布批准。
                  </p>
                </>
              )}
            </div>
          </div>
        </section>
        <PaneHandle side="right" />
        <aside className="panel activity-panel">
          <div className="assistant-tabs">
            <button
              className={rightTab === "assistant" ? "active" : ""}
              onClick={() => setRightTab("assistant")}
            >
              创作助手
            </button>
            <button
              className={rightTab === "team" ? "active" : ""}
              onClick={() => setRightTab("team")}
            >
              团队动态
            </button>
          </div>
          {rightTab === "assistant" ? (
            <CreativeAssistant
              id={id}
              selected={selected}
              range={creativeRange}
              job={data.job}
              refresh={refresh}
              fail={fail}
            />
          ) : (
            <>
              <div className="section-heading">
                <h2>制作动态</h2>
                <Activity size={17} />
              </div>
              <div className="job-status">
                {badge(data.job?.status || data.status)}
                <p>
                  {data.reason ||
                    (running
                      ? "本地任务由独立后台进程运行，关闭页面不会重复启动。"
                      : "仅展示真实状态与事件，没有模拟Agent聊天。")}
                </p>
                <p>
                  {data.job
                    ? `本任务模型 ${data.job.model_calls ?? "未知"} / TTS ${data.job.tts_calls ?? "未知"} / 上传 ${data.job.media_uploads ?? "未知"}；费用以实际收据为准。`
                    : `任务库已记录${data.usage.attempts || 0}次尝试；费用未知，历史独立调用可能不在本库。`}
                </p>
              </div>
              <TeamFlow tasks={data.tasks} />
              <div className="event-feed">
                {data.events.length ? (
                  data.events.slice(-20).map((e: Row) => (
                    <div key={e.id} className="event">
                      <span className="event-dot" />
                      <div>
                        <p>{e.summary}</p>
                        <small>
                          {e.at
                            ? new Date(e.at).toLocaleTimeString("zh-CN")
                            : ""}
                          {e.role ? " · " + e.role : ""}
                        </small>
                      </div>
                    </div>
                  ))
                ) : (
                  <p className="empty-inline">还没有执行事件。</p>
                )}
              </div>
              <div className="feedback-form">
                <h3>这个时间点，你怎么看？</h3>
                <span className="small muted">
                  {sec(current)} · 绑定当前实际视频版本
                </span>
                <textarea
                  aria-label="视频时间点反馈"
                  rows={3}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="比如：这里文字太小，或这段动画很好看。"
                />
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!selected || !comment.trim()}
                  onClick={() =>
                    act(async () => {
                      await api("feedback", {
                        project: id,
                        video_url: selected.url,
                        text: comment,
                        start: current,
                        end: Math.min(
                          current + 1,
                          chapterData?.duration || data.duration || 10,
                        ),
                      });
                      setComment("");
                    }, "反馈已绑定视频；仅用于本次要求")
                  }
                >
                  保存反馈
                  <MessageSquare size={14} />
                </Button>
              </div>
              <p className="small muted control-note">
                暂停在当前操作完成后生效；取消仅停止本任务登记的进程。
              </p>
            </>
          )}
        </aside>
      </div>
      <Dialog
        open={!!sourceName}
        onOpenChange={(v) => !v && setSourceName("")}
        title={sourceName}
        description="实际产物源码，只读；不会在浏览器中执行。"
      >
        <pre className="source-code">{source}</pre>
      </Dialog>
      <Dialog
        open={patchOpen}
        onOpenChange={setPatchOpen}
        title="局部重新渲染"
        description="仅允许原后端支持的视觉参数或合格素材替换，旧版本完整保留。"
      >
        <Field label="受影响章节">
          <select
            value={chapter || data.chapters[0]?.id}
            onChange={(e) => setChapter(e.target.value)}
          >
            {data.chapters.map((c: Row) => (
              <option key={c.id}>{c.id}</option>
            ))}
          </select>
        </Field>
        <VisualPatchForm
          chapter={chapterData || data.chapters[0]}
          patch={patch}
          setPatch={setPatch}
        />
        <Button disabled={busy} onClick={() => execute("revise")}>
          核对输入并局部渲染
        </Button>
      </Dialog>
    </>
  );
}

function Agents({ roles, projects }: { roles: Row[]; projects: Row[] }) {
  const [family, setFamily] = useState("全部"),
    [selected, setSelected] = useState<Row | null>(null),
    [tasks, setTasks] = useState<Row[]>([]);
  useEffect(() => {
    Promise.all(projects.slice(0, 12).map((p) => api("projects/" + p.id)))
      .then((rows) => setTasks(rows.flatMap((p) => p.tasks || [])))
      .catch((e) =>
        setTasks([
          {
            task: "load-error",
            role: "读取失败",
            status: "failed",
            reason: e.message,
          },
        ]),
      );
  }, [projects]);
  return (
    <>
      <Head
        title="Agent团队"
        sub="24个专业岗位。配置可用、实际执行与验收通过是不同状态。"
      >
        <span className="badge">不进行实时渠道探测</span>
      </Head>
      <div className="filterbar">
        <div className="segmented">
          {["全部", "Claude", "Gemini", "GPT", "Codex"].map((f) => (
            <button
              className={family === f ? "active" : ""}
              onClick={() => setFamily(f)}
              key={f}
            >
              {f}
            </button>
          ))}
        </div>
        <span className="muted small">从现有模型绑定和任务数据库读取</span>
      </div>
      <div className="agent-grid">
        {roles
          .filter((r) => family === "全部" || r.family === family)
          .map((r) => {
            const jobs = tasks.filter((t) => t.role === r.id),
              current = jobs.find((t) => t.status === "running");
            return (
              <button
                className="agent-tile"
                key={r.id}
                onClick={() => setSelected({ ...r, jobs })}
              >
                <div className="agent-top">
                  <div className={"agent-avatar " + r.family.toLowerCase()}>
                    <Users size={21} />
                  </div>
                  {badge(current ? "running" : r.availability.status)}
                </div>
                <h3>{r.name}</h3>
                <p className="agent-role">{r.department}</p>
                <p className="agent-description">{r.responsibilities[0]}</p>
                <div className="agent-binding">
                  <span>{r.family}</span>
                  <strong>{r.model || r.alias}</strong>
                </div>
                <div className="agent-bottom">
                  <span>
                    {jobs.length
                      ? `${jobs.length}条实际任务记录`
                      : "尚无本页面项目任务"}
                  </span>
                  <ChevronRight size={14} />
                </div>
              </button>
            );
          })}
      </div>
      <section className="panel section-space">
        <div className="section-heading">
          <h2>团队交接</h2>
          <Workflow size={17} />
        </div>
        <div className="workflow-lanes">
          {[
            "研究与内容",
            "分镜与制作前审核",
            "真实配音与时间轴",
            "视觉与动画源码",
            "合成与独立检测",
            "完整视频审核",
          ].map((name, i) => (
            <div key={name}>
              <span>{name}</span>
              <small>
                {(() => {
                  const members = [
                    ["deep_researcher", "fact_checker", "head_writer"],
                    ["storyboard_director", "content_reviewer"],
                    ["voice_director"],
                    ["art_director", "motion_designer", "animation_engineer"],
                    ["composition_engineer", "qa_engineer"],
                    [
                      "visual_reviewer",
                      "audiovisual_reviewer",
                      "audience_reviewer",
                    ],
                  ][i];
                  const local = tasks.filter((t) => members.includes(t.role));
                  return local.length
                    ? `${local.filter((t) => t.status === "completed").length}已完成 / ${local.filter((t) => t.status === "running").length}执行中 / ${local.filter((t) => t.status !== "completed" && t.status !== "running").length}等待或阻塞`
                    : "当前项目库无对应任务";
                })()}
              </small>
              {i < 5 && <ChevronRight size={17} />}
            </div>
          ))}
        </div>
      </section>
      <Dialog
        open={!!selected}
        onOpenChange={(v) => !v && setSelected(null)}
        title={selected?.name || ""}
        description="真实岗位定义与已有任务证据；未执行不显示为完成。"
      >
        {selected && (
          <>
            <p>{selected.responsibilities.join("；")}</p>
            <dl className="key-values">
              <dt>绑定别名</dt>
              <dd>{selected.alias}</dd>
              <dt>实际模型</dt>
              <dd>{selected.model || "沿用现有执行器，需独立授权"}</dd>
              <dt>供应商</dt>
              <dd>{selected.provider || "未配置"}</dd>
              <dt>协议</dt>
              <dd>{selected.protocol || "原App Server"}</dd>
              <dt>超时</dt>
              <dd>{selected.timeout}秒</dd>
              <dt>输出预算</dt>
              <dd>{selected.output_budget} Token</dd>
            </dl>
            {selected.jobs.map((t: Row) => (
              <details key={t.task}>
                <summary>
                  {t.task} {labels[t.status] || t.status}
                </summary>
                <pre>{JSON.stringify(t, null, 2)}</pre>
              </details>
            ))}
            {!selected.jobs.length && (
              <p className="empty-inline">
                没有对应执行记录；耗时及Token不作推测。
              </p>
            )}
          </>
        )}
      </Dialog>
    </>
  );
}

function Assets({
  rows,
  act: globalAct,
  fail,
}: {
  rows: Row[];
  act: (f: () => Promise<unknown>, m?: string) => Promise<void>;
  fail: (s: string) => void;
}) {
  const [pickProject, setPickProject] = useState(""),
    [pickProjects, setPickProjects] = useState<Row[]>([]);
  useEffect(() => {
    api("projects")
      .then((p) => setPickProjects(p.filter((r: Row) => r.kind === "studio")))
      .catch((e) => fail(e.message));
  }, []);
  const [query, setQuery] = useState(""),
    [kind, setKind] = useState(""),
    [mode, setMode] = useState("keyword"),
    [rights, setRights] = useState(""),
    [results, setResults] = useState<Row[] | null>(null),
    [list, setList] = useState(false),
    [detail, setDetail] = useState<Row | null>(null),
    [importOpen, setImportOpen] = useState(false),
    [file, setFile] = useState<File | null>(null),
    [name, setName] = useState(""),
    [license, setLicense] = useState("unknown"),
    [note, setNote] = useState(""),
    [busy, setBusy] = useState(false),
    [component, setComponent] = useState("");
  const searchGeneration = useRef(0);
  const act = (fn: () => Promise<unknown>, message?: string) =>
    globalAct(async () => {
      await fn();
      if (results !== null) {
        const ticket = ++searchGeneration.current;
        const value = await api(
          "assets?" + new URLSearchParams({ kind, rights, q: query, mode }),
        );
        if (ticket === searchGeneration.current) setResults(value);
      }
    }, message);
  useEffect(() => {
    const ticket = ++searchGeneration.current;
    if (kind || rights)
      api("assets?" + new URLSearchParams({ kind, rights, q: query, mode }))
        .then((value) => {
          if (ticket === searchGeneration.current) setResults(value);
        })
        .catch((e) => {
          if (ticket === searchGeneration.current) fail(e.message);
        });
  }, [kind, rights]);
  const all = (results || rows).filter(
    (a) =>
      (!kind || a.metadata.kind === kind) &&
      (!rights || a.metadata.rights === rights),
  );
  const search = async (e: FormEvent) => {
    e.preventDefault();
    const ticket = ++searchGeneration.current;
    try {
      const value = await api(
        "assets?" +
          new URLSearchParams({
            q: query,
            mode,
            ...(kind ? { kind } : {}),
            ...(rights ? { rights } : {}),
          }),
      );
      if (ticket === searchGeneration.current) setResults(value);
    } catch (e) {
      if (ticket === searchGeneration.current) fail((e as Error).message);
    }
  };
  return (
    <>
      <Head
        title="创作素材库"
        sub="素材、源码、经验与反馈，保留来源、许可和版本。"
      >
        <Button onClick={() => setImportOpen(true)}>
          <Upload size={17} />
          导入本地素材
        </Button>
      </Head>
      <IntelligenceLibrary fail={fail} />
      <form className="filterbar asset-filters" onSubmit={search}>
        <div className="search-input">
          <Search size={17} />
          <input
            aria-label="搜索素材"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索素材、描述或风格标签"
          />
        </div>
        <select
          aria-label="素材类型"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setResults(null);
          }}
        >
          <option value="">全部类型</option>
          {Object.entries(kinds).map(([k, v]) => (
            <option value={k} key={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          aria-label="授权筛选"
          value={rights}
          onChange={(e) => setRights(e.target.value)}
        >
          <option value="">全部授权</option>
          {["allowed", "unknown", "restricted", "denied"].map((k) => (
            <option value={k} key={k}>
              {labels[k]}
            </option>
          ))}
        </select>
        <select
          aria-label="检索方式"
          value={mode}
          onChange={(e) => setMode(e.target.value)}
        >
          <option value="keyword">关键词</option>
          <option value="hybrid">语义与关键词</option>
          <option value="semantic">本地E5语义</option>
        </select>
        <Button variant="outline" size="sm" type="submit">
          检索
        </Button>
        <Button
          variant="ghost"
          size="icon"
          type="button"
          aria-label="切换素材视图"
          onClick={() => setList(!list)}
        >
          {list ? <Grid2X2 size={17} /> : <List size={17} />}
        </Button>
      </form>
      <div className="section-heading">
        <span className="muted small">
          {all.length}项已加载 /{" "}
          {(results as any)?.total ?? (rows as any).total ?? all.length}项素材 ·
          E5用于文字描述，不冒充媒体语义理解
        </span>
        <button
          className="text-link"
          onClick={() => {
            searchGeneration.current++;
            setQuery("");
            setKind("");
            setResults(null);
            setRights("");
          }}
        >
          清除筛选
        </button>
      </div>
      {all.length ? (
        <div className={list ? "asset-list" : "asset-grid"}>
          {all.map((a) => (
            <article className="asset-tile" key={a.id}>
              <button className="asset-preview" onClick={() => setDetail(a)}>
                {a.previews?.[0] ? (
                  <img src={a.previews[0]} alt={a.metadata.name} />
                ) : a.url && a.mime?.startsWith("image/") ? (
                  <img src={a.url} alt={a.metadata.name} />
                ) : a.metadata.kind === "audio" ? (
                  <AudioLines size={36} />
                ) : a.metadata.kind === "animation" ? (
                  <Code2 size={36} />
                ) : a.metadata.kind === "visual" ? (
                  <Film size={36} />
                ) : (
                  <BookOpen size={36} />
                )}
                <span>{kinds[a.metadata.kind]}</span>
              </button>
              <div className="asset-body">
                <button className="asset-title" onClick={() => setDetail(a)}>
                  {a.metadata.name}
                </button>
                <div className="asset-tags">
                  {a.metadata.tags.slice(0, 3).map((t: string) => (
                    <span key={t}>{t}</span>
                  ))}
                </div>
                <div className="asset-bottom">
                  {badge(a.metadata.rights)}
                  {badge(a.metadata.lifecycle)}
                  <button
                    aria-label={"收藏" + a.metadata.name}
                    className={a.metadata.favorite ? "favorited" : ""}
                    onClick={() =>
                      act(() =>
                        api("assets/" + a.id, {
                          action: "favorite",
                          patch: { favorite: !a.metadata.favorite },
                        }),
                      )
                    }
                  >
                    <Star
                      size={16}
                      fill={a.metadata.favorite ? "currentColor" : "none"}
                    />
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <Empty
          title="没有匹配素材"
          description="尝试调整关键词，或导入本地图片、视频、音乐与源码。"
        />
      )}
      {(results || (rows as any)).hasMore && (
        <Button
          variant="outline"
          onClick={async () => {
            try {
              const next = await api(
                "assets?" +
                  new URLSearchParams({
                    q: query,
                    kind,
                    rights,
                    mode,
                    offset: String(all.length),
                  }),
              );
              setResults(
                Object.assign([...all, ...next], {
                  total: next.total,
                  hasMore: next.hasMore,
                }),
              );
            } catch (e) {
              fail((e as Error).message);
            }
          }}
        >
          加载更多素材
        </Button>
      )}
      <section className="panel section-space">
        <div className="section-heading">
          <h2>通用动画组件</h2>
          <span className="small muted">候选 · 尚需用户认可与安全检查</span>
        </div>
        <div className="component-grid">
          {Object.entries(componentNames).map(([id, title]) => (
            <button key={id} onClick={() => setComponent(id)}>
              <Code2 size={17} />
              <span>{title}</span>
              <Play size={13} />
            </button>
          ))}
        </div>
      </section>
      <Dialog
        open={!!component}
        onOpenChange={(v) => !v && setComponent("")}
        title={componentNames[component] || "组件预览"}
        description="使用真实通用组件代码本地预览，不是Agent正式交付。"
      >
        <ComponentPreview name={component} />
      </Dialog>
      <Dialog
        open={!!detail}
        onOpenChange={(v) => !v && setDetail(null)}
        title={detail?.metadata.name || ""}
        description="每次认可、归档或回滚都保存真实版本，不覆盖历史。"
      >
        {detail && (
          <>
            {detail.url && <MediaAsset asset={detail} />}
            <p>{detail.metadata.description || "尚无语义描述"}</p>
            <dl className="key-values">
              <dt>授权</dt>
              <dd>{labels[detail.metadata.rights]}</dd>
              <dt>许可说明</dt>
              <dd>{detail.metadata.license_note || "未确认"}</dd>
              <dt>来源</dt>
              <dd>{detail.metadata.source}</dd>
              <dt>版本</dt>
              <dd>v{detail.version}</dd>
              <dt>已使用</dt>
              <dd>{JSON.stringify(detail.usage || {})}</dd>
            </dl>
            <div className="dialog-actions wrap">
              <Button
                variant="outline"
                onClick={() =>
                  act(async () => {
                    await api("assets/" + detail.id, { action: "analyze" });
                    setDetail(null);
                  }, "已完成本地分析与缩略图生成")
                }
              >
                本地分析
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  act(async () => {
                    await api("assets/" + detail.id, { action: "archive" });
                    setDetail(null);
                  })
                }
              >
                归档
              </Button>
              <Button
                variant="outline"
                disabled={detail.version < 2}
                onClick={() =>
                  act(async () => {
                    await api("assets/" + detail.id, {
                      action: "rollback",
                      version: detail.version - 1,
                    });
                    setDetail(null);
                  })
                }
              >
                回滚上一版
              </Button>
              <Button
                disabled={
                  detail.metadata.rights !== "allowed" ||
                  detail.metadata.kind === "animation"
                }
                onClick={() =>
                  act(async () => {
                    await api("assets/" + detail.id, {
                      action: "approve",
                      patch: { confirmed: true },
                    });
                    setDetail(null);
                  }, "已记录你的明确认可")
                }
              >
                明确认可
              </Button>
            </div>
            <Field label="加入当前创作项目备选（不自动应用到镜头）">
              <select
                value={pickProject}
                onChange={(e) => setPickProject(e.target.value)}
              >
                <option value="">选择已创建的项目</option>
                {pickProjects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
              <Button
                variant="outline"
                disabled={
                  !pickProject ||
                  detail.metadata.rights !== "allowed" ||
                  detail.metadata.lifecycle !== "active"
                }
                onClick={() =>
                  act(
                    () =>
                      api("projects/" + pickProject + "/assets", {
                        asset_id: detail.id,
                        version: detail.version,
                      }),
                    "已加入项目备选；尚未应用到镜头",
                  )
                }
              >
                加入项目备选
              </Button>
            </Field>
            <Field label="我的评分（不会由技术QA自动生成）">
              <select
                defaultValue=""
                onChange={(e) => {
                  if (e.target.value)
                    act(
                      () =>
                        api("assets/" + detail.id, {
                          action: "rate",
                          patch: { score: Number(e.target.value) },
                        }),
                      "已保存用户评分",
                    );
                }}
              >
                <option value="">选择评分</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option value={n} key={n}>
                    {n} / 5
                  </option>
                ))}
              </select>
            </Field>
            <details>
              <summary>技术与版本详情</summary>
              <pre>{JSON.stringify(detail, null, 2)}</pre>
            </details>
          </>
        )}
      </Dialog>
      <Dialog
        open={importOpen}
        onOpenChange={setImportOpen}
        title="导入本地素材"
        description="仅上传到本机服务。私人参考与未确认许可不会自动用于生产。"
      >
        <Field label="文件">
          <input
            aria-label="素材文件"
            type="file"
            onChange={(e) => {
              const f = e.target.files?.[0];
              setFile(f || null);
              if (f) setName(f.name);
            }}
          />
        </Field>
        <Field label="名称">
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="类型">
          <select
            value={kind || "visual"}
            onChange={(e) => setKind(e.target.value)}
          >
            {Object.entries(kinds).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </Field>
        <Field label="来源与授权">
          <select value={license} onChange={(e) => setLicense(e.target.value)}>
            <option value="unknown">尚未确认授权</option>
            <option value="restricted">私人参考 / 限定使用</option>
            <option value="allowed">许可明确（需填写依据）</option>
          </select>
          <textarea
            placeholder="来源、许可证及允许使用范围"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </Field>
        <Button
          disabled={!file || !name || busy}
          onClick={async () => {
            if (!file) return;
            setBusy(true);
            try {
              await upload("import-asset", file, {
                kind: kind || "visual",
                name,
                source: "User local import",
                rights: license,
                license_note: note,
                lifecycle: "candidate",
              });
              await act(async () => {}, "已导入本地候选素材");
              setImportOpen(false);
            } catch (e) {
              fail((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          导入为候选
        </Button>
      </Dialog>
    </>
  );
}
function MediaAsset({ asset }: { asset: Row }) {
  const [mime, setMime] = useState("");
  useEffect(() => {
    fetch(asset.url, { method: "HEAD" })
      .then((r) => setMime(r.ok ? r.headers.get("content-type") || "" : ""))
      .catch(() => setMime(""));
  }, [asset.url]);
  return mime.startsWith("video/") ? (
    <video className="asset-media" controls src={asset.url} />
  ) : mime.startsWith("audio/") ? (
    <audio controls src={asset.url} />
  ) : mime.startsWith("image/") ? (
    <img className="asset-media" src={asset.url} alt={asset.metadata.name} />
  ) : (
    <p className="small muted">
      文字或源码资产，请展开技术详情；不执行外来代码。
    </p>
  );
}
function ComponentPreview({ name }: { name: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setError("");
    let stopped = false,
      id = 0;
    const modulePath = "/api/component-module";
    import(/* @vite-ignore */ modulePath)
      .then((module) => {
        const start = performance.now();
        const tick = () => {
          if (stopped) return;
          const c = canvas.current?.getContext("2d");
          if (c) {
            c.setTransform(0.4, 0, 0, 0.4, 0, 0);
            c.fillStyle = "#0b1721";
            c.fillRect(0, 0, 1920, 1080);
            module.drawComponent(
              c,
              name,
              { text: componentNames[name] },
              ((performance.now() - start) / 1000) % 4,
              4,
              {
                palette: ["#0b1721", "#e8f2e9", "#70e0bb", "#f5be69"],
                title_size: 100,
              },
            );
          }
          id = requestAnimationFrame(tick);
        };
        tick();
      })
      .catch(() => {
        if (!stopped) setError("本地组件预览加载失败，请关闭后重试。");
      });
    return () => {
      stopped = true;
      cancelAnimationFrame(id);
    };
  }, [name]);
  return error ? (
    <p role="alert" className="notice">
      {error}
    </p>
  ) : (
    <canvas
      className="component-canvas"
      width={768}
      height={432}
      ref={canvas}
    />
  );
}

function Memory({
  rows,
  act,
}: {
  rows: Row[];
  act: (f: () => Promise<unknown>, m?: string) => Promise<void>;
}) {
  const [text, setText] = useState(""),
    [scope, setScope] = useState("*"),
    [confirmed, setConfirmed] = useState(false),
    [polarity, setPolarity] = useState("like"),
    [filter, setFilter] = useState("all"),
    [editing, setEditing] = useState<Row | null>(null),
    [editText, setEditText] = useState("");
  return (
    <>
      <Head
        title="个人审美记忆"
        sub="记住你明确喜欢的，也尊重每一次不同的创作要求。"
      >
        <span className="badge">当前要求始终优先</span>
      </Head>
      <IntelligenceLibrary
        mode="memory"
        fail={(s) => {
          void act(async () => {
            throw new Error(s);
          });
        }}
      />
      <div className="memory-layout">
        <section>
          <div className="filterbar">
            <div className="segmented">
              {[
                ["all", "全部"],
                ["active", "已生效"],
                ["candidate", "待确认"],
                ["disabled", "已停用"],
              ].map(([v, l]) => (
                <button
                  key={v}
                  className={filter === v ? "active" : ""}
                  onClick={() => setFilter(v)}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>
          <div className="memory-list">
            {rows
              .filter((m) => filter === "all" || m.status === filter)
              .map((m) => (
                <article className="memory-row panel" key={m.id}>
                  <div
                    className={
                      "preference-icon " +
                      (m.polarity === "dislike" ? "negative" : "")
                    }
                  >
                    <Heart size={19} />
                  </div>
                  <div className="memory-content">
                    <div className="section-heading">
                      <h3>{m.text}</h3>
                      {badge(m.status)}
                    </div>
                    <p>
                      {m.scope === "*"
                        ? "全局个人偏好"
                        : "项目限定：" + m.scope}{" "}
                      ·{" "}
                      {m.origin === "ai_inferred"
                        ? "AI推断候选"
                        : "用户明确意见"}{" "}
                      · v{m.version}
                    </p>
                    <div className="memory-actions">
                      <button
                        onClick={() => {
                          setEditing(m);
                          setEditText(m.text);
                        }}
                      >
                        编辑
                      </button>
                      {m.status !== "active" && (
                        <button
                          onClick={() =>
                            act(
                              () =>
                                api("preferences/" + m.id, {
                                  action: "confirm",
                                }),
                              "已记录你的明确确认并生效",
                            )
                          }
                        >
                          确认启用
                        </button>
                      )}
                      {m.status === "active" && (
                        <button
                          onClick={() =>
                            act(() =>
                              api("preferences/" + m.id, { action: "disable" }),
                            )
                          }
                        >
                          停用
                        </button>
                      )}
                      {m.version > 1 && (
                        <button
                          onClick={() =>
                            act(() =>
                              api("preferences/" + m.id, {
                                action: "rollback",
                                version: m.version - 1,
                              }),
                            )
                          }
                        >
                          回滚
                        </button>
                      )}
                      <button
                        onClick={() =>
                          act(() =>
                            api("preferences/" + m.id, { action: "delete" }),
                          )
                        }
                      >
                        删除
                      </button>
                    </div>
                    <details>
                      <summary>查看来源</summary>
                      <p>{m.source}</p>
                    </details>
                  </div>
                </article>
              ))}
            {!rows.length && (
              <Empty
                title="还没有审美记忆"
                description="添加你明确喜欢或不喜欢的设计，默认先保留为候选。"
              />
            )}
          </div>
        </section>
        <aside className="panel memory-composer">
          <div className="section-heading">
            <h2>记下一条创作偏好</h2>
            <Heart size={18} />
          </div>
          <p className="muted">
            比如“我喜欢大字表达核心信息”。临时视频要求请在作品里反馈。
          </p>
          <Field label="自然语言偏好">
            <textarea
              rows={4}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="写下你的偏好…"
            />
          </Field>
          <Field label="倾向">
            <select
              value={polarity}
              onChange={(e) => setPolarity(e.target.value)}
            >
              <option value="like">喜欢</option>
              <option value="dislike">不喜欢</option>
              <option value="requirement">明确要求</option>
            </select>
          </Field>
          <Field label="适用范围">
            <input
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              placeholder="* 为全局，否则填写项目ID"
            />
          </Field>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
            />
            我明确确认这是一条长期偏好
          </label>
          <Button
            disabled={!text.trim()}
            onClick={() =>
              act(
                async () => {
                  await api("preferences", {
                    text,
                    scope,
                    confirmed,
                    polarity,
                  });
                  setText("");
                },
                confirmed
                  ? "偏好已确认，后续检索立即生效"
                  : "已保存为待确认候选",
              )
            }
          >
            <Plus size={15} />
            {confirmed ? "确认并生效" : "保存为候选"}
          </Button>
          <div className="notice-box small">
            <ShieldCheck size={18} />
            <span>模型审核通过或使用次数，不会被当作你的喜好。</span>
          </div>
        </aside>
      </div>
      <Dialog
        open={!!editing}
        onOpenChange={(v) => !v && setEditing(null)}
        title="编辑审美记忆"
      >
        <textarea
          rows={4}
          value={editText}
          onChange={(e) => setEditText(e.target.value)}
        />
        <div className="dialog-actions">
          <Button
            onClick={() =>
              act(async () => {
                await api("preferences/" + editing?.id, {
                  action: "edit",
                  patch: { text: editText },
                });
                setEditing(null);
              })
            }
          >
            保存新版本
          </Button>
        </div>
      </Dialog>
    </>
  );
}
function Settings({
  roles,
  act,
}: {
  roles: Row[];
  act: (f: () => Promise<unknown>, m?: string) => Promise<void>;
}) {
  const [settings, setSettings] = useState<Row | null>(null),
    [disk, setDisk] = useState<Row | null>(null);
  useEffect(() => {
    api("settings")
      .then(setSettings)
      .catch((e) => setSettings({ secrets: e.message }));
  }, []);
  return (
    <>
      <Head
        title="模型及系统设置"
        sub="显示当前真实绑定；本轮不探测失效渠道、不修改生产模型。"
      />
      <ResourcePanel
        fail={(s) =>
          act(async () => {
            throw new Error(s);
          })
        }
      />
      <div className="settings-layout">
        <section className="panel">
          <div className="section-heading">
            <h2>岗位与模型路由</h2>
            <ShieldCheck size={17} />
          </div>
          <div className="route-table">
            <div className="table-head">
              <span>岗位</span>
              <span>实际模型 / 别名</span>
              <span>协议与状态</span>
            </div>
            {roles.map((r) => (
              <div key={r.id}>
                <b>{r.name}</b>
                <span>
                  {r.model || r.alias}
                  <small>{r.alias}</small>
                </span>
                <span>
                  {r.protocol || "App Server"}
                  {badge(r.availability.status)}
                </span>
              </div>
            ))}
          </div>
        </section>
        <aside>
          <section className="panel">
            <h2>磁盘与缓存</h2>
            <p className="small muted">
              归档保留历史，不删除素材。这里只清理已确认无引用的上传临时文件。
            </p>
            <Button
              variant="outline"
              onClick={() =>
                act(
                  async () => setDisk(await api("storage")),
                  "已生成清理预览，尚未删除文件",
                )
              }
            >
              查看实际占用与清理预览
            </Button>
            {disk && (
              <>
                <p>
                  创作库 {(disk.creative_bytes / 1048576).toFixed(1)}{" "}
                  MB；预览缓存 {(disk.cache_bytes / 1048576).toFixed(1)}{" "}
                  MB；可回收 {(disk.reclaimable_bytes / 1048576).toFixed(1)} MB
                </p>
                <Button
                  disabled={!disk.reclaimable_bytes}
                  variant="outline"
                  onClick={() =>
                    act(async () => {
                      await api("storage/cleanup", {
                        signature: disk.signature,
                      });
                      setDisk(await api("storage"));
                    }, "已清理预览范围内的临时文件")
                  }
                >
                  执行此预览的安全清理
                </Button>
              </>
            )}
          </section>
          <section className="panel">
            <h2>本地执行边界</h2>
            <dl className="key-values">
              <dt>监听地址</dt>
              <dd>127.0.0.1</dd>
              <dt>模型调用</dt>
              <dd>按项目逐项授权，无永久付费开关</dd>
              <dt>本地并发</dt>
              <dd>1（原模型并发不变）</dd>
              <dt>输出目录</dt>
              <dd>reports/studio</dd>
              <dt>MiniMax</dt>
              <dd>沿用原配置，真实TTS需独立许可</dd>
            </dl>
            <Button
              variant="outline"
              onClick={() =>
                act(
                  () =>
                    api("settings", {
                      max_concurrency: 1,
                      default_budget: 0,
                      output_directory: "reports/studio",
                    }),
                  "本地安全设置已保存",
                )
              }
            >
              保存本地设置
            </Button>
          </section>
          <section className="panel section-space">
            <h2>密钥与渠道</h2>
            <p>{settings?.secrets}</p>
            <p>
              凭据与模型渠道请使用原「配置AI模型.bat」向导。网页不存储密钥，也不会自动测试模型。
            </p>
            <p className="small muted">
              不在localStorage、前端源码或公开日志保存API密钥。模型绑定与全局超时本轮只读。
            </p>
          </section>
        </aside>
      </div>
    </>
  );
}

function HistoryWorks({
  projects,
  go,
}: {
  projects: Row[];
  go: (p: string) => void;
}) {
  const choices = projects.flatMap((p) =>
    p.videos.map((v: Row) => ({
      ...v,
      project: p.id,
      title: p.title + " / " + v.label,
    })),
  );
  const [left, setLeft] = useState(""),
    [right, setRight] = useState(""),
    [open, setOpen] = useState(false);
  return (
    <>
      <Head
        title="历史作品"
        sub="实际存在的视频、版本与审核记录。工程候选和正式作品分别标记。"
      >
        <Button
          variant="outline"
          disabled={choices.length < 2}
          onClick={() => {
            setLeft(choices[0]?.url || "");
            setRight(choices[1]?.url || "");
            setOpen(true);
          }}
        >
          <Columns3 size={16} />
          视频版本对比
        </Button>
      </Head>
      <ProjectList projects={projects.filter((p) => p.videos.length)} go={go} />
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="实际视频版本对比"
        description="分别播放原文件，不将技术候选描述为发布合格成片。"
      >
        <div className="form-grid">
          {[
            [left, setLeft],
            [right, setRight],
          ].map(([value, setter]: any, i) => (
            <div key={i}>
              <select
                aria-label={i ? "右侧视频" : "左侧视频"}
                value={value}
                onChange={(e) => setter(e.target.value)}
              >
                {choices.map((v) => (
                  <option key={v.url} value={v.url}>
                    {v.title}
                  </option>
                ))}
              </select>
              <video
                className="asset-media"
                key={value}
                src={value}
                controls
                preload="metadata"
              />
            </div>
          ))}
        </div>
      </Dialog>
    </>
  );
}

function VisualPatchForm({
  chapter,
  patch,
  setPatch,
}: {
  chapter: Row;
  patch: string;
  setPatch: (s: string) => void;
}) {
  let value: Row;
  try {
    value = JSON.parse(patch);
  } catch {
    value = { scenes: {} };
  }
  const sid =
      Object.keys(value.scenes || {})[0] || chapter?.scenes[0]?.id || "S01",
    params = value.scenes?.[sid]?.params || {};
  const update = (id: string, key: string, v: any) => {
    const next = { ...params, [key]: v };
    setPatch(
      JSON.stringify(
        {
          reason: "用户在Studio明确要求局部视觉修改",
          scenes: { [id]: { params: next } },
        },
        null,
        2,
      ),
    );
  };
  return (
    <>
      <Field label="需要调整的镜头">
        <select
          value={sid}
          onChange={(e) =>
            update(
              e.target.value,
              "position",
              params.position || { x: 0, y: 0 },
            )
          }
        >
          {chapter?.scenes.map((s: Row) => (
            <option key={s.id} value={s.id}>
              {s.id} · {s.text}
            </option>
          ))}
        </select>
      </Field>
      <div className="form-grid">
        <Field label="水平位置调整（像素）">
          <input
            type="number"
            min={-600}
            max={600}
            value={params.position?.x || 0}
            onChange={(e) =>
              update(sid, "position", {
                ...params.position,
                x: Number(e.target.value),
              })
            }
          />
        </Field>
        <Field label="垂直位置调整（像素）">
          <input
            type="number"
            min={-600}
            max={600}
            value={params.position?.y || 0}
            onChange={(e) =>
              update(sid, "position", {
                ...params.position,
                y: Number(e.target.value),
              })
            }
          />
        </Field>
        <Field label="动画缓动">
          <select
            value={params.easing || "cubic"}
            onChange={(e) => update(sid, "easing", e.target.value)}
          >
            <option value="cubic">自然减速</option>
            <option value="sine">平滑缓动</option>
            <option value="linear">匀速</option>
          </select>
        </Field>
        <Field label="文字大小（不修改文字内容）">
          <input
            type="number"
            min={32}
            max={180}
            value={params.size || 100}
            onChange={(e) => update(sid, "size", Number(e.target.value))}
          />
        </Field>
      </div>
      <p className="small muted">
        只修改所选章节；文稿、真实旁白与其他章节保持不变。原后端仍会检查范围和修订轮数。
      </p>
      <details>
        <summary>高级补丁JSON（可选）</summary>
        <textarea
          rows={9}
          value={patch}
          onChange={(e) => setPatch(e.target.value)}
        />
      </details>
    </>
  );
}
