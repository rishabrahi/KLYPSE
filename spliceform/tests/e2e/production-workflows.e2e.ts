import { expect, test } from "@playwright/test"

test("live rehearsal captures a moment and can be stopped", async ({ page }) => {
  await page.goto("/live")
  await page.getByLabel("Stream URL").fill("not-a-url")
  await page.getByRole("button", { name: "Start demo", exact: true }).click()
  await expect(page.getByRole("main").getByRole("alert")).toContainText(/public stream URL/i)
  await page.getByRole("button", { name: "Use demo footage" }).click()
  const captureButton = page.getByRole("button", { name: "Capture recent moment" })
  await expect(captureButton).toBeEnabled()
  await captureButton.click()
  await expect(page.getByRole("status").filter({ hasText: /added|queue/i })).toBeVisible()

  await page.getByRole("button", { name: "Stop demo" }).click()
  await expect(page.getByRole("button", { name: "Use demo footage" })).toBeVisible()
})

test("scheduling adds a local post and permits removal", async ({ page }) => {
  await page.goto("/publishing")
  await page.getByRole("button", { name: "Schedule post" }).first().click()

  const form = page.getByRole("dialog")
  const clip = form.getByLabel("Clip", { exact: true })
  const title = "Playwright local scheduling rehearsal"

  await clip.selectOption({ index: 1 })
  await form.getByLabel("Post title").fill(title)
  await form.getByLabel("Description").fill("Verify draft persistence in the browser.")
  await form.getByLabel("Platform").selectOption({ label: "YouTube" })
  const futureDate = await page.evaluate(() => {
    const date = new Date()
    date.setDate(date.getDate() + 2)
    return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
      .map((part) => String(part).padStart(2, "0"))
      .join("-")
  })
  await form.getByLabel("Date", { exact: true }).fill(futureDate)
  await form.getByLabel("Time", { exact: true }).fill("14:30")
  await form.getByRole("button", { name: "Add to demo queue" }).click()
  await expect(form).toBeHidden()

  await page.reload()
  const row = page.getByRole("button", { name: new RegExp(title) })
  await expect(row).toBeVisible()
  await row.click()
  await page.getByRole("button", { name: "Remove scheduled post" }).click()
  await expect(row).toHaveCount(0)
})
