import { Suspense } from "react"
import { QueryContent } from "./query-content"

export const metadata = { title: "Editor" }

export default function Page() {
  return <Suspense fallback={<p role="status">Loading editor…</p>}>
    <QueryContent />
  </Suspense>
}
