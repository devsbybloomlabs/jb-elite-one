"use client"

/**
 * The app's one switch (P21 H1): the shadcn wrapper now renders the Squish Switch, so every page that imports `Switch`
 * gets it with no page edits. Same props as the Radix switch (checked, onCheckedChange, disabled, aria-label, ...).
 */
import SquishSwitch from "@/components/ui/motion/SquishSwitch"

const Switch = SquishSwitch
Switch.displayName = "Switch"

export { Switch }
