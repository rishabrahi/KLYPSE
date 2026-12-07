import type { Metadata } from "next"
import Image from "next/image"
import Link from "next/link"
import { ArrowDown, ArrowRight, ArrowUpRight, Captions, Clapperboard, Crop, Radio } from "lucide-react"
import { editorHref } from "@/lib/studio-routes"
import { ApertureMount } from "@/components/marketing/aperture-mount"
import { EditingPreview, SignalPreview } from "@/components/marketing/feature-previews"
import { HomeHeader, Wordmark } from "@/components/marketing/home-header"
import { IntroController, IntroTrigger } from "@/components/marketing/onboarding"
import { ReleasePreview } from "@/components/marketing/release-preview"
import { WorkflowDemo } from "@/components/marketing/workflow-demo"
import styles from "@/components/marketing/marketing.module.css"

export const metadata: Metadata = {
  title: { absolute: "KLYPSE — The art of the cut" },
  description: "Find the strongest moments in long-form footage, refine your clips, and plan the next release in one creative studio.",
}

function StudioLink({ children = "Open the studio" }: { children?: string }) {
  return <Link href="/dashboard" className={styles.primary}>{children}<ArrowUpRight size={17} aria-hidden="true" /></Link>
}

function ContactSheet() {
  return (
    <figure className={styles.sheet} aria-label="Illustration showing a widescreen source reframed as a vertical short">
      <div className={styles.sheetHeader}>
        <span><Clapperboard size={14} aria-hidden="true" /> Field notes</span>
        <span>Example project <i /></span>
      </div>
      <div className={styles.stage}>
        <div className={styles.source}><Image src="/media/hero.webp" alt="" sizes="(max-width: 800px) 90vw, 52vw" fill preload /></div>
        <span className={styles.sourceLabel}>Source · 16:9</span>
        <div className={styles.grid} aria-hidden="true" />
        <div className={styles.cross} aria-hidden="true">+</div>
        <div className={styles.crop} aria-hidden="true"><i /><i /><i /><i /></div>
        <div className={styles.short}>
          <Image src="/media/hero.webp" alt="" fill sizes="(max-width: 800px) 34vw, 235px" />
          <div className={styles.safe} />
          <span className={styles.shortLabel}><i /> Short · 9:16</span>
          <p>The quiet<br /><em>miles.</em></p>
          <span className={styles.shortTime}>00:38</span>
        </div>
        <ApertureMount className={styles.aperture} />
      </div>
      <div className={styles.sheetFooter}>
        <span>00:00:00</span><div className={styles.ruler} aria-hidden="true"><i /><b /></div><span>00:42:18</span>
      </div>
    </figure>
  )
}

export default function Home() {
  return (
    <div className={styles.page}>
      <a href="#home-main" className={styles.skipLink}>Skip to content</a>
      <HomeHeader />
      <main id="home-main" tabIndex={-1}>
        <section className={styles.hero} aria-labelledby="hero-title">
          <div className={styles.heroCopy}>
            <p className={styles.kicker}>The art of the cut</p>
            <h1 id="hero-title">Long stories.<br /><em>Sharp cuts.</em></h1>
            <p className={styles.description}>Find the moments worth keeping. Turn long recordings into short, considered edits with a studio built around your footage.</p>
            <div className={styles.actions}>
              <StudioLink /><IntroTrigger className={styles.textLink}>Take a tour</IntroTrigger>
            </div>
          </div>
          <ContactSheet />
        </section>
        <div className={styles.heroFoot}>
          <span><Crop size={15} aria-hidden="true" /> From wide frame to vertical cut</span>
          <a href="#workflow" className={styles.scrollLink}><ArrowDown size={16} aria-hidden="true" /><span>See the workflow</span></a>
          <span>Import · Discover · Edit · Plan</span>
        </div>

        <section className={styles.workflow} id="workflow" aria-labelledby="workflow-title">
          <div className={styles.section}>
            <div className={styles.workflowIntro}>
              <div><p className={styles.kicker}>The workflow</p><h2 id="workflow-title">Find the <em>good part.</em></h2></div>
              <p>Start with a recording. Explore example clip suggestions and see how a wide source becomes a cut you can shape.</p>
            </div>
            <WorkflowDemo />
          </div>
        </section>

        <section id="editing" aria-labelledby="editing-title">
          <div className={styles.section}>
            <div className={styles.featureIntro}>
              <p className={styles.kicker}>Editing and live clipping</p>
              <h2 id="editing-title">Make the frame <em>yours.</em></h2>
              <p>Keep the timeline, canvas, and details close when you edit. Give live moments their own space to develop.</p>
            </div>
            <div className={styles.featureGrid}>
              <article className={styles.feature}>
                <EditingPreview />
                <div className={styles.featureHeading}><Captions size={22} aria-hidden="true" /><h3>Tools for the finer cuts</h3></div>
                <p>Trim precisely, reframe across four ratios, and see caption typography and safe zones directly in the preview.</p>
                <Link className={styles.textLink} href={editorHref("sample-clip")}>Explore the editor <ArrowUpRight size={15} aria-hidden="true" /></Link>
              </article>
              <article className={styles.feature}>
                <SignalPreview />
                <div className={styles.featureHeading}><Radio size={22} aria-hidden="true" /><h3>Catch it while it happens</h3></div>
                <p>Explore a rolling buffer and save moments to a clip queue in the live studio simulation.</p>
                <Link className={styles.textLink} href="/live">Visit live studio <ArrowUpRight size={15} aria-hidden="true" /></Link>
              </article>
            </div>
          </div>
        </section>

        <section className={styles.publishing} id="publishing" aria-labelledby="publishing-title">
          <div className={styles.section}>
            <div>
              <p className={styles.kicker}>Publishing workflow</p><h2 id="publishing-title">A place for <em>every cut.</em></h2>
              <p>Choose a channel, draft your post, and lay out a release plan for Shorts, Reels, and TikTok in the local calendar.</p>
              <Link className={styles.textLink} href="/publishing">Explore publishing <ArrowUpRight size={15} aria-hidden="true" /></Link>
            </div>
            <ReleasePreview />
          </div>
        </section>

        <section className={styles.cta} aria-labelledby="cta-title">
          <div className={styles.ctaGuides} aria-hidden="true"><i /><i /><i /><span /></div>
          <div className={styles.section}>
            <h2 id="cta-title">Your next cut <em>starts here.</em></h2>
            <StudioLink>Launch KLYPSE</StudioLink>
          </div>
        </section>
      </main>
      <footer className={styles.footer}>
        <div className={styles.section}>
          <Link href="/" aria-label="KLYPSE home"><Wordmark /></Link>
          <nav aria-label="Footer">
            <a href="#workflow">Workflow</a><a href="#editing">Editing</a><a href="#publishing">Publishing</a>
            <IntroTrigger className={styles.footerTour}>Take a tour</IntroTrigger>
            <Link href="/dashboard">Studio <ArrowRight size={13} aria-hidden="true" /></Link>
          </nav>
        </div>
      </footer>
      <IntroController />
    </div>
  )
}
