import { expect, test } from "@playwright/test"

test("local editing persists a caption and export queue selection", async ({ page }) => {
  await page.goto("/editor")
  await page.getByRole("button", { name: "Play preview", exact: true }).click()
  await expect(page.getByRole("button", { name: "Pause preview", exact: true })).toBeVisible()
  await page.getByRole("button", { name: "Pause preview", exact: true }).click()
  await page.getByRole("button", { name: "1:1", exact: true }).click()
  await page.getByRole("tab", { name: "Captions", exact: true }).click()

  const caption = page.getByLabel("Caption text")
  await caption.fill("The rehearsal caption")
  await page.getByRole("button", { name: "Save edits" }).click()
  await page.getByRole("button", { name: "Queue export", exact: true }).click()

  await page.reload()
  await expect(page.getByRole("button", { name: "Remove from export queue" })).toBeVisible()
  await page.getByRole("tab", { name: "Captions", exact: true }).click()
  await expect(caption).toHaveValue("The rehearsal caption")
})

test("creator creation and workspace activation survive a reload", async ({ page }) => {
  await page.goto("/creators")
  await page.getByRole("button", { name: "New creator" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Creator name").fill("Second Cut Studio")
  await dialog.getByLabel("Avatar initials").fill("SC")
  await dialog.getByRole("button", { name: "Create creator", exact: true }).click()

  await expect(dialog).toBeHidden()
  const createdCard = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "Second Cut Studio" }) })
  const seedCard = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "Fieldwork Studio" }) })
  await expect(createdCard.getByText("Active workspace")).toBeVisible()
  await seedCard.getByRole("button", { name: "Switch workspace" }).click()
  await expect(seedCard.getByText("Active workspace")).toBeVisible()
  await createdCard.getByRole("button", { name: "Switch workspace" }).click()
  await page.reload()
  await expect(createdCard.getByText("Active workspace")).toBeVisible()
})

test("provider settings keep a sample key out of browser storage", async ({ page }) => {
  await page.goto("/settings")
  await page.getByRole("tab", { name: "AI providers" }).click()
  const apiKey = page.getByLabel("API key", { exact: true })
  const temporaryKey = "playwright-volatile-test-credential"
  await apiKey.fill(temporaryKey)
  await page.getByRole("button", { name: "Test connection" }).click()
  await expect(page.getByRole("status").filter({ hasText: /backend/i })).toBeVisible()
  await page.getByRole("button", { name: "Save preferences" }).click()

  const storage = await page.evaluate(() =>
    [localStorage, sessionStorage].flatMap((store) =>
      Object.keys(store).map((key) => store.getItem(key)),
    ),
  )
  expect(storage.join()).not.toContain(temporaryKey)
})
