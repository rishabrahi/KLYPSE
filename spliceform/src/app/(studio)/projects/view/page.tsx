import { Suspense } from "react"
import { QueryContent } from "./query-content"

export const metadata = { title: "Project analysis" }

export default function Page() {
  return <Suspense fallback={<p role="status">Loading project…</p>}>
    <QueryContent />
  </Suspense>
}
