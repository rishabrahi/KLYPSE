import { Suspense } from "react"
import { QueryContent } from "./query-content"

export const metadata = { title: "New project" }

export default function Page() {
  return <Suspense fallback={<p role="status">Loading video importer…</p>}>
    <QueryContent />
  </Suspense>
}
