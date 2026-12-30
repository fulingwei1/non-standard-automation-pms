import * as React from "react";
import { cn } from "../../lib/utils";
import { FORM_CONTROL_THEME } from "../../lib/formControlTheme";

const Textarea = React.forwardRef(({ className, error, ...props }, ref) => {
  return (
    <textarea
      className={cn(
        FORM_CONTROL_THEME,
        "flex w-full min-h-[100px] rounded-xl text-sm transition-all duration-200",
        "px-4 py-3 resize-none",
        error && "border-red-500/50 focus:border-red-500 focus:ring-red-500/20",
        className,
      )}
      ref={ref}
      {...props}
    />
  );
});
Textarea.displayName = "Textarea";

export { Textarea };
