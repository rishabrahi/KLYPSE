"use client"

import { Dialog as Primitive } from "radix-ui"
import { X } from "lucide-react"
import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"
import "./dialog.css"

export const Dialog = Primitive.Root
export const DialogTrigger = Primitive.Trigger
export const DialogClose = Primitive.Close
export const DialogTitle = Primitive.Title
export const DialogDescription = Primitive.Description

export function DialogHeader(props: ComponentProps<"header">) {
  return <header {...props} />
}

export function DialogContent({
  className, children, showCloseButton = true, ...props
}: ComponentProps<typeof Primitive.Content> & { showCloseButton?: boolean }) {
  return (
    <Primitive.Portal>
      <Primitive.Overlay className="sf-overlay" />
      <Primitive.Content {...props} className={cn("sf-overlay-panel", className)}>
        {children}
        {showCloseButton && <Primitive.Close type="button" className="sf-overlay-close" aria-label="Close dialog"><X size={17} aria-hidden="true" /></Primitive.Close>}
      </Primitive.Content>
    </Primitive.Portal>
  )
}
