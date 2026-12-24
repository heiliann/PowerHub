import { createRoot } from "react-dom/client";
import {
  lazy,
  Suspense,
  useState,
  useEffect,
  useRef,
  type FormEvent,
} from "react";
import {
  createRouter,
  createRoute,
  createRootRoute,
  RouterProvider,
  useNavigate,
  useLocation,
} from "@tanstack/react-router";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { motion, MotionConfig } from "motion/react";
import {
  Zap,
  LayoutGrid,
  Layers,
  ChartNoAxesCombined,
  Bell,
  Sparkles,
  SlidersHorizontal,
  Settings,
  Sun,
  Moon,
  Plus,
  ArrowUpRight,
  Radio,
  Activity,
  BatteryCharging,
  LogOut,
  ChevronLeft,
  Send,
  Search,
} from "lucide-react";
import {
  api,
  qc,
  logout,
  useLive,
  type State,
  type Device,
  type Energy,
} from "./client";
const AsyncChart = lazy(() =>
  import("./chart").then((m) => ({ default: m.Chart })),
);
function Chart(props: React.ComponentProps<typeof AsyncChart>) {
  return (
    <Suspense fallback={<div className="chart animate-pulse" />}>
      <AsyncChart {...props} />
    </Suspense>
  );
}
import { Button } from "./button";
import "./style.css";
const pages = ["总览", "设备", "数据分析", "告警", "AI 助手", "模拟器", "设置"];
const paths = [
  "/",
  "/devices",
  "/analytics",
  "/alerts",
  "/assistant",
  "/simulator",
  "/settings",
];
const icons = [
  LayoutGrid,
  Layers,
  ChartNoAxesCombined,
  Bell,
  Sparkles,
  SlidersHorizontal,
  Settings,
];
const modes = {
  normal: "正常运行",
  pause: "暂停",
  stop: "停止",
  offline: "模拟离线",
  hot: "温度异常",
  power: "功率异常",
  low: "电量过低",
  bad: "上报异常",
};
const kinds = ["移动电源", "桌面充电器", "户外储能"];
const fmt = (t: number) =>
  new Date(t * 1000).toLocaleString("zh-CN", {
    hour12: false,
    timeZone: localStorage.tz || "Asia/Shanghai",
  });
const val = (x?: number | null) => (x == null ? "—" : Number(x.toFixed(2)));
function Logo() {
  return (
    <strong className="logo">
      <i>
        <Zap fill="white" />
      </i>
      PowerHub
    </strong>
  );
}
function Login() {
  const [reg, toggle] = useState(false),
    [error, set] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (reg) await api("register", "POST", data);
      sessionStorage.token = (
        await api<{ token: string }>("login", "POST", data)
      ).token;
      location.href = "/";
    } catch (e) {
      set(String(e));
    }
  }
  return (
    <main className="login">
      <section>
        <Logo />
        <h1>{reg ? "创建账户" : "欢迎回来"}</h1>
        <p>连接设备，掌握每一瓦能量。</p>
        <form onSubmit={submit}>
          {reg && <input name="full_name" placeholder="昵称" />}
          <input required name="email" type="email" placeholder="邮箱" />
          <input
            required
            name="password"
            minLength={8}
            maxLength={128}
            type="password"
            placeholder="密码（至少 8 位）"
          />
          <Button>{reg ? "注册并登录" : "登录"}</Button>
        </form>
        <p role="alert">{error}</p>
        <button onClick={() => toggle(!reg)}>
          {reg ? "已有账户？登录" : "注册新账户"}
        </button>
      </section>
    </main>
  );
}
function App() {
  const live = useLive(),
    nav = useNavigate(),
    path = useLocation().pathname;
  const page = Math.max(0, paths.indexOf(path)),
    go = (i: number) => nav({ to: paths[i] });
  const [dark, theme] = useState(localStorage.theme === "dark");
  const [selected, select] = useState(""),
    [edit, open] = useState<Device | null | false>(false),
    [filter, search] = useState(""),
    [group, choose] = useState(""),
    [online, filterOnline] = useState(""),
    [hours, range] = useState("1"),
    [metric, setMetric] = useState<"power" | "temp" | "battery" | "wh">(
      "power",
    ),
    [days, period] = useState("7"),
    [aid, deviceFilter] = useState(""),
    [since, after] = useState(""),
    [msg, toast] = useState(""),
    [notify, pref] = useState(localStorage.notify !== "off");
  const dialog = useRef<HTMLDialogElement>(null);
  const { data, error } = useQuery({
    queryKey: ["state"],
    queryFn: () => api<State>("state"),
    refetchInterval: live ? 30000 : 5000,
  });
  const devices = data?.devices || [],
    alerts = data?.alerts || [];
  const active = devices.filter((d) => d.online),
    pending = alerts.filter((a) => !a.confirmed && !a.recovered);
  const focus = devices.find((d) => d.id === selected) || devices[0],
    detail = page === 1 && !!selected && focus;
  const span = page === 2 ? days : "1";
  const energy = useQuery({
    queryKey: ["energy", span],
    queryFn: () => api<Record<string, Energy>>("energy?days=" + span),
    enabled: page === 0 || page === 2,
    staleTime: 3000,
  });
  const hist = useQuery({
    queryKey: ["history", focus?.id, hours],
    queryFn: () => api<Energy>("devices/" + focus.id + "?hours=" + hours),
    enabled: !!focus && (page === 0 || !!detail),
  });
  const total = Object.values(energy.data || {}).reduce((a, b) => a + b.wh, 0);
  const dayMap: Record<string, number> = {};
  Object.values(energy.data || {}).forEach((e) =>
    Object.entries(e.days).forEach(
      ([k, v]) => (dayMap[k] = (dayMap[k] || 0) + v),
    ),
  );
  const last = useRef<number | null>(null);
  useEffect(() => {
    if (data) {
      if (notify && last.current !== null && alerts.length > last.current)
        toast("新告警 · " + alerts[0].kind);
      last.current = alerts.length;
    }
  }, [data]);
  useEffect(() => {
    const id = setTimeout(() => toast(""), 3200);
    return () => clearTimeout(id);
  }, [msg]);
  useEffect(() => {
    if (edit !== false) dialog.current?.showModal();
  }, [edit]);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  async function act(url: string, method = "PATCH", body?: unknown) {
    try {
      await api(url, method, body);
      await qc.invalidateQueries();
      toast("操作成功");
      return true;
    } catch (e) {
      toast(String(e));
      return false;
    }
  }
  function show(id: string) {
    select(id);
    setMetric("power");
    go(1);
  }
  if (!data)
    return (
      <div className="empty">
        {error ? (
          <button onClick={() => qc.invalidateQueries()}>
            网络异常，点击重试
          </button>
        ) : (
          <div className="animate-pulse">
            正在连接 PowerHub…
            <div className="stats">
              {[1, 2, 3, 4].map((i) => (
                <section key={i} className="h-24" />
              ))}
            </div>
            <section className="chart" />
          </div>
        )}
      </div>
    );
  const list = devices.filter(
    (d) =>
      d.name.includes(filter) &&
      (!group || group === d.group) &&
      (!online || String(d.online) === online),
  );
  const cards = (items: Device[]) =>
    items.length ? (
      <div className="cards">
        {items.map((d) => (
          <button className="device" key={d.id} onClick={() => show(d.id)}>
            <div className="row">
              <span className={d.online ? "green" : ""}>
                ● {d.online ? "在线" : "离线"}
              </span>
              <ArrowUpRight size={17} />
            </div>
            <div className="flex items-center gap-4">
              <div aria-hidden className={"product p" + kinds.indexOf(d.kind)}>
                <b>
                  {d.kind === "桌面充电器"
                    ? "▮ ▮"
                    : val(d.reading?.battery) + "%"}
                </b>
              </div>
              <div>
                <h3>{d.name}</h3>
                <small>
                  {d.group} · {d.model}
                </small>
              </div>
            </div>
            <div className="row">
              <strong>{d.online ? val(d.reading?.power) : "—"} W</strong>
              <small>
                {d.reading ? fmt(d.reading.ts).split(" ").pop() : "未上报"}
              </small>
            </div>
          </button>
        ))}
      </div>
    ) : (
      <section className="empty">
        暂无匹配设备 <button onClick={() => open(null)}>添加设备</button>
      </section>
    );
  const timeline = (brief = false) => {
    const rows = alerts
      .filter(
        (a) =>
          brief ||
          ((!aid || aid === a.device) &&
            (!since || a.ts >= Date.parse(since) / 1000)),
      )
      .slice(0, brief ? 4 : undefined);
    return rows.length ? (
      rows.map((a) => (
        <div className="line" key={a.id}>
          <Bell size={18} color={a.recovered ? "#15af85" : "#ef9234"} />
          <div>
            <b>
              {!a.read && "• "}
              {a.kind}
            </b>{" "}
            · {a.level}
            <p>
              {devices.find((d) => d.id === a.device)?.name} · {fmt(a.ts)}
            </p>
          </div>
          <span>
            {a.recovered ? "已恢复" : a.confirmed ? "已确认" : "未处理"}
          </span>
          {!brief && !a.read && (
            <button onClick={() => act("alerts/" + a.id + "?ack=false")}>
              已读
            </button>
          )}
          {!brief && !a.confirmed && (
            <button onClick={() => act("alerts/" + a.id)}>确认</button>
          )}
        </div>
      ))
    ) : (
      <p className="empty">暂无告警记录</p>
    );
  };
  const trend = (
    <section>
      <div className="row">
        <h2>
          {detail ? "历史趋势" : "输出功率"}{" "}
          <small>
            {{ power: "W", battery: "%", temp: "°C", wh: "Wh" }[metric]}
          </small>
        </h2>
        <div className="flex gap-2 flex-wrap">
          {!detail && focus && (
            <select
              aria-label="趋势设备"
              value={focus.id}
              onChange={(e) => select(e.target.value)}
            >
              {devices.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          )}
          <select
            aria-label="时间范围"
            value={hours}
            onChange={(e) => range(e.target.value)}
          >
            {["1", "24", "168", "720"].map((h, i) => (
              <option key={h} value={h}>
                {["近 1 小时", "近 24 小时", "近 7 天", "近 30 天"][i]}
              </option>
            ))}
          </select>
        </div>
      </div>
      {detail && (
        <div className="tools">
          {(["power", "battery", "temp", "wh"] as const).map((k, i) =>
            k === "battery" && focus.kind === "桌面充电器" ? null : (
              <button
                key={k}
                className={metric === k ? "on" : ""}
                onClick={() => setMetric(k)}
              >
                {["功率", "电量", "温度", "累计电能"][i]}
              </button>
            ),
          )}
        </div>
      )}
      <Chart
        unit={metric}
        points={(hist.data?.points || []).map((r) => [
          hours === "1" ? fmt(r.ts).split(" ").pop()! : fmt(r.ts).slice(5, -3),
          r[detail ? metric : "power"],
        ])}
      />
    </section>
  );
  const controls = (d: Device) => (
    <div className="tools">
      <select
        aria-label="模拟状态"
        value={d.mode}
        onChange={(e) =>
          act("devices/" + d.id, "PATCH", { mode: e.target.value })
        }
      >
        {Object.entries(modes).map(([k, v]) =>
          k === "low" && d.kind === "桌面充电器" ? null : (
            <option key={k} value={k}>
              {v}
            </option>
          ),
        )}
      </select>
      <label>
        间隔{" "}
        <input
          key={d.interval}
          type="number"
          min="1"
          max="60"
          defaultValue={d.interval}
          onBlur={(e) => {
            if (+e.target.value !== d.interval)
              act("devices/" + d.id, "PATCH", { interval: +e.target.value });
          }}
        />{" "}
        秒
      </label>
      {d.kind !== "桌面充电器" && (
        <label>
          <input
            type="checkbox"
            checked={d.charging}
            onChange={() =>
              act("devices/" + d.id, "PATCH", { charging: !d.charging })
            }
          />{" "}
          充电
        </label>
      )}
    </div>
  );
  const r = focus?.reading;
  return (
    <>
      <aside>
        <Logo />
        <nav>
          {pages.map((name, i) => {
            const Icon = icons[i];
            return (
              <button
                className={i === page ? "on" : ""}
                key={name}
                onClick={() => {
                  select("");
                  setMetric("power");
                  go(i);
                }}
              >
                <Icon size={20} />
                {name}
              </button>
            );
          })}
        </nav>
        <small>● 虚拟设备环境</small>
      </aside>
      <main>
        <header className="row">
          <span className={live ? "green" : ""}>
            <Radio size={16} /> {live ? "实时连接" : "重连中"}
          </span>
          <div className="tools">
            <button aria-label="切换主题" onClick={() => theme(!dark)}>
              {dark ? <Sun /> : <Moon />}
            </button>
            <button aria-label="告警中心" onClick={() => go(3)}>
              <Bell />
            </button>
            <button className="avatar" onClick={() => go(6)}>
              {(data.user.full_name || data.user.email)[0].toUpperCase()}
            </button>
          </div>
        </header>
        <motion.div
          key={path}
          initial={{ opacity: 0, y: 5 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.18 }}
        >
          <div className="row title">
            <div>
              <h1>
                {detail ? focus.name : page === 0 ? "能源总览" : pages[page]}
              </h1>
              <p>
                {
                  [
                    "查看设备状态与今日能源使用情况",
                    "管理你的虚拟能源设备",
                    "按 UTC+8 自然日统计输出电能",
                    "演示阈值，仅用于模拟",
                    "只读查询 · " + data.ai,
                    "仅控制虚拟设备 · 异常阈值为演示配置",
                    "账户与偏好",
                  ][page]
                }
              </p>
            </div>
            {[0, 1, 5].includes(page) && !detail && (
              <Button onClick={() => open(null)}>
                <Plus />
                添加设备
              </Button>
            )}
          </div>
          {(error || energy.error || hist.error) && (
            <p role="alert">数据加载失败，请检查网络</p>
          )}
          {page === 0 && (
            <>
              <div className="stats">
                {[
                  ["设备总数", devices.length, "台", Layers],
                  ["在线设备", active.length, "台", Activity],
                  [
                    "当前总功率",
                    val(
                      active.reduce((a, d) => a + (d.reading?.power || 0), 0),
                    ),
                    "W",
                    Zap,
                  ],
                  ["今日输出电能", val(total), "Wh", BatteryCharging],
                ].map(([label, n, u, I], i) => {
                  const Icon = I as typeof Zap;
                  return (
                    <section key={i}>
                      <p>
                        <Icon size={18} />
                        {String(label)}
                      </p>
                      <strong>{String(n)}</strong> <small>{String(u)}</small>
                      {i === 1 && (
                        <small> · 离线 {devices.length - active.length}</small>
                      )}
                    </section>
                  );
                })}
              </div>
              {trend}
              <div className="row title">
                <h2>我的设备</h2>
                <button
                  onClick={() => {
                    select("");
                    go(1);
                  }}
                >
                  全部设备 →
                </button>
              </div>
              {cards(devices.slice(0, 3))}
              <section>
                <div className="row">
                  <h2>最近告警 · {pending.length} 未处理</h2>
                  <button onClick={() => go(3)}>查看全部</button>
                </div>
                {timeline(true)}
              </section>
            </>
          )}
          {page === 1 && !detail && (
            <>
              <div className="tools">
                <Search size={18} />
                <input
                  placeholder="搜索设备"
                  value={filter}
                  onChange={(e) => search(e.target.value)}
                />
                <select value={group} onChange={(e) => choose(e.target.value)}>
                  <option value="">全部分组</option>
                  {[...new Set(devices.map((d) => d.group))].map((g) => (
                    <option key={g}>{g}</option>
                  ))}
                </select>
                <select
                  value={online}
                  onChange={(e) => filterOnline(e.target.value)}
                >
                  <option value="">全部状态</option>
                  <option value="true">在线</option>
                  <option value="false">离线</option>
                </select>
              </div>
              {cards(list)}
            </>
          )}
          {detail && (
            <>
              <div className="tools">
                <button onClick={() => select("")}>
                  <ChevronLeft />
                  返回列表
                </button>
                <button onClick={() => open(focus)}>编辑设备</button>
                <button
                  className="danger"
                  onClick={async () => {
                    if (
                      confirm("删除设备及所有历史记录？") &&
                      (await act("devices/" + focus.id, "DELETE"))
                    )
                      select("");
                  }}
                >
                  删除设备
                </button>
              </div>
              <section>
                <h2>
                  {focus.kind} · {focus.model} ·{" "}
                  {focus.online ? "在线" : "离线"}
                </h2>
                <p>
                  {r
                    ? "最后上报 " +
                      fmt(r.ts) +
                      " · 在线 " +
                      (focus.online ? Math.floor(r.ts - focus.since) : 0) +
                      " 秒"
                    : "尚无上报"}
                </p>
                <div className="stats">
                  {Object.entries({
                    "输入 W": r?.input,
                    "输出 W": r?.power,
                    "温度 °C": r?.temp,
                    "电压 V": r?.voltage,
                    "电流 A": r?.current,
                    ...(focus.kind !== "桌面充电器"
                      ? {
                          "电量 %": r?.battery,
                          充电状态: r?.charging ? "充电中" : "放电中",
                        }
                      : {}),
                  }).map(([k, v]) => (
                    <div key={k}>
                      <p>{k}</p>
                      <b>{typeof v === "string" ? v : val(v)}</b>
                    </div>
                  ))}
                </div>
                {controls(focus)}
              </section>
              {trend}
            </>
          )}
          {page === 2 && (
            <>
              <div className="tools">
                {["1", "7", "30"].map((n) => (
                  <button
                    key={n}
                    className={days === n ? "on" : ""}
                    onClick={() => period(n)}
                  >
                    {n} 天
                  </button>
                ))}
              </div>
              <section>
                <h2>
                  累计 {val(total)} Wh ·{" "}
                  {
                    alerts.filter(
                      (a) =>
                        a.ts >=
                        (Math.floor((Date.now() / 1000 + 28800) / 86400) -
                          Number(days) +
                          1) *
                          86400 -
                          28800,
                    ).length
                  }{" "}
                  条告警
                </h2>
                <Chart
                  bar
                  unit="Wh"
                  points={Object.entries(dayMap)
                    .sort()
                    .map(([k, v]) => [k, val(v) as number])}
                />
              </section>
              <section>
                <h2>设备用量比较</h2>
                {devices.map((d) => {
                  const x = energy.data?.[d.id];
                  return (
                    <div className="line" key={d.id}>
                      <b>{d.name}</b>
                      <span>{val(x?.wh)} Wh</span>
                      <small>
                        峰值 {val(x?.peak)} W · 平均 {val(x?.average)} W · 有效{" "}
                        {val(x?.seconds)} 秒
                      </small>
                    </div>
                  );
                })}
              </section>
            </>
          )}
          {page === 3 && (
            <section>
              <div className="tools">
                <select
                  value={aid}
                  onChange={(e) => deviceFilter(e.target.value)}
                >
                  <option value="">全部设备</option>
                  {devices.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
                <input
                  type="datetime-local"
                  value={since}
                  onChange={(e) => after(e.target.value)}
                />
              </div>
              {timeline()}
            </section>
          )}
          {page === 4 && <Chat />}
          {page === 5 && (
            <>
              <section>
                <h2>批量创建</h2>
                <div className="tools">
                  {[3, 10, 50, 100].map((n) => (
                    <button
                      key={n}
                      onClick={() =>
                        act("devices", "POST", { name: "模拟设备", count: n })
                      }
                    >
                      + {n} 台
                    </button>
                  ))}
                </div>
                <p>选择正常运行即可启动或恢复。温度随负载逐步变化。</p>
              </section>
              {devices.map((d) => (
                <section key={d.id}>
                  <div className="row">
                    <h3>
                      {d.name} · {d.online ? "在线" : "离线"}
                    </h3>
                    <small>
                      {val(d.reading?.power)} W · {val(d.reading?.temp)} °C
                    </small>
                  </div>
                  {controls(d)}
                </section>
              ))}
            </>
          )}
          {page === 6 && (
            <>
              <section>
                <h2>{data.user.email}</h2>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    act(
                      "profile?name=" +
                        encodeURIComponent(
                          String(new FormData(e.currentTarget).get("name")),
                        ),
                    );
                  }}
                >
                  <input
                    name="name"
                    required
                    defaultValue={data.user.full_name || ""}
                    placeholder="昵称"
                  />
                  <Button>保存昵称</Button>
                </form>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (
                      await act(
                        "password",
                        "POST",
                        Object.fromEntries(new FormData(e.currentTarget)),
                      )
                    )
                      logout();
                  }}
                >
                  <input
                    name="current_password"
                    type="password"
                    required
                    placeholder="原密码"
                  />
                  <input
                    name="new_password"
                    type="password"
                    required
                    minLength={8}
                    placeholder="新密码"
                  />
                  <Button>修改密码</Button>
                </form>
              </section>
              <section>
                <p>
                  {data.ai} · {data.transport} · WebSocket{" "}
                  {live ? "在线" : "离线"}
                </p>
                <div className="tools">
                  <label>
                    <input
                      type="checkbox"
                      checked={notify}
                      onChange={() => {
                        localStorage.notify = notify ? "off" : "on";
                        pref(!notify);
                      }}
                    />{" "}
                    告警提示
                  </label>
                  <select
                    defaultValue={localStorage.tz}
                    onChange={(e) => {
                      localStorage.tz = e.target.value;
                      location.reload();
                    }}
                  >
                    <option>Asia/Shanghai</option>
                    <option>UTC</option>
                  </select>
                  <button onClick={() => theme(!dark)}>
                    {dark ? "浅色" : "深色"}
                  </button>
                  <button onClick={logout}>
                    <LogOut />
                    退出登录
                  </button>
                </div>
              </section>
            </>
          )}
        </motion.div>
      </main>
      <dialog ref={dialog} onClose={() => open(false)}>
        {edit !== false && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (
                await act(
                  edit ? "devices/" + edit.id : "devices",
                  edit ? "PATCH" : "POST",
                  Object.fromEntries(new FormData(e.currentTarget)),
                )
              )
                dialog.current?.close();
            }}
          >
            <h2>{edit ? "编辑设备" : "添加设备"}</h2>
            <input
              required
              maxLength={50}
              name="name"
              placeholder="设备名称"
              defaultValue={edit?.name}
            />
            <input
              required
              name="group"
              placeholder="分组"
              defaultValue={edit?.group || "我的家"}
            />
            {!edit && (
              <select name="kind">
                {kinds.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            )}
            <Button>保存</Button>
            <button type="button" onClick={() => dialog.current?.close()}>
              取消
            </button>
          </form>
        )}
        {msg && <p>{msg}</p>}
      </dialog>
      {msg && <div role="status">{msg}</div>}
    </>
  );
}
function Chat() {
  const [q, set] = useState(""),
    [busy, wait] = useState(false),
    [rows, update] = useState<
      { q: string; answer: string; sources: string[]; ts: number }[]
    >([]);
  async function send(text: string) {
    if (!text.trim() || busy) return;
    wait(true);
    try {
      const res = await api<(typeof rows)[number]>("ask", "POST", { text });
      update([...rows, { ...res, q: text }]);
      set("");
    } catch (e) {
      update([
        ...rows,
        { q: text, answer: String(e), sources: [], ts: Date.now() / 1000 },
      ]);
    } finally {
      wait(false);
    }
  }
  return (
    <section>
      <h2>设备运行助手</h2>
      <div className="tools">
        {[
          "我有哪些设备？",
          "哪台设备电量最低？",
          "最近24小时有哪些异常？",
          "总结今天的设备运行情况",
        ].map((x) => (
          <button key={x} onClick={() => send(x)}>
            {x}
          </button>
        ))}
      </div>
      {rows.map((r, i) => (
        <article key={i}>
          <p>{r.q}</p>
          <h3>{r.answer}</h3>
          <small>
            {r.sources.join(" / ")} · {fmt(r.ts)}
          </small>
        </article>
      ))}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(q);
        }}
      >
        <input
          maxLength={500}
          placeholder="输入设备问题"
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <Button disabled={busy}>
          <Send />
          {busy ? "查询中" : "发送"}
        </Button>
      </form>
    </section>
  );
}
const root = createRootRoute();
const router = createRouter({
  routeTree: root.addChildren(
    paths.map((path) =>
      createRoute({
        path,
        getParentRoute: () => root,
        component: sessionStorage.token ? App : Login,
      }),
    ),
  ),
});
createRoot(document.getElementById("root")!).render(
  <MotionConfig reducedMotion="user">
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </MotionConfig>,
);
