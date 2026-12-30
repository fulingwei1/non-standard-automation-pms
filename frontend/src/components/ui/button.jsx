import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils";

const buttonVariants = cva(
  // Base styles
  [
    "inline-flex items-center justify-center gap-2",
    "text-sm font-medium whitespace-nowrap",
    "rounded-xl transition-all duration-200",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50",
    "disabled:pointer-events-none disabled:opacity-50",
  ],
  {
    variants: {
      variant: {
        default: [
          "bg-primary",
          "text-primary-foreground",
          "shadow-sm shadow-primary/20",
          "hover:bg-primary/90 hover:shadow-md",
          "active:scale-[0.98]",
        ],
        secondary: [
          "bg-surface-200",
          "text-foreground",
          "border border-border",
          "hover:bg-surface-300/80 dark:hover:bg-surface-300",
        ],
        outline: [
          "border border-border",
          "text-foreground",
          "bg-transparent",
          "hover:bg-surface-200/80 hover:border-primary/40",
        ],
        ghost: [
          "text-muted-foreground",
          "hover:text-foreground hover:bg-surface-200/80 dark:hover:bg-white/[0.05]",
        ],
        destructive: [
          "bg-red-500/10",
          "text-red-700 dark:text-red-400",
          "border border-red-500/20",
          "hover:bg-red-500/20",
        ],
        success: [
          "bg-emerald-500/10",
          "text-emerald-700 dark:text-emerald-400",
          "border border-emerald-500/20",
          "hover:bg-emerald-500/20",
        ],
        link: [
          "text-primary underline-offset-4",
          "hover:underline",
          "p-0 h-auto",
        ],
      },
      size: {
        default: "h-10 px-4 py-2",
        sm: "h-8 px-3 text-xs",
        lg: "h-12 px-6 text-base",
        xl: "h-14 px-8 text-lg",
        icon: "h-10 w-10",
        "icon-sm": "h-8 w-8",
        "icon-lg": "h-12 w-12",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

const Button = React.forwardRef(
  (
    {
      className,
      variant,
      size,
      asChild = false,
      loading = false,
      children,
      ...props
    },
    ref,
  ) => {
    const Comp = asChild ? Slot : "button";
    const isRippleVariant = variant !== "link" && variant !== "ghost";

    const handlePointerDown = (e) => {
      if (isRippleVariant) {
        const rect = e.currentTarget.getBoundingClientRect();
        const x = ((e.clientX - rect.left) / rect.width) * 100;
        const y = ((e.clientY - rect.top) / rect.height) * 100;
        e.currentTarget.style.setProperty("--ripple-x", `${x}%`);
        e.currentTarget.style.setProperty("--ripple-y", `${y}%`);
      }
      props.onPointerDown?.(e);
    };

    return (
      <Comp
        className={cn(
          buttonVariants({ variant, size }),
          isRippleVariant && "btn-ripple",
          className,
        )}
        ref={ref}
        disabled={loading || props.disabled}
        {...props}
        onPointerDown={handlePointerDown}
      >
        {loading ? (
          <>
            <svg
              className="animate-spin h-4 w-4"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
            <span>加载中...</span>
          </>
        ) : (
          children
        )}
      </Comp>
    );
  },
);
Button.displayName = "Button";

export { Button, buttonVariants };
