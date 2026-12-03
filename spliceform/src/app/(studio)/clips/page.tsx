import { Suspense } from "react"
import { QueryContent } from "./query-content"

export const metadata = { title: "Clip library" }

export default function Page() {
  return <Suspense fallback={<p role="status">Loading clips…</p>}>
    <QueryContent />
  </Suspense>
}
