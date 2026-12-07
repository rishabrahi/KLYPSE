export function projectHref(id: string) {
  return `/projects/view/?id=${encodeURIComponent(id)}`
}

export function editorHref(id: string) {
  return `/editor/?id=${encodeURIComponent(id)}`
}

export function projectClipsHref(id: string) {
  return `/clips/?project=${encodeURIComponent(id)}`
}
