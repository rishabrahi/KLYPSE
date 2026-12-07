"use client"

import { useSyncExternalStore } from "react"

const subscribe = () => () => {}
const browserSnapshot = () => true
const serverSnapshot = () => false

export function useBrowserReady() {
  return useSyncExternalStore(subscribe, browserSnapshot, serverSnapshot)
}
