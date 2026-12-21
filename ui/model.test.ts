import { test, expect } from "vitest";
import { detect, qualities } from "./model";
test("provider and format controls", () => {
  expect(detect("https://music.youtube.com/playlist?list=abcdef")).toBe(
    "YouTube",
  );
  expect(detect("Artist - Title")).toBe("Track list");
  expect(qualities.FLAC).not.toContain("320 kbps");
});
