"use client"

import * as React from "react"
import * as TabsPrimitive from "@radix-ui/react-tabs"

import { cn } from "@/lib/utils"
import { TAB_BASE, TAB_OFF } from "@/lib/tabs"
import { mergeRefs, TabPill, useTabSlide } from "@/components/ui/motion/TabRow"

const Tabs = TabsPrimitive.Root

// the sliding pill and edge fades from TabRow, so Radix tab rows move like every other tab row
const TabsList = React.forwardRef(({ className, children, ...props }, ref) => {
  const slide = useTabSlide()
  return (
    <TabsPrimitive.List
      ref={mergeRefs(slide, ref)}
      data-tab-row=""
      className={cn(
        "relative mb-3 flex h-auto w-full justify-start gap-1 overflow-x-auto bg-transparent p-0 px-1 pb-1 text-white [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className
      )}
      {...props}
    >
      <TabPill />
      {children}
    </TabsPrimitive.List>
  )
})
TabsList.displayName = TabsPrimitive.List.displayName

const TabsTrigger = React.forwardRef(({ className, ...props }, ref) => (
  <TabsPrimitive.Trigger
    ref={ref}
    className={cn(
      TAB_BASE, TAB_OFF, "disabled:pointer-events-none disabled:opacity-50 data-[state=active]:bg-jb/15 data-[state=active]:text-jb-soft data-[state=active]:hover:bg-jb/15",
      className
    )}
    {...props}
  />
))
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName

const TabsContent = React.forwardRef(({ className, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      "mt-2 ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
      className
    )}
    {...props}
  />
))
TabsContent.displayName = TabsPrimitive.Content.displayName

export { Tabs, TabsList, TabsTrigger, TabsContent }
