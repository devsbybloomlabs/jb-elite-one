"use client";
import * as React from "react"
import * as SheetPrimitive from "@radix-ui/react-dialog"
import { cva } from "class-variance-authority";
import { X } from "lucide-react"

import { cn } from "@/lib/utils"
import { mergeRefs, useSwipeDismiss } from "@/lib/useSwipeDismiss"
import { ScrollLock } from "@/lib/scrollLock"

// The sheet content reads the open state from the root so a swipe can close it (see lib/useSwipeDismiss).
const SheetCtx = React.createContext(null)
const Sheet = ({ open, onOpenChange, ...props }) => (
  <SheetCtx.Provider value={onOpenChange}>
    <SheetPrimitive.Root open={open} onOpenChange={onOpenChange} {...props} />
  </SheetCtx.Provider>
)

const SheetTrigger = SheetPrimitive.Trigger

const SheetClose = SheetPrimitive.Close

const SheetPortal = SheetPrimitive.Portal

const SheetOverlay = React.forwardRef(({ className, ...props }, ref) => (
  <SheetPrimitive.Overlay
    className={cn(
      "fixed inset-0 z-50 bg-black/80 data-[swiped=true]:!animate-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0",
      className
    )}
    {...props}
    ref={ref}
  />
))
SheetOverlay.displayName = SheetPrimitive.Overlay.displayName

const sheetVariants = cva(
  "sheet-ease fixed z-50 gap-4 bg-background p-6 shadow-lg overscroll-contain data-[swiped=true]:!animate-none data-[state=closed]:duration-200 data-[state=open]:[animation-duration:420ms] data-[state=open]:animate-in data-[state=closed]:animate-out",
  {
    variants: {
      side: {
        top: "inset-x-0 top-0 border-b data-[state=closed]:slide-out-to-top data-[state=open]:slide-in-from-top",
        bottom:
          "inset-x-0 bottom-0 border-t data-[state=closed]:slide-out-to-bottom data-[state=open]:slide-in-from-bottom",
        left: "inset-y-0 left-0 h-full w-3/4 border-r data-[state=closed]:slide-out-to-left data-[state=open]:slide-in-from-left sm:max-w-sm",
        right:
          "inset-y-0 right-0 h-full w-3/4 border-l data-[state=closed]:slide-out-to-right data-[state=open]:slide-in-from-right sm:max-w-sm",
      },
    },
    defaultVariants: {
      side: "right",
    },
  }
)

const SheetContent = React.forwardRef(({ side = "right", className, overlayClassName, children, handle = false, ...props }, ref) => {
  const onOpenChange = React.useContext(SheetCtx)
  const swipe = useSwipeDismiss({ side, enabled: side !== "top", onDismiss: () => onOpenChange?.(false) })
  return (
    <SheetPortal>
      <ScrollLock />
      <SheetOverlay ref={swipe.setOverlay} className={overlayClassName} />
      <SheetPrimitive.Content
        ref={mergeRefs(ref, swipe.setNode)}
        className={cn(sheetVariants({ side }), className)}
        {...props}
      >
        {handle && (
          <div {...swipe.handleProps} aria-hidden className="mb-1 grid h-7 shrink-0 cursor-grab touch-none place-items-center">
            <span className="h-1 w-9 rounded-full bg-white/25" />
          </div>
        )}
        {!handle && (
          <SheetPrimitive.Close className="absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-full opacity-70 transition-[opacity,background-color] hover:opacity-100 active:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none">
            <X className="h-4 w-4" />
            <span className="sr-only">Close</span>
          </SheetPrimitive.Close>
        )}
        {children}
      </SheetPrimitive.Content>
    </SheetPortal>
  )
})
SheetContent.displayName = SheetPrimitive.Content.displayName

const SheetHeader = ({
  className,
  ...props
}) => (
  <div
    className={cn(
      "flex flex-col space-y-2 text-center sm:text-left",
      className
    )}
    {...props}
  />
)
SheetHeader.displayName = "SheetHeader"

const SheetFooter = ({
  className,
  ...props
}) => (
  <div
    className={cn(
      "flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2",
      className
    )}
    {...props}
  />
)
SheetFooter.displayName = "SheetFooter"

const SheetTitle = React.forwardRef(({ className, ...props }, ref) => (
  <SheetPrimitive.Title
    ref={ref}
    className={cn("text-lg font-semibold text-foreground", className)}
    {...props}
  />
))
SheetTitle.displayName = SheetPrimitive.Title.displayName

const SheetDescription = React.forwardRef(({ className, ...props }, ref) => (
  <SheetPrimitive.Description
    ref={ref}
    className={cn("text-sm text-muted-foreground", className)}
    {...props}
  />
))
SheetDescription.displayName = SheetPrimitive.Description.displayName

export {
  Sheet,
  SheetPortal,
  SheetOverlay,
  SheetTrigger,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetFooter,
  SheetTitle,
  SheetDescription,
}
