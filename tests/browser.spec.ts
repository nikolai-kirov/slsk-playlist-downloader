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
    expect(errors).toEqual([]);
  } finally {
    await browser.close();
    execFileSync("python", ["-m", "app.server", "--stop"], options);
    expect(
      await new Promise((resolve) => server.once("exit", resolve)),
    ).toEqual(0);
  }
});
