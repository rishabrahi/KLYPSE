import { describe, expect, it } from "vitest"
import { browserVideoSource } from "../../src/services/media"

describe("direct video URLs", () => {
  it("accepts HTTPS sources with a browser video extension", () => {
    expect(browserVideoSource("https://example.org/source.WEBM?revision=1")).toBe("https://example.org/source.WEBM?revision=1")
  })

  it("rejects embedded credentials and unsupported protocols", () => {
    expect(browserVideoSource("https://user:pass@example.org/source.mp4")).toBeUndefined()
    expect(browserVideoSource("file:///source.mp4")).toBeUndefined()
  })

  it("rejects ordinary pages", () => {
    expect(browserVideoSource("https://example.org/channel")).toBeUndefined()
  })
})
