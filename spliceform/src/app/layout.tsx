import type { Metadata } from "next"
import { Geist, Geist_Mono, Instrument_Serif } from "next/font/google"
import "./globals.css"

const sans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] })
const mono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] })
const editorial = Instrument_Serif({
  variable: "--font-editorial", subsets: ["latin"], weight: "400", style: ["normal", "italic"],
})

export const metadata: Metadata = {
  title: { default: "KLYPSE — The short-form video studio", template: "%s · KLYPSE" },
  description: "Import longer footage, find the good parts, refine your short clips, and prepare a release plan.",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable} ${editorial.variable}`}>
      <body>{children}</body>
    </html>
  )
}
