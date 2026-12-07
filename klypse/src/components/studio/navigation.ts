import {
  Captions, Clapperboard, FolderOpen, HardDrive, LayoutGrid, Radio, CalendarDays,
  Settings2, UsersRound, ChartNoAxesColumnIncreasing, Video,
} from "lucide-react"

export const groups = [
  { title: "Workspace", links: [
    { href: "/dashboard", label: "Overview", icon: LayoutGrid },
    { href: "/projects", label: "Projects", icon: FolderOpen },
    { href: "/clips", label: "Clip library", icon: Clapperboard },
    { href: "/editor", label: "Editor", icon: Captions },
  ] },
  { title: "Distribution", links: [
    { href: "/live", label: "Live studio", icon: Radio },
    { href: "/publishing", label: "Publishing", icon: CalendarDays },
  ] },
  { title: "Manage", links: [
    { href: "/creators", label: "Creators", icon: UsersRound },
    { href: "/analytics", label: "Analytics", icon: ChartNoAxesColumnIncreasing },
    { href: "/storage", label: "Storage", icon: HardDrive },
    { href: "/settings", label: "Settings", icon: Settings2 },
  ] },
]

export const routes = [...groups.flatMap(({ links }) => links), { href: "/projects/new", label: "New project", icon: Video }]

export function breadcrumb(path: string) {
  return routes.find((route) => route.href === path)?.label ?? (path.startsWith("/projects/") ? "Analysis" : "Editor")
}
