const welcome = {
  visual: "welcome",
  title: "Welcome to KLYPSE.",
  description: "Take a short tour of the studio, from your first piece of footage to a cut ready to share.",
  action: "Start introduction",
} as const

const steps = [
  {
    visual: "import",
    title: "Start with your footage.",
    description: "Upload a video or bring a supported source link. KLYPSE gives you a workspace to start shaping your next cut.",
    action: "Continue",
  },
  {
    visual: "moments",
    title: "Find the good part.",
    description: "Explore suggested moments, discover interesting segments and identify the parts worth turning into short-form content.",
    action: "Continue",
  },
  {
    visual: "edit",
    title: "Make the frame yours.",
    description: "Adjust your clip, choose an aspect ratio, refine the crop and create captions that match your style.",
    action: "Continue",
  },
  {
    visual: "release",
    title: "Give every cut a place.",
    description: "Organize your clips, prepare captions and create a publishing plan for your short-form content.",
    action: "Enter KLYPSE",
  },
] as const

const completion = {
  visual: "complete",
  title: "Ready to make your cut.",
  description: "Open the studio to explore the sample project or start with your own footage.",
  action: "Get started",
} as const

export const introFrames = [welcome, ...steps, completion] as const
export const stepCount = steps.length
export const completionIndex = introFrames.length - 1
export type IntroVisualKind = (typeof introFrames)[number]["visual"]
