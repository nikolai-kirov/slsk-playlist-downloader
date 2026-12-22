import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  AudioLines,
  Download,
  ListMusic,
  Library,
  History,
  Settings,
  FolderOpen,
  Clipboard,
  Link2,
  SlidersHorizontal,
  ChevronDown,
  Eye,
  FileUp,
  Music2,
  Pause,
  Play,
  X,
  RotateCcw,
  Check,
  Radio,
  HardDrive,
  Search,
} from "lucide-react";
import {
  qualities,
  sample,
  detect,
  terminal,
  type State,
  type Track,
  type Row,
  type Config,
} from "./model";
import "./style.css";
const client = new QueryClient();
const pages = ["Download", "Queue", "Library", "History", "Settings"];
const icons = [Download, ListMusic, Library, History, Settings];
async function api(url: string, body?: unknown) {
  const r = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Music": "local" },
          body: JSON.stringify(body),
        },
  );
  if (r.status === 204) return null;
  const data = await r.json().catch(() => undefined);
  if (!r.ok || data === undefined) {
    if (typeof data?.detail === "string") throw Error(data.detail);
    const action = url === "preview" ? "Playlist preview" : "Request";
    throw Error(
      `${action} failed (HTTP ${r.status}). Check the Soundwell server terminal for details.`,
    );
  }
  return data;
}
function App() {
  const { data: s, error } = useQuery<State>({
    queryKey: ["state"],
    queryFn: () => api("state"),
    refetchInterval: 1000,
  });
  if (!s)
    return (
      <main>
        {error
          ? "Local service unavailable. Restart Soundwell."
          : "Opening Soundwell…"}
      </main>
    );
  return <Workspace s={s} />;
}
function Workspace({ s }: { s: State }) {
  const [page, go] = useState(0),
    [value, setValue] = useState(s.demo ? sample : ""),
    [csv, setCsv] = useState(""),
    [format, setFormat] = useState("FLAC"),
    [quality, setQuality] = useState("Best available"),
    [threshold, setThreshold] = useState(90),
    [maximum, setMax] = useState(200),
    [tracks, setTracks] = useState<Track[]>([]),
    [edit, setEdit] = useState(-1),
    [skip, exclude] = useState<number[]>([]),
    [busy, setBusy] = useState(false),
    [error, fail] = useState(""),
    [config, set] = useState(s.config),
    [password, pass] = useState(""),
    [youtube, key] = useState(""),
    [filter, search] = useState(""),
    [saved, save] = useState(false);
  const active = s.rows.filter((x) => !terminal.includes(x.status));
  const batches = [...new Set(s.rows.map((x) => x.batch))];
  const library = [
    ...new Map(s.rows.filter((x) => x.path).map((x) => [x.path, x])).values(),
  ];
  const rows = (
    page === 2
      ? library
      : page === 3
        ? s.rows.filter((x) => terminal.includes(x.status))
        : s.rows
  ).filter((x) =>
    (x.track.artist + " " + x.track.title)
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  function navigate(n: number) {
    go(n);
    fail("");
    search("");
    save(false);
  }
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    fail("");
    try {
      await fn();
      await client.invalidateQueries({ queryKey: ["state"] });
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function change(v: string, name = "") {
    setValue(v);
    setCsv(name);
    setTracks([]);
    setEdit(-1);
    exclude([]);
    fail("");
  }
  function control(action: string, row?: Row, index = -1) {
    run(() =>
      api(
        "control/" + action + "?id=" + (row?.id || "") + "&index=" + index,
        {},
      ),
    );
  }
  const linked = !csv && /^https?:\/\//i.test(value.trim());
  const excluded = new Set(skip);
  const selected = tracks.filter((_, i) => !excluded.has(i));
  function invalid(t: Track) {
    return (
      !t.title.trim() ||
      !t.artist.trim() ||
      t.artist.length > 150 ||
      t.title.length > 200 ||
      (t.album?.length || 0) > 200
    );
  }
  function start(download: boolean) {
    run(async () => {
      if (!download || !tracks.length) {
        const items: Track[] = await client.fetchQuery({
          queryKey: ["preview", value, !!csv],
          queryFn: () => api("preview", { value, csv: !!csv }),
          staleTime: tracks.length ? 0 : 120000,
          retry: false,
        });
        setTracks(items);
        setEdit(-1);
        exclude(
          items.flatMap((t, i) =>
            t.unavailable || t.review || invalid(t) ? [i] : [],
          ),
        );
        if (!download || linked) return;
        await submit(items);
      } else {
        await submit(selected);
      }
    });
  }
  async function submit(items: Track[]) {
    await api("jobs", {
      tracks: items.map((t) => ({
        ...t,
        artist: t.artist.trim(),
        title: t.title.trim(),
      })),
      format,
      quality,
      maximum,
      threshold,
    });
    navigate(1);
  }
  const field = (k: keyof Config, label: string) => (
    <label>
      {label}
      <input
        type={typeof config[k] === "number" ? "number" : "text"}
        value={config[k]}
        onChange={(e) =>
          set({
            ...config,
            [k]:
              typeof config[k] === "number"
                ? Number(e.target.value)
                : e.target.value,
          })
        }
      />
    </label>
  );
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <AudioLines />
          Soundwell
        </div>
        <nav>
          {pages.map((p, i) => {
            const Icon = icons[i];
            return (
              <button
                key={p}
                className={page === i ? "current" : ""}
                onClick={() => navigate(i)}
              >
                <Icon />
                {p}
                {i === 1 && active.length > 0 && (
                  <b className="ml-auto">{active.length}</b>
                )}
              </button>
            );
          })}
        </nav>
        <div className="bottom">
          <button onClick={() => navigate(4)}>
            <Radio />
            <span>
              {s.demo ? "Demo mode" : "Soulseek"}
              <small>
                <i className={s.online ? "on" : ""} />
                {s.demo ? "Simulated" : s.online ? "Connected" : "Disconnected"}
              </small>
            </span>
          </button>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <h1>{pages[page]}</h1>
            <p>
              {
                [
                  "Import a playlist or find individual tracks.",
                  active.length + " active · " + s.rows.length + " total",
                  "Files saved by Soundwell",
                  "Past transfers on this device",
                  "Local storage and connections",
                ][page]
              }
            </p>
          </div>
          <span className="pill">
            <HardDrive />
            {s.demo ? "Demo mode · synthetic audio" : "Local session"}
          </span>
        </header>
        {error && <p role="alert">{error}</p>}
        {page === 0 ? (
          <>
            <section className="panel">
              <div className="flex items-center justify-between mb-2">
                <strong>Playlist or tracks</strong>
                <label className="upload">
                  <FileUp />
                  Import CSV
                  <input
                    type="file"
                    disabled={busy}
                    accept=".csv"
                    className="sr-only"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) run(async () => change(await f.text(), f.name));
                      e.target.value = "";
                    }}
                  />
                </label>
              </div>
              <div className="entry">
                <Link2 />
                <textarea
                  aria-label="Playlist or tracks"
                  rows={
                    value.includes("\n") && !csv
                      ? Math.min(value.split("\n").length, 6)
                      : 1
                  }
                  value={csv || value}
                  readOnly={busy || !!csv}
                  placeholder="Paste a YouTube playlist URL or Artist - Title"
                  onChange={(e) => change(e.target.value)}
                />
                {value ? (
                  <button
                    disabled={busy}
                    aria-label="Clear"
                    onClick={() => change("")}
                  >
                    <X />
                  </button>
                ) : (
                  <button
                    onClick={() =>
                      run(async () =>
                        change(await navigator.clipboard.readText()),
                      )
                    }
                  >
                    <Clipboard />
                    Paste
                  </button>
                )}
              </div>
              <small>
                {csv
                  ? "CSV"
                  : detect(value) ||
                    "Public YouTube & YouTube Music playlists · No API key needed"}
                {!csv && (!value || detect(value) === "Track list") && (
                  <span className="block">
                    Optional album filter · Artist - Title album: Album Name
                  </span>
                )}
              </small>
              <div className="pair">
                <label>
                  Audio format
                  <select
                    value={format}
                    onChange={(e) => {
                      setFormat(e.target.value);
                      setQuality(qualities[e.target.value][0]);
                    }}
                  >
                    {Object.keys(qualities).map((q) => (
                      <option key={q}>{q}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Quality
                  <select
                    value={quality}
                    onChange={(e) => setQuality(e.target.value)}
                  >
                    {qualities[format].map((q) => (
                      <option key={q}>{q}</option>
                    ))}
                  </select>
                </label>
              </div>
              <strong>Download folder</strong>
              <button className="folder" onClick={() => navigate(4)}>
                <FolderOpen />
                <span className="truncate">{s.config.root}</span>
                <b className="ml-auto">Change</b>
              </button>
              <details>
                <summary>
                  <SlidersHorizontal />
                  Advanced options
                  <ChevronDown className="ml-auto" />
                </summary>
                <div className="pair">
                  <label>
                    Auto-match score (%)
                    <input
                      type="number"
                      min="75"
                      max="100"
                      value={threshold}
                      onChange={(e) => setThreshold(+e.target.value)}
                    />
                  </label>
                  <label>
                    Max file size (MiB)
                    <input
                      type="number"
                      min="1"
                      max="1000"
                      value={maximum}
                      onChange={(e) => setMax(+e.target.value)}
                    />
                  </label>
                </div>
                <small>
                  Other formats require your approval in Queue. No transcoding.
                </small>
              </details>
              <footer>
                {!s.online && (
                  <button onClick={() => navigate(4)}>Set up Soulseek</button>
                )}
                <button
                  disabled={busy || !value}
                  onClick={() => start(false)}
                  className="outline ml-auto"
                >
                  <Eye />
                  {busy
                    ? "Working…"
                    : tracks.length
                      ? "Reload preview"
                      : "Preview"}
                </button>
                <button
                  className="primary"
                  disabled={
                    busy ||
                    !value ||
                    !s.online ||
                    (linked && !tracks.length) ||
                    selected.some(invalid) ||
                    (!!tracks.length && skip.length === tracks.length)
                  }
                  onClick={() => start(true)}
                >
                  <Download />
                  Start download
                </button>
              </footer>
            </section>
            <div className="flex items-center justify-between">
              <h2>Track preview</h2>
              <small>{tracks[0]?.provider}</small>
              <small>
                {tracks.length
                  ? tracks.length -
                    skip.length +
                    " of " +
                    tracks.length +
                    " selected"
                  : "0 tracks"}
              </small>
            </div>
            {!tracks.length ? (
              <div className="empty">
                <div className="wave">
                  {Array.from({ length: 51 }, (_, i) => (
                    <span
                      key={i}
                      style={{
                        height:
                          5 +
                          Math.abs(Math.sin(i * 2.7) * Math.cos(i * 0.21)) *
                            46 *
                            (1 - Math.abs(i - 25) / 26),
                      }}
                    />
                  ))}
                </div>
                <strong>Preview your tracks here</strong>
                <p>Enter a playlist or track above, then select Preview.</p>
              </div>
            ) : (
              <section>
                {tracks[0]?.warning && (
                  <div role="alert">{tracks[0].warning}</div>
                )}
                {linked && (
                  <p className="p-4">
                    {tracks.filter((t) => t.review).length} to review ·{" "}
                    {tracks.filter((t) => t.unavailable).length} unavailable.
                    Check uncertain tracks to include them.
                  </p>
                )}
                {tracks.map((t, i) => (
                  <div key={i} className="row">
                    <input
                      type="checkbox"
                      aria-label={"Select track " + (t.position || i + 1)}
                      disabled={busy || t.unavailable || invalid(t)}
                      checked={!excluded.has(i)}
                      onChange={() =>
                        exclude(
                          skip.includes(i)
                            ? skip.filter((j) => i !== j)
                            : [...skip, i],
                        )
                      }
                    />
                    {t.position || i + 1}
                    <Music2 />
                    {edit === i ? (
                      <div className="grow min-w-0">
                        {(["artist", "title", "album"] as const).map(
                          (field) => (
                            <input
                              key={field}
                              aria-label={field}
                              placeholder={field}
                              maxLength={field === "artist" ? 150 : 200}
                              value={t[field] || ""}
                              onChange={(e) =>
                                setTracks(
                                  tracks.map((x, j) =>
                                    j === i
                                      ? { ...x, [field]: e.target.value }
                                      : x,
                                  ),
                                )
                              }
                            />
                          ),
                        )}
                        {invalid(t) && (
                          <small>
                            Enter an artist and title within the length limits.
                          </small>
                        )}
                      </div>
                    ) : (
                      <>
                        <span className="grow">
                          {t.title}
                          <small>{t.artist}</small>
                        </span>
                        {t.album && <span className="truncate">{t.album}</span>}
                        <small>
                          {t.unavailable
                            ? "Unavailable"
                            : t.review
                              ? "Review"
                              : format + " · " + quality}
                          {!!t.duration &&
                            " · " +
                              Math.floor(t.duration / 60) +
                              ":" +
                              String(t.duration % 60).padStart(2, "0")}
                        </small>
                      </>
                    )}
                    {linked && !t.unavailable && (
                      <button
                        disabled={busy}
                        onClick={() => setEdit(edit === i ? -1 : i)}
                      >
                        {edit === i ? "Done" : "Edit"}
                      </button>
                    )}
                  </div>
                ))}
              </section>
            )}
          </>
        ) : page === 4 ? (
          <section className="panel">
            <h3>Music folder</h3>
            {field("root", "Absolute download path")}
            {navigator.userAgent.includes("Windows") && (
              <button
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    const root = await api("folder", {});
                    if (root) set({ ...config, root });
                  })
                }
              >
                <FolderOpen />
                Browse folders
              </button>
            )}
            {!s.demo && (
              <>
                <small className="mt-4">
                  Managed by slskd · AGPL-3.0-only with Section 7 terms · See
                  .runtime/LICENSE
                </small>
                <h3>Soulseek · {s.online ? "Connected" : "Disconnected"}</h3>
                <div className="pair">
                  {field("user", "Username")}
                  <label>
                    Password
                    <input
                      type="password"
                      autoComplete="new-password"
                      value={password}
                      placeholder="Leave blank to keep saved"
                      onChange={(e) => pass(e.target.value)}
                    />
                  </label>
                </div>
                {field(
                  "share",
                  "Shared music folder · optional, shares contents recursively",
                )}
                <div className="pair">
                  {field("port", "Peer port")}
                  {field("upload", "Upload (KiB/s)")}
                  {field("download", "Download (KiB/s)")}
                </div>
                <h3>Playlist providers</h3>
                <label>
                  YouTube Data API key · optional fallback
                  <input
                    type="password"
                    value={youtube}
                    onChange={(e) => key(e.target.value)}
                  />
                </label>
              </>
            )}
            <footer>
              <button
                className="primary"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await api("settings", {
                      settings: config,
                      password,
                      youtube,
                    });
                    pass("");
                    key("");
                    save(true);
                  })
                }
              >
                <Check />
                Save settings
              </button>
              {saved && (
                <span>{s.online ? "Saved" : "Saved · waiting for login"}</span>
              )}
            </footer>
            {s.problem && <p>{s.problem}</p>}
          </section>
        ) : (
          <>
            <div className="tools">
              <Search />
              <input
                placeholder="Filter by track or artist"
                value={filter}
                onChange={(e) => search(e.target.value)}
              />
              {page === 1 && (
                <button
                  className="outline"
                  onClick={() => control(s.paused ? "resume" : "pause")}
                >
                  {s.paused ? <Play /> : <Pause />}
                  {s.paused ? "Resume" : "Pause queue"}
                </button>
              )}
              {page === 2 && navigator.userAgent.includes("Windows") && (
                <button onClick={() => control("open")}>
                  <FolderOpen />
                  Open folder
                </button>
              )}
            </div>
            {page === 3 &&
              batches.map((batch) => (
                <div key={batch} className="row">
                  <span className="grow">
                    {s.rows
                      .find((x) => x.batch === batch)
                      ?.date.replace("T", " ")}
                  </span>
                  <a download href={"/api/export/" + batch + "/json"}>
                    Report
                  </a>
                  <a download href={"/api/export/" + batch + "/m3u8"}>
                    M3U8
                  </a>
                </div>
              ))}
            {page === 1 && s.rows.length > 0 && (
              <progress
                value={s.rows.filter((x) => terminal.includes(x.status)).length}
                max={s.rows.length}
              />
            )}
            <section>
              {!rows.length && (
                <div className="empty">
                  <ListMusic />
                  No tracks to show
                </div>
              )}
              {rows.map((x) => (
                <div key={x.id}>
                  <div className="row">
                    <Music2 />
                    <div className="grow min-w-0">
                      <b>{x.track.title}</b>
                      <small>
                        {x.track.artist}
                        {x.track.album && " · " + x.track.album} ·{" "}
                        {x.savedFormat || x.settings.format}{" "}
                        {x.score ? "· " + x.score + "% match" : ""}
                      </small>
                      <small>
                        {x.error || x.verified}{" "}
                        {page === 2
                          ? x.path
                          : page === 3
                            ? x.finished || x.date
                            : ""}
                      </small>
                      {!terminal.includes(x.status) && (
                        <progress value={x.progress} max={100} />
                      )}
                    </div>
                    <div>
                      {x.status}
                      <small>
                        {x.speed > 0
                          ? Math.round(x.speed / 1024) +
                            " KiB/s · " +
                            x.progress +
                            "%" +
                            (x.size
                              ? " · " +
                                Math.ceil(
                                  (x.size * (1 - x.progress / 100)) / x.speed,
                                ) +
                                "s left"
                              : "")
                          : ""}
                      </small>
                    </div>
                    {!terminal.includes(x.status) ? (
                      <button
                        aria-label="Cancel"
                        onClick={() => control("cancel", x)}
                      >
                        <X />
                      </button>
                    ) : (
                      !x.path && (
                        <button
                          aria-label="Retry"
                          onClick={() => control("retry", x)}
                        >
                          <RotateCcw />
                        </button>
                      )
                    )}
                  </div>
                  {x.searchProgress && (
                    <small className="px-5 pb-3">
                      {x.searchProgress.query} · {x.searchProgress.seconds}s ·{" "}
                      {x.searchProgress.responses} responses ·{" "}
                      {x.searchProgress.files} files
                    </small>
                  )}
                  {page !== 2 && !!x.searches?.length && (
                    <details className="search-report">
                      <summary>
                        Search details <ChevronDown />
                      </summary>
                      {x.searches.map((report, i) => (
                        <div key={i}>
                          <strong>{report.query}</strong>
                          <small>
                            {report.outcome} · {report.seconds}s ·{" "}
                            {report.peers} peers · {report.files} public files ·{" "}
                            {report.locked} locked
                            {Object.entries(report.formats || {}).map(
                              ([fmt, count]) => (
                                <span key={fmt}>
                                  {" "}
                                  · {count} {fmt}
                                </span>
                              ),
                            )}
                          </small>
                          <div className="flex flex-wrap gap-3">
                            {Object.entries(report.counts).map(
                              ([label, count]) => (
                                <span key={label}>
                                  {label} ({count})
                                </span>
                              ),
                            )}
                            {report.best !== null && (
                              <b>Best match {report.best}%</b>
                            )}
                          </div>
                        </div>
                      ))}
                    </details>
                  )}
                  {x.status === "Awaiting review" && (
                    <div className="px-5 pb-4">
                      <div className="flex items-center justify-between gap-3">
                        <strong>
                          {x.choices.length
                            ? "Choose a file or skip this track"
                            : "No selectable files"}
                        </strong>
                        <button
                          disabled={busy}
                          onClick={() => control("skip", x)}
                        >
                          Skip track
                        </button>
                      </div>
                      {!!x.choices.length && (
                        <small>
                          Requested {x.settings.format} · {x.settings.quality}
                          {x.track.duration
                            ? " · " + x.track.duration + "s"
                            : ""}
                          . Choosing a file accepts its listed differences for
                          this track only. Showing up to 30 sources.
                        </small>
                      )}
                      {x.choices.map((c, i) => (
                        <div className="row" key={i}>
                          <div className="grow min-w-0">
                            <b>{c.filename}</b>
                            <small>
                              {c.user} · {c.score}% match ·{" "}
                              {(c.size / 1048576).toFixed(1)} MiB
                              {c.seconds ? " · " + c.seconds + "s" : ""}
                              {c.bitrate ? " · " + c.bitrate + " kbps" : ""}
                              {c.depth ? " · " + c.depth + " bit" : ""}
                              {c.rate ? " · " + c.rate + " Hz" : ""}
                            </small>
                            <small className="text-amber-300">
                              {c.reasons?.join(" · ")}
                            </small>
                          </div>
                          <button
                            className="outline"
                            disabled={busy}
                            onClick={() => control("choose", x, i)}
                          >
                            Use {c.format || "file"}
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <App />
  </QueryClientProvider>,
);
