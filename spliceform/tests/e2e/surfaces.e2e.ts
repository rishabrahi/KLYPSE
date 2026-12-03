import { expect, test, type Page } from "@playwright/test"

const studioRoutes = [
  "/dashboard",
  "/projects",
  "/projects/new",
  "/projects/view/?id=sample-film",
  "/clips",
  "/editor",
  "/editor/?id=sample-clip",
  "/live",
  "/creators",
  "/publishing",
  "/analytics",
  "/storage",
  "/settings",
]

function observeRuntimeErrors(page: Page) {
  const errors: string[] = []
  page.on("pageerror", (error) => errors.push(error.message))
  page.on("response", (response) => {
    const type = response.request().resourceType()
    if (["image", "font", "script", "stylesheet", "media"].includes(type) && response.status() >= 400) {
      errors.push(`HTTP ${response.status()} for ${response.url()}`)
    }
  })
  page.on("console", (message) => {
    if (message.type() === "error" && /hydrat/i.test(message.text())) errors.push(message.text())
  })
  return errors
}

for (const route of ["/", ...studioRoutes]) {
  test(`${route} renders without horizontal overflow or runtime errors`, async ({ page }) => {
    const errors = observeRuntimeErrors(page)
    const response = await page.goto(route)
    expect(response?.status()).toBe(200)
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth))
      .toBeLessThanOrEqual(1)
    expect(errors).toEqual([])
  })
}

test("the landing call to action opens the studio", async ({ page }) => {
  await page.goto("/")
  await page.locator("main").getByRole("link").and(page.locator("a[href='/dashboard/']")).first().click()
  await expect(page).toHaveURL(/\/dashboard\/?$/)
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible()
})

test("studio navigation transitions into projects and live clipping", async ({ page }) => {
  await page.goto("/dashboard")
  const menu = page.getByRole("button", { name: "Open navigation" })
  const drawer = page.getByRole("dialog", { name: "Studio navigation" })
  const mobile = await menu.isVisible()
  for (const [name, pathname] of [[/^projects$/i, "/projects"], [/live/i, "/live"]] as const) {
    if (mobile) await menu.click()
    const navigation = mobile ? drawer.getByRole("navigation") : page.getByRole("navigation", { name: "Studio navigation" })
    await navigation.getByRole("link", { name }).click()
    await expect(page).toHaveURL(new RegExp(`${pathname}/?$`))
    if (mobile) await expect(drawer).toBeHidden()
  }
})

test("the landing hero remains available without motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" })
  await page.goto("/")
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await expect(page.locator("main").getByRole("link").and(page.locator("a[href='/dashboard/']")).first()).toBeVisible()
  await expect(page.locator("canvas")).toHaveCount(0)
})

test("command search opens a project by keyboard", async ({ page }) => {
  await page.goto("/dashboard")
  await expect(page.locator("html")).toHaveAttribute("data-studio-theme", /^(dark|light|system)$/)
  await page.keyboard.press("Control+k")
  const search = page.getByRole("dialog", { name: "Search studio" })
  const input = search.getByRole("searchbox")
  await expect(input).toBeVisible()
  await input.fill("long way home")
  await input.press("ArrowDown")
  await expect(search.getByRole("link", { name: "The Long Way Home" })).toBeFocused()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(/\/projects\/view\/\?id=sample-film$/)
  await expect(search).toBeHidden()
})
