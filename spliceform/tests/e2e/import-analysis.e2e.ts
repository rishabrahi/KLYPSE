import path from "node:path"
import { expect, test } from "@playwright/test"

test("a local video previews, enters analysis, and yields demo clip candidates", async ({ page }) => {
  await page.goto("/projects/new")
  const input = page.getByLabel("Video file")
  await expect(input).toBeEnabled()
  await input.setInputFiles(path.resolve("public/media/sample.mp4"))

  const video = page.locator("video").first()
  await expect(video).toBeVisible()
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).readyState)).toBeGreaterThan(0)
  await expect(video).toHaveAttribute("src", /^blob:/)

  await page.getByRole("button", { name: "Start demo analysis" }).click()
  await expect(page).toHaveURL(/\/projects\/view\/\?id=[^&]+$/)
  await page.reload()
  await expect(page.getByRole("heading", { level: 1, name: "sample" })).toBeVisible()
  const restoredSource = page.locator("video").first()
  await expect(restoredSource).toHaveAttribute("src", /^blob:/)
  const candidates = page.getByRole("link", { name: /view clip candidates/i })
  await expect(candidates).toBeVisible({ timeout: 20_000 })
  await candidates.click()

  await expect(page).toHaveURL(/\/clips\/\?project=[^&]+$/)
  await expect(page.getByLabel("Search clips")).toBeVisible()
})

test("project search and status filters can be cleared", async ({ page }) => {
  await page.goto("/projects")
  const search = page.getByRole("searchbox", { name: "Search projects" })
  const status = page.getByLabel("Project status")
  await expect(page.getByText("The Long Way Home", { exact: true })).toBeVisible()

  await search.fill("waterline")
  await expect(page.getByText("At the waterline", { exact: true })).toBeVisible()
  await expect(page.getByText("The Long Way Home", { exact: true })).toHaveCount(0)

  await status.selectOption("draft")
  await expect(page.getByRole("heading", { name: "No matching projects" })).toBeVisible()
  await page.getByRole("button", { name: "Clear filters" }).click()
  await expect(search).toHaveValue("")
  await expect(status).toHaveValue("all")
})
