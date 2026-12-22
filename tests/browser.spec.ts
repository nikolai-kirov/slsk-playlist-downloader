import { test, expect, chromium } from "@playwright/test";
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
test("launch, preview, transfer and shutdown", async () => {
  const options = {
    env: {
      ...process.env,
      MUSIC_HOME: mkdtempSync(join(tmpdir(), "soundwell-")),
    },
  };
  const server = spawn(
    "python",
    ["-m", "app.server", "--demo", "--no-browser"],
    options,
  );
  server.stderr.pipe(process.stderr);
  const url = await new Promise<string>((resolve) =>
    server.stdout.once("data", (d) => resolve(d.toString().trim())),
  );
  expect(
    execFileSync(
      "python",
      ["-m", "app.server", "--demo", "--no-browser"],
      options,
    )
      .toString()
      .trim(),
  ).toBe(url);
  const browser = await chromium.launch({ executablePath: process.env.CHROME });
  try {
    const p = await browser.newPage({ viewport: { width: 1280, height: 940 } });
    const errors: string[] = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.goto(url);
    await p.route("**/api/preview", (route) =>
      route.fulfill({
        json: [
          {
            position: 1,
            title: "Lost",
            artist: "",
            unavailable: true,
            provider: "Simulated YouTube",
          },
          { position: 2, title: "Rain", artist: "Uploader", review: true },
        ],
      }),
    );
    await p
      .getByLabel("Playlist or tracks")
      .fill("https://youtube.com/playlist?list=PLabcde");
    await expect(p.getByText("Start download")).toBeDisabled();
    await p.route(
      "**/api/preview",
      (route) =>
        route.fulfill({
          status: 500,
          contentType: "text/plain",
          body: "Internal Server Error",
        }),
      { times: 1 },
    );
    await p.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(p.getByRole("alert")).toContainText(
      "Playlist preview failed (HTTP 500)",
    );
    await p.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(p.getByLabel("Select track 1")).toBeDisabled();
    await expect(p.getByLabel("Select track 2")).not.toBeChecked();
    await p.getByText("Edit", { exact: true }).click();
    await p.getByLabel("artist", { exact: true }).fill("Echo");
    await p.getByText("Done", { exact: true }).click();
    await p.getByLabel("Select track 2").check();
    await p.route("**/api/jobs", (route) => route.fulfill({ json: null }));
    const posted = p.waitForRequest("**/api/jobs");
    await p.getByText("Start download").click();
    expect((await posted).postDataJSON().tracks).toMatchObject([
      { position: 2, artist: "Echo", title: "Rain" },
    ]);
    await expect(
      p.getByRole("heading", { name: "Queue", exact: true }),
    ).toBeVisible();
    await p.getByText("Download", { exact: true }).click();
    await p.unroute("**/api/jobs");
    await p.unroute("**/api/preview");
    await p
      .getByLabel("Playlist or tracks")
      .fill("dark - nightmare album: nightmare EP\nOrion Lane - Still Water");
    await p.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(p.getByText("nightmare EP", { exact: true })).toBeVisible();
    await p.getByRole("checkbox").last().uncheck();
    if (process.env.CHROME) await p.screenshot({ path: "/tmp/mdscreen.png" });
    await p.getByText("Start download").click();
    await expect(p.getByText(/^Downloading/)).toBeVisible({ timeout: 8000 });
    await expect(p.getByText("Completed", { exact: true })).toBeVisible({
      timeout: 10000,
    });
    await p.getByText("Search details").click();
    await expect(p.getByText("Format mismatch (2)")).toBeVisible();
    await expect(p.getByText("Best match 100%")).toBeVisible();
    await p.getByText("History", { exact: true }).click();
    await expect(p.getByText("nightmare", { exact: true })).toBeVisible();
    await expect(p.getByText("Still Water")).toHaveCount(0);
    await p.setViewportSize({ width: 768, height: 960 });
    await p.getByText("Download", { exact: true }).click();
    if (process.env.CHROME) await p.screenshot({ path: "/tmp/mdtablet.png" });
    expect(
      await p.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(768);
    const state = await p.evaluate(async () =>
      (await fetch("/api/state")).json(),
    );
    await p.route("**/api/state", async (route) => {
      state.rows = [
        {
          ...state.rows[0],
          id: "fixture",
          status: "Awaiting review",
          path: null,
          choices: [
            {
              user: "simulated",
              filename: "Alternative.mp3",
              size: 5000000,
              score: 99,
              format: "MP3",
              bitrate: 320,
              reasons: ["Format mismatch"],
            },
          ],
        },
      ];
      await route.fulfill({ json: state });
    });
    await p.getByRole("button", { name: /^Queue/ }).click();
    await expect(p.getByText("Format mismatch", { exact: true })).toBeVisible();
    await expect(p.getByRole("button", { name: "Skip track" })).toBeVisible();
    await p.route("**/api/control/choose**", (route) =>
      route.fulfill({ json: null }),
    );
    const choice = p.waitForRequest("**/api/control/choose**");
    await p.getByRole("button", { name: "Use MP3" }).click();
    expect((await choice).url()).toContain("id=fixture&index=0");
    expect(errors).toEqual([]);
  } finally {
    await browser.close();
    execFileSync("python", ["-m", "app.server", "--stop"], options);
    expect(
      await new Promise((resolve) => server.once("exit", resolve)),
    ).toEqual(0);
  }
});
